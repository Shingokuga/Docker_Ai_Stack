"""
title: Lecture de documents (Docling)
author: Stack Universelle AI
version: 1.3.0
description: Convertit en Markdown propre (tableaux compris) un document (PDF, Word, PowerPoint, page web) joint a la conversation, deja stocke dans Open WebUI (identifiant donne par chercher_fichiers) ou accessible par adresse. Peut aussi indexer le document converti dans une base de connaissance en un seul appel (ingerer_document).
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


# ---------------------------------------------------------------- fichiers joints a la conversation
# Open WebUI passe aux outils les fichiers joints au message (__files__). On lit leur contenu dans son
# stockage (local ou S3) : l'utilisateur n'a pas a fournir d'adresse.

def _nom_joint(f) -> str:
    d = f.get("file") or {}
    return f.get("name") or d.get("filename") or (d.get("meta") or {}).get("name") or ""


def _id_joint(f):
    return f.get("id") or (f.get("file") or {}).get("id")


def _choisir_joint(fichiers, nom: str, extensions):
    """Le fichier joint demande (nom exact puis partiel, sans casse), sinon le DERNIER joint du bon type."""
    joints = [f for f in (fichiers or []) if isinstance(f, dict) and _id_joint(f)
              and f.get("type") not in ("collection", "folder", "web_search", "url")]
    if nom:
        n = nom.strip().lower()
        trouves = [f for f in joints if _nom_joint(f).lower() == n] or [f for f in joints if n in _nom_joint(f).lower()]
        return trouves[-1] if trouves else None
    bons = [f for f in joints if _nom_joint(f).lower().rsplit(".", 1)[-1] in extensions]
    return bons[-1] if bons else None


async def _lire_joint(f):
    """(nom, octets) d'un fichier joint, lu dans le stockage d'Open WebUI."""
    import asyncio
    import inspect
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    modele = Files.get_file_by_id(_id_joint(f))
    if inspect.isawaitable(modele):
        modele = await modele
    if not modele or not getattr(modele, "path", None):
        raise ValueError("fichier joint introuvable dans Open WebUI")
    chemin = await asyncio.to_thread(Storage.get_file, modele.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    return (getattr(modele, "filename", "") or _nom_joint(f) or "fichier"), await asyncio.to_thread(lire)


async def _lire_par_id(fid: str, user: dict):
    """(nom, octets) d'un fichier d'Open WebUI designe par son identifiant (chercher_fichiers). Seulement les
    fichiers de l'utilisateur (ou tous pour un administrateur)."""
    import inspect
    from open_webui.models.files import Files

    modele = Files.get_file_by_id(fid)
    if inspect.isawaitable(modele):
        modele = await modele
    if not modele:
        raise ValueError("aucun fichier avec l'identifiant " + fid)
    if (user or {}).get("role") != "admin" and modele.user_id != (user or {}).get("id"):
        raise ValueError("ce fichier appartient a un autre utilisateur")
    return await _lire_joint({"id": fid, "name": getattr(modele, "filename", "")})


def _lister_joints(fichiers) -> str:
    noms = [_nom_joint(f) for f in (fichiers or []) if isinstance(f, dict) and _id_joint(f)]
    return ", ".join(n for n in noms if n) or "aucun"

DOC_EXTENSIONS = {"pdf", "docx", "doc", "pptx", "ppt", "xlsx", "xls", "odt", "odp", "ods", "rtf", "html", "htm", "md", "txt", "csv", "png", "jpg", "jpeg", "tif", "tiff"}


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://docling-serve:5001", description="URL interne de Docling")
        API_KEY: str = Field(default="", description="Cle API Docling (laisser vide si non protege)")
        OCR: bool = Field(default=False, description="Activer la reconnaissance de texte (OCR) pour les scans")
        MAX_CARACTERES: int = Field(default=15000, description="Taille maximale du texte renvoye au modele")
        TIMEOUT: float = Field(default=300.0, description="Delai maximal d'une conversion (secondes)")
        NOM_BASE: str = Field(default="Documents ingérés", description="Base de connaissance ou indexer le document converti (ingerer_document)")
        URL_INTERNE: str = Field(default="http://localhost:8080", description="Adresse d'Open WebUI vue depuis lui-même (indexation)")

    def __init__(self):
        self.valves = self.Valves()

    async def _lire_source(self, url: str, fichier: str, fichier_id: str, __files__, __user__):
        """(nom, octets) du document a convertir, (None, None) si adresse http, ou leve ValueError."""
        if fichier_id.strip():
            return await _lire_par_id(fichier_id.strip(), __user__)
        if url:
            if not url.startswith(("http://", "https://")):
                raise ValueError("Adresse invalide : elle doit commencer par http:// ou https://.")
            return None
        joint = _choisir_joint(__files__, fichier, DOC_EXTENSIONS)
        if not joint:
            raise ValueError("Aucun document a lire : donne son adresse ou joins-le a la conversation (fichiers joints : "
                             + _lister_joints(__files__) + ").")
        return await _lire_joint(joint)

    async def _convertir_md(self, source, url: str):
        """Convertit en Markdown via Docling ; renvoie (markdown, erreur)."""
        entetes = {"X-Api-Key": self.valves.API_KEY} if self.valves.API_KEY else {}
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                if source:
                    r = await c.post(self.valves.BASE_URL.rstrip("/") + "/v1/convert/file", headers=entetes,
                                     data={"to_formats": "md", "do_ocr": str(self.valves.OCR).lower()},
                                     files=[("files", (source[0], source[1]))])
                else:
                    corps = {"options": {"to_formats": ["md"], "do_ocr": self.valves.OCR},
                             "sources": [{"kind": "http", "url": url}]}
                    r = await c.post(self.valves.BASE_URL.rstrip("/") + "/v1/convert/source", json=corps, headers=entetes)
                r.raise_for_status()
                d = r.json()
        except httpx.HTTPStatusError as e:
            return "", "Docling a refuse la conversion (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "", "Erreur Docling : " + str(e) + ". Verifie que le service docling-serve est demarre."
        md = ((d.get("document") or {}).get("md_content")) or ""
        if not md:
            return "", "Conversion terminee mais aucun texte extrait (statut : " + str(d.get("status")) + "). Essaie d'activer l'OCR dans les Valves."
        return md, ""

    async def convertir_document(self, url: str = "", fichier: str = "", fichier_id: str = "", __files__: list = None,
                                 __user__: dict = None, __event_emitter__=None) -> str:
        """
        Convertit en Markdown un document (PDF, DOCX, PPTX, XLSX, HTML, image scannee...) joint a la conversation,
        deja stocke dans Open WebUI (envoye ou cree dans une autre conversation) ou accessible par adresse. A utiliser
        pour lire, resumer ou analyser un document de l'utilisateur.

        :param url: L'adresse complete (http ou https) du document, ou vide.
        :param fichier: Le nom du fichier joint a cette conversation (ex. "contrat.pdf"), ou vide pour le dernier document joint.
        :param fichier_id: L'identifiant d'un document d'Open WebUI donne par chercher_fichiers (document d'une autre conversation), ou vide.
        :return: Le contenu en Markdown (tronque si tres long) ou un message d'erreur.
        """
        try:
            source = await self._lire_source(url, fichier, fichier_id, __files__, __user__)
        except ValueError as e:
            return str(e)
        except Exception as e:
            return "Lecture du fichier impossible : " + str(e) + ". Utilise chercher_fichiers pour trouver son identifiant."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Conversion du document...", "done": False}})
        md, err = await self._convertir_md(source, url)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Echec" if err else "Conversion terminee", "done": True}})
        if err:
            return err
        lim = self.valves.MAX_CARACTERES
        return md[:lim] + ("\n\n[... document tronque a " + str(lim) + " caracteres sur " + str(len(md)) + "]" if len(md) > lim else "")

    async def _indexer(self, user, titre: str, contenu: str, nom_source: str):
        """Indexe un Markdown dans la base de connaissance de l'utilisateur ; renvoie (ok, detail)."""
        import asyncio
        import re
        import time
        from datetime import timedelta
        user = user or {}
        if not user.get("id"):
            return False, "utilisateur inconnu"
        try:
            from open_webui.models.auths import Auths
            from open_webui.utils.auth import create_token
            auth = await Auths.get_auth_by_id(user["id"])
            if auth is None or not auth.active:
                return False, "compte inactif"
            jeton = create_token({"id": user["id"], "typ": "automation", "session_stamp": auth.session_stamp},
                                 expires_delta=timedelta(minutes=2))
        except Exception as e:
            return False, str(e)[:120]
        entetes = {"Authorization": "Bearer " + jeton}
        base = self.valves.URL_INTERNE.rstrip("/")
        prefixe = re.sub(r"[^\w\- ]+", "", titre).strip().replace(" ", "-")[:60] or "document"
        nom_fichier = prefixe + "-" + time.strftime("%Y%m%d-%H%M%S") + ".md"
        try:
            async with httpx.AsyncClient(timeout=60, headers=entetes) as c:
                kid = None
                r = await c.get(base + "/api/v1/knowledge/")
                if r.status_code == 200:
                    liste = r.json()
                    liste = liste.get("items", []) if isinstance(liste, dict) else liste
                    kid = next((k["id"] for k in liste if k.get("name") == self.valves.NOM_BASE
                                and k.get("user_id") == user["id"]), None)
                if not kid:
                    r = await c.post(base + "/api/v1/knowledge/create", json={
                        "name": self.valves.NOM_BASE,
                        "description": "Documents convertis et indexes par la stack.", "access_grants": []})
                    r.raise_for_status()
                    kid = r.json()["id"]
                corps = "# " + titre + "\n\n- Source : " + nom_source + " · indexe le " + time.strftime("%d/%m/%Y a %H:%M") + "\n\n" + contenu + "\n"
                r = await c.post(base + "/api/v1/files/", files={"file": (nom_fichier, corps.encode("utf-8"), "text/markdown")})
                r.raise_for_status()
                fid = r.json()["id"]
                for _ in range(30):
                    s = await c.get(base + "/api/v1/files/" + fid + "/process/status")
                    if s.status_code == 200 and s.json().get("status") in ("completed", "failed"):
                        break
                    if s.status_code != 200:
                        break
                    await asyncio.sleep(1)
                r = await c.post(base + "/api/v1/knowledge/" + kid + "/file/add", json={"file_id": fid})
                r.raise_for_status()
        except Exception as e:
            return False, str(e)[:120]
        return True, ""

    async def ingerer_document(self, url: str = "", fichier: str = "", fichier_id: str = "", titre: str = "",
                               __files__: list = None, __user__: dict = None, __event_emitter__=None) -> str:
        """
        Chaine documentaire en un seul appel : convertit le document en Markdown (Docling) puis l'indexe dans
        une base de connaissance, sans aller-retour. Degradation propre : si l'indexation echoue, le texte
        converti est renvoye quand meme.

        :param url: L'adresse complete (http ou https) du document, ou vide.
        :param fichier: Le nom du fichier joint a cette conversation, ou vide pour le dernier document joint.
        :param fichier_id: L'identifiant d'un document d'Open WebUI donne par chercher_fichiers, ou vide.
        :param titre: Titre de la note indexee (facultatif, sinon le nom du fichier).
        :return: Un bilan (conversion + base) ou le texte converti en cas d'echec d'indexation.
        """
        try:
            source = await self._lire_source(url, fichier, fichier_id, __files__, __user__)
        except ValueError as e:
            return str(e)
        except Exception as e:
            return "Lecture du fichier impossible : " + str(e) + "."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Conversion du document...", "done": False}})
        md, err = await self._convertir_md(source, url)
        if err:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return err
        nom = source[0] if source else (url.rsplit("/", 1)[-1] or "document")
        titre = (titre.strip() or nom)[:100]
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Indexation dans « " + self.valves.NOM_BASE + " »...", "done": False}})
        ok, detail = await self._indexer(__user__, titre, md, nom)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Indexation terminee", "done": True}})
        if not ok:
            return ("Document converti (" + str(len(md)) + " caracteres) mais indexation impossible : " + detail
                    + "\n\n---\n\n" + md[:self.valves.MAX_CARACTERES])
        return ("Document ingere : « " + titre + " » (" + str(len(md)) + " caracteres convertis) ajoute a la base « "
                + self.valves.NOM_BASE + " ».")

    async def etat_service(self, __event_emitter__=None) -> str:
        """
        Verifie que le service de conversion de documents repond.

        :return: L'etat du service.
        """
        try:
            async with httpx.AsyncClient(timeout=15.0) as c:
                r = await c.get(self.valves.BASE_URL.rstrip("/") + "/health")
            return "Docling : " + ("operationnel" if r.status_code == 200 else "reponse " + str(r.status_code))
        except httpx.HTTPError as e:
            return "Docling injoignable : " + str(e)
