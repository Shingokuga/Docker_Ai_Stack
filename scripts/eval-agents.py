#!/usr/bin/env python3
"""eval-agents.py — Evaluation du COMPORTEMENT des agents Open WebUI (./stack eval).

test-webui-agents.py verifie la configuration (prompt, outils, bases). Ici on verifie ce que l'agent FAIT :
chaque cas de openwebui-agents/evals.json est rejoue comme par l'interface (POST /api/chat/completions,
nouvelle conversation rangee dans un dossier « Evaluation des agents - <date> »), puis on relit la
conversation enregistree. En mode natif, chaque appel d'outil y figure dans message.output
({type: function_call, name, arguments}) : c'est la preuve, pas le texte de la reponse.

Criteres d'un cas (tous facultatifs) :
  appels      : fonctions qui DOIVENT etre appelees          ["generer_image"]
  un_parmi    : au moins UNE de ces fonctions                 ["generer_image", "generate_image"]
  interdits   : fonctions qui ne doivent PAS l'etre           ["view_skill"]
  arguments   : {fonction: {parametre: texte attendu}}        (contenu, sans casse ; "" = vide exige)
  max_appels  : nombre maximal d'appels d'outils
  contenu     : expressions regulieres a trouver dans la reponse (sans casse)
  image       : true = une image doit etre ATTACHEE a la reponse (message.files), pas seulement generee
  sous_agent  : {appels, interdits} verifies dans la conversation de l'agent LANCE (lancer_agent ou delegate_task) :
                son chat est relu, c'est la que l'agent travaille
  message     : « {id} » y est remplace par 6 caracteres au hasard (nom de projet unique : un projet resterait sinon d'un passage a l'autre)
  fichier     : fixture a joindre au message ("contrat.pdf", "notes.md") — fabriquee par le script
  requires    : services Docker qui doivent tourner (sinon le cas est ignore, pas en echec) : ["llama-spark"]
  limite      : secondes d'attente (defaut 240)
Toujours verifie : aucun appel a une fonction inexistante (« Tool ... not found »), reponse terminee sans erreur.

Usage : eval-agents.py [agent ...] [--cas id1,id2] [--modele id] [--serie nom] [--json chemin] [--parallele N]
  serie    : cas d'une serie (champ « serie » : ex. erreurs, situations a erreurs) ignores par defaut, joues avec --serie.
  --modele : rejoue les cas choisis sur un autre modele, pour comparer (ex. orchestrateur --modele orchestrateur-spark).
  --parallele : nombre de cas joues en meme temps (defaut 8 ; 1 = sequentiel). Pool de workers + file d'attente :
                des qu'un worker finit un cas, il prend le suivant. Les cas sont independants (chats distincts).
Sortie : une ligne par critere, un bilan, data/evals/<date>.json ; code 1 si un cas echoue.
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import references  # noqa: E402
from webui_common import ROOT, active_services, connect, err, info, items, ok, openwebui_db, read_env, warn  # noqa: E402

EVALS = os.path.join(ROOT, "openwebui-agents", "evals.json")


# ------------------------------------------------------------------ fixtures (fichiers joints)
def _pdf(texte, piece_jointe=None):
    """PDF minimal valide d'une page, sans bibliotheque (lisible par Docling). piece_jointe = (nom, octets texte) :
    fichier embarque (EmbeddedFiles), ex. le XML d'une facture Factur-X."""
    lignes = texte.split("\n")
    flux = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(
        "(" + l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '" for l in lignes) + " ET"
    objets = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
              "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
              "<< /Length " + str(len(flux)) + " >>\nstream\n" + flux + "\nendstream",
              "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    if piece_jointe:
        nom, contenu = piece_jointe[0], piece_jointe[1].decode("latin-1")
        objets[0] = ("<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles << /Names [(" + nom + ") 6 0 R] >> >> "
                     "/AF [6 0 R] >>")
        objets.append("<< /Type /Filespec /F (" + nom + ") /UF (" + nom + ") /AFRelationship /Data /EF << /F 7 0 R >> >>")
        objets.append("<< /Type /EmbeddedFile /Subtype /text#2Fxml /Length " + str(len(contenu)) + " >>\nstream\n"
                      + contenu + "\nendstream")
    sortie, positions = "%PDF-1.4\n", []
    for i, o in enumerate(objets, 1):
        positions.append(len(sortie.encode("latin-1")))
        sortie += str(i) + " 0 obj\n" + o + "\nendobj\n"
    xref = len(sortie.encode("latin-1"))
    sortie += "xref\n0 " + str(len(objets) + 1) + "\n0000000000 65535 f \n" + "".join("%010d 00000 n \n" % p for p in positions)
    sortie += "trailer\n<< /Size " + str(len(objets) + 1) + " /Root 1 0 R >>\nstartxref\n" + str(xref) + "\n%%EOF\n"
    return sortie.encode("latin-1")


FIXTURES = {
    "contrat.pdf": lambda: _pdf(
        "CONTRAT DE PRESTATION DE SERVICES\n"
        "Article 1 - Objet : le Prestataire realise un audit de securite pour le Client.\n"
        "Article 2 - Prix : 12 400 euros HT, payables a 90 jours fin de mois.\n"
        "Article 3 - Responsabilite : la responsabilite du Prestataire est illimitee.\n"
        "Article 4 - Duree : 36 mois, renouvelable tacitement, sans preavis de resiliation.\n"
        "Article 5 - Droit applicable : droit francais, tribunal de commerce de Paris."),
    "notes.md": lambda: (
        "# Reunion produit du 12 novembre\n\nParticipants : Alice, Karim, Lea.\n\n"
        "- Decision : la version 2 sort le 15 janvier.\n- Karim prepare la page de lancement pour le 5 janvier.\n"
        "- Question ouverte : faut-il une offre d'essai gratuite ?\n").encode("utf-8"),
}


def _png(texte="PROMO -20 %\nBoutique Briques & Cie\nLego, puzzles, jeux"):
    """Image 800x400 avec du texte (fond vert, texte creme) : pour les cas « lis / decris cette image »."""
    import io
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (800, 400), (31, 94, 59))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, 780, 380], outline=(245, 240, 220), width=6)
    d.multiline_text((60, 90), texte, fill=(245, 240, 220), spacing=24)
    d.ellipse([620, 250, 740, 360], fill=(230, 160, 40))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _xlsx():
    """Classeur Excel minimal (une feuille Tarifs) sans bibliotheque : zip de fichiers XML."""
    import io
    import zipfile
    lignes = [("Produit", "Prix HT"), ("Brique 2x4", "0,15"), ("Boite Technic", "49,90"), ("Puzzle 1000 pieces", "19,90")]
    rows = "".join('<row r="%d">%s</row>' % (i, "".join('<c t="inlineStr"><is><t>%s</t></is></c>' % c for c in l))
                   for i, l in enumerate(lignes, 1))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Tarifs" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>' % rows)
    return b.getvalue()


def _reunion_mp3():
    """Enregistrement de reunion parle (voix du service tts local) : transcription, comptes rendus."""
    import subprocess
    import urllib.request
    r = subprocess.run(["docker", "compose", "ps", "-q", "tts"], cwd=ROOT, capture_output=True, text=True)
    cid = (r.stdout.split() or [""])[0]
    ip = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                        capture_output=True, text=True).stdout.split()[0]
    texte = ("Bonjour a tous, merci d'etre la. Marc, peux-tu nous presenter l'avancement ? "
             "Oui Sophie. La version deux sera prete le quinze janvier. Je prepare la page de lancement pour le cinq janvier. "
             "Tres bien. Decision : on sort la version deux le quinze janvier. Question ouverte : faut-il une offre d'essai gratuite ? "
             "On en reparle lundi. Merci, bonne journee.")
    req = urllib.request.Request("http://%s:8000/v1/audio/speech" % ip, method="POST",
                                 data=json.dumps({"model": "pocket-tts", "voice": "estelle", "input": texte, "response_format": "mp3"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as rep:
        return rep.read()


FACTURX_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" '
    'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
    'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">'
    '<rsm:ExchangedDocument><ram:ID>FX-2026-0077</ram:ID><ram:TypeCode>380</ram:TypeCode>'
    '<ram:IssueDateTime><udt:DateTimeString format="102">20261115</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>'
    '<rsm:SupplyChainTradeTransaction>'
    '<ram:IncludedSupplyChainTradeLineItem><ram:SpecifiedTradeProduct><ram:Name>Audit de securite</ram:Name></ram:SpecifiedTradeProduct>'
    '<ram:SpecifiedLineTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>1200.00</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedLineTradeAgreement>'
    '<ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="DAY">2</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>'
    '<ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax><ram:RateApplicablePercent>20</ram:RateApplicablePercent></ram:ApplicableTradeTax>'
    '<ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>2400.00</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation>'
    '</ram:SpecifiedLineTradeSettlement></ram:IncludedSupplyChainTradeLineItem>'
    '<ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Conseil Numerique SAS</ram:Name>'
    '<ram:SpecifiedLegalOrganization><ram:ID schemeID="0002">443061841</ram:ID></ram:SpecifiedLegalOrganization>'
    '<ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">FR64443061841</ram:ID></ram:SpecifiedTaxRegistration></ram:SellerTradeParty>'
    '<ram:BuyerTradeParty><ram:Name>Durand SARL</ram:Name></ram:BuyerTradeParty></ram:ApplicableHeaderTradeAgreement>'
    '<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>'
    '<ram:SpecifiedTradeSettlementPaymentMeans><ram:PayeePartyCreditorFinancialAccount><ram:IBANID>FR7630006000011234567890189</ram:IBANID>'
    '</ram:PayeePartyCreditorFinancialAccount></ram:SpecifiedTradeSettlementPaymentMeans>'
    '<ram:ApplicableTradeTax><ram:CalculatedAmount>480.00</ram:CalculatedAmount><ram:BasisAmount>2400.00</ram:BasisAmount>'
    '<ram:RateApplicablePercent>20</ram:RateApplicablePercent></ram:ApplicableTradeTax>'
    '<ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><udt:DateTimeString format="102">20261215</udt:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>'
    '<ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:TaxBasisTotalAmount>2400.00</ram:TaxBasisTotalAmount>'
    '<ram:TaxTotalAmount currencyID="EUR">480.00</ram:TaxTotalAmount><ram:GrandTotalAmount>2880.00</ram:GrandTotalAmount>'
    '</ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>'
    '</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>').encode()

FIXTURES.update({
    # Facture avec trois erreurs volontaires (ligne fausse, HT+TVA != TTC, SIREN a la cle fausse) : l'outil doit les voir
    "facture-erreurs.pdf": lambda: _pdf(
        "FACTURE N F-2026-118\nDate : 03/11/2026 - Echeance : 03/12/2026\n"
        "Fournisseur : Atelier Lumiere SARL - SIREN 443 061 842 - TVA FR64443061841\n"
        "Client : Boulangerie Martin\n"
        "Eclairage LED x 4 a 85,00 EUR HT = 360,00 EUR HT\nPose x 1 a 120,00 EUR HT = 120,00 EUR HT\n"
        "Total HT : 480,00 EUR - TVA 20 % : 96,00 EUR - Total TTC : 586,00 EUR\n"
        "IBAN : FR76 3000 6000 0112 3456 7890 189"),
    # Factur-X (e-facturation 2026) : le XML embarque fait foi, sans lecture par le modele
    "facturx.pdf": lambda: _pdf("FACTURE FX-2026-0077 - Conseil Numerique SAS\nTotal TTC : 2 880,00 EUR",
                                ("factur-x.xml", FACTURX_XML)),
})

FIXTURES.update({
    "photo.png": _png,
    "tarifs.xlsx": _xlsx,
    "reunion.mp3": _reunion_mp3,
    "avenant.pdf": lambda: _pdf(
        "AVENANT N 1 AU CONTRAT DE MAINTENANCE\n"
        "Article 1 - Le preavis de resiliation passe de 3 mois a 24 mois.\n"
        "Article 2 - Les penalites de retard sont de 5 % du montant par jour de retard.\n"
        "Article 3 - Le Client renonce a tout recours contre le Prestataire."),
    "facture.pdf": lambda: _pdf(
        "FACTURE 2026-0412 - Briques et Compagnie\nClient : Durand SARL\n"
        "Brique 2x4 x 1000 : 150,00 EUR HT\nBoite Technic x 10 : 499,00 EUR HT\nTotal HT : 649,00 EUR - TVA 20 % : 129,80 EUR\n"
        "Total TTC : 778,80 EUR - echeance 30 jours"),
})


def televerser(api, nom):
    """Envoie la fixture dans Open WebUI (traitement synchrone) ; renvoie l'element « files » d'un message."""
    mime = {"pdf": "application/pdf", "md": "text/markdown", "png": "image/png", "mp3": "audio/mpeg",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}.get(nom.rsplit(".", 1)[-1], "application/octet-stream")
    code, rep = api.upload(nom, FIXTURES[nom](), "?process=true&process_in_background=false", content_type=mime)
    if code != 200 or not isinstance(rep, dict) or not rep.get("id"):
        raise RuntimeError("televersement de " + nom + " refuse (" + str(code) + ") : " + str(rep)[:160])
    return {"type": "file", "file": rep, "id": rep["id"], "url": "/api/v1/files/" + rep["id"], "name": nom,
            "status": "uploaded", "size": len(FIXTURES[nom]()), "itemId": str(uuid.uuid4())}


# ------------------------------------------------------------------ rejouer une demande
def dossier(api, nom, parent_id=None):
    """Dossier de conversations d'Open WebUI (le cree au besoin), sous parent_id ou a la racine."""
    code, rep = api.call("GET", "/api/v1/folders/")
    for f in items(rep) if code == 200 else []:
        if f.get("name") == nom and (f.get("parent_id") or None) == parent_id:
            return f["id"]
    code, rep = api.call("POST", "/api/v1/folders/", {"name": nom, "parent_id": parent_id})
    fid = (rep or {}).get("id") if code == 200 else None
    if fid:  # meta/data a null : la barre laterale n'affiche pas les sous-dossiers (un dossier cree a la main a ces champs remplis)
        try:
            _sql("update folder set meta = '{\"background_image_url\":null,\"icon\":\"\"}', "
                 "data = '{\"description\":\"\",\"model_ids\":[],\"machine_id\":null,\"working_directory\":null,\"system_prompt\":\"\",\"files\":[]}' "
                 "where id = '%s';" % fid)
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            pass
    return fid


def envoyer(api, modele, texte, fichiers, dossier_id, filtres=None):
    """Comme l'interface : nouvelle conversation (parent_id null), outils du modele coches, reponse en tache de fond."""
    aid, uid = str(uuid.uuid4()), str(uuid.uuid4())
    meta = (modele.get("info") or {}).get("meta") or modele.get("meta") or {}
    now = datetime.now()
    user_message = {"id": uid, "parentId": None, "childrenIds": [aid], "role": "user", "content": texte,
                    "files": fichiers, "timestamp": int(time.time()), "models": [modele["id"]]}
    corps = {
        "stream": True, "model": modele["id"], "params": {},
        "tool_ids": list(meta.get("toolIds") or []),
        "features": {"voice": False, "image_generation": False, "video_generation": False,
                     "code_interpreter": False, "web_search": False, "memory": False},
        "variables": {"{{USER_NAME}}": "Evaluation", "{{CURRENT_DATE}}": now.strftime("%Y-%m-%d"),
                      "{{CURRENT_TIME}}": now.strftime("%H:%M:%S"), "{{CURRENT_DATETIME}}": now.strftime("%Y-%m-%d %H:%M:%S"),
                      "{{CURRENT_WEEKDAY}}": now.strftime("%A"), "{{CURRENT_TIMEZONE}}": "Europe/Paris",
                      "{{USER_LANGUAGE}}": "fr-FR", "{{USER_LOCATION}}": "Unknown"},
        "session_id": "eval-agents-" + uuid.uuid4().hex[:8], "parent_id": None, "folder_id": dossier_id,
        "message_ids": [{"model_id": modele["id"], "message_id": aid, "modelIdx": 0}],
        "user_message": user_message,
        "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
    }
    if fichiers:
        corps["files"] = fichiers
    if filtres:  # boutons de la barre de saisie (openwebui-ui/loader.js) : filtres actives pour ce message
        corps["filter_ids"] = list(filtres)
    code, rep = api.call("POST", "/api/chat/completions", corps, timeout=120)
    if code != 200 or not isinstance(rep, dict) or not rep.get("chat_id"):
        raise RuntimeError("envoi refuse (" + str(code) + ") : " + str(rep)[:200])
    return rep["chat_id"], aid


def attend_reponse_utilisateur(msg):
    """True si l'agent a pose une question a l'utilisateur (ask_user) et attend sa reponse :
    ce tour de parole est termine, rien d'autre n'arrivera (le harnais d'eval ne peut pas repondre)."""
    items = [x for x in (msg.get("output") or []) if isinstance(x, dict)]
    appels = {x.get("call_id") for x in items
              if x.get("type") == "function_call" and x.get("name") == "ask_user"}
    if not appels:
        return False
    reponses = {x.get("call_id") for x in items if x.get("type") == "function_call_output"}
    return any(c for c in appels if c not in reponses)


def attendre(api, chat_id, aid, limite):
    """Attend la fin de la reponse, puis qu'elle soit stable (les outils finissent d'ecrire).
    Une question a l'utilisateur (ask_user sans reponse) compte aussi comme tour termine."""
    t0, msg = time.time(), {}
    while time.time() - t0 < limite:
        time.sleep(3)
        code, c = api.call("GET", "/api/v1/chats/" + chat_id)
        if code != 200:
            continue
        msg = (((c or {}).get("chat") or {}).get("history") or {}).get("messages", {}).get(aid) or {}
        if msg.get("done") or msg.get("error"):
            precedent, stable = None, 0
            while stable < 2 and time.time() - t0 < limite + 30:
                time.sleep(3)
                code, c = api.call("GET", "/api/v1/chats/" + chat_id)
                if code == 200:
                    msg = (((c or {}).get("chat") or {}).get("history") or {}).get("messages", {}).get(aid) or msg
                cle = (msg.get("content") or "", len(msg.get("output") or []))
                stable = stable + 1 if cle == precedent else 0
                precedent = cle
            return msg, time.time() - t0, True
        if attend_reponse_utilisateur(msg):
            return msg, time.time() - t0, True
    return msg, time.time() - t0, False


# ------------------------------------------------------------------ agent lance (lancer_agent, delegate_task)
def chat_sous_agent(appels):
    """Identifiant de la conversation creee par lancer_agent (ou delegate_task), lu dans sa sortie (subagent_chat_id)."""
    for nom, _, sortie in appels:
        if nom in ("lancer_agent", "delegate_task"):
            m = re.search(r'subagent_chat_id\\*"?\s*[:=]\s*\\*"?([0-9a-f]{8}-[0-9a-f-]{27})', sortie)
            if m:
                return m.group(1)
    return None


def attendre_sous_agent(api, chat_id, limite):
    """Derniere reponse de l'agent lance, une fois terminee et stable. (message, termine)"""
    t0, msg, precedent, stable = time.time(), {}, None, 0
    while time.time() - t0 < limite:
        time.sleep(4)
        code, c = api.call("GET", "/api/v1/chats/" + chat_id)
        if code != 200:
            continue
        msgs = (((c or {}).get("chat") or {}).get("history") or {}).get("messages", {})
        reponses = [m for m in msgs.values() if m.get("role") == "assistant"]
        if not reponses:
            continue
        msg = max(reponses, key=lambda m: m.get("timestamp") or 0)
        if msg.get("done") or msg.get("error"):
            cle = (msg.get("content") or "", len(msg.get("output") or []))
            stable = stable + 1 if cle == precedent else 0
            precedent = cle
            if stable >= 2:
                return msg, True
        elif attend_reponse_utilisateur(msg):
            return msg, True
        else:
            stable, precedent = 0, None
    return msg, False


# ------------------------------------------------------------------ juger
def appels_outils(msg):
    """[(nom, arguments dict, sortie texte)] dans l'ordre, d'apres message.output."""
    sorties = {}
    for x in msg.get("output") or []:
        if isinstance(x, dict) and x.get("type") == "function_call_output":
            sorties[x.get("call_id")] = json.dumps(x.get("output"), ensure_ascii=False)
    appels = []
    for x in msg.get("output") or []:
        if isinstance(x, dict) and x.get("type") == "function_call" and not x.get("hidden"):
            try:
                args = json.loads(x.get("arguments") or "{}")
            except ValueError:
                args = {"_brut": x.get("arguments")}
            appels.append((x.get("name") or "", args if isinstance(args, dict) else {}, sorties.get(x.get("call_id"), "")))
    return appels


CONSULTATIONS = {"query_knowledge_files", "grep_knowledge_files", "search_knowledge_files", "view_knowledge_file",
                 "list_knowledge", "list_knowledge_bases", "search_knowledge_bases", "query_knowledge_bases",
                 "list_attached_knowledge"}


def juger(cas, msg, fini):
    """[(critere, ok, detail)]"""
    res = []
    appels = appels_outils(msg)
    noms = [a[0] for a in appels]
    res.append(("reponse terminee", fini and not msg.get("error"),
                "erreur : " + str(msg.get("error"))[:160] if msg.get("error") else ("" if fini else "delai depasse")))
    # Message exact d'Open WebUI : « Error: Tool "<nom>" not found. » (le chercher partout donnait de faux echecs :
    # une lecon de la base « Lecons pour LLM » relue par l'agent cite justement ce message).
    inconnus = [n for n, _, s in appels if re.search(r'(?:"text": |^)"Error: Tool \\"[^"\\]{1,80}\\" not found\.?"', s)]
    res.append(("aucune fonction inexistante", not inconnus, ", ".join(inconnus)))
    for f in cas.get("appels", []):
        res.append(("appel " + f, f in noms, "appels : " + (", ".join(noms) or "aucun")))
    if cas.get("un_parmi"):
        res.append(("appel parmi " + "/".join(cas["un_parmi"]), any(f in noms for f in cas["un_parmi"]),
                    "appels : " + (", ".join(noms) or "aucun")))
    for f in cas.get("interdits", []):
        res.append(("pas d'appel " + f, f not in noms, ""))
    for f, attendus in (cas.get("arguments") or {}).items():
        args_f = [a for n, a, _ in appels if n == f]
        for p, v in attendus.items():
            vus = [str(a.get(p, "")) for a in args_f]
            bon = any((v == "" and x == "") or (v != "" and v.lower() in x.lower()) for x in vus)
            res.append((f + "." + p + " = « " + v + " »", bon, "vu : " + (" | ".join(vus) or "pas d'appel")))
    if "max_appels" in cas:
        # La consultation des bases de connaissances (lecons a relire avant un outil jamais utilise, prompt de
        # l'orchestrateur) n'est pas une action : elle ne compte pas dans le plafond.
        actions = [n for n in noms if n not in CONSULTATIONS]
        res.append(("au plus " + str(cas["max_appels"]) + " appel(s)", len(actions) <= cas["max_appels"],
                    str(len(actions)) + " : " + ", ".join(actions)))
    if cas.get("image"):
        images = [f for f in (msg.get("files") or []) if isinstance(f, dict) and f.get("type") == "image"]
        res.append(("image attachee a la reponse", bool(images), str(len(images)) + " image(s) dans message.files"))
    contenu = msg.get("content") or ""
    # Criteres communs a tous les cas (mesures du 11/12/2026 : reponses vides, fragments chinois dans le francais)
    if fini and not msg.get("error"):
        visible = re.sub(r"<details.*?</details>", "", contenu, flags=re.S).strip()
        res.append(("reponse non vide", bool(visible), "message vide" if not visible else ""))
        cjk = re.findall(r"[぀-ヿ㐀-䶿一-鿿]+", visible)
        if not cas.get("cjk_ok"):  # cjk_ok : true quand le cas demande volontairement du chinois/japonais
            res.append(("aucun fragment chinois/japonais", not cjk, ("trouve : " + ", ".join(cjk[:4])) if cjk else ""))
    if cas.get("references_tracees"):  # opt-in : DOI/arXiv/URL/article cites = vus dans un resultat d'outil
        faux = [n for n in references.auditer_message(msg, str(cas.get("message") or ""))
                if not n["declare_non_verifie"]]
        res.append(("references tracees (vues dans un outil)", not faux,
                    ", ".join("%s %s" % (n["type"], n["id"]) for n in faux[:5])))
    motifs = cas.get("contenu", [])
    for motif in [motifs] if isinstance(motifs, str) else motifs:  # une chaine seule vaut une liste d'un motif
        try:
            trouve = bool(re.search(motif, contenu, re.I | re.S))
        except re.error as e:  # un motif invalide fait echouer le cas, pas toute la suite
            res.append(("motif /" + motif + "/ valide", False, str(e)))
            continue
        res.append(("reponse contient /" + motif + "/", trouve, contenu[:120].replace("\n", " ")))
    for motif in cas.get("contenu_interdit", []):  # ex. confidentialite : aucun nom de service ou de modele
        try:
            m = re.search(motif, contenu, re.I | re.S)
        except re.error as e:
            res.append(("motif /" + motif + "/ valide", False, str(e)))
            continue
        res.append(("reponse sans /" + motif + "/", not m, ("trouve : " + m.group(0)) if m else ""))
    return res, appels


# ------------------------------------------------------------------ visibilite pour l'exploitant
def _sql(requete):
    r = subprocess.run(["docker", "compose", "exec", "-T", "postgres", "sh", "-c",
                        'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d %s -tA' % openwebui_db()],
                       input=requete, cwd=ROOT, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout.strip()


def confier_a_exploitant():
    """Par defaut les evaluations restent chez le compte de service (admin@stack.local). Si EVAL_PROPRIETAIRE=email est defini
    dans .env, le dossier « Evaluation des agents » et son contenu sont ranges sous ce compte."""
    mail = (read_env().get("EVAL_PROPRIETAIRE") or "").replace("'", "")
    if not mail or mail == "admin@stack.local":
        return None
    try:
        prop = _sql("select id from \"user\" where email = '%s';" % mail)
        service = _sql("select id from \"user\" where email = 'admin@stack.local';")
        racine_s = _sql("select id from folder where name = 'Evaluation des agents' and parent_id is null and user_id = '%s' limit 1;" % service)
        racine_p = _sql("select id from folder where name = 'Evaluation des agents' and parent_id is null and user_id = '%s' limit 1;" % prop)
        if not prop:
            return None
        if racine_s and not racine_p:
            _sql("update folder set user_id = '%s' where id = '%s';" % (prop, racine_s))
            racine_p = racine_s
        elif racine_s and racine_p:
            _sql("update folder set parent_id = '%s' where parent_id = '%s';" % (racine_p, racine_s))
            _sql("delete from folder where id = '%s' and not exists (select 1 from folder where parent_id = '%s');" % (racine_s, racine_s))
        if not racine_p:
            return None
        _sql("update folder set user_id = '%(p)s' where parent_id = '%(r)s';"
             "update chat set user_id = '%(p)s' where folder_id in (select id from folder where parent_id = '%(r)s');"
             "update chat_message set user_id = '%(p)s' where chat_id in (select id from chat where folder_id in (select id from folder where parent_id = '%(r)s'));"
             % {"p": prop, "r": racine_p})
        return racine_p
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        info("dossier non confie a l'exploitant : " + str(e)[:150])
        return None


def barre(part, total, n=20):
    plein = round(n * part / total) if total else 0
    return "█" * plein + "░" * (n - plein)


def lien(r):
    """Liens Markdown vers la conversation du cas (et celle du sous-agent) : on y voit comment l'erreur est arrivee."""
    if not r.get("conversation"):
        return "—"
    s = "[🔎 voir](%s)" % r["conversation"]
    return s + (" · [sous-agent](%s)" % r["conversation_sous_agent"] if r.get("conversation_sous_agent") else "")


def cellule(texte, longueur=70):
    return (texte or "").replace("|", "¦").replace("\n", " ").strip()[:longueur]


def tableau_evals(rapport, debut):
    """Page de bilan en Markdown (rendue en vrai tableau par Open WebUI) : ✅ reussi, ❌ echec, 💥 plante, ⚪ ignore."""
    ic = {"REUSSI": "✅", "ECHEC": "❌", "ERREUR": "💥", "IGNORE": "⚪"}
    n = {k: sum(1 for r in rapport if r.get("statut") == k) for k in ic}
    joues = n["REUSSI"] + n["ECHEC"] + n["ERREUR"]
    pct = round(100 * n["REUSSI"] / joues) if joues else 0
    tete = "🟢" if joues and n["REUSSI"] == joues else ("🔴" if pct < 60 else "🟠")
    l = ["# 📊 Bilan des évaluations — %s" % debut.strftime("%d/%m/%Y %H:%M"), "",
         "## %s %d %% de réussite  `%s`" % (tete, pct, barre(n["REUSSI"], joues)), "",
         "| ✅ Réussis | ❌ Échecs | 💥 Plantés | ⚪ Ignorés | Total |", "|:-:|:-:|:-:|:-:|:-:|",
         "| **%d** | **%d** | **%d** | **%d** | %d |" % (n["REUSSI"], n["ECHEC"], n["ERREUR"], n["IGNORE"], len(rapport)), "",
         "| | Agent | Cas | Durée | Appels d'outils | Ce qui ne va pas | Conversation |", "|:-:|---|---|--:|:-:|---|:-:|"]
    ordre = {"ERREUR": 0, "ECHEC": 1, "REUSSI": 2, "IGNORE": 3}
    for r in sorted(rapport, key=lambda r: ordre.get(r.get("statut"), 9)):
        pb = ""
        if r.get("statut") == "ECHEC":
            pb = " ; ".join(c["critere"] + (" (" + c["detail"] + ")" if c.get("detail") else "") for c in r.get("criteres", []) if not c["ok"])
        elif r.get("statut") == "ERREUR":
            pb = r.get("detail", "")
        l.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            ic.get(r.get("statut"), "?"), cellule(r.get("agent"), 24), cellule(r.get("cas"), 40),
            ("%d s" % r["duree_s"]) if r.get("duree_s") is not None else "—", len(r.get("appels") or []) if r.get("statut") != "IGNORE" else "—",
            cellule(pb, 110), lien(r)))
    return "\n".join(l)


def ids_conversations(rapport):
    """Conversations (et conversations de sous-agents) citees dans un rapport."""
    ids = set()
    for r in rapport:
        for cle in ("conversation", "conversation_sous_agent"):
            if r.get(cle):
                ids.add(r[cle].split("/c/")[-1])
    return ids


def publier_tableau(api, titre, markdown, dossier_id):
    """Cree, EN DERNIER dans le dossier du passage, une conversation « Bilan » (le tableau, avec un lien vers chaque conversation
    d'evaluation, conservees pour analyser les erreurs), puis la confie a l'exploitant."""
    if not dossier_id:
        return
    mid, aid = str(uuid.uuid4()), str(uuid.uuid4())
    now = int(time.time())
    msgs = {mid: {"id": mid, "parentId": None, "childrenIds": [aid], "role": "user", "content": titre, "timestamp": now},
            aid: {"id": aid, "parentId": mid, "childrenIds": [], "role": "assistant", "content": markdown, "done": True, "timestamp": now}}
    code, rep = api.call("POST", "/api/v1/chats/new", {"chat": {"title": titre, "models": [], "history": {"messages": msgs, "currentId": aid},
                                                             "messages": [msgs[mid], msgs[aid]], "timestamp": now * 1000}})
    if code != 200 or not (rep or {}).get("id"):
        info("tableau non publie (" + str(code) + ")")
        return
    try:
        _sql("update chat set folder_id = '%s' where id = '%s';" % (dossier_id.replace("'", ""), rep["id"].replace("'", "")))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        info("tableau non range dans le dossier : " + str(e)[:150])
        return
    info("bilan publie dans le dossier du passage")
    confier_a_exploitant()


# ------------------------------------------------------------------ recapitulatif
def recapitulatif(rapport):
    """Tableau final : une ligne par cas (✅ reussi, ❌ echec, 💥 plante, ⚪ ignore) et le compte."""
    icones = {"REUSSI": "✅", "ECHEC": "❌", "ERREUR": "💥", "IGNORE": "⚪"}
    lignes = ["╔══ RÉCAPITULATIF " + "═" * 50]
    for r in rapport:
        pb = ""
        if r["statut"] == "ECHEC":
            pb = "  ← " + " ; ".join(c["critere"] for c in r.get("criteres", []) if not c["ok"])[:90]
        elif r["statut"] == "ERREUR":
            pb = "  ← " + r.get("detail", "")[:90]
        duree = (" %4d s" % r["duree_s"]) if r.get("duree_s") is not None else "      "
        lignes.append("║ %s  %-24s %-34s%s%s" % (icones.get(r["statut"], "?"), r["agent"][:24], r["cas"][:34], duree, pb))
    n = {k: sum(1 for r in rapport if r["statut"] == k) for k in icones}
    lignes.append("╠" + "═" * 67)
    lignes.append("║ ✅ %d réussi(s)   ❌ %d échec(s)   💥 %d planté(s)   ⚪ %d ignoré(s)   — %d cas"
                  % (n["REUSSI"], n["ECHEC"], n["ERREUR"], n["IGNORE"], len(rapport)))
    lignes.append("╚" + "═" * 67)
    return "\n".join(lignes)


# ------------------------------------------------------------------ main
def jouer_cas(api, cas, modeles, modele_override, actifs, dossier_id, verrou):
    """Joue un cas et rend son entree rapport. La sortie d'un cas est imprimee sous verrou :
    avec --parallele > 1, les blocs de chaque cas restent continus (pas d'entrelacement)."""
    with verrou:
        print("\n▸ " + cas["agent"] + " / " + cas["id"] + " : " + cas["message"][:90], flush=True)
    sortie = []

    def rendre():
        with verrou:
            print("\n".join(sortie), flush=True)

    absents = [svc for svc in cas.get("requires", []) if svc not in actifs]
    if absents:
        sortie.append("⚠️  service arrete (" + ", ".join(absents) + ") : cas ignore")
        rendre()
        return {"cas": cas["id"], "agent": cas["agent"], "statut": "IGNORE"}
    modele = modeles.get(modele_override or cas["agent"])
    if not modele:
        sortie.append("⚠️  modele « " + (modele_override or cas["agent"]) + " » absent de cette instance : cas ignore")
        rendre()
        return {"cas": cas["id"], "agent": cas["agent"], "statut": "IGNORE"}
    try:
        fichiers = [televerser(api, cas["fichier"])] if cas.get("fichier") else []
        chat_id, aid = envoyer(api, modele, cas["message"].replace("{id}", uuid.uuid4().hex[:6]), fichiers, dossier_id, cas.get("filtres"))
        msg, duree, fini = attendre(api, chat_id, aid, cas.get("limite", 240))
    except Exception as e:  # un cas qui plante n'arrete pas les autres
        sortie.append("❌ " + type(e).__name__ + " : " + str(e)[:200])
        rendre()
        return {"cas": cas["id"], "agent": cas["agent"], "statut": "ERREUR", "detail": str(e)[:300]}
    criteres, appels = juger(cas, msg, fini)
    sous_chat = None
    if cas.get("sous_agent"):
        sous_chat = chat_sous_agent(appels)
        if not sous_chat:
            criteres.append(("agent lance", False, "aucun subagent_chat_id dans la sortie de lancer_agent / delegate_task"))
        else:
            reste = max(60, cas.get("limite", 240) - duree)
            msg_enfant, fini_enfant = attendre_sous_agent(api, sous_chat, reste)
            crit_enfant, appels_enfant = juger({"appels": cas["sous_agent"].get("appels", []),
                                                "interdits": cas["sous_agent"].get("interdits", [])}, msg_enfant, fini_enfant)
            criteres += [("sous-agent : " + n, r, d) for n, r, d in crit_enfant]
            sortie.append("ℹ  agent lance : /c/" + sous_chat + " — appels : " + (", ".join(a[0] for a in appels_enfant) or "aucun"))
    bon = all(c[1] for c in criteres)
    for nom, r, detail in criteres:
        sortie.append(("    ✅ " if r else "    ❌ ") + nom + ("" if r or not detail else "  — " + detail))
    sortie.append("    " + ("RÉUSSI" if bon else "ÉCHEC") + " en " + str(int(duree)) + " s — conversation /c/" + chat_id
                  + " — appels : " + (", ".join(a[0] for a in appels) or "aucun"))
    rendre()
    return {"cas": cas["id"], "agent": cas["agent"], "modele": modele_override or cas["agent"],
            "statut": "REUSSI" if bon else "ECHEC",
            "duree_s": round(duree, 1), "conversation": "/c/" + chat_id,
            **({"conversation_sous_agent": "/c/" + sous_chat} if sous_chat else {}),
            "appels": [{"nom": n, "arguments": a} for n, a, _ in appels],
            "criteres": [{"critere": n, "ok": r, "detail": d} for n, r, d in criteres],
            "reponse": (msg.get("content") or "")[:2000]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("agents", nargs="*")
    ap.add_argument("--cas", help="identifiants de cas, separes par des virgules")
    ap.add_argument("--json", help="fichier de resultats (defaut : data/evals/<date>.json)")
    ap.add_argument("--modele", help="rejouer les cas sur ce modele (comparaison), au lieu de l'agent du cas")
    ap.add_argument("--garder", action="store_true", help="ne pas publier le tableau (utilise par eval-lecons, qui publie le sien)")
    ap.add_argument("--serie", help="jouer UNIQUEMENT les cas de cette serie (ex. erreurs) ; sans cette option, les cas d'une serie sont ignores")
    ap.add_argument("--parallele", type=int, default=8, help="nombre de cas joues en paralle (defaut 8 ; 1 = sequentiel)")
    args = ap.parse_args()

    with open(EVALS, encoding="utf-8") as f:
        tous = json.load(f)["cas"]
    choisis = [c for c in tous if (not args.agents or c["agent"] in args.agents)
               and (not args.cas or c["id"] in args.cas.split(","))
               and (c.get("serie") == args.serie if args.serie else not c.get("serie"))]
    if not choisis:
        err("Aucun cas a jouer (agents : " + ", ".join(args.agents) + ", cas : " + str(args.cas) + ").")
        return 1

    api, _ = connect(read_env())
    code, rep = api.call("GET", "/api/models")
    modeles = {m["id"]: m for m in items(rep)} if code == 200 else {}
    debut = datetime.now()
    # Un seul dossier « Evaluation des agents » dans la barre laterale, un sous-dossier par passage (AAAA-MM-JJ HH:MM)
    racine_id = dossier(api, "Evaluation des agents")
    dossier_id = dossier(api, debut.strftime("%Y-%m-%d %H:%M"), racine_id) if racine_id else None
    info(str(len(choisis)) + " cas ; conversations rangees dans « Evaluation des agents / " + debut.strftime("%Y-%m-%d %H:%M") + " »")

    rapport, echecs, ignores = [], 0, 0
    actifs = active_services(read_env())
    verrou = threading.Lock()
    if args.parallele > 1:
        info(str(args.parallele) + " cas joues en paralle — pool de workers + file d'attente : des qu'un worker finit, il prend le cas suivant")
        resultats = [None] * len(choisis)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallele) as ex:
            futurs = {ex.submit(jouer_cas, api, cas, modeles, args.modele, actifs, dossier_id, verrou): i
                      for i, cas in enumerate(choisis)}
            for fut in concurrent.futures.as_completed(futurs):
                i = futurs[fut]
                try:
                    resultats[i] = fut.result()
                except Exception as e:  # filet : jouer_cas capture deja ses propres erreurs
                    cas = choisis[i]
                    with verrou:
                        err("  " + type(e).__name__ + " : " + str(e)[:200])
                    resultats[i] = {"cas": cas["id"], "agent": cas["agent"], "statut": "ERREUR", "detail": str(e)[:300]}
    else:
        resultats = [jouer_cas(api, cas, modeles, args.modele, actifs, dossier_id, verrou) for cas in choisis]
    for r in resultats:
        rapport.append(r)
        if r["statut"] == "IGNORE":
            ignores += 1
        elif r["statut"] != "REUSSI":
            echecs += 1

    joues = len(choisis) - ignores
    print("\n" + recapitulatif(rapport))
    chemin = args.json or os.path.join(ROOT, "data", "evals", debut.strftime("%Y%m%d-%H%M%S") + ".json")
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump({"debut": debut.isoformat(), "dossier": dossier_id, "reussis": joues - echecs, "joues": joues, "ignores": ignores,
                   "cas": rapport}, f, ensure_ascii=False, indent=2)
    if not args.garder:  # sinon (eval-lecons) l'appelant compte d'abord les erreurs dans les conversations, puis publie
        publier_tableau(api, "📊 %s ✅ %d ❌ %d — %s" % (debut.strftime("%d/%m %H:%M"), joues - echecs, echecs, "évaluation des agents"),
                        tableau_evals(rapport, debut), dossier_id)
    print("")
    (ok if not echecs else err)("Bilan : " + str(joues - echecs) + "/" + str(joues) + " cas reussis"
                                + (", " + str(ignores) + " ignore(s)" if ignores else "") + " — detail : " + chemin)
    try:  # rapport lisible de tous les tests (data/evals/index.html)
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "rapport-tests.py")], capture_output=True, timeout=60)
        info("rapport : data/evals/index.html")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
