"""
title: Extraction de factures
author: Stack Universelle AI
version: 1.0.0
description: Lit une facture (PDF, scan, image, Word) jointe a la conversation et en extrait les champs comptables (fournisseur, SIREN/SIRET, TVA intracommunautaire, numero, dates, lignes, HT/TVA/TTC, IBAN), puis CONTROLE les calculs et les identifiants. Factur-X : le XML embarque est lu tel quel. Export Excel de plusieurs factures. Tout reste sur le serveur.
requirements: httpx, pydantic, pypdf, openpyxl
"""

import asyncio
import inspect
import io
import json
import re
from datetime import date, datetime

import httpx
from pydantic import BaseModel, Field

# ---------------------------------------------------------------- controles (sans LLM, testables)
TAUX_FRANCE = {0.0, 2.1, 5.5, 8.5, 10.0, 20.0}  # 8,5 : DOM ; 2,1 : presse, medicaments rembourses


def _chiffres(x) -> str:
    return re.sub(r"\D", "", str(x or ""))


def luhn(nombre: str) -> bool:
    if not nombre or not nombre.isdigit():
        return False
    total = 0
    for i, c in enumerate(reversed(nombre)):
        d = int(c) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def siren_valide(siren) -> bool:
    s = _chiffres(siren)
    return len(s) == 9 and luhn(s)


def siret_valide(siret) -> bool:
    s = _chiffres(siret)
    if len(s) != 14:
        return False
    if s.startswith("356000000"):  # La Poste : somme des chiffres multiple de 5 (exception officielle INSEE)
        return sum(int(c) for c in s) % 5 == 0
    return luhn(s)


def tva_fr_valide(tva) -> bool:
    """FR + cle (2 chiffres) + SIREN ; cle = (12 + 3 * (SIREN mod 97)) mod 97."""
    t = re.sub(r"[\s.\-]", "", str(tva or "")).upper()
    m = re.fullmatch(r"FR(\d{2})(\d{9})", t)
    if not m:
        return False
    return int(m.group(1)) == (12 + 3 * (int(m.group(2)) % 97)) % 97


def iban_valide(iban) -> bool:
    i = re.sub(r"\s", "", str(iban or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", i):
        return False
    n = "".join(str(int(c, 36)) for c in i[4:] + i[:4])
    return int(n) % 97 == 1


def _nombre(x):
    if x is None or x == "":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace(" ", "").replace("\xa0", "").replace(" ", "").replace("€", "").replace("EUR", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _date(x):
    try:
        return datetime.strptime(str(x)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def controler(f: dict) -> list:
    """Liste de (niveau, message) ; niveau = "erreur" (a corriger) ou "a verifier"."""
    res = []
    four, cli, tot = f.get("fournisseur") or {}, f.get("client") or {}, f.get("totaux") or {}
    ht, tva, ttc = _nombre(tot.get("ht")), _nombre(tot.get("tva")), _nombre(tot.get("ttc"))
    for champ, valeur in (("numero de facture", f.get("numero")), ("date", f.get("date")),
                          ("nom du fournisseur", four.get("nom")), ("total TTC", ttc)):
        if valeur in (None, ""):
            res.append(("erreur", "mention obligatoire absente : " + champ))
    if not (four.get("siren") or four.get("siret")):
        res.append(("a verifier", "SIREN/SIRET du fournisseur absent (obligatoire pour une entreprise francaise)"))
    if ht is not None and tva is not None and ttc is not None and abs(ht + tva - ttc) > 0.02:
        res.append(("erreur", "HT + TVA ≠ TTC : %.2f + %.2f = %.2f, facture : %.2f" % (ht, tva, ht + tva, ttc)))
    lignes = f.get("lignes") or []
    somme = [(_nombre(l.get("montant_ht"))) for l in lignes]
    if lignes and ht is not None and all(x is not None for x in somme):
        s = sum(somme)
        if abs(s - ht) > max(0.05, abs(ht) * 0.001):
            res.append(("erreur", "somme des lignes (%.2f HT) ≠ total HT (%.2f)" % (s, ht)))
    for i, l in enumerate(lignes, 1):
        q, pu, m = _nombre(l.get("quantite")), _nombre(l.get("prix_unitaire_ht")), _nombre(l.get("montant_ht"))
        if q is not None and pu is not None and m is not None and abs(q * pu - m) > max(0.02, abs(m) * 0.001):
            res.append(("erreur", "ligne %d (%s) : %g × %.2f = %.2f, facture : %.2f" % (i, (l.get("designation") or "")[:30], q, pu, q * pu, m)))
        t = _nombre(l.get("taux_tva"))
        if t is not None and t not in TAUX_FRANCE:
            res.append(("a verifier", "ligne %d : taux de TVA %g %% inhabituel en France" % (i, t)))
    vent = f.get("ventilation_tva") or []
    if vent and tva is not None:
        st = sum(_nombre(v.get("montant_tva")) or 0 for v in vent)
        if abs(st - tva) > 0.02:
            res.append(("erreur", "ventilation de TVA (%.2f) ≠ total TVA (%.2f)" % (st, tva)))
        for v in vent:
            b, t, mt = _nombre(v.get("base_ht")), _nombre(v.get("taux")), _nombre(v.get("montant_tva"))
            if b is not None and t is not None and mt is not None and abs(b * t / 100 - mt) > 0.02:
                res.append(("erreur", "TVA à %g %% sur %.2f = %.2f, facture : %.2f" % (t, b, b * t / 100, mt)))
    elif ht and tva is not None and ht > 0 and not f.get("autoliquidation"):
        taux = round(tva / ht * 100, 1)
        if tva > 0 and not any(abs(taux - t) < 0.15 for t in TAUX_FRANCE):
            res.append(("a verifier", "taux de TVA apparent %.1f %% : plusieurs taux ? verifier la ventilation" % taux))
    if tva == 0 and ht and not f.get("autoliquidation") and not f.get("mention_exoneration"):
        res.append(("a verifier", "TVA a 0 sans mention d'autoliquidation ni d'exoneration (art. 293 B, 283...)"))
    for qui, d in (("fournisseur", four), ("client", cli)):
        if d.get("siren") and not siren_valide(d["siren"]):
            res.append(("erreur", "SIREN du %s invalide (cle de controle) : %s" % (qui, d["siren"])))
        if d.get("siret") and not siret_valide(d["siret"]):
            res.append(("erreur", "SIRET du %s invalide (cle de controle) : %s" % (qui, d["siret"])))
        if d.get("siret") and d.get("siren") and _chiffres(d["siret"])[:9] != _chiffres(d["siren"]):
            res.append(("erreur", "SIRET et SIREN du %s ne correspondent pas" % qui))
        t = str(d.get("tva_intracom") or "")
        if t.upper().replace(" ", "").startswith("FR"):
            if not tva_fr_valide(t):
                res.append(("erreur", "numero de TVA intracommunautaire du %s invalide : %s" % (qui, t)))
            elif d.get("siren") and re.sub(r"\D", "", t)[2:] != _chiffres(d["siren"]):
                res.append(("erreur", "TVA intracommunautaire et SIREN du %s ne correspondent pas" % qui))
    if four.get("iban") and not iban_valide(four["iban"]):
        res.append(("erreur", "IBAN invalide (cle de controle) : %s" % four["iban"]))
    d0, de = _date(f.get("date")), _date(f.get("echeance"))
    if d0 and d0 > date.today():
        res.append(("a verifier", "date de facture dans le futur : %s" % d0))
    if d0 and de and de < d0:
        res.append(("erreur", "echeance (%s) avant la date de facture (%s)" % (de, d0)))
    if d0 and de and (de - d0).days > 60:
        res.append(("a verifier", "delai de paiement de %d jours : au-dela de 60 jours (loi LME, art. L441-10)" % (de - d0).days))
    return res


# ---------------------------------------------------------------- Factur-X (XML CII embarque)
NS = {"rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
      "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
      "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"}


def xml_facturx(pdf: bytes):
    """Le XML Factur-X / ZUGFeRD joint au PDF, ou None."""
    if not pdf.startswith(b"%PDF") or (b"factur-x" not in pdf.lower() and b"zugferd" not in pdf.lower()
                                        and b"CrossIndustryInvoice" not in pdf):
        return None
    try:
        from pypdf import PdfReader
        lecteur = PdfReader(io.BytesIO(pdf))
        for nom, contenus in (lecteur.attachments or {}).items():
            if nom.lower().endswith(".xml") and any(k in nom.lower() for k in ("factur", "zugferd", "xrechnung")):
                return contenus[0] if isinstance(contenus, list) else contenus
    except Exception:
        return None
    return None


def lire_facturx(xml: bytes) -> dict:
    from lxml import etree

    r = etree.fromstring(xml)

    def t(chemin, base=r):
        n = base.find(chemin, NS)
        return n.text.strip() if n is not None and n.text else ""

    def partie(chemin):
        p = r.find(chemin, NS)
        if p is None:
            return {}
        ids = {i.get("schemeID"): (i.text or "").strip() for i in p.findall("ram:SpecifiedLegalOrganization/ram:ID", NS)}
        siren_siret = ids.get("0002", "") or t("ram:SpecifiedLegalOrganization/ram:ID", p)
        return {"nom": t("ram:Name", p),
                "siren": siren_siret if len(_chiffres(siren_siret)) == 9 else _chiffres(siren_siret)[:9],
                "siret": siren_siret if len(_chiffres(siren_siret)) == 14 else "",
                "tva_intracom": t("ram:SpecifiedTaxRegistration/ram:ID", p),
                "adresse": " ".join(x for x in (t("ram:PostalTradeAddress/ram:LineOne", p), t("ram:PostalTradeAddress/ram:PostcodeCode", p),
                                                t("ram:PostalTradeAddress/ram:CityName", p)) if x)}

    def d(x):
        return "%s-%s-%s" % (x[:4], x[4:6], x[6:8]) if re.fullmatch(r"\d{8}", x or "") else x

    accord = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/"
    regl = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/"
    somme = regl + "ram:SpecifiedTradeSettlementHeaderMonetarySummation/"
    four = partie(accord + "ram:SellerTradeParty")
    four["iban"] = t(regl + "ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:IBANID")
    lignes = []
    for l in r.findall("rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem", NS):
        lignes.append({"designation": t("ram:SpecifiedTradeProduct/ram:Name", l),
                       "quantite": _nombre(t("ram:SpecifiedLineTradeDelivery/ram:BilledQuantity", l)),
                       "prix_unitaire_ht": _nombre(t("ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount", l)),
                       "taux_tva": _nombre(t("ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:RateApplicablePercent", l)),
                       "montant_ht": _nombre(t("ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount", l))})
    vent = [{"taux": _nombre(t("ram:RateApplicablePercent", v)), "base_ht": _nombre(t("ram:BasisAmount", v)),
             "montant_tva": _nombre(t("ram:CalculatedAmount", v))} for v in r.findall(regl + "ram:ApplicableTradeTax", NS)]
    code = t("rsm:ExchangedDocument/ram:TypeCode")
    return {"type": "avoir" if code == "381" else "facture", "numero": t("rsm:ExchangedDocument/ram:ID"),
            "date": d(t("rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString")),
            "echeance": d(t(regl + "ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString")),
            "devise": t(regl + "ram:InvoiceCurrencyCode") or "EUR",
            "fournisseur": four, "client": partie(accord + "ram:BuyerTradeParty"), "lignes": lignes,
            "ventilation_tva": vent,
            "totaux": {"ht": _nombre(t(somme + "ram:TaxBasisTotalAmount")), "tva": _nombre(t(somme + "ram:TaxTotalAmount")),
                       "ttc": _nombre(t(somme + "ram:GrandTotalAmount"))}}


# ---------------------------------------------------------------- extraction par le modele
SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["facture", "avoir", "devis", "autre"]},
        "numero": {"type": "string"}, "date": {"type": "string", "description": "AAAA-MM-JJ"},
        "echeance": {"type": "string", "description": "AAAA-MM-JJ ou vide"}, "devise": {"type": "string"},
        "fournisseur": {"type": "object", "properties": {k: {"type": "string"} for k in ("nom", "siren", "siret", "tva_intracom", "adresse", "iban")}},
        "client": {"type": "object", "properties": {k: {"type": "string"} for k in ("nom", "siren", "siret", "tva_intracom", "adresse")}},
        "lignes": {"type": "array", "items": {"type": "object", "properties": {
            "designation": {"type": "string"}, "quantite": {"type": ["number", "null"]},
            "prix_unitaire_ht": {"type": ["number", "null"]}, "taux_tva": {"type": ["number", "null"]},
            "montant_ht": {"type": ["number", "null"]}}}},
        "ventilation_tva": {"type": "array", "items": {"type": "object", "properties": {
            "taux": {"type": "number"}, "base_ht": {"type": "number"}, "montant_tva": {"type": "number"}}}},
        "totaux": {"type": "object", "properties": {"ht": {"type": ["number", "null"]}, "tva": {"type": ["number", "null"]},
                                                     "ttc": {"type": ["number", "null"]}}},
        "autoliquidation": {"type": "boolean"}, "mention_exoneration": {"type": "string"},
    },
    "required": ["type", "numero", "date", "fournisseur", "client", "lignes", "totaux"],
}

CONSIGNE = """Tu extrais les donnees d'une facture francaise. Recopie EXACTEMENT ce qui est ecrit : n'invente rien,
ne calcule rien, ne corrige rien (une erreur de la facture doit rester visible). Champ absent = chaine vide ou null.
Montants en nombres (point decimal, sans symbole). Dates au format AAAA-MM-JJ. Taux de TVA en pourcentage (20, 5.5).
SIREN = 9 chiffres, SIRET = 14 chiffres, sans espaces. IBAN (coordonnees bancaires) = fournisseur.iban.
autoliquidation = true SEULEMENT si la facture porte la mention « autoliquidation » ; sinon false.
mention_exoneration = la mention d'exoneration de TVA recopiee (ex. « TVA non applicable, art. 293 B du CGI »), sinon vide.
type : facture, avoir (montants credites), devis ou autre.
Reponds uniquement par l'objet JSON."""


def _json(texte: str):
    texte = re.sub(r"<think>.*?</think>", "", texte or "", flags=re.S)
    m = re.search(r"\{.*\}", texte, re.S)
    return json.loads(m.group(0)) if m else None


# ---------------------------------------------------------------- fichiers joints (meme logique que les autres outils)
def _nom_joint(f) -> str:
    d = f.get("file") or {}
    return f.get("name") or d.get("filename") or (d.get("meta") or {}).get("name") or ""


def _id_joint(f):
    return f.get("id") or (f.get("file") or {}).get("id")


EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "tif", "tiff", "webp", "docx", "odt", "txt", "md", "xml", "html"}


def _joints(fichiers, noms: str = ""):
    joints = [f for f in (fichiers or []) if isinstance(f, dict) and _id_joint(f)
              and f.get("type") not in ("collection", "folder", "web_search", "url")
              and _nom_joint(f).lower().rsplit(".", 1)[-1] in EXTENSIONS]
    if noms.strip():
        voulus = [n.strip().lower() for n in noms.split(",") if n.strip()]
        joints = [f for f in joints if any(v == _nom_joint(f).lower() or v in _nom_joint(f).lower() for v in voulus)]
    return joints


async def _attendre(x):
    return await x if inspect.isawaitable(x) else x


async def _lire(fid: str, user: dict):
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    modele = await _attendre(Files.get_file_by_id(fid))
    if not modele or not getattr(modele, "path", None):
        raise ValueError("fichier introuvable dans Open WebUI")
    if (user or {}).get("role") != "admin" and modele.user_id != (user or {}).get("id"):
        raise ValueError("ce fichier appartient a un autre utilisateur")
    chemin = await asyncio.to_thread(Storage.get_file, modele.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    return getattr(modele, "filename", "") or fid, await asyncio.to_thread(lire)


async def joindre_fichier(request, user: dict, octets: bytes, nom: str, mime: str, chat_id, message_id, emetteur) -> dict:
    from fastapi import UploadFile
    from open_webui.models.chats import Chats
    from open_webui.models.users import UserModel
    from open_webui.routers.files import upload_file_handler

    utilisateur = UserModel(**{k: v for k, v in (user or {}).items() if k != "valves"})
    item = await upload_file_handler(request, file=UploadFile(file=io.BytesIO(octets), filename=nom, headers={"content-type": mime}),
                                     metadata={}, process=False, user=utilisateur)
    entree = {"type": "file", "id": item.id, "url": "/api/v1/files/" + item.id + "/content", "name": nom,
              "content_type": mime, "size": len(octets)}
    fichiers = [entree]
    if chat_id and message_id and not str(chat_id).startswith("local:"):
        enregistres = await Chats.add_message_files_by_id_and_message_id(chat_id, message_id, fichiers)
        if enregistres is not None:
            fichiers = enregistres
    if emetteur:
        await emetteur({"type": "chat:message:files", "data": {"files": fichiers}})
    return entree


def _eur(x) -> str:
    n = _nombre(x)
    return "-" if n is None else ("%.2f" % n).replace(".", ",") + " €"


def resume(nom: str, f: dict, controles: list, source: str) -> str:
    four, cli, tot = f.get("fournisseur") or {}, f.get("client") or {}, f.get("totaux") or {}
    l = ["### %s — %s n° %s du %s" % (nom, (f.get("type") or "facture").capitalize(), f.get("numero") or "?", f.get("date") or "?"),
         "Source des donnees : %s." % source, "",
         "| Champ | Valeur |", "|---|---|",
         "| Fournisseur | %s |" % (four.get("nom") or "-"),
         "| SIREN / SIRET | %s |" % (" / ".join(x for x in (four.get("siren"), four.get("siret")) if x) or "-"),
         "| TVA intracom. | %s |" % (four.get("tva_intracom") or "-"),
         "| Client | %s |" % (cli.get("nom") or "-"),
         "| Echeance | %s |" % (f.get("echeance") or "-"),
         "| Total HT | %s |" % _eur(tot.get("ht")), "| TVA | %s |" % _eur(tot.get("tva")), "| Total TTC | %s |" % _eur(tot.get("ttc")),
         "| IBAN | %s |" % (four.get("iban") or "-"), ""]
    if f.get("lignes"):
        l += ["| Designation | Qte | PU HT | TVA | Montant HT |", "|---|---|---|---|---|"]
        for x in f["lignes"][:40]:
            l.append("| %s | %s | %s | %s | %s |" % ((x.get("designation") or "")[:60].replace("|", "/"), x.get("quantite") if x.get("quantite") is not None else "-",
                                                    _eur(x.get("prix_unitaire_ht")), ("%g %%" % x["taux_tva"]) if x.get("taux_tva") is not None else "-", _eur(x.get("montant_ht"))))
        l.append("")
    erreurs = [m for n, m in controles if n == "erreur"]
    a_voir = [m for n, m in controles if n != "erreur"]
    if not controles:
        l.append("**Controles : tout est coherent** (calculs, identifiants, dates).")
    else:
        if erreurs:
            l.append("**Erreurs a corriger avant de payer ou de comptabiliser :**")
            l += ["- ❌ " + m for m in erreurs]
        if a_voir:
            l.append("**A verifier :**")
            l += ["- ⚠️ " + m for m in a_voir]
    return "\n".join(l)


class Tools:
    class Valves(BaseModel):
        LLM_URL: str = Field(default="http://litellm:4000/v1", description="Passerelle OpenAI-compatible (LiteLLM)")
        LLM_CLE: str = Field(default="", description="Cle LiteLLM de l'instance")
        LLM_MODELE: str = Field(default="chat", description="Modele qui lit la facture")
        DOCLING_URL: str = Field(default="http://docling-serve:5001", description="Docling (lecture des scans et documents)")
        MAX_CARACTERES: int = Field(default=30000, description="Texte maximal envoye au modele par facture")
        MAX_FACTURES: int = Field(default=30, description="Nombre maximal de factures par export Excel")

    def __init__(self):
        self.valves = self.Valves()

    # ------------------------------------------------------------ texte de la facture
    async def _texte(self, nom: str, octets: bytes) -> str:
        ext = nom.lower().rsplit(".", 1)[-1]
        if ext in ("txt", "md", "xml", "html"):
            return octets.decode("utf-8", "replace")
        if ext == "pdf":
            try:
                from pypdf import PdfReader
                texte = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(octets)).pages[:20])
                if len(re.sub(r"\s", "", texte)) > 80:
                    return texte
            except Exception:
                pass  # PDF scanne ou illisible : Docling avec OCR
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post(self.valves.DOCLING_URL.rstrip("/") + "/v1/convert/file",
                             data={"to_formats": "md", "do_ocr": "true"}, files=[("files", (nom, octets))])
            r.raise_for_status()
            return ((r.json().get("document") or {}).get("md_content")) or ""

    async def _extraire(self, nom: str, octets: bytes):
        """(donnees, source) ; leve une exception si la facture est illisible."""
        xml = xml_facturx(octets) if nom.lower().endswith(".pdf") else None
        if xml:
            return lire_facturx(xml), "XML Factur-X embarque (donnees exactes, sans lecture par le modele)"
        if nom.lower().endswith(".xml") and b"CrossIndustryInvoice" in octets[:2000]:
            return lire_facturx(octets), "XML Factur-X / CII (donnees exactes)"
        texte = (await self._texte(nom, octets)).strip()
        if len(texte) < 20:
            raise ValueError("aucun texte lisible (scan trop flou ?)")
        corps = {"model": self.valves.LLM_MODELE, "temperature": 0, "max_tokens": 4000,
                 "messages": [{"role": "system", "content": CONSIGNE},
                              {"role": "user", "content": texte[: self.valves.MAX_CARACTERES]}],
                 "response_format": {"type": "json_schema", "json_schema": {"name": "facture", "schema": SCHEMA}},
                 "chat_template_kwargs": {"enable_thinking": False}}
        entetes = {"Authorization": "Bearer " + self.valves.LLM_CLE} if self.valves.LLM_CLE else {}
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post(self.valves.LLM_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
            if r.status_code >= 400:  # moteur sans sortie structuree : on redemande sans contrainte
                corps.pop("response_format")
                r = await c.post(self.valves.LLM_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
            r.raise_for_status()
            donnees = _json(r.json()["choices"][0]["message"].get("content") or "")
        if not isinstance(donnees, dict):
            raise ValueError("le modele n'a pas rendu de donnees lisibles")
        return donnees, "lecture du document par le modele local (a relire pour les champs signales)"

    # ------------------------------------------------------------ fonctions exposees
    async def extraire_facture(self, fichier: str = "", fichier_id: str = "", __files__: list = None,
                               __user__: dict = None, __event_emitter__=None) -> str:
        """
        Lit UNE facture (ou un avoir) jointe a la conversation et en extrait les champs comptables (fournisseur,
        SIREN/SIRET, TVA intracommunautaire, numero, date, echeance, lignes, HT, TVA, TTC, IBAN), puis controle
        les calculs (HT + TVA = TTC, lignes, ventilation de TVA), les cles du SIREN/SIRET/TVA/IBAN et les dates.
        A utiliser quand l'utilisateur veut saisir, verifier ou comprendre une facture.

        :param fichier: Nom du fichier joint (ex. "facture-0412.pdf"), ou vide pour la derniere facture jointe.
        :param fichier_id: Identifiant d'un fichier d'Open WebUI (donne par chercher_fichiers), ou vide.
        :return: Un tableau des champs, les anomalies, et les donnees en JSON.
        """
        try:
            if fichier_id.strip():
                nom, octets = await _lire(fichier_id.strip(), __user__)
            else:
                joints = _joints(__files__, fichier)
                if not joints:
                    return ("Aucune facture a lire : joins le fichier (PDF, scan, photo) a la conversation. Fichiers joints : "
                            + (", ".join(_nom_joint(f) for f in (__files__ or []) if isinstance(f, dict)) or "aucun") + ".")
                nom, octets = await _lire(_id_joint(joints[-1]), __user__)
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Lecture de la facture " + nom + "...", "done": False}})
            donnees, source = await self._extraire(nom, octets)
        except httpx.HTTPError as e:
            return "Service de lecture injoignable (" + type(e).__name__ + ") : verifie que LiteLLM et Docling tournent."
        except Exception as e:
            return "Lecture de la facture impossible : " + str(e)[:300] + "."
        finally:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Facture lue", "done": True}})
        controles = controler(donnees)
        return (resume(nom, donnees, controles, source)
                + "\n\nDonnees (pour un export ou un logiciel comptable) :\n```json\n" + json.dumps(donnees, ensure_ascii=False) + "\n```"
                + "\n\nPresente ce tableau a l'utilisateur tel quel, avec les anomalies. Ne recalcule rien toi-meme.")

    async def exporter_factures_excel(self, fichiers: str = "", __files__: list = None, __user__: dict = None,
                                      __request__=None, __metadata__: dict = None, __event_emitter__=None) -> str:
        """
        Lit TOUTES les factures jointes a la conversation (ou celles nommees) et les exporte dans un classeur Excel :
        une ligne par facture (feuille Factures), le detail des lignes (feuille Lignes) et les anomalies (feuille
        Controles). A utiliser pour une saisie comptable en lot, un rapprochement ou un envoi au comptable.

        :param fichiers: Noms des fichiers separes par des virgules, ou vide pour toutes les factures jointes.
        :return: Le lien du classeur et le bilan des controles.
        """
        joints = _joints(__files__, fichiers)[: self.valves.MAX_FACTURES]
        if not joints:
            return "Aucune facture jointe a la conversation : joins les fichiers (PDF, scans, photos) puis redemande l'export."
        lues, rates = [], []
        for i, j in enumerate(joints, 1):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Facture %d/%d : %s" % (i, len(joints), _nom_joint(j)), "done": False}})
            try:
                nom, octets = await _lire(_id_joint(j), __user__)
                d, source = await self._extraire(nom, octets)
                lues.append((nom, d, controler(d), source))
            except Exception as e:
                rates.append("%s (%s)" % (_nom_joint(j), str(e)[:120]))
        if not lues:
            return "Aucune facture n'a pu etre lue : " + " ; ".join(rates)
        octets = classeur(lues)
        meta = __metadata__ or {}
        nom = "factures-" + datetime.now().strftime("%Y%m%d-%H%M") + ".xlsx"
        if __request__ is None or not __user__:
            return "Classeur construit (%d facture(s)) mais impossible de le joindre (contexte Open WebUI absent)." % len(lues)
        entree = await joindre_fichier(__request__, __user__, octets, nom,
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       meta.get("chat_id"), meta.get("message_id"), __event_emitter__)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Classeur pret", "done": True}})
        bilan = ["- %s : %s" % (n, "coherente" if not c else "%d erreur(s), %d point(s) a verifier" % (
            sum(1 for x in c if x[0] == "erreur"), sum(1 for x in c if x[0] != "erreur"))) for n, _, c, _ in lues]
        return ("Classeur joint : [%s](%s) — %d facture(s) lue(s)%s.\n%s\n\nDonne ce lien a l'utilisateur, avec le bilan."
                % (nom, entree["url"], len(lues), (", %d illisible(s) : %s" % (len(rates), " ; ".join(rates))) if rates else "", "\n".join(bilan)))

    async def traiter_factures(self, fichiers: str = "", __files__: list = None,
                               __user__: dict = None, __request__=None, __metadata__: dict = None,
                               __event_emitter__=None) -> str:
        """
        Traite TOUTES les factures jointes en UN seul appel : lit chaque facture, en extrait les champs
        comptables (fournisseur, SIREN/SIRET, TVA intracommunautaire, numero, dates, lignes, HT/TVA/TTC, IBAN),
        controle les calculs ET les identifiants (cles de controle SIREN/SIRET/TVA/IBAN), puis joint un classeur
        Excel. Remplace extraire_facture + verifier_identifiants + exporter_factures_excel en un seul geste :
        un seul aller-retour au lieu d'en chainer trois, pour le meme resultat.

        :param fichiers: Noms des fichiers separes par des virgules, ou vide pour toutes les factures jointes.
        :return: Le detail de chaque facture (champs + anomalies), le bilan des controles, et le lien du classeur.
        """
        joints = _joints(__files__, fichiers)[: self.valves.MAX_FACTURES]
        if not joints:
            return ("Aucune facture a traiter : joins les fichiers (PDF, scan, photo) a la conversation. Fichiers joints : "
                    + (", ".join(_nom_joint(f) for f in (__files__ or []) if isinstance(f, dict)) or "aucun") + ".")
        lues, rates = [], []
        for i, j in enumerate(joints, 1):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Facture %d/%d : %s" % (i, len(joints), _nom_joint(j)), "done": False}})
            try:
                nom, octets = await _lire(_id_joint(j), __user__)
                d, source = await self._extraire(nom, octets)
                lues.append((nom, d, controler(d), source))
            except Exception as e:
                rates.append("%s (%s)" % (_nom_joint(j), str(e)[:120]))
        if not lues:
            return "Aucune facture n'a pu etre lue : " + " ; ".join(rates)
        corps = "\n\n".join(resume(nom, d, ctrl, source) for nom, d, ctrl, source in lues)
        meta = __metadata__ or {}
        nom_xlsx = "factures-" + datetime.now().strftime("%Y%m%d-%H%M") + ".xlsx"
        if __request__ is not None and __user__:
            try:
                entree = await joindre_fichier(__request__, __user__, classeur(lues), nom_xlsx,
                                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                               meta.get("chat_id"), meta.get("message_id"), __event_emitter__)
                lien = "Classeur Excel joint : [%s](%s)." % (nom_xlsx, entree["url"])
            except Exception as e:
                lien = "Classeur Excel non joint (%s) ; le detail ci-dessus reste valable." % str(e)[:120]
        else:
            lien = "Classeur Excel non produit (contexte Open WebUI absent) ; le detail ci-dessus reste valable."
        bilan = ["- %s : %s" % (n, "coherente" if not c else "%d erreur(s), %d point(s) a verifier" % (
            sum(1 for x in c if x[0] == "erreur"), sum(1 for x in c if x[0] != "erreur"))) for n, _, c, _ in lues]
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Factures traitees", "done": True}})
        return (corps + "\n\n" + lien + "\nBilan : %d facture(s) lue(s)%s.\n%s\n\n"
                "Presente ce detail a l'utilisateur tel quel, avec les anomalies et le lien du classeur. Ne recalcule rien toi-meme."
                % (len(lues), (", %d illisible(s) : %s" % (len(rates), " ; ".join(rates))) if rates else "", "\n".join(bilan)))

    async def synthese_depenses(self, fichiers: str = "", __files__: list = None,
                                __user__: dict = None, __request__=None, __metadata__: dict = None,
                                __event_emitter__=None) -> str:
        """
        Synthese de depenses en UN seul appel : lit toutes les factures jointes, en extrait les montants,
        agrege en code (totaux HT/TVA/TTC, par fournisseur, par mois, plus grosses factures) et joint un
        classeur Excel avec une feuille de synthese. Remplace N x (extraire + controler + exporter) par un
        seul geste pour un bilan de depenses agrege, pret a presenter.

        :param fichiers: Noms des fichiers separes par des virgules, ou vide pour toutes les factures jointes.
        :return: Le bilan agrege (totaux, par fournisseur, par mois, plus grosses factures) et le lien du classeur.
        """
        joints = _joints(__files__, fichiers)[: self.valves.MAX_FACTURES]
        if not joints:
            return ("Aucune facture a synthetiser : joins les fichiers (PDF, scan, photo) a la conversation. Fichiers joints : "
                    + (", ".join(_nom_joint(f) for f in (__files__ or []) if isinstance(f, dict)) or "aucun") + ".")
        lues, rates = [], []
        for i, j in enumerate(joints, 1):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Facture %d/%d : %s" % (i, len(joints), _nom_joint(j)), "done": False}})
            try:
                nom, octets = await _lire(_id_joint(j), __user__)
                d, source = await self._extraire(nom, octets)
                lues.append((nom, d, controler(d), source))
            except Exception as e:
                rates.append("%s (%s)" % (_nom_joint(j), str(e)[:120]))
        if not lues:
            return "Aucune facture n'a pu etre lue : " + " ; ".join(rates)
        agg = _agreger(lues)
        meta = __metadata__ or {}
        nom_xlsx = "synthese-depenses-" + datetime.now().strftime("%Y%m%d-%H%M") + ".xlsx"
        if __request__ is not None and __user__:
            try:
                entree = await joindre_fichier(__request__, __user__, classeur_synthese(lues, agg), nom_xlsx,
                                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                               meta.get("chat_id"), meta.get("message_id"), __event_emitter__)
                lien = "Classeur Excel joint : [%s](%s)." % (nom_xlsx, entree["url"])
            except Exception as e:
                lien = "Classeur Excel non joint (%s) ; le bilan ci-dessus reste valable." % str(e)[:120]
        else:
            lien = "Classeur Excel non produit (contexte Open WebUI absent) ; le bilan ci-dessus reste valable."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Synthese de depenses", "done": True}})
        return (_rapport_synthese(lues, agg, rates) + "\n\n" + lien +
                "\n\nPresente ce bilan a l'utilisateur tel quel. Ne recalcule rien toi-meme.")

    async def verifier_identifiants(self, siren: str = "", siret: str = "", tva_intracom: str = "", iban: str = "") -> str:
        """
        Verifie la cle de controle d'un SIREN, d'un SIRET, d'un numero de TVA intracommunautaire francais ou d'un
        IBAN (faute de frappe, numero invente). Ne dit pas si l'entreprise existe : seulement si le numero est bien forme.

        :param siren: 9 chiffres, ou vide.
        :param siret: 14 chiffres, ou vide.
        :param tva_intracom: ex. FR40303265045, ou vide.
        :param iban: ex. FR76 3000 6000 0112 3456 7890 189, ou vide.
        :return: Le verdict pour chaque numero donne.
        """
        res = []
        if siren:
            res.append("SIREN %s : %s" % (siren, "cle valide" if siren_valide(siren) else "INVALIDE (cle de controle ou longueur)"))
        if siret:
            res.append("SIRET %s : %s" % (siret, "cle valide" if siret_valide(siret) else "INVALIDE (cle de controle ou longueur)"))
        if tva_intracom:
            t = tva_intracom.upper().replace(" ", "")
            if t.startswith("FR"):
                v = tva_fr_valide(t)
                attendu = ""
                if not v and re.fullmatch(r"FR\d{11}", t):
                    s = int(t[4:])
                    attendu = " ; pour ce SIREN la cle serait %02d" % ((12 + 3 * (s % 97)) % 97)
                res.append("TVA %s : %s%s" % (tva_intracom, "cle valide" if v else "INVALIDE", attendu))
            else:
                res.append("TVA %s : numero non francais, a verifier sur le service VIES de la Commission europeenne" % tva_intracom)
        if iban:
            res.append("IBAN %s : %s" % (iban, "cle valide" if iban_valide(iban) else "INVALIDE (cle de controle)"))
        return "\n".join(res) or "Donne au moins un numero (siren, siret, tva_intracom ou iban)."


def _agreger(lues):
    tot = {"ht": 0.0, "tva": 0.0, "ttc": 0.0}
    par_fourn, par_mois = {}, {}
    for nom, d, ctrl, source in lues:
        t = d.get("totaux") or {}
        ht, tva, ttc = _nombre(t.get("ht")), _nombre(t.get("tva")), _nombre(t.get("ttc"))
        tot["ht"] += ht
        tot["tva"] += tva
        tot["ttc"] += ttc
        four = (d.get("fournisseur") or {}).get("nom") or "Fournisseur inconnu"
        pf = par_fourn.setdefault(four, {"ht": 0.0, "ttc": 0.0, "nb": 0})
        pf["ht"] += ht
        pf["ttc"] += ttc
        pf["nb"] += 1
        mois = str(d.get("date") or "")[:7]
        if len(mois) == 7:
            pm = par_mois.setdefault(mois, {"ht": 0.0, "ttc": 0.0, "nb": 0})
            pm["ht"] += ht
            pm["ttc"] += ttc
            pm["nb"] += 1
    grosses = sorted(lues, key=lambda x: _nombre((x[1].get("totaux") or {}).get("ttc")), reverse=True)[:5]
    return {"tot": tot, "par_fourn": par_fourn, "par_mois": par_mois, "grosses": grosses, "nb": len(lues)}


def _rapport_synthese(lues, agg, rates):
    tot = agg["tot"]
    lignes = ["Synthese de %d facture(s) : total HT %s, TVA %s, TTC %s." % (
        agg["nb"], _eur(tot["ht"]), _eur(tot["tva"]), _eur(tot["ttc"]))]
    if agg["par_fourn"]:
        lignes.append("Par fournisseur :")
        for four, v in sorted(agg["par_fourn"].items(), key=lambda kv: kv[1]["ttc"], reverse=True):
            lignes.append("- %s : %s TTC (%d facture(s))" % (four, _eur(v["ttc"]), v["nb"]))
    if agg["par_mois"]:
        lignes.append("Par mois :")
        for m, v in sorted(agg["par_mois"].items()):
            lignes.append("- %s : %s TTC (%d facture(s))" % (m, _eur(v["ttc"]), v["nb"]))
    if agg["grosses"]:
        lignes.append("Plus grosses factures :")
        for nom, d, ctrl, source in agg["grosses"]:
            lignes.append("- %s : %s TTC" % (nom, _eur(_nombre((d.get("totaux") or {}).get("ttc")))))
    if rates:
        lignes.append("Illisible(s) : %s" % " ; ".join(rates))
    return "\n".join(lignes)


def classeur_synthese(lues, agg) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    f0 = wb.active
    f0.title = "Synthese"
    tot = agg["tot"]
    f0.append(["Total HT", _nombre(tot["ht"])])
    f0.append(["Total TVA", _nombre(tot["tva"])])
    f0.append(["Total TTC", _nombre(tot["ttc"])])
    f0.append(["Nombre de factures", agg["nb"]])
    f0.append([])
    f0.append(["Par fournisseur", "TTC", "Nb"])
    for four, v in sorted(agg["par_fourn"].items(), key=lambda kv: kv[1]["ttc"], reverse=True):
        f0.append([four, _nombre(v["ttc"]), v["nb"]])
    f0.append([])
    f0.append(["Par mois", "TTC", "Nb"])
    for m, v in sorted(agg["par_mois"].items()):
        f0.append([m, _nombre(v["ttc"]), v["nb"]])
    f1 = wb.create_sheet("Factures")
    f1.append(["Fichier", "Numero", "Date", "Fournisseur", "Total HT", "TVA", "Total TTC"])
    for nom, d, ctrl, source in lues:
        four = (d.get("fournisseur") or {}).get("nom")
        t = d.get("totaux") or {}
        f1.append([nom, d.get("numero"), d.get("date"), four, _nombre(t.get("ht")), _nombre(t.get("tva")), _nombre(t.get("ttc"))])
    gras, fond = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79")
    for f in (f0, f1):
        for c in f[1]:
            c.font, c.fill = gras, fond
        for i, col in enumerate(f.columns, 1):
            f.column_dimensions[get_column_letter(i)].width = min(45, max(10, max(len(str(c.value or "")) for c in col) + 2))
    for ligne in f1.iter_rows(min_row=2):
        for c in ligne[4:7]:
            c.number_format = '#,##0.00 "€"'
    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()


def classeur(lues) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    f1 = wb.active
    f1.title = "Factures"
    entetes = ["Fichier", "Type", "Numero", "Date", "Echeance", "Fournisseur", "SIREN", "SIRET", "TVA intracom.", "IBAN",
               "Client", "Devise", "Total HT", "TVA", "Total TTC", "Erreurs", "A verifier", "Source"]
    f1.append(entetes)
    f2 = wb.create_sheet("Lignes")
    f2.append(["Fichier", "Numero", "Designation", "Quantite", "PU HT", "Taux TVA", "Montant HT"])
    f3 = wb.create_sheet("Controles")
    f3.append(["Fichier", "Numero", "Niveau", "Message"])
    for nom, d, ctrl, source in lues:
        four, cli, tot = d.get("fournisseur") or {}, d.get("client") or {}, d.get("totaux") or {}
        f1.append([nom, d.get("type"), d.get("numero"), d.get("date"), d.get("echeance"), four.get("nom"), four.get("siren"),
                   four.get("siret"), four.get("tva_intracom"), four.get("iban"), cli.get("nom"), d.get("devise") or "EUR",
                   _nombre(tot.get("ht")), _nombre(tot.get("tva")), _nombre(tot.get("ttc")),
                   sum(1 for x in ctrl if x[0] == "erreur"), sum(1 for x in ctrl if x[0] != "erreur"), source.split(" (")[0]])
        for l in d.get("lignes") or []:
            f2.append([nom, d.get("numero"), l.get("designation"), _nombre(l.get("quantite")), _nombre(l.get("prix_unitaire_ht")),
                       _nombre(l.get("taux_tva")), _nombre(l.get("montant_ht"))])
        for niveau, msg in ctrl:
            f3.append([nom, d.get("numero"), niveau, msg])
    gras, fond = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79")
    rouge = PatternFill("solid", fgColor="F8D7DA")
    for f in (f1, f2, f3):
        for c in f[1]:
            c.font, c.fill = gras, fond
        f.freeze_panes = "A2"
        for i, col in enumerate(f.columns, 1):
            f.column_dimensions[get_column_letter(i)].width = min(45, max(10, max(len(str(c.value or "")) for c in col) + 2))
    for ligne in f1.iter_rows(min_row=2):
        for c in ligne[12:15]:
            c.number_format = '#,##0.00 "€"'
        if ligne[15].value:
            for c in ligne:
                c.fill = rouge
    for ligne in f2.iter_rows(min_row=2):
        for c in (ligne[4], ligne[6]):
            c.number_format = '#,##0.00 "€"'
    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
