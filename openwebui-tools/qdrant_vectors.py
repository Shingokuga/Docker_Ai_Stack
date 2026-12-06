"""
title: Base vectorielle (Qdrant)
author: Stack Universelle AI
version: 1.0.0
description: Inspecte les collections Qdrant (RAG) et lance des recherches semantiques en texte libre.
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://qdrant:6333", description="URL interne de Qdrant")
        API_KEY: str = Field(default="", description="Cle API Qdrant (QDRANT_API_KEY)", json_schema_extra={"input": {"type": "password"}})
        EMBED_URL: str = Field(default="http://litellm:4000", description="URL de la passerelle LiteLLM pour les embeddings")
        EMBED_KEY: str = Field(default="", description="Cle LiteLLM (LITELLM_MASTER_KEY)", json_schema_extra={"input": {"type": "password"}})
        EMBED_MODEL: str = Field(default="bge-m3", description="Modele d'embeddings : doit etre celui qui a indexe la collection")
        TIMEOUT: float = Field(default=25.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    def _h(self) -> dict:
        return {"api-key": self.valves.API_KEY} if self.valves.API_KEY else {}

    async def _q(self, methode: str, chemin: str, **kw):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.request(methode, self.valves.BASE_URL.rstrip("/") + chemin, headers=self._h(), **kw)
            r.raise_for_status()
            return r.json().get("result")

    async def lister_collections(self, __event_emitter__=None) -> str:
        """
        Liste les collections de la base vectorielle avec le nombre de points qu'elles contiennent.
        A utiliser pour savoir quelles connaissances sont indexees pour le RAG.

        :return: Une ligne par collection, ou un message d'erreur.
        """
        try:
            res = await self._q("GET", "/collections")
            lignes = []
            for c in res.get("collections", []):
                info = await self._q("GET", "/collections/" + c["name"])
                lignes.append("- " + c["name"] + " : " + str(info.get("points_count", "?")) + " point(s)")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Qdrant : " + str(e) + ". Verifie QDRANT_API_KEY dans les Valves."
        return "\n".join(lignes) or "Aucune collection (rien n'est encore indexe)."

    async def details_collection(self, nom: str, __event_emitter__=None) -> str:
        """
        Donne les details d'une collection : nombre de points, dimension des vecteurs, distance, statut.

        :param nom: Le nom exact de la collection.
        :return: Un resume technique ou un message d'erreur.
        """
        try:
            info = await self._q("GET", "/collections/" + nom)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return "Collection '" + nom + "' introuvable. Utilise lister_collections."
            return "Erreur Qdrant : " + str(e)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Qdrant : " + str(e)
        vecteurs = info.get("config", {}).get("params", {}).get("vectors", {})
        return (
            "Collection : " + nom + "\nStatut : " + str(info.get("status")) + "\nPoints : " + str(info.get("points_count"))
            + "\nVecteurs : " + str(vecteurs)
        )

    async def rechercher(self, collection: str, texte: str, limite: int = 5, __event_emitter__=None) -> str:
        """
        Recherche semantique : trouve les passages les plus proches d'un texte dans une collection.
        La collection doit avoir ete indexee avec le meme modele d'embeddings.

        :param collection: Le nom exact de la collection.
        :param texte: La question ou le sujet recherche, en langage naturel.
        :param limite: Nombre maximal de passages (1 a 20).
        :return: Les passages trouves avec leur score de similarite.
        """
        limite = max(1, min(int(limite), 20))
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Recherche semantique...", "done": False}})
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                e = await c.post(
                    self.valves.EMBED_URL.rstrip("/") + "/v1/embeddings",
                    headers={"Authorization": "Bearer " + self.valves.EMBED_KEY},
                    json={"model": self.valves.EMBED_MODEL, "input": texte},
                )
                e.raise_for_status()
                vecteur = e.json()["data"][0]["embedding"]
            res = await self._q(
                "POST", "/collections/" + collection + "/points/search",
                json={"vector": vecteur, "limit": limite, "with_payload": True},
            )
        except httpx.HTTPStatusError as err:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur de recherche (" + str(err.response.status_code) + ") : " + err.response.text[:300]
        except (httpx.HTTPError, ValueError, KeyError) as err:
            return "Erreur de recherche : " + str(err)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": str(len(res)) + " passage(s)", "done": True}})
        if not res:
            return "Aucun passage trouve dans '" + collection + "'."
        lignes = []
        for i, p in enumerate(res, 1):
            charge = p.get("payload") or {}
            extrait = str(charge.get("text") or charge.get("content") or charge)[:300].replace("\n", " ")
            lignes.append(str(i) + ". (" + ("%.3f" % p.get("score", 0)) + ") " + extrait)
        return "\n".join(lignes)
