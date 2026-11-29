"""
title: Serveur LLM (llama.cpp)
author: Stack Universelle AI
version: 1.0.0
description: Etat du serveur d'inference llama.cpp, parametres du modele charge, occupation des slots et comptage de tokens.
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://llama-server:8080", description="URL interne du serveur llama.cpp")
        TIMEOUT: float = Field(default=15.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _get(self, chemin: str):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.get(self.valves.BASE_URL.rstrip("/") + chemin)
            r.raise_for_status()
            return r.json()

    async def etat_serveur(self, __event_emitter__=None) -> str:
        """
        Verifie si le serveur d'inference du modele principal repond et s'il est pret.
        A utiliser quand le chat est lent ou ne repond pas, ou pour diagnostiquer le modele.

        :return: L'etat du serveur (pret, en chargement, indisponible).
        """
        try:
            d = await self._get("/health")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 503:
                return "Le serveur est en cours de chargement du modele (503). Reessaie dans quelques instants."
            return "Le serveur repond avec une erreur : " + str(e)
        except (httpx.HTTPError, ValueError) as e:
            return "Serveur d'inference injoignable : " + str(e)
        return "Serveur d'inference : " + str(d.get("status", "ok"))

    async def proprietes_modele(self, __event_emitter__=None) -> str:
        """
        Donne les caracteristiques du modele charge : nom, taille de contexte, nombre de slots paralleles, capacites.

        :return: Un resume des proprietes ou un message d'erreur.
        """
        try:
            d = await self._get("/props")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur llama.cpp : " + str(e)
        gen = d.get("default_generation_settings", {})
        return (
            "Modele : " + str(d.get("model_alias") or d.get("model_path", "?")) + "\nContexte par slot : " + str(gen.get("n_ctx", "?"))
            + " tokens\nSlots paralleles : " + str(d.get("total_slots", "?"))
            + "\nVision (image) : " + str(bool((d.get("modalities") or {}).get("vision", False)))
        )

    async def occupation_slots(self, __event_emitter__=None) -> str:
        """
        Indique combien de requetes le serveur traite en ce moment (slots occupes ou libres).

        :return: Le nombre de slots occupes sur le total.
        """
        try:
            slots = await self._get("/slots")
        except httpx.HTTPStatusError as e:
            return "Le point /slots est desactive sur ce serveur (" + str(e.response.status_code) + ")."
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur llama.cpp : " + str(e)
        occupes = sum(1 for s in slots if s.get("is_processing"))
        return str(occupes) + " slot(s) occupe(s) sur " + str(len(slots)) + "."

    async def compter_tokens(self, texte: str, __event_emitter__=None) -> str:
        """
        Compte les tokens d'un texte avec le tokenizer exact du modele principal. Utile pour verifier qu'un
        texte tient dans la fenetre de contexte.

        :param texte: Le texte a analyser.
        :return: Le nombre de tokens.
        """
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(self.valves.BASE_URL.rstrip("/") + "/tokenize", json={"content": texte})
                r.raise_for_status()
                n = len(r.json().get("tokens", []))
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur llama.cpp : " + str(e)
        return str(n) + " token(s) pour " + str(len(texte)) + " caractere(s)."
