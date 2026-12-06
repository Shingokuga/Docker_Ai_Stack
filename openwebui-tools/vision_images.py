"""
title: Voir les images et retrouver les fichiers
author: Stack Universelle AI
version: 2.0.2
description: Montre une image au modele (jointe, generee, modifiee, capture d'ecran d'un outil comme le navigateur Obscura, image d'une autre conversation ou d'une adresse web) et retrouve les fichiers de l'utilisateur dans Open WebUI (images, documents, audio deja crees ou envoyes, toutes conversations). Modele avec vision (Qwen) : il voit l'image elle-meme. Modele sans vision (Spark) : LFM3-VL-2B la decrit.
requirements: httpx, pydantic
"""

# Pourquoi cet outil. Open WebUI n'envoie au modele que les images jointes par l'utilisateur au message en cours.
# Les images generees ou modifiees, celles des autres conversations et les captures d'outils (pour un modele sans
# vision, Open WebUI 0.13.5 les remplace par « [image] ») ne lui parviennent pas.
# - voir_image : pour un modele AVEC vision, renvoie l'image elle-meme (data:image/...) : Open WebUI la passe au
#   modele comme une image (process_tool_result -> input_image), il la voit directement. Pour un modele SANS vision
#   (capabilities.vision = false, ou valve SANS_VISION), LFM3-VL-2B (service llama-vision) la decrit.
# - chercher_fichiers : les fichiers de l'utilisateur dans Open WebUI (images, documents, audio), toutes
#   conversations confondues, avec le titre de la conversation et la demande qui les a produits ou joints ;
#   l'identifiant sert a voir_image / modifier_image (image) et a convertir_document (document).
# Images de la conversation : fichiers des messages (historique) et table chat_file, ou Open WebUI rattache les
# images d'outils des leur creation (upload_image -> insert_chat_files) : visibles au milieu d'une tache.
# Doublons : une image montree par voir_image est re-enregistree par Open WebUI ; meme contenu = une seule image.

import asyncio
import base64
import hashlib
import inspect
import re
import unicodedata

from pydantic import BaseModel, Field

REGLES_VISION = (
    "Regles : decris uniquement ce qui est visible dans l'image. N'invente rien et n'interprete pas : pas de "
    "detail que tu supposes (matiere, texture, partie cachee, intention, marque) sans le voir clairement. Si un "
    "element est flou, petit, cache ou ambigu, ecris « incertain » a cote. Si tu ne peux pas repondre d'apres "
    "l'image, reponds « je ne vois pas ». Pour un nombre d'objets, compte-les un par un en indiquant leur position."
)
CONSIGNE = (
    "Decris cette image en francais, precisement : ce qu'elle montre (sujet, objets, personnes et leurs "
    "actions), le texte lisible recopie mot pour mot, les couleurs, la disposition, le style (photo, dessin, "
    "capture d'ecran, schema, document scanne). S'il s'agit d'un document ou d'un tableau, recopie son contenu. "
    "Pas de preambule.\n\n" + REGLES_VISION
)
EXTENSIONS_IMAGE = re.compile(r"\.(png|jpe?g|webp|gif|bmp)$", re.I)
_EMPREINTES = {}  # id de fichier -> sha256 du contenu (un fichier ne change pas)


def _id_fichier(f: dict):
    if f.get("id"):
        return f["id"]
    m = re.search(r"/api/v1/files/([^/]+)/content", str(f.get("url") or ""))
    return m.group(1) if m else None


def _est_image(f) -> bool:
    ct = str(((getattr(f, "meta", None) or {}).get("content_type")) or "")
    return ct.startswith("image/") or bool(EXTENSIONS_IMAGE.search(getattr(f, "filename", "") or ""))


def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn").lower()


async def _attendre(x):
    return await x if inspect.isawaitable(x) else x


async def _octets(f):
    from open_webui.storage.provider import Storage

    if not f or not getattr(f, "path", None):
        return None
    chemin = await asyncio.to_thread(Storage.get_file, f.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    return await asyncio.to_thread(lire)


async def _empreinte(f):
    if f.id not in _EMPREINTES:
        try:
            octets = await _octets(f)
        except Exception:
            octets = None
        _EMPREINTES[f.id] = hashlib.sha256(octets).hexdigest() if octets else f.id
        if len(_EMPREINTES) > 5000:
            _EMPREINTES.clear()
    return _EMPREINTES[f.id]


async def _sans_doublons(fichiers):
    """Garde la premiere occurrence de chaque contenu (ordre conserve)."""
    vus, gardes = set(), []
    for f in fichiers:
        e = await _empreinte(f)
        if e not in vus:
            vus.add(e)
            gardes.append(f)
    return gardes


def _a_le_droit(proprietaire_id, user) -> bool:
    """Isolation entre comptes : Open WebUI accepte un chat_id qui n'est pas a l'utilisateur (il ne le refuse pas),
    donc chaque outil verifie lui-meme le proprietaire du chat et de chaque fichier (les admins voient tout)."""
    user = user or {}
    return user.get("role") == "admin" or (bool(proprietaire_id) and proprietaire_id == user.get("id"))


async def _ids_images(chat_id, user=None) -> list:
    """Ids des images de la conversation (jointes, generees, renvoyees par un outil), de la plus ancienne a la
    plus recente, sans doublon de contenu."""
    from open_webui.models.chats import Chats
    from open_webui.models.files import Files

    ids = []
    chat = await _attendre(Chats.get_chat_by_id(chat_id))
    if chat and not _a_le_droit(chat.user_id, user):
        return []
    if chat:
        messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
        for m in messages.values():
            for f in m.get("files") or []:
                if isinstance(f, dict):
                    fid = _id_fichier(f)
                    if fid and fid not in ids:
                        ids.append(fid)
    # Images rattachees a la conversation mais pas (encore) aux messages : captures d'outils en cours de tache.
    try:
        from sqlalchemy import select
        from open_webui.internal.db import get_async_db_context
        from open_webui.models.chats import ChatFile

        async with get_async_db_context() as session:
            r = await session.execute(select(ChatFile.file_id).filter_by(chat_id=chat_id))
            for fid in r.scalars().all():
                if fid and fid not in ids:
                    ids.append(fid)
    except Exception:
        pass
    if not ids:
        return []
    fichiers = await _attendre(Files.get_files_by_ids(ids))
    images = [f for f in fichiers or [] if _est_image(f) and _a_le_droit(f.user_id, user)]
    images.sort(key=lambda f: f.created_at or 0)
    return [f.id for f in await _sans_doublons(images)]


async def _image_web(url: str):
    """Image a une adresse web publique, en data: URL. Refuse le reseau interne (services de la stack)."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    import httpx

    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return None, "adresse invalide (http ou https attendu)"
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, u.hostname, None)
    except Exception:
        return None, "nom de domaine introuvable"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            return None, "adresse du reseau interne refusee"
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as c:
        r = await c.get(url, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        return None, "la page a repondu " + str(r.status_code)
    ct = (r.headers.get("content-type") or "").split(";")[0].strip()
    if not ct.startswith("image/"):
        return None, "ce n'est pas une image (" + (ct or "type inconnu") + ")"
    if len(r.content) > 15_000_000:
        return None, "image trop lourde"
    return "data:" + ct + ";base64," + base64.b64encode(r.content).decode(), None


async def _fichier_autorise(fid: str, user: dict):
    """Le fichier, s'il existe, est une image et appartient a l'utilisateur (ou l'utilisateur est administrateur)."""
    from open_webui.models.files import Files

    f = await _attendre(Files.get_file_by_id(fid))
    if not f:
        return None, "image introuvable (identifiant " + fid + ")"
    if not _est_image(f):
        return None, "ce fichier n'est pas une image"
    if (user or {}).get("role") != "admin" and f.user_id != (user or {}).get("id"):
        return None, "cette image appartient a un autre utilisateur"
    return f, None


async def _data_url(f):
    octets = await _octets(f)
    if not octets:
        return None
    ct = ((getattr(f, "meta", None) or {}).get("content_type")) or "image/png"
    return "data:" + ct + ";base64," + base64.b64encode(octets).decode()


def _reponse(donnees: dict) -> str:
    """Reponse de LFM3-VL. Modele qui raisonne (<think>) : si la reponse finale est vide (raisonnement coupe),
    on rend la fin du raisonnement plutot que rien."""
    message = ((donnees.get("choices") or [{}])[0].get("message") or {})
    texte = (message.get("content") or "").strip()
    if texte:
        return texte
    raisonnement = (message.get("reasoning_content") or "").strip()
    if raisonnement:
        return "(reponse incomplete, fin du raisonnement du modele de vision) ..." + raisonnement[-1500:]
    return ""


async def _demandes_par_image(chat) -> dict:
    """{id de fichier : demande de l'utilisateur qui l'a produite ou jointe} pour une conversation."""
    messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
    resultat = {}
    for m in messages.values():
        for f in m.get("files") or []:
            if not isinstance(f, dict):
                continue
            fid = _id_fichier(f)
            if not fid:
                continue
            source = m if m.get("role") == "user" else messages.get(m.get("parentId") or "") or {}
            texte = source.get("content") or ""
            if isinstance(texte, list):
                texte = " ".join(p.get("text", "") for p in texte if isinstance(p, dict))
            resultat[fid] = " ".join(str(texte).split())[:160]
    return resultat


class Tools:
    class Valves(BaseModel):
        VISION_URL: str = Field(default="http://litellm:4000/v1", description="API compatible OpenAI (LiteLLM)")
        VISION_CLE: str = Field(default="", description="Cle de l'API (LITELLM_MASTER_KEY)", json_schema_extra={"input": {"type": "password"}})
        VISION_MODELE: str = Field(default="vision", description="Modele de vision (LFM3-VL-2B, service llama-vision)")
        SANS_VISION: str = Field(default="spark,orchestrateur-spark",
                                 description="Modeles sans vision (id Open WebUI, separes par des virgules), en plus de ceux declares sans la capacite Vision")
        TIMEOUT: float = Field(default=180.0, description="Delai maximal d'une lecture (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    def _modele_voit(self, model: dict) -> bool:
        model = model or {}
        info = model.get("info") or {}
        sans = {x.strip() for x in self.valves.SANS_VISION.split(",") if x.strip()}
        if sans & {model.get("id") or "", info.get("base_model_id") or ""}:
            return False
        return bool(((info.get("meta") or {}).get("capabilities") or {}).get("vision", True))

    async def _decrire(self, data_url: str, question: str, statut) -> str:
        """Description par LFM3-VL-2B (modeles sans vision)."""
        q = question.strip()
        consigne = (q + "\n\nReponds en francais, d'apres l'image seule.\n\n" + REGLES_VISION) if q else CONSIGNE
        # Si la reponse revient vide (raisonnement trop long), une seule relance, plus courte.
        relance = ((q + "\n\nReponds en une ou deux phrases, d'apres l'image seule. Si tu ne sais pas, "
                    "reponds « je ne vois pas ».") if q else
                   "Decris cette image en francais en trois phrases : sujet, elements principaux, texte lisible. "
                   "N'invente rien.")
        entetes = {"Authorization": "Bearer " + self.valves.VISION_CLE} if self.valves.VISION_CLE else {}
        import httpx

        texte = ""
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            for tentative, texte_consigne in enumerate((consigne, relance)):
                # Image avant la consigne (ordre de la fiche LFM3-VL). 4096 jetons : raisonnement (plafonne a
                # 2048 par le serveur, --reasoning-budget) + reponse. Echantillonnage : celui du serveur.
                corps = {"model": self.valves.VISION_MODELE, "max_tokens": 4096,
                         "messages": [{"role": "user", "content": [
                             {"type": "image_url", "image_url": {"url": data_url}},
                             {"type": "text", "text": texte_consigne}]}]}
                r = await c.post(self.valves.VISION_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
                r.raise_for_status()
                texte = _reponse(r.json())
                if texte and not texte.startswith("(reponse incomplete"):
                    break
                if tentative == 0:
                    await statut("Réponse vide, je reformule...")
        return texte

    async def voir_image(
        self,
        question: str = "",
        image: int = -1,
        image_id: str = "",
        url: str = "",
        __user__: dict = None,
        __model__: dict = None,
        __chat_id__: str = None,
        __metadata__: dict = None,
        __event_emitter__=None,
    ) -> str:
        """
        Regarde une image. Appelle cet outil de toi-meme des que tu dois voir quelque chose, pas seulement quand
        l'utilisateur le demande : image generee ou modifiee (verifier le resultat), image d'un message precedent,
        capture d'ecran ou image renvoyee par un outil (navigateur Obscura...), image d'une autre conversation
        (image_id, trouve avec chercher_fichiers) ou image a une adresse web (url).

        :param question: Ce que tu cherches a savoir, en francais (ex. "La page affiche-t-elle une erreur ou un formulaire de connexion ?") ; vide = description complete.
        :param image: Le numero de l'image dans la conversation : -1 = la plus recente (defaut, ex. la capture qu'un outil vient de renvoyer), -2 = l'avant-derniere, 1 = la premiere.
        :param image_id: L'identifiant d'une image d'une autre conversation, donne par chercher_fichiers (a la place de image).
        :param url: L'adresse web (http/https) d'une image, a la place d'une image de la conversation.
        :return: L'image elle-meme (modele avec vision) ou ce qu'elle montre, lu par le modele de vision.
        """

        async def statut(t, fini=False):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": t, "done": fini}})

        if url.strip():
            try:
                data_url, erreur = await _image_web(url.strip())
            except Exception as e:
                data_url, erreur = None, type(e).__name__
            if not data_url:
                return "Image a l'adresse " + url.strip() + " illisible : " + str(erreur) + "."
            origine = "l'image " + url.strip()
        elif image_id.strip():
            f, erreur = await _fichier_autorise(image_id.strip(), __user__)
            if not f:
                return "Impossible de voir cette image : " + erreur + ". Utilise chercher_fichiers pour trouver son identifiant."
            data_url = await _data_url(f)
            if not data_url:
                return "Image illisible (fichier introuvable dans le stockage d'Open WebUI)."
            origine = "l'image " + image_id.strip()
        else:
            from open_webui.models.files import Files

            ids = await _ids_images(__chat_id__ or (__metadata__ or {}).get("chat_id"), __user__)
            if not ids:
                return ("Aucune image dans cette conversation. Pour une image d'une autre conversation : "
                        "chercher_fichiers puis voir_image(image_id=...).")
            i = image - 1 if image > 0 else len(ids) + image
            if not 0 <= i < len(ids):
                return "Il n'y a que " + str(len(ids)) + " image(s) dans la conversation."
            data_url = await _data_url(await _attendre(Files.get_file_by_id(ids[i])))
            if not data_url:
                return "Image illisible (fichier introuvable dans le stockage d'Open WebUI)."
            origine = "l'image " + str(i + 1) + " sur " + str(len(ids))

        if self._modele_voit(__model__):
            # Open WebUI transmet cette image au modele comme une image (pas comme du texte) : il la voit.
            await statut("Image transmise au modèle", True)
            return data_url

        await statut("Je regarde l'image...")
        try:
            texte = await self._decrire(data_url, question, statut)
        except Exception as e:
            await statut("Lecture impossible", True)
            return ("Lecture de l'image impossible (" + type(e).__name__ + ") : le service de vision "
                    "(llama-vision) est-il demarre ? ./stack petite-carte demarrer")
        await statut("Image lue", True)
        return "Ce que montre " + origine + " (lu par le modele de vision) :\n" + (texte or "(aucune description)")

    async def chercher_fichiers(
        self,
        texte: str = "",
        type_fichier: str = "",
        limite: int = 10,
        __user__: dict = None,
        __event_emitter__=None,
    ) -> str:
        """
        Liste les fichiers de l'utilisateur stockes dans Open WebUI : images generees ou modifiees, images,
        documents et enregistrements qu'il a envoyes, documents crees (Word, PDF...), dans TOUTES ses conversations,
        des plus recents aux plus anciens. A utiliser des que l'utilisateur parle d'un fichier ou d'une image
        d'avant (« l'image du lapin d'hier », « le contrat que je t'ai envoye ») : ne le regenere pas et ne le
        cherche pas dans Fileshed (Fileshed est un autre espace, ses dossiers de travail).
        Ensuite, avec l'identifiant : image -> voir_image(image_id=...) ou modifier_image(image_id=...) ;
        document -> convertir_document(fichier_id=...) ; audio -> transcrire_audio(fichier_id=...).

        :param texte: Mots a chercher dans le nom du fichier, la demande qui l'a produit ou joint, ou le titre de la conversation (ex. "lapin tasse", "contrat") ; vide = les plus recents.
        :param type_fichier: "image", "document", "audio" ou "" pour tous.
        :param limite: Nombre maximal de fichiers a lister (1 a 30).
        :return: Une ligne par fichier : type, identifiant, nom, date, conversation, demande d'origine.
        """
        import datetime

        from open_webui.models.chats import Chats
        from open_webui.models.files import Files

        user = __user__ or {}
        if not user.get("id"):
            return "Utilisateur inconnu : recherche impossible."
        limite = max(1, min(int(limite or 10), 30))

        def genre(f) -> str:
            if _est_image(f):
                return "image"
            ct = str(((f.meta or {}).get("content_type")) or "")
            nom = (f.filename or "").lower()
            if ct.startswith(("audio/", "video/")) or re.search(r"\.(mp3|wav|m4a|ogg|flac|webm|mp4|mov|mkv)$", nom):
                return "audio"
            return "document"

        voulu = _sans_accents(type_fichier).strip()
        fichiers = await _attendre(Files.get_files_by_user_id(user["id"]))
        fichiers = sorted([f for f in fichiers or [] if not voulu or genre(f) == voulu],
                          key=lambda f: f.created_at or 0, reverse=True)[:400]
        if not fichiers:
            return "Aucun fichier" + (" de type " + type_fichier if voulu else "") + " enregistre pour cet utilisateur."

        # Conversation de chaque fichier (table chat_file), puis titre et demande d'origine
        conversations = {}
        try:
            from sqlalchemy import select
            from open_webui.internal.db import get_async_db_context
            from open_webui.models.chats import ChatFile

            async with get_async_db_context() as session:
                r = await session.execute(select(ChatFile.file_id, ChatFile.chat_id)
                                          .where(ChatFile.file_id.in_([f.id for f in fichiers])))
                for fid, cid in r.all():
                    conversations.setdefault(fid, cid)
        except Exception:
            pass
        titres, demandes = {}, {}
        for cid in list(dict.fromkeys(conversations.values()))[:80]:
            try:
                chat = await _attendre(Chats.get_chat_by_id(cid))
            except Exception:
                chat = None
            if chat:
                titres[cid] = chat.title or ""
                demandes.update(await _demandes_par_image(chat))

        mots = [m for m in _sans_accents(texte).split() if len(m) > 1]
        candidats = [f for f in fichiers
                     if not mots or all(m in _sans_accents(" ".join((demandes.get(f.id, ""), titres.get(conversations.get(f.id), ""),
                                                                       f.filename or ""))) for m in mots)][:limite * 4]
        # Doublons : meme contenu pour les images (copie re-enregistree quand voir_image montre une image au modele),
        # meme nom et taille sinon. On garde l'ORIGINALE (la plus ancienne), qui porte la demande d'origine.
        gardes, vus = set(), set()
        for f in reversed(candidats):
            cle = await _empreinte(f) if genre(f) == "image" else ((f.filename or ""), (f.meta or {}).get("size"))
            if cle not in vus:
                vus.add(cle)
                gardes.add(f.id)
        lignes = []
        for f in candidats:
            if f.id not in gardes:
                continue
            cid = conversations.get(f.id)
            demande, titre, g = demandes.get(f.id, ""), titres.get(cid, ""), genre(f)
            date = datetime.datetime.fromtimestamp(f.created_at or 0).strftime("%d/%m/%Y %H:%M")
            ligne = "- " + g + " | " + ("image_id" if g == "image" else "fichier_id") + ": " + f.id + " | " + (f.filename or "?") + " | " + date
            if titre:
                ligne += " | conversation « " + titre[:60] + " »"
            if demande:
                ligne += " | demande : « " + demande + " »"
            lignes.append(ligne)
            if len(lignes) >= limite:
                break
        if not lignes:
            return ("Aucun fichier ne correspond a « " + texte + " ». Reessaie avec d'autres mots, ou texte vide "
                    "pour les plus recents.")
        return ("Fichiers trouves (plus recents d'abord) :\n" + "\n".join(lignes)
                + "\n\nImage : voir_image(image_id=...) pour la regarder, modifier_image(image_id=...) pour la modifier."
                + "\nDocument : convertir_document(fichier_id=...) pour le lire. Audio : transcrire_audio(fichier_id=...).")
