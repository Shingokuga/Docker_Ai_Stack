"""
title: Rapport quotidien
author: Stack Universelle AI
version: 1.3.0
description: Modele « Rapport quotidien » (fonction pipe, sans LLM) : etat des services + rapport chiffre des dernieres 24 h par modele (Langfuse) et par instance (LiteLLM). Administrateurs seulement ; utilise par l'automatisation du dossier « Administration ».
requirements: httpx, pydantic
"""

import asyncio
import datetime
import json

import httpx
from pydantic import BaseModel, Field


MARQUEUR_VEILLE = "[veille-sre]"


def _n(x) -> str:
    return "{:,}".format(int(x or 0)).replace(",", " ")


class Pipe:
    class Valves(BaseModel):
        LANGFUSE_URL: str = Field(default="http://langfuse-web:3000", description="URL interne de Langfuse")
        PUBLIC_KEY: str = Field(default="", description="Cle publique du projet Langfuse")
        SECRET_KEY: str = Field(default="", description="Cle secrete du projet Langfuse", json_schema_extra={"input": {"type": "password"}})
        LITELLM_URL: str = Field(default="http://litellm:4000", description="URL interne de LiteLLM")
        MASTER_KEY: str = Field(default="", description="Cle maitre LiteLLM (lecture des journaux de consommation)", json_schema_extra={"input": {"type": "password"}})
        SERVICES: str = Field(default="{}", description='JSON {nom: url_de_sante} des services a verifier (rempli automatiquement avec les services actifs, comme la supervision). Vide = rubrique Services ignoree.')
        TIMEOUT: float = Field(default=30.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def pipe(self, body: dict, __user__: dict = None) -> str:
        """Le message peut donner une periode : « 48 h », « 7 jours ». Defaut : 24 h."""
        if (__user__ or {}).get("role") != "admin":
            return "Reserve aux administrateurs."
        texte = ""
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                texte = m.get("content") if isinstance(m.get("content"), str) else ""
                break
        # Message de l'automatisation « Veille SRE » (scripts/veille-sre.py) : deja compose, sans LLM ; affiche tel quel.
        if (texte or "").startswith(MARQUEUR_VEILLE):
            return texte[len(MARQUEUR_VEILLE):].strip()
        import re
        heures = 24
        j = re.search(r"(\d+)\s*(?:jours?|j)\b", texte or "")
        h = re.search(r"(\d+)\s*h", texte or "")
        if j:
            heures = int(j.group(1)) * 24
        elif h:
            heures = int(h.group(1))
        return await self.rapport_du_jour(heures)

    async def _langfuse(self, c, requete: dict) -> list:
        r = await c.get(self.valves.LANGFUSE_URL.rstrip("/") + "/api/public/v2/metrics",
                        params={"query": json.dumps(requete)}, auth=(self.valves.PUBLIC_KEY, self.valves.SECRET_KEY))
        r.raise_for_status()
        return r.json().get("data", [])

    async def _journaux_litellm(self, c, debut, fin) -> list:
        lignes, page = [], 1
        while page <= 100:
            r = await c.get(self.valves.LITELLM_URL.rstrip("/") + "/spend/logs/v2",
                            headers={"Authorization": "Bearer " + self.valves.MASTER_KEY},
                            params={"start_date": debut.strftime("%Y-%m-%d %H:%M:%S"),
                                    "end_date": fin.strftime("%Y-%m-%d %H:%M:%S"), "page": page, "page_size": 100})
            r.raise_for_status()
            d = r.json()
            lignes += d.get("data", [])
            if page >= (d.get("total_pages") or 1):
                break
            page += 1
        return lignes

    def _signalements(self, debut) -> list:
        """Lignes Markdown des signalements depuis « debut » (journal ecrit par signaler_probleme)."""
        import json, os
        chemin = "/app/backend/data/signalements.jsonl"
        recents = []
        if os.path.exists(chemin):
            limite = debut.astimezone().strftime("%Y-%m-%d %H:%M:%S")
            with open(chemin, encoding="utf-8") as f:
                for ligne in f:
                    try:
                        s = json.loads(ligne)
                    except ValueError:
                        continue
                    if s.get("date", "") >= limite:
                        recents.append(s)
        sortie = ["### Signalements des utilisateurs (%d)" % len(recents), ""]
        if not recents:
            return sortie + ["Aucun.", ""]
        sortie += ["| Date | Agent | Description | Erreur | Conversation |", "|---|---|---|---|---|"]
        for s in recents[-30:]:
            cellule = lambda t: str(t or "").replace("|", "/").replace("\n", " ")[:160] or "–"
            lien = "[ouvrir](%s)" % s["lien"] if s.get("lien") else "non jointe"
            sortie.append("| %s | %s | %s | %s | %s |" % (s.get("date", "")[5:16], cellule(s.get("agent")), cellule(s.get("description")),
                                                       cellule(s.get("erreur")), lien))
        return sortie + [""]

    async def _sonder_service(self, c, nom: str, url: str):
        try:
            r = await c.get(url)
            if r.status_code >= 400:
                return "%s — HTTP %s" % (nom, r.status_code)
        except httpx.HTTPError:
            return "%s — injoignable" % nom
        return None

    async def _services(self, c) -> list:
        """Rubrique « Services » : sonde les /health des services actifs (pur code, sans IA).
        Meme liste que la supervision (valve SERVICES = special:health). Ne signale que les difficultes."""
        try:
            services = json.loads(self.valves.SERVICES or "{}")
        except ValueError:
            return ["### Services", "", "Valve SERVICES non-RSS (JSON invalide) : rubrique ignoree.", ""]
        if not services:
            return ["### Services", "", "Valve SERVICES vide : rubrique ignoree (remplie automatiquement a l'installation).", ""]
        lignes = await asyncio.gather(*[self._sonder_service(c, n, u) for n, u in services.items()])
        pannes = [l for l in lignes if l]
        if not pannes:
            return ["### Services", "", "✅ Tous les services repondent (%d)." % len(services), ""]
        return ["### Services", "", "⚠️ %d service(s) en difficulte sur %d :" % (len(pannes), len(services))] + ["- " + p for p in sorted(pannes)] + [""]

    async def rapport_du_jour(self, heures: int = 24) -> str:
        """
        Rapport d'exploitation chiffre des dernieres heures (24 par defaut), en Markdown, a recopier tel quel.

        :param heures: Periode couverte, en heures (1 a 168).
        :return: Le rapport en Markdown.
        """
        heures = max(1, min(int(heures), 168))
        fin = datetime.datetime.now(datetime.timezone.utc)
        debut = fin - datetime.timedelta(hours=heures)
        local = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        sortie = ["## Rapport d'exploitation — %s (dernières %d h)" % (local, heures), ""]
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            # 1. Langfuse : par modele
            if self.valves.PUBLIC_KEY and self.valves.SECRET_KEY:
                periode = {"fromTimestamp": debut.strftime("%Y-%m-%dT%H:%M:%SZ"), "toTimestamp": fin.strftime("%Y-%m-%dT%H:%M:%SZ"), "filters": []}
                try:
                    modeles = await self._langfuse(c, dict(periode, view="observations", dimensions=[{"field": "providedModelName"}], metrics=[
                        {"measure": "count", "aggregation": "count"}, {"measure": "inputTokens", "aggregation": "sum"},
                        {"measure": "outputTokens", "aggregation": "sum"}, {"measure": "latency", "aggregation": "avg"},
                        {"measure": "latency", "aggregation": "p95"}]))
                    niveaux = await self._langfuse(c, dict(periode, view="observations", dimensions=[{"field": "level"}],
                                                           metrics=[{"measure": "count", "aggregation": "count"}]))
                    erreurs = sum(x.get("count_count", 0) for x in niveaux if x.get("level") == "ERROR")
                    total = sum(x.get("count_count", 0) for x in niveaux)
                    sortie += ["### Par modèle (Langfuse)", "",
                               "| Modèle | Appels | Jetons entrée | Jetons sortie | Latence moy. | Latence p95 |",
                               "|---|---:|---:|---:|---:|---:|"]
                    for x in sorted(modeles, key=lambda x: -x.get("count_count", 0)):
                        nom = str(x.get("providedModelName") or "")
                        if not nom or not x.get("count_count") or nom.startswith("__") or nom == "model":
                            continue
                        sortie.append("| %s | %s | %s | %s | %.1f s | %.1f s |" % (
                            nom.replace("openai/", ""), _n(x.get("count_count")), _n(x.get("sum_inputTokens")),
                            _n(x.get("sum_outputTokens")), (x.get("avg_latency") or 0) / 1000, (x.get("p95_latency") or 0) / 1000))
                    taux = 100 * erreurs / total if total else 0
                    sortie += ["", "**Erreurs** : %s sur %s appels (%.1f %%)%s" % (_n(erreurs), _n(total), taux,
                               " ⚠️" if taux >= 5 else ""), ""]
                except (httpx.HTTPError, ValueError) as e:
                    sortie += ["Langfuse indisponible : " + str(e)[:200], ""]
            else:
                sortie += ["Langfuse : PUBLIC_KEY / SECRET_KEY non renseignées.", ""]
            # 2. LiteLLM : par instance (cle)
            if self.valves.MASTER_KEY:
                try:
                    journaux = await self._journaux_litellm(c, debut, fin)
                    par = {}
                    for j in journaux:
                        alias = (j.get("metadata") or {}).get("user_api_key_alias") or "cle maitre / scripts"
                        p = par.setdefault(alias, {"req": 0, "jetons": 0, "echecs": 0, "duree": []})
                        p["req"] += 1
                        p["jetons"] += j.get("total_tokens") or 0
                        p["echecs"] += 0 if j.get("status") in (None, "success") else 1
                        if j.get("request_duration_ms"):
                            p["duree"].append(j["request_duration_ms"] / 1000)
                    sortie += ["### Par instance (clés LiteLLM)", "", "| Instance | Requêtes | Jetons | Échecs | Durée moy. |",
                               "|---|---:|---:|---:|---:|"]
                    for alias, p in sorted(par.items(), key=lambda x: -x[1]["jetons"]):
                        sortie.append("| %s | %s | %s | %s | %.1f s |" % (alias, _n(p["req"]), _n(p["jetons"]), _n(p["echecs"]),
                                                                       sum(p["duree"]) / len(p["duree"]) if p["duree"] else 0))
                    if not par:
                        sortie.append("| (aucune requête) | 0 | 0 | 0 | – |")
                    sortie.append("")
                except (httpx.HTTPError, ValueError) as e:
                    sortie += ["LiteLLM indisponible : " + str(e)[:200], ""]
            else:
                sortie += ["LiteLLM : MASTER_KEY non renseignée.", ""]
            # 3. Services : etat des endpoints de sante (pur code, sans IA) — rubrique ajoutee
            sortie += await self._services(c)
        # 4. Signalements des utilisateurs (action « Signaler un probleme ») : vus ici meme si Telegram n'est pas branche
        sortie += self._signalements(debut)
        sortie.append("_Généré automatiquement (fonction rapport_quotidien, sans IA)._")
        return "\n".join(sortie)
