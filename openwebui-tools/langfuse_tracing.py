"""
title: Suivi des appels IA (Langfuse)
author: Stack Universelle AI
version: 1.1.0
description: Derniers appels traces, detail d'un appel, usage et cout par modele et par jour dans Langfuse (API v2, mode events_only).
requirements: httpx, pydantic
"""

import datetime
import json

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://langfuse-web:3000", description="URL interne de Langfuse")
        PUBLIC_KEY: str = Field(default="", description="Cle publique du projet (pk-lf-...)")
        SECRET_KEY: str = Field(default="", description="Cle secrete du projet (sk-lf-...)", json_schema_extra={"input": {"type": "password"}})
        TIMEOUT: float = Field(default=25.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    # Langfuse 4.x en mode « events_only » : les anciennes routes /api/public/traces, /metrics/daily et
    # /scores sont desactivees. On lit les observations et les metriques par les routes v2.
    async def _get(self, chemin: str, params: dict = None):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.get(
                self.valves.BASE_URL.rstrip("/") + chemin,
                params=params,
                auth=(self.valves.PUBLIC_KEY, self.valves.SECRET_KEY),
            )
            r.raise_for_status()
            return r.json()

    def _cles(self) -> bool:
        return bool(self.valves.PUBLIC_KEY and self.valves.SECRET_KEY)

    async def derniers_appels(self, limite: int = 10, nom: str = "", __event_emitter__=None) -> str:
        """
        Liste les derniers appels aux modeles enregistres par Langfuse (generations, avec modele, duree, tokens, cout).
        A utiliser pour savoir ce qui s'est passe recemment ou diagnostiquer une reponse etrange ou en erreur.

        :param limite: Nombre d'appels a afficher (1 a 50).
        :param nom: Filtre optionnel : ne garde que les appels dont le nom ou le modele contient ce texte.
        :return: Une ligne par appel (date, modele, statut, duree, tokens, cout, id de trace) ou un message d'erreur.
        """
        if not self._cles():
            return "Configuration manquante : renseigne PUBLIC_KEY et SECRET_KEY dans les Valves de l'outil Langfuse."
        try:
            d = await self._get(
                "/api/public/v2/observations",
                {"limit": max(1, min(int(limite) * (4 if nom else 1), 200)), "fields": "core,basic,model,usage"},
            )
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
        obs = d.get("data", [])
        if nom:
            n = nom.lower()
            obs = [o for o in obs if n in str(o.get("name", "")).lower() or n in str(o.get("model", "")).lower()]
        obs = obs[: max(1, min(int(limite), 50))]
        if not obs:
            return "Aucun appel enregistre pour le moment."
        return "\n".join(
            "- " + str(o.get("startTime", ""))[:19] + " | " + str(o.get("model") or o.get("name") or "?") + " | " + str(o.get("level", "?"))
            + " | " + str(o.get("latency", "?")) + " s | " + str(o.get("totalUsage", 0)) + " token(s) | cout " + str(o.get("totalPrice") or 0)
            + " | trace " + str(o.get("traceId"))
            + ((" | " + str(o.get("statusMessage"))[:120]) if o.get("level") == "ERROR" else "")
            for o in obs
        )

    async def detail_appel(self, trace: str, __event_emitter__=None) -> str:
        """
        Donne le detail d'un appel : entree, sortie, modele, tokens et message d'erreur eventuel.

        :param trace: L'id de la trace (obtenu via derniers_appels).
        :return: Le detail des etapes de la trace ou un message d'erreur.
        """
        if not self._cles():
            return "Configuration manquante : renseigne PUBLIC_KEY et SECRET_KEY dans les Valves."
        try:
            d = await self._get("/api/public/v2/observations", {"traceId": trace, "limit": 20, "fields": "core,basic,io,model,usage"})
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
        obs = d.get("data", [])
        if not obs:
            return "Trace '" + trace + "' introuvable."
        lignes = []
        for o in obs:
            lignes.append(
                "Etape " + str(o.get("name")) + " (" + str(o.get("type")) + ", " + str(o.get("level")) + ") modele " + str(o.get("model"))
                + "\n  Entree : " + str(o.get("input"))[:400] + "\n  Sortie : " + str(o.get("output"))[:400]
                + "\n  Tokens : " + str(o.get("totalUsage", 0)) + " | cout " + str(o.get("totalPrice") or 0)
                + (("\n  Erreur : " + str(o.get("statusMessage"))) if o.get("statusMessage") else "")
            )
        return "\n".join(lignes)

    async def usage_par_jour(self, jours: int = 7, __event_emitter__=None) -> str:
        """
        Donne le nombre d'appels et le cout par jour et par modele sur les derniers jours.

        :param jours: Nombre de jours a couvrir (1 a 31).
        :return: Un releve par jour et par modele, ou un message d'erreur.
        """
        if not self._cles():
            return "Configuration manquante : renseigne PUBLIC_KEY et SECRET_KEY dans les Valves."
        jours = max(1, min(int(jours), 31))
        fin = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
        debut = fin - datetime.timedelta(days=jours + 1)
        requete = {
            "view": "observations",
            "metrics": [{"measure": "count", "aggregation": "count"}, {"measure": "totalCost", "aggregation": "sum"}],
            "dimensions": [{"field": "providedModelName"}],
            "filters": [],
            "timeDimension": {"granularity": "day"},
            "fromTimestamp": debut.strftime("%Y-%m-%dT00:00:00Z"),
            "toTimestamp": fin.strftime("%Y-%m-%dT00:00:00Z"),
        }
        try:
            d = await self._get("/api/public/v2/metrics", {"query": json.dumps(requete)})
        except httpx.HTTPStatusError as e:
            return "Erreur Langfuse (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
        lignes = [
            str(r.get("time_dimension", ""))[:10] + " | " + str(r.get("providedModelName") or "(tous)") + " : "
            + str(r.get("count_count", 0)) + " appel(s), cout " + str(r.get("sum_totalCost") or 0)
            for r in d.get("data", []) if r.get("count_count")
        ]
        return "\n".join(lignes) or "Aucun appel sur la periode."
