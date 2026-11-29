"""
title: Modeles Ollama
author: Stack Universelle AI
version: 1.0.0
description: Liste, inspecte et telecharge les modeles du serveur Ollama local ; indique ceux charges en memoire.
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


def _taille(octets) -> str:
    try:
        n = float(octets)
    except (TypeError, ValueError):
        return "?"
    for unite in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unite == "To":
            return ("%.1f %s" % (n, unite)) if unite != "o" else ("%d o" % n)
        n /= 1024
    return "?"


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://ollama:11434", description="URL interne d'Ollama")
        TIMEOUT: float = Field(default=20.0, description="Delai pour les requetes courtes (secondes)")
        PULL_TIMEOUT: float = Field(default=900.0, description="Delai maximal d'un telechargement de modele (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _get(self, chemin: str):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.get(self.valves.BASE_URL.rstrip("/") + chemin)
            r.raise_for_status()
            return r.json()

    async def lister_modeles(self, __event_emitter__=None) -> str:
        """
        Liste les modeles installes sur le serveur Ollama local avec leur taille.
        A utiliser quand l'utilisateur demande quels modeles Ollama sont disponibles.

        :return: Une ligne par modele (nom, taille, famille) ou un message d'erreur.
        """
        try:
            data = await self._get("/api/tags")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Ollama : " + str(e) + ". Verifie que le service ollama est demarre."
        modeles = data.get("models", [])
        if not modeles:
            return "Aucun modele installe sur Ollama."
        return "\n".join(
            "- " + m.get("name", "?") + " : " + _taille(m.get("size")) + " (" + str(m.get("details", {}).get("family", "?")) + ", "
            + str(m.get("details", {}).get("parameter_size", "?")) + ")"
            for m in modeles
        )

    async def modeles_en_memoire(self, __event_emitter__=None) -> str:
        """
        Indique quels modeles Ollama sont actuellement charges en memoire (GPU ou RAM).

        :return: La liste des modeles charges avec la memoire utilisee, ou un message si aucun n'est charge.
        """
        try:
            data = await self._get("/api/ps")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Ollama : " + str(e)
        actifs = data.get("models", [])
        if not actifs:
            return "Aucun modele charge en memoire pour le moment."
        return "\n".join(
            "- " + m.get("name", "?") + " : " + _taille(m.get("size")) + " en memoire (GPU : " + _taille(m.get("size_vram")) + ")"
            for m in actifs
        )

    async def details_modele(self, nom: str, __event_emitter__=None) -> str:
        """
        Donne les details d'un modele Ollama : format, quantification, taille de contexte, modele de prompt.

        :param nom: Le nom exact du modele, par exemple 'llama3:8b'.
        :return: Un resume des caracteristiques ou un message d'erreur.
        """
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(self.valves.BASE_URL.rstrip("/") + "/api/show", json={"model": nom})
                if r.status_code == 404:
                    return "Modele '" + nom + "' introuvable. Utilise lister_modeles pour voir les noms exacts."
                r.raise_for_status()
                d = r.json()
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Ollama : " + str(e)
        det = d.get("details", {})
        info = d.get("model_info", {})
        contexte = next((v for k, v in info.items() if k.endswith(".context_length")), "?")
        return (
            "Modele : " + nom + "\nFormat : " + str(det.get("format", "?")) + "\nFamille : " + str(det.get("family", "?"))
            + "\nParametres : " + str(det.get("parameter_size", "?")) + "\nQuantification : " + str(det.get("quantization_level", "?"))
            + "\nContexte maximal : " + str(contexte) + " tokens"
        )

    async def telecharger_modele(self, nom: str, __event_emitter__=None) -> str:
        """
        Telecharge un modele depuis le registre Ollama. Operation longue (plusieurs minutes) et volumineuse :
        ne l'utiliser que sur demande explicite de l'utilisateur.

        :param nom: Le nom du modele a telecharger, par exemple 'qwen2.5:7b'.
        :return: Un message de confirmation ou l'erreur rencontree.
        """
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Telechargement de " + nom + "...", "done": False}})
        try:
            async with httpx.AsyncClient(timeout=self.valves.PULL_TIMEOUT) as c:
                r = await c.post(self.valves.BASE_URL.rstrip("/") + "/api/pull", json={"model": nom, "stream": False})
                r.raise_for_status()
                statut = r.json().get("status", "?")
        except (httpx.HTTPError, ValueError) as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec du telechargement", "done": True}})
            return "Echec du telechargement de '" + nom + "' : " + str(e)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Termine", "done": True}})
        return "Modele '" + nom + "' : " + statut
