"""
title: Retenir cette réponse
author: Stack Universelle AI
version: 1.1.0
description: Bouton sous chaque réponse : enregistre la réponse dans la base personnelle « Mes réponses retenues », que l'assistant peut ensuite consulter (bonnes réponses, procédures, modèles validés). Chaque note garde sa provenance (conversation, modèle, date) ; une note de même titre devient une révision, l'ancienne n'est jamais écrasée.
"""

# Action globale. La base appartient a l'utilisateur (creee a la premiere utilisation, privee). Appels a l'API
# d'Open WebUI en interne avec un jeton de 2 minutes au nom de l'utilisateur : il ne peut rien faire de plus que ce
# qu'il fait deja depuis l'interface.
# Provenance : chaque note porte la conversation d'origine, le modele et la date. Une note de meme titre ne remplace
# jamais la precedente (elle reste dans la base) : la nouvelle est marquee « revision N », la plus recente fait foi.

import asyncio
import re
import time
from datetime import timedelta
from typing import Optional

import httpx
from pydantic import BaseModel, Field

ICONE = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' "
    "stroke='currentColor' stroke-width='1.6'><path stroke-linecap='round' stroke-linejoin='round' "
    "d='M17.593 3.322c1.1.128 1.907 1.077 1.907 2.185V21L12 17.25 4.5 21V5.507c0-1.108.806-2.057 1.907-2.185a48.507 "
    "48.507 0 0 1 11.186 0Z'/></svg>"
)
NOM_BASE = "Mes réponses retenues"


class Action:
    class Valves(BaseModel):
        URL_INTERNE: str = Field(default="http://localhost:8080", description="Adresse d'Open WebUI vue depuis lui-même")
        NOM_BASE: str = Field(default=NOM_BASE, description="Nom de la base personnelle")

    def __init__(self):
        self.valves = self.Valves()
        self.icon = ICONE

    async def _notifier(self, emetteur, genre: str, texte: str):
        if emetteur:
            await emetteur({"type": "notification", "data": {"type": genre, "content": texte}})

    async def _demander(self, appel, donnees):
        try:
            return await appel(donnees)
        except Exception:
            return None

    async def action(self, body: dict, __user__: Optional[dict] = None, __event_emitter__=None, __event_call__=None, **kwargs):
        user = __user__ or {}
        if not user.get("id"):
            return
        messages = body.get("messages") or []
        cible = next((m for m in messages if m.get("id") == body.get("id")), None) or (messages[-1] if messages else {})
        texte = (cible.get("content") or "").strip()
        if not texte or cible.get("role") != "assistant":
            await self._notifier(__event_emitter__, "warning", "Il n'y a pas de réponse à retenir ici.")
            return
        precedent = ""
        for m in reversed(messages[: messages.index(cible)] if cible in messages else []):
            if m.get("role") == "user":
                precedent = (m.get("content") if isinstance(m.get("content"), str) else "").strip()
                break

        titre = ""
        if __event_call__ is not None:
            rep = await self._demander(__event_call__, {"type": "input", "data": {
                "title": "Retenir cette réponse",
                "message": "Donnez un titre court pour la retrouver (facultatif).",
                "placeholder": "Ex. : Procédure de relance de facture"}})
            if rep is None or rep is False:
                return
            titre = ((rep.get("value") if isinstance(rep, dict) else rep) or "").strip()[:100]
        titre = titre or (precedent[:60] or "Réponse retenue")
        prefixe = re.sub(r"[^\w\- ]+", "", titre).strip().replace(" ", "-")[:60] or "reponse"
        nom_fichier = prefixe + "-" + time.strftime("%Y%m%d-%H%M%S") + ".md"
        chat_id = str(body.get("chat_id") or "")
        source = "- Source : %s · modèle : %s · retenue le %s" % (
            ("conversation /c/" + chat_id) if chat_id and not chat_id.startswith("local") else "conversation",
            body.get("model") or "?", time.strftime("%d/%m/%Y à %H:%M"))

        try:
            from open_webui.models.auths import Auths
            from open_webui.utils.auth import create_token
            auth = await Auths.get_auth_by_id(user["id"])
            if auth is None or not auth.active:
                raise ValueError("compte inactif")
            jeton = create_token({"id": user["id"], "typ": "automation", "session_stamp": auth.session_stamp},
                                 expires_delta=timedelta(minutes=2))
        except Exception:
            await self._notifier(__event_emitter__, "error", "Enregistrement impossible pour le moment.")
            return
        entetes = {"Authorization": "Bearer " + jeton}
        base = self.valves.URL_INTERNE.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=60, headers=entetes) as c:
                kid = None
                r = await c.get(base + "/api/v1/knowledge/")
                if r.status_code == 200:
                    liste = r.json()
                    liste = liste.get("items", []) if isinstance(liste, dict) else liste
                    kid = next((k["id"] for k in liste if k.get("name") == self.valves.NOM_BASE and k.get("user_id") == user["id"]), None)
                if not kid:
                    r = await c.post(base + "/api/v1/knowledge/create", json={
                        "name": self.valves.NOM_BASE, "description": "Réponses que vous avez choisi de conserver.",
                        "access_grants": []})
                    r.raise_for_status()
                    kid = r.json()["id"]
                # Revision : notes deja retenues sous le meme titre (jamais modifiees ni supprimees)
                anciennes = 0
                r = await c.get(base + "/api/v1/knowledge/" + kid + "/files")
                if r.status_code == 200:
                    fl = r.json()
                    fl = fl.get("items", []) if isinstance(fl, dict) else fl
                    noms = [(f.get("filename") or (f.get("meta") or {}).get("name") or "") for f in fl or []]
                    anciennes = sum(1 for n in noms if re.fullmatch(re.escape(prefixe) + r"-\d{8}-\d{4,6}\.md", n))
                revision = ("\n- Révision %d de cette note : les versions précédentes restent dans la base ; en cas de "
                            "différence, la plus récente fait foi." % (anciennes + 1)) if anciennes else ""
                contenu = ("# " + titre + "\n\n" + source + revision + "\n\n"
                           + ("Question : " + precedent + "\n\n" if precedent else "") + texte + "\n")
                r = await c.post(base + "/api/v1/files/", files={"file": (nom_fichier, contenu.encode("utf-8"), "text/markdown")})
                r.raise_for_status()
                fid = r.json()["id"]
                for _ in range(30):  # traitement du fichier (extraction, vecteurs)
                    s = await c.get(base + "/api/v1/files/" + fid + "/process/status")
                    if s.status_code == 200 and s.json().get("status") in ("completed", "failed"):
                        break
                    if s.status_code != 200:
                        break
                    await asyncio.sleep(1)
                r = await c.post(base + "/api/v1/knowledge/" + kid + "/file/add", json={"file_id": fid})
                r.raise_for_status()
        except Exception as e:
            await self._notifier(__event_emitter__, "error", "Enregistrement impossible : " + str(e)[:120])
            return
        await self._notifier(__event_emitter__, "success", "Réponse retenue dans « " + self.valves.NOM_BASE + " ».")
