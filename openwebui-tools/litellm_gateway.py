"""
title: Passerelle LLM (LiteLLM)
author: Stack Universelle AI
version: 1.0.0
description: Modeles exposes par LiteLLM, etat de sante, reranking de documents, embeddings et consommation de tokens.
requirements: httpx, pydantic
"""

import datetime
from typing import List

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://litellm:4000", description="URL interne de LiteLLM")
        MASTER_KEY: str = Field(default="", description="Cle maitre LiteLLM (LITELLM_MASTER_KEY)", json_schema_extra={"input": {"type": "password"}})
        MODELE_RERANK: str = Field(default="bge-reranker-v2-m3", description="Nom du modele de reranking")
        MODELE_EMBEDDING: str = Field(default="bge-m3", description="Nom du modele d'embeddings")
        TIMEOUT: float = Field(default=30.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    def _entetes(self) -> dict:
        return {"Authorization": "Bearer " + self.valves.MASTER_KEY} if self.valves.MASTER_KEY else {}

    async def _requete(self, methode: str, chemin: str, **kw):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.request(methode, self.valves.BASE_URL.rstrip("/") + chemin, headers=self._entetes(), **kw)
            r.raise_for_status()
            return r.json()

    async def lister_modeles(self, __event_emitter__=None) -> str:
        """
        Liste les modeles exposes par la passerelle LiteLLM (chat, embeddings, reranking).
        A utiliser quand l'utilisateur demande quels modeles ou quelles API sont disponibles.

        :return: Une ligne par modele, ou un message d'erreur explicite.
        """
        if not self.valves.MASTER_KEY:
            return "Configuration manquante : renseigne MASTER_KEY dans les Valves de cet outil."
        try:
            d = await self._requete("GET", "/v1/models")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur LiteLLM : " + str(e)
        modeles = d.get("data", [])
        return "\n".join("- " + m.get("id", "?") for m in modeles) or "Aucun modele declare."

    async def etat_sante(self, __event_emitter__=None) -> str:
        """
        Verifie que la passerelle LiteLLM est vivante et prete (base de donnees comprise).

        :return: L'etat de la passerelle.
        """
        resultat = []
        for chemin, nom in (("/health/liveliness", "vivante"), ("/health/readiness", "prete")):
            try:
                async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                    r = await c.get(self.valves.BASE_URL.rstrip("/") + chemin)
                resultat.append(nom + " : " + ("oui" if r.status_code == 200 else "non (" + str(r.status_code) + ")"))
            except httpx.HTTPError as e:
                resultat.append(nom + " : injoignable (" + str(e) + ")")
        return "LiteLLM - " + " | ".join(resultat)

    async def reordonner_documents(self, requete: str, documents: List[str], garder: int = 3, __event_emitter__=None) -> str:
        """
        Classe des textes par pertinence par rapport a une question (reranking). A utiliser pour trier des
        passages avant de repondre, ou pour comparer plusieurs candidats.

        :param requete: La question ou le sujet de reference.
        :param documents: La liste des textes a classer.
        :param garder: Nombre de meilleurs resultats a renvoyer.
        :return: Les textes classes du plus au moins pertinent, avec leur score.
        """
        if not documents:
            return "Aucun document a classer."
        try:
            d = await self._requete("POST", "/rerank", json={"model": self.valves.MODELE_RERANK, "query": requete, "documents": documents})
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur de reranking : " + str(e)
        res = sorted(d.get("results", []), key=lambda x: x.get("relevance_score", 0), reverse=True)[: max(1, garder)]
        return "\n".join(
            str(i) + ". score " + ("%.3f" % x.get("relevance_score", 0)) + " : " + documents[x["index"]][:200].replace("\n", " ")
            for i, x in enumerate(res, 1)
        )

    async def calculer_embedding(self, texte: str, __event_emitter__=None) -> str:
        """
        Calcule le vecteur d'embedding d'un texte et renvoie sa dimension et ses premieres valeurs.
        Utile pour verifier que le modele d'embeddings du RAG repond.

        :param texte: Le texte a vectoriser.
        :return: La dimension du vecteur et un apercu.
        """
        try:
            d = await self._requete("POST", "/v1/embeddings", json={"model": self.valves.MODELE_EMBEDDING, "input": texte})
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur d'embedding : " + str(e)
        vec = d["data"][0]["embedding"]
        return "Modele " + self.valves.MODELE_EMBEDDING + " : vecteur de dimension " + str(len(vec)) + ", debut " + str([round(x, 4) for x in vec[:5]])

    async def consommation(self, jours: int = 7, __event_emitter__=None) -> str:
        """
        Resume la consommation de la passerelle (requetes, tokens, cout) sur les derniers jours.

        :param jours: Nombre de jours a couvrir (1 a 90).
        :return: Un resume chiffre ou un message d'erreur.
        """
        jours = max(1, min(int(jours), 90))
        fin = datetime.date.today()
        debut = fin - datetime.timedelta(days=jours)
        try:
            d = await self._requete("GET", "/global/activity", params={"start_date": debut.isoformat(), "end_date": fin.isoformat()})
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur LiteLLM (consommation) : " + str(e)
        return (
            "Du " + debut.isoformat() + " au " + fin.isoformat() + " : " + str(d.get("sum_api_requests", 0)) + " requete(s), "
            + str(d.get("sum_total_tokens", 0)) + " token(s)."
        )
