"""
title: Lecture de documents (Docling)
author: Stack Universelle AI
version: 1.0.0
description: Convertit un document (PDF, Word, PowerPoint, page web) accessible par adresse en Markdown propre, tableaux compris.
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://docling-serve:5001", description="URL interne de Docling")
        API_KEY: str = Field(default="", description="Cle API Docling (laisser vide si non protege)")
        OCR: bool = Field(default=False, description="Activer la reconnaissance de texte (OCR) pour les scans")
        MAX_CARACTERES: int = Field(default=15000, description="Taille maximale du texte renvoye au modele")
        TIMEOUT: float = Field(default=300.0, description="Delai maximal d'une conversion (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def convertir_document(self, url: str, __event_emitter__=None) -> str:
        """
        Telecharge un document depuis une adresse (PDF, DOCX, PPTX, XLSX, HTML...) et le convertit en Markdown.
        A utiliser pour lire ou resumer un document dont l'utilisateur donne l'adresse.

        :param url: L'adresse complete (http ou https) du document.
        :return: Le contenu en Markdown (tronque si tres long) ou un message d'erreur.
        """
        if not url.startswith(("http://", "https://")):
            return "Adresse invalide : elle doit commencer par http:// ou https://."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Conversion du document...", "done": False}})
        entetes = {"X-Api-Key": self.valves.API_KEY} if self.valves.API_KEY else {}
        corps = {"options": {"to_formats": ["md"], "do_ocr": self.valves.OCR}, "sources": [{"kind": "http", "url": url}]}
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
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
