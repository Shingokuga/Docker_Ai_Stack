"""
title: Veille
author: Stack Universelle AI
version: 1.0.0
description: Modèle « Veille » (fonction pipe) : le message liste des sujets (un par ligne) ; le modèle cherche l'actualité de la semaine sur chacun (SearXNG) et rédige une synthèse datée avec ses sources. Fait pour une automatisation hebdomadaire.
requirements: httpx, pydantic
"""

# Procedure fixe (et non « le modele decide quoi chercher ») : une recherche par sujet sur la periode choisie, puis une
# seule synthese a partir des resultats trouves. Elle ne retient que ce que les sources disent, avec leur adresse.
# Utilisation : automatisation Open WebUI (modele « Veille », prompt = la liste des sujets), ou conversation directe.
#   Premiere ligne facultative : « periode: jour|semaine|mois » (defaut : semaine).

import datetime
import re

import httpx
from pydantic import BaseModel, Field

PERIODES = {"jour": "day", "semaine": "week", "mois": "month"}


class Pipe:
    class Valves(BaseModel):
        SEARXNG_URL: str = Field(default="http://searxng:8080", description="URL interne de SearXNG")
        LITELLM_URL: str = Field(default="http://litellm:4000", description="URL interne de LiteLLM")
        LITELLM_CLE: str = Field(default="", description="Cle LiteLLM de l'instance", json_schema_extra={"input": {"type": "password"}})
        MODELE: str = Field(default="chat", description="Modele qui redige la synthese")
        RESULTATS_PAR_SUJET: int = Field(default=6, description="Resultats gardes par sujet")
        MAX_SUJETS: int = Field(default=8, description="Nombre maximal de sujets")
        TIMEOUT: float = Field(default=120.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    @staticmethod
    def _sujets(texte: str):
        periode = "week"
        sujets = []
        for ligne in (texte or "").splitlines():
            ligne = ligne.strip(" -*•\t")
            if not ligne:
                continue
            m = re.match(r"p[ée]riode\s*:\s*(\w+)", ligne, re.I)
            if m:
                periode = PERIODES.get(m.group(1).lower(), "week")
                continue
            sujets.append(ligne[:200])
        return periode, sujets

    async def pipe(self, body: dict, __user__: dict = None) -> str:
        texte = ""
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                texte = m.get("content") if isinstance(m.get("content"), str) else ""
                break
        periode, sujets = self._sujets(texte)
        if not sujets:
            return ("Indiquez les sujets à surveiller, un par ligne (secteur, concurrents, réglementation, appels d'offres…). "
                    "Première ligne facultative : « période : jour / semaine / mois ».")
        sujets = sujets[: self.valves.MAX_SUJETS]
        blocs, manque = [], []
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            for s in sujets:
                try:
                    r = await c.get(self.valves.SEARXNG_URL.rstrip("/") + "/search", params={
                        "q": s, "format": "json", "categories": "news,general", "language": "fr", "time_range": periode})
                    r.raise_for_status()
                    res = r.json().get("results", [])[: self.valves.RESULTATS_PAR_SUJET]
                except Exception:
                    manque.append(s)
                    continue
                if not res:
                    manque.append(s)
                    continue
                lignes = []
                for x in res:
                    extrait = (x.get("content") or "").strip().replace("\n", " ")[:280]
                    lignes.append("- %s (%s) %s — %s" % ((x.get("title") or "").strip(), (x.get("publishedDate") or "")[:10],
                                                         extrait, x.get("url")))
                blocs.append("### " + s + "\n" + "\n".join(lignes))
            if not blocs:
                return "Aucune actualité trouvée sur la période pour : " + " ; ".join(sujets) + "."
            consigne = (
                "Tu rédiges une note de veille en français pour un décideur, à partir UNIQUEMENT des résultats de recherche "
                "ci-dessous. Pour chaque sujet : 2 à 4 faits marquants (une phrase chacun) avec le lien de la source entre "
                "parenthèses, puis « À retenir » en une phrase. Termine par « Points d'attention » (3 puces maximum). "
                "N'invente rien ; si les résultats sont minces ou hors sujet, dis-le. Pas d'introduction.\n\n"
                + "\n\n".join(blocs))
            try:
                r = await c.post(self.valves.LITELLM_URL.rstrip("/") + "/v1/chat/completions",
                                 headers={"Authorization": "Bearer " + self.valves.LITELLM_CLE},
                                 json={"model": self.valves.MODELE, "temperature": 0.2,
                                       "messages": [{"role": "user", "content": consigne}]})
                r.raise_for_status()
                synthese = r.json()["choices"][0]["message"]["content"].strip()
            except Exception as e:
                return "La synthèse n'a pas pu être rédigée (" + str(e)[:100] + "). Résultats bruts :\n\n" + "\n\n".join(blocs)
        entete = "# Veille du " + datetime.date.today().strftime("%d/%m/%Y") + " (" + {"day": "24 h", "week": "7 jours", "month": "30 jours"}[periode] + ")\n\n"
        pied = ("\n\n_Sujets sans résultat : " + " ; ".join(manque) + "._") if manque else ""
        return entete + synthese + pied
