"""
title: Lecture de documents (Docling)
author: Stack Universelle AI
version: 1.2.0
description: Convertit en Markdown propre (tableaux compris) un document (PDF, Word, PowerPoint, page web) joint a la conversation, deja stocke dans Open WebUI (identifiant donne par chercher_fichiers) ou accessible par adresse.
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

    def __init__(self):
        self.valves = self.Valves()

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
        source = None
        if fichier_id.strip():
            try:
                source = await _lire_par_id(fichier_id.strip(), __user__)
            except Exception as e:
                return "Lecture du fichier impossible : " + str(e) + ". Utilise chercher_fichiers pour trouver son identifiant."
        elif url:
            if not url.startswith(("http://", "https://")):
                return "Adresse invalide : elle doit commencer par http:// ou https://."
        else:
            joint = _choisir_joint(__files__, fichier, DOC_EXTENSIONS)
            if not joint:
                return ("Aucun document a lire : donne son adresse ou joins-le a la conversation (fichiers joints : "
                        + _lister_joints(__files__) + ").")
            try:
                source = await _lire_joint(joint)
            except Exception as e:
                return "Lecture du fichier joint impossible : " + str(e) + "."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Conversion du document...", "done": False}})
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
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Docling a refuse la conversion (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Docling : " + str(e) + ". Verifie que le service docling-serve est demarre."
        md = ((d.get("document") or {}).get("md_content")) or ""
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Conversion terminee", "done": True}})
        if not md:
            return "Conversion terminee mais aucun texte extrait (statut : " + str(d.get("status")) + "). Essaie d'activer l'OCR dans les Valves."
        lim = self.valves.MAX_CARACTERES
        return md[:lim] + ("\n\n[... document tronque a " + str(lim) + " caracteres sur " + str(len(md)) + "]" if len(md) > lim else "")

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
