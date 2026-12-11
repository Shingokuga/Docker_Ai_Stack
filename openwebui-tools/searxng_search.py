"""
title: Recherche web (SearXNG)
author: Stack Universelle AI
version: 1.1.0
description: Recherche sur le web via l'instance SearXNG locale (metamoteur sans pistage) : web, actualites, images, videos, science, code.
requirements: httpx, pydantic
"""

import json
import time
from typing import Optional

import httpx
from pydantic import BaseModel, Field

CATEGORIES = ("general", "web", "news", "images", "videos", "science", "it", "files", "music", "social media", "map")
PERIODES = ("", "day", "week", "month", "year")

# Cache des recherches (30 min) : une meme requete n'est pas renvoyee aux moteurs. Les moteurs gratuits (bing, yahoo,
# duckduckgo...) bloquent l'IP du serveur quand les requetes s'enchainent ; c'est la recherche gratuite sans cle.
_CACHE: dict = {}
_CACHE_DUREE = 1800


def moteurs_en_echec(data):
    """Ligne d'avertissement (vide si tout va bien) listant les moteurs SearXNG qui n'ont pas repondu."""
    morts = []
    for e in data.get("unresponsive_engines") or []:
        nom = e[0] if isinstance(e, (list, tuple)) and e else str(e)
        raison = e[1] if isinstance(e, (list, tuple)) and len(e) > 1 else "sans reponse"
        morts.append("%s (%s)" % (nom, raison))
    if not morts:
        return ""
    return ("\n\nATTENTION : %d moteur(s) n'ont pas repondu : %s. Les resultats ci-dessus sont PARTIELS : "
            "ne les presente pas comme l'ensemble du web, et dis a l'utilisateur ce qui n'a pas pu etre verifie."
            % (len(morts), ", ".join(morts[:8])))


def cache_lire(cle):
    v = _CACHE.get(cle)
    if v and time.time() - v[0] < _CACHE_DUREE:
        return v[1]
    return None


def cache_ecrire(cle, valeur):
    if len(_CACHE) > 300:
        for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:100]:
            _CACHE.pop(k, None)
    _CACHE[cle] = (time.time(), valeur)


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://searxng:8080", description="URL interne de SearXNG")
        TIMEOUT: float = Field(default=25.0, description="Delai maximal d'une recherche (secondes)")
        MAX_RESULTATS: int = Field(default=10, description="Nombre maximal de resultats renvoyes au modele")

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
        cle_cache = json.dumps(params, sort_keys=True)
        data = cache_lire(cle_cache) or {}
        try:
            if not data:
                async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as client:
                    r = await client.get(self.valves.BASE_URL.rstrip("/") + "/search", params=params)
                    r.raise_for_status()
                    data = r.json()
                if data.get("results"):
                    cache_ecrire(cle_cache, data)
        except httpx.HTTPError as e:
            erreur = "Erreur SearXNG : " + str(e) + ". Verifie que le service searxng est demarre, puis reessaie."
        except ValueError:
            erreur = "Erreur SearXNG : reponse non JSON (le format json est peut-etre desactive dans settings.yml)."

        resultats = data.get("results", [])[:nombre]
        await self._statut(__event_emitter__, str(len(resultats)) + " resultat(s)", True)
        # Moteurs que SearXNG n'a pas pu interroger (403, captcha, suspendu, delai) : sans cette ligne l'agent
        # prend une liste partielle ou vide pour la reponse complete du web et construit dessus.
        avertissement = moteurs_en_echec(data)
        if not resultats:
            return (erreur or ("Aucun resultat pour '" + requete + "'. Reformule avec d'autres mots-cles.")) + avertissement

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
        return "\n".join(lignes) + avertissement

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
