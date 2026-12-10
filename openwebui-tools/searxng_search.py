"""
title: Recherche web (SearXNG)
author: Stack Universelle AI
version: 1.0.0
description: Recherche sur le web via l'instance SearXNG locale (metamoteur sans pistage) : web, actualites, images, videos, science, code.
requirements: httpx, pydantic
"""

from typing import Optional

import httpx
from pydantic import BaseModel, Field

CATEGORIES = ("general", "web", "news", "images", "videos", "science", "it", "files", "music", "social media", "map")
PERIODES = ("", "day", "week", "month", "year")

async def recherche_exa(cle: str, requete: str, n: int = 8, periode: str = "", timeout: float = 25.0) -> list:
    """Repli quand SearXNG ne renvoie rien (moteurs bloques) : API Exa (mode « lite », ~0,004 $ la recherche).
    La requete part chez Exa (service americain) : seulement si une cle EXA_API_KEY est renseignee."""
    if not cle:
        return []
    corps = {"query": requete, "type": "lite", "numResults": max(1, min(int(n), 20)), "contents": {"highlights": True}}
    jours = {"day": 1, "week": 7, "month": 31, "year": 366}.get(periode or "")
    if jours:
        from datetime import datetime, timedelta, timezone
        corps["startPublishedDate"] = (datetime.now(timezone.utc) - timedelta(days=jours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.post("https://api.exa.ai/search", json=corps, headers={"x-api-key": cle})
            r.raise_for_status()
            sortie = []
            for x in r.json().get("results") or []:
                if not (x.get("url") or "").startswith("http"):
                    continue
                extrait = " ".join(x.get("highlights") or []) or (x.get("text") or "")
                sortie.append({"title": x.get("title") or "", "url": x["url"], "content": extrait.strip()[:300],
                               "publishedDate": x.get("publishedDate") or "", "engine": "exa (repli)"})
            return sortie
    except (httpx.HTTPError, ValueError):
        return []


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://searxng:8080", description="URL interne de SearXNG")
        TIMEOUT: float = Field(default=25.0, description="Delai maximal d'une recherche (secondes)")
        MAX_RESULTATS: int = Field(default=10, description="Nombre maximal de resultats renvoyes au modele")
        EXA_CLE: str = Field(default="", description="Cle API Exa : repli quand SearXNG ne renvoie rien (pages web seulement). Vide = pas de repli")

    class UserValves(BaseModel):
        LANGUE: str = Field(default="fr", description="Langue preferee des resultats (fr, en, de...)")

    def __init__(self):
        self.valves = self.Valves()

    async def _statut(self, emit, texte: str, fini: bool) -> None:
        if emit:
            await emit({"type": "status", "data": {"description": texte, "done": fini}})

    async def rechercher_web(
        self,
        requete: str,
        categorie: str = "web",
        periode: str = "",
        nombre: int = 8,
        __user__: Optional[dict] = None,
        __event_emitter__=None,
    ) -> str:
        """
        Recherche des informations sur Internet. A utiliser pour tout fait recent, une actualite,
        une documentation technique ou une verification dont la reponse n'est pas deja connue.

        :param requete: Les mots-cles de la recherche, de preference en une phrase courte et precise.
        :param categorie: Type de recherche : web (le plus complet, tous moteurs), general, news, images, videos, science, it (informatique), files, music, social media, map.
        :param periode: Limite de date : day, week, month, year, ou vide pour ne pas limiter.
        :param nombre: Nombre de resultats souhaites (1 a 20).
        :return: Liste numerotee de resultats (titre, adresse, extrait) ou un message d'erreur explicite.
        """
        if not (requete or "").strip():
            return "Requete vide : donne les mots-cles a rechercher."
        if categorie not in CATEGORIES:
            return "Categorie inconnue '" + categorie + "'. Valeurs possibles : " + ", ".join(CATEGORIES) + "."
        if periode not in PERIODES:
            return "Periode inconnue '" + periode + "'. Valeurs possibles : day, week, month, year ou vide."
        nombre = max(1, min(int(nombre), self.valves.MAX_RESULTATS, 20))
        langue = "fr"
        if __user__ and isinstance(__user__.get("valves"), BaseModel):
            langue = __user__["valves"].LANGUE
        params = {"q": requete, "format": "json", "categories": categorie, "language": langue}
        if periode:
            params["time_range"] = periode

        await self._statut(__event_emitter__, "Recherche : " + requete, False)
        erreur = ""
        data = {}
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as client:
                r = await client.get(self.valves.BASE_URL.rstrip("/") + "/search", params=params)
                r.raise_for_status()
                data = r.json()
        except httpx.HTTPError as e:
            erreur = "Erreur SearXNG : " + str(e) + ". Verifie que le service searxng est demarre, puis reessaie."
        except ValueError:
            erreur = "Erreur SearXNG : reponse non JSON (le format json est peut-etre desactive dans settings.yml)."

        resultats = data.get("results", [])[:nombre]
        if not resultats and self.valves.EXA_CLE and categorie in ("web", "general", "news", "science", "it"):
            await self._statut(__event_emitter__, "Moteurs indisponibles : recherche de secours (Exa)", False)
            resultats = await recherche_exa(self.valves.EXA_CLE, requete, nombre, periode, self.valves.TIMEOUT)
        await self._statut(__event_emitter__, str(len(resultats)) + " resultat(s)", True)
        if not resultats:
            return erreur or ("Aucun resultat pour '" + requete + "'. Reformule avec d'autres mots-cles.")

        lignes = []
        reponses = data.get("answers") or []
        if reponses:
            lignes.append("Reponse directe : " + str(reponses[0] if isinstance(reponses[0], str) else reponses[0].get("answer", "")))
        for i, res in enumerate(resultats, 1):
            extrait = (res.get("content") or "").strip().replace("\n", " ")[:300]
            date = res.get("publishedDate") or ""
            lignes.append(
                str(i) + ". " + (res.get("title") or "(sans titre)") + "\n   " + (res.get("url") or "")
                + ("\n   Date : " + date[:10] if date else "")
                + ("\n   " + extrait if extrait else "")
                + "\n   Source : " + str(res.get("engine", "?"))
            )
        return "\n".join(lignes)

    async def moteurs_disponibles(self, __event_emitter__=None) -> str:
        """
        Liste les moteurs de recherche actifs sur cette instance SearXNG, regroupes par categorie.
        A utiliser si une recherche ne donne rien ou pour savoir quelles sources sont interrogees.

        :return: Les categories et le nombre de moteurs actifs, ou un message d'erreur.
        """
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as client:
                r = await client.get(self.valves.BASE_URL.rstrip("/") + "/config")
                r.raise_for_status()
                cfg = r.json()
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur SearXNG : " + str(e)
        par_cat: dict = {}
        for m in cfg.get("engines", []):
            if m.get("enabled"):
                for c in m.get("categories", []):
                    par_cat.setdefault(c, []).append(m.get("name"))
        if not par_cat:
            return "Aucun moteur actif."
        return "\n".join(c + " (" + str(len(v)) + ") : " + ", ".join(sorted(v)[:12]) for c, v in sorted(par_cat.items()))
