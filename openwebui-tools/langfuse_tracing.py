"""
title: Suivi des appels IA (Langfuse)
author: Stack Universelle AI
version: 1.2.0
description: Derniers appels traces, detail d'un appel, usage et cout par modele et par jour dans Langfuse (API v2, mode events_only). bilan_usage_cout : bilan d'usage et de cout (appels, cout par jour et par modele, anomalies, tendance) en un seul appel.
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

    # Requetes brutes partagees par les methodes publiques et le composite bilan_usage_cout.
    async def _observations_brutes(self, limite: int, nom: str = "") -> list:
        d = await self._get(
            "/api/public/v2/observations",
            {"limit": max(1, min(int(limite) * (4 if nom else 1), 200)), "fields": "core,basic,model,usage"},
        )
        obs = d.get("data", [])
        if nom:
            n = nom.lower()
            obs = [o for o in obs if n in str(o.get("name", "")).lower() or n in str(o.get("model", "")).lower()]
        return obs[: max(1, min(int(limite), 50))]

    async def _metrics_brutes(self, jours: int, decalage: int = 0) -> list:
        # decalage=1 : la fenetre des `jours` jours precedents (pour la tendance).
        jours = max(1, min(int(jours), 31))
        fin = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1 - decalage * jours)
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
        d = await self._get("/api/public/v2/metrics", {"query": json.dumps(requete)})
        return [r for r in d.get("data", []) if r.get("count_count")]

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
            obs = await self._observations_brutes(limite, nom)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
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
        try:
            rows = await self._metrics_brutes(jours)
        except httpx.HTTPStatusError as e:
            return "Erreur Langfuse (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
        lignes = [
            str(r.get("time_dimension", ""))[:10] + " | " + str(r.get("providedModelName") or "(tous)") + " : "
            + str(r.get("count_count", 0)) + " appel(s), cout " + str(r.get("sum_totalCost") or 0)
            for r in rows
        ]
        return "\n".join(lignes) or "Aucun appel sur la periode."

    async def bilan_usage_cout(self, jours: int = 7, __event_emitter__=None) -> str:
        """
        Bilan d'usage et de cout en UN seul appel : nombre d'appels et cout par jour et par modele sur
        la periode, tokens des appels recents, anomalies (appels en erreur) et tendance vs la periode
        precedente. Remplace usage_par_jour + derniers_appels + une synthese (plusieurs tours LLM) par
        un seul geste, en pur code (aucune cle LLM requise, marche client frais). Rapport en Markdown :
        l'orchestrateur peut ensuite l'exporter en Word/PDF.

        :param jours: Nombre de jours a couvrir (1 a 31).
        :return: Le bilan Markdown, ou un message de configuration / d'erreur.
        """
        if not self._cles():
            return "Configuration manquante : renseigne PUBLIC_KEY et SECRET_KEY dans les Valves de l'outil Langfuse."
        try:
            jours = max(1, min(int(jours), 31))
        except (TypeError, ValueError):
            jours = 7
        try:
            rows = await self._metrics_brutes(jours)
        except httpx.HTTPStatusError as e:
            return "Erreur Langfuse (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Langfuse : " + str(e)
        if not rows:
            return "Aucun appel enregistre sur les %d derniers jours." % jours

        par_jour, par_modele = {}, {}
        total_appels, total_cout = 0, 0.0
        for r in rows:
            jour = str(r.get("time_dimension", ""))[:10]
            modele = str(r.get("providedModelName") or "(tous)")
            n = int(r.get("count_count") or 0)
            cout = float(r.get("sum_totalCost") or 0)
            pj = par_jour.setdefault(jour, [0, 0.0])
            pj[0] += n
            pj[1] += cout
            pm = par_modele.setdefault(modele, [0, 0.0])
            pm[0] += n
            pm[1] += cout
            total_appels += n
            total_cout += cout

        lignes = ["## Bilan d'usage et de cout — %d derniers jours" % jours, ""]
        lignes.append("| Jour | Appels | Cout |")
        lignes.append("|---|---|---|")
        for jour in sorted(par_jour):
            n, c = par_jour[jour]
            lignes.append("| %s | %d | %.4f |" % (jour, n, c))
        lignes.append("")
        lignes.append("| Modele | Appels | Cout |")
        lignes.append("|---|---|---|")
        for modele in sorted(par_modele, key=lambda m: -par_modele[m][1]):
            n, c = par_modele[modele]
            lignes.append("| %s | %d | %.4f |" % (modele, n, c))
        lignes.append("")
        lignes.append("**Total : %d appel(s), cout %.4f** sur la periode." % (total_appels, total_cout))

        # Tendance vs la periode precedente (degradation propre si la requete echoue).
        try:
            prev = await self._metrics_brutes(jours, decalage=1)
            prev_appels = sum(int(r.get("count_count") or 0) for r in prev)
            prev_cout = sum(float(r.get("sum_totalCost") or 0) for r in prev)
            if prev_appels:
                ev_appels = (total_appels - prev_appels) * 100.0 / prev_appels
                ev_cout = (total_cout - prev_cout) * 100.0 / prev_cout if prev_cout else 0.0
                lignes.append("Tendance vs %d jours precedents : %s de %d appel(s) (%+.0f %%), cout %+.0f %%."
                              % (jours, "hausse" if total_appels >= prev_appels else "baisse",
                                 abs(total_appels - prev_appels), ev_appels, ev_cout))
        except (httpx.HTTPError, ValueError):
            pass

        # Anomalies et tokens sur les appels recents (les observations ne couvrent que les N derniers).
        try:
            obs = await self._observations_brutes(50, "")
        except (httpx.HTTPError, ValueError):
            obs = []
        if obs:
            tokens = sum(int(o.get("totalUsage") or 0) for o in obs)
            lignes.append("Tokens (sur les %d derniers appels) : %d." % (len(obs), tokens))
            erreurs = [o for o in obs if str(o.get("level", "")).upper() == "ERROR"]
            if erreurs:
                lignes.append("")
                lignes.append("**%d anomalie(s) sur les %d derniers appels :**" % (len(erreurs), len(obs)))
                for o in erreurs[:5]:
                    lignes.append("- %s | %s | %s" % (str(o.get("startTime", ""))[:19],
                                  str(o.get("model") or o.get("name") or "?"),
                                  str(o.get("statusMessage") or "")[:120]))
        return "\n".join(lignes)
