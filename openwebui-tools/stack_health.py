"""
title: Supervision de la stack
author: Stack Universelle AI
version: 1.2.0
description: Verifie en un appel que tous les services actifs de la stack repondent (etat et temps de reponse) ; tendance (disponibilite 24 h / 7 j, service le plus lent, dernieres alertes) d'apres l'historique de la surveillance ; diagnostic complet (etat + tendance + surveillance) en un seul bilan.
requirements: httpx, pydantic
"""

import asyncio
import json
import os
import statistics
import time

import httpx
from pydantic import BaseModel, Field

SERVICES_PAR_DEFAUT = {
    "open-webui": "http://open-webui:8080/health",
    "litellm": "http://litellm:4000/health/liveliness",
    "llama-server": "http://llama-server:8080/health",
    "bge-embed": "http://bge-embed:8080/health",
    "bge-rerank": "http://bge-rerank:8080/health",
    "ollama": "http://ollama:11434/api/tags",
    "qdrant": "http://qdrant:6333/healthz",
    "n8n": "http://n8n:5678/healthz",
    "langfuse": "http://langfuse-web:3000/api/public/health",
    "searxng": "http://searxng:8080/healthz",
    "portainer": "http://portainer:9000/api/system/status",
    "s3": "http://s3:9000/health",
    "clickhouse": "http://clickhouse:8123/ping",
    "docling": "http://docling-serve:5001/health",
    "kokoro": "http://kokoro:8880/health",
    "whisper": "http://whisper:8000/health",
    "stt": "http://stt:8000/health",
    "tts": "http://tts:8000/health",
    "comfyui": "http://comfyui:8188/api/system_stats",
}


class Tools:
    class Valves(BaseModel):
        SERVICES: str = Field(
            default=json.dumps(SERVICES_PAR_DEFAUT),
            description="JSON {nom: url_de_sante}. Renseigne automatiquement avec les services actifs a l'installation.",
        )
        TIMEOUT: float = Field(default=6.0, description="Delai maximal par service (secondes)")
        DOSSIER_SURVEILLANCE: str = Field(
            default="/srv/surveillance",
            description="Dossier de la surveillance (etat.json, historique.jsonl, alertes.log), monte en lecture seule dans Open WebUI.",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def _sonder(self, client: httpx.AsyncClient, nom: str, url: str) -> str:
        debut = time.monotonic()
        try:
            r = await client.get(url)
            ms = int((time.monotonic() - debut) * 1000)
            return ("OK     " if r.status_code < 400 else "ERREUR ") + nom.ljust(14) + " " + str(r.status_code) + " en " + str(ms) + " ms"
        except httpx.HTTPError as e:
            return "HORS    " + nom.ljust(14) + " injoignable (" + type(e).__name__ + ")"

    async def etat_de_la_stack(self, __event_emitter__=None) -> str:
        """
        Verifie l'etat de tous les services de la stack (chat, passerelle, base vectorielle, automatisations, etc.).
        A utiliser quand l'utilisateur demande si tout fonctionne ou quand quelque chose ne repond pas.

        :return: Une ligne par service (OK, ERREUR ou HORS) avec son temps de reponse.
        """
        try:
            services = json.loads(self.valves.SERVICES)
        except ValueError:
            return "La Valve SERVICES n'est pas un JSON valide."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Verification de " + str(len(services)) + " services...", "done": False}})
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            lignes = await asyncio.gather(*[self._sonder(c, n, u) for n, u in services.items()])
        pannes = [l for l in lignes if not l.startswith("OK")]
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Termine", "done": True}})
        return ("Tout fonctionne (" + str(len(lignes)) + " services)." if not pannes else str(len(pannes)) + " service(s) en difficulte sur " + str(len(lignes)) + ".") + "\n" + "\n".join(sorted(lignes))

    # --- Historique de la surveillance (scripts/surveillance.py, un passage toutes les 5 min) ---

    def _fichier(self, nom: str) -> str:
        return os.path.join(self.valves.DOSSIER_SURVEILLANCE, nom)

    def _historique(self, depuis: float) -> list:
        """Lignes de historique.jsonl posterieures a `depuis` ; lignes illisibles ignorees."""
        lignes = []
        try:
            with open(self._fichier("historique.jsonl"), encoding="utf-8") as f:
                for l in f:
                    try:
                        d = json.loads(l)
                    except ValueError:
                        continue
                    if d.get("t", 0) >= depuis:
                        lignes.append(d)
        except OSError:
            return []
        return lignes

    def _alertes(self, depuis: float) -> list:
        """[(date, niveau, message)] du journal des alertes, posterieures a `depuis`."""
        sortie = []
        try:
            with open(self._fichier("alertes.log"), encoding="utf-8") as f:
                for l in f:
                    try:
                        d = json.loads(l)
                        # t (epoch) d'abord : le conteneur peut ne pas avoir le fuseau de l'hote qui ecrit « date »
                        t = d.get("t") or time.mktime(time.strptime(d.get("date", ""), "%Y-%m-%d %H:%M:%S"))
                    except (ValueError, OverflowError, AttributeError):
                        continue
                    if t >= depuis:
                        for a in d.get("alertes") or []:
                            sortie.append((d["date"], a.get("niveau", ""), a.get("message", "")))
        except OSError:
            return []
        return sortie

    @staticmethod
    def _disponibilite(lignes: list) -> dict:
        """{service: (pourcentage, nb_mesures)} : part des passages ou le service repondait."""
        compte = {}
        for d in lignes:
            for svc, (vivant, _ms) in (d.get("services") or {}).items():
                ok, n = compte.get(svc, (0, 0))
                compte[svc] = (ok + (1 if vivant else 0), n + 1)
        return {s: (100.0 * ok / n, n) for s, (ok, n) in compte.items() if n}

    async def tendance(self, jours: int = 7, __event_emitter__=None) -> str:
        """
        Fiabilite de la stack dans le temps, d'apres l'historique de la surveillance : disponibilite (uptime) par
        service sur 24 h et sur la periode, services les plus lents, nombre et liste des dernieres alertes.
        A utiliser quand l'utilisateur demande si la stack a ete fiable, quel service ralentit ou tombe, ou un bilan.

        :param jours: Periode du bilan en jours (1 a 30, defaut 7).
        :return: Le bilan en texte.
        """
        jours = max(1, min(int(jours or 7), 30))
        maintenant = time.time()
        periode = self._historique(maintenant - jours * 86400)
        if not periode:
            return ("Aucun historique de surveillance lisible dans " + self.valves.DOSSIER_SURVEILLANCE + ". "
                    "La surveillance n'est pas installee (./stack surveillance --cron) ou le dossier n'est pas monte dans Open WebUI.")
        jour = [d for d in periode if d.get("t", 0) >= maintenant - 86400]
        dispo_p, dispo_j = self._disponibilite(periode), self._disponibilite(jour)
        debut = time.strftime("%d/%m %H:%M", time.localtime(periode[0]["t"]))
        sortie = ["Bilan sur %d j (%d controles depuis le %s ; un controle toutes les 5 min)." % (jours, len(periode), debut), ""]
        sortie.append("Disponibilite par service (24 h | %d j) :" % jours)
        for svc in sorted(dispo_p, key=lambda s: (dispo_p[s][0], s)):
            p24 = dispo_j.get(svc)
            sortie.append("  %-16s %7s | %6.2f %%" % (svc, ("%.2f %%" % p24[0]) if p24 else "-", dispo_p[svc][0]))
        parfaits = [s for s in dispo_p if dispo_p[s][0] >= 100.0]
        sortie.append("  -> %d service(s) a 100 %% sur la periode, %d en dessous." % (len(parfaits), len(dispo_p) - len(parfaits)))
        latences = {}
        for d in jour or periode:
            for svc, (vivant, ms) in (d.get("services") or {}).items():
                if vivant and isinstance(ms, (int, float)):
                    latences.setdefault(svc, []).append(ms)
        lents = sorted(((statistics.median(v), max(v), s) for s, v in latences.items()), reverse=True)[:3]
        if lents:
            sortie += ["", "Services les plus lents (sonde de sante, %s) :" % ("24 h" if jour else "%d j" % jours)]
            sortie += ["  %-16s mediane %d ms, pire %d ms" % (s, med, pire) for med, pire, s in lents]
        modele = [d["modele_ms"] for d in (jour or periode) if isinstance(d.get("modele_ms"), (int, float))]
        if modele:
            sortie.append("  %-16s mediane %d ms, pire %d ms (appel d'un jeton)" % ("modele de chat", statistics.median(modele), max(modele)))
        alertes = self._alertes(maintenant - jours * 86400)
        hors = [a for a in alertes if a[1] in ("critique", "alerte")]
        sortie += ["", "Alertes sur %d j : %d (dont %d critiques, %d retablissements)." % (
            jours, len(hors), sum(1 for a in hors if a[1] == "critique"), sum(1 for a in alertes if a[1] == "retabli"))]
        for date, niveau, msg in alertes[-10:]:
            sortie.append("  %s  %-8s %s" % (date[5:16], niveau, msg))
        return "\n".join(sortie)

    async def veille(self, __event_emitter__=None) -> str:
        """
        Etat courant compact de la stack pour la veille automatique (JSON : signature des problemes en cours, texte).
        Utilise par l'automatisation « Veille SRE » ; un utilisateur prefere etat_de_la_stack ou tendance.

        :return: JSON {"signature", "problemes", "texte"}.
        """
        try:
            with open(self._fichier("etat.json"), encoding="utf-8") as f:
                etat = json.load(f)
        except (OSError, ValueError) as e:
            return json.dumps({"signature": "illisible", "problemes": {},
                               "texte": "Etat de la surveillance illisible (%s) : surveillance non installee ou dossier non monte." % type(e).__name__})
        problemes = {k: v for k, v in (etat.get("problemes") or {}).items()}
        try:
            age = time.time() - (etat.get("t") or time.mktime(time.strptime(etat.get("date", ""), "%Y-%m-%d %H:%M:%S")))
        except (ValueError, OverflowError):
            age = 0  # ancien etat.json sans « t » et date illisible : ne pas crier a l'arret sur un doute
        if age > 20 * 60:  # la surveillance tourne toutes les 5 min : 20 min sans passage = elle est arretee
            problemes["surveillance"] = ["critique", "La surveillance n'a pas tourne depuis %d min (tache cron arretee ?)" % (age // 60)]
        dispo = self._disponibilite(self._historique(time.time() - 86400))
        bas = sorted((p, s) for s, (p, _n) in dispo.items() if p < 100.0)[:5]
        texte = ["Etat au %s : %s" % (etat.get("date", "?"), "%d probleme(s) en cours" % len(problemes) if problemes else "tout fonctionne")]
        for k in sorted(problemes):
            niveau, msg = (list(problemes[k]) + ["", ""])[:2]
            texte.append("  - [%s] %s" % (niveau, msg))
        if bas:
            texte.append("")  # ligne vide : sinon le Markdown colle la ligne au dernier point de la liste
            texte.append("Disponibilite 24 h sous 100 % : " + ", ".join("%s %.1f %%" % (s, p) for p, s in bas))
        return json.dumps({"signature": "|".join(sorted(problemes)), "problemes": problemes, "texte": "\n".join(texte)},
                          ensure_ascii=False)

    async def diagnostic_complet(self, jours: int = 7, __event_emitter__=None) -> str:
        """
        Diagnostic complet de la stack en UN seul appel : etat courant de tous les services, tendance
        (disponibilite 24 h / periode, services lents, dernieres alertes) et etat de la surveillance.
        Remplace etat_de_la_stack + tendance + veille enchaines (3 tours LLM) par un seul bilan agrege.
        A utiliser quand l'utilisateur demande un diagnostic complet, « tout va-t-il bien », ou un bilan general.

        :param jours: Periode de la tendance en jours (1 a 30, defaut 7).
        :return: Un bilan unique en trois sections (etat, tendance, surveillance) et la marche a suivre si problemes.
        """
        jours = max(1, min(int(jours or 7), 30))
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Diagnostic complet de la stack...", "done": False}})
        etat = await self.etat_de_la_stack()
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Tendance sur %d jours..." % jours, "done": False}})
        tend = await self.tendance(jours=jours)
        surveil, problemes = "(etat de la surveillance illisible)", []
        try:
            v = json.loads(await self.veille())
            surveil = v.get("texte") or "(vide)"
            problemes = sorted((v.get("problemes") or {}).keys())
        except ValueError:
            pass
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Diagnostic termine", "done": True}})
        rapport = ["=== ETAT COURANT ===", etat, "", "=== TENDANCE (%d j) ===" % jours, tend,
                   "", "=== SURVEILLANCE ===", surveil]
        if problemes:
            rapport += ["", "Problemes en cours signales par la surveillance : " + ", ".join(problemes),
                        "Suggere a l'utilisateur le bouton « Signaler un probleme » sous ce message pour prevenir l'administrateur."]
        else:
            rapport += ["", "Aucun probleme en cours signale par la surveillance."]
        return ("\n".join(rapport) + "\n\nPresente ce bilan a l'utilisateur tel quel (les trois sections), "
                "sans rien recalculer toi-meme.")
