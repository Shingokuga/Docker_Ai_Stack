"""
title: Signaler un problème
author: Stack Universelle AI
version: 1.0.0
description: Bouton sous chaque réponse : l'utilisateur décrit le problème et choisit de joindre ou non la conversation (lien de partage). Le signalement part vers n8n (Telegram) et reste dans un journal local.
"""

# Action globale (bouton sous chaque message). Ce qui est envoye a l'administrateur : instance, nom de
# l'utilisateur, agent, date, description saisie, erreur affichee sur le message s'il y en a une et, SEULEMENT si
# l'utilisateur accepte, un lien de partage de la conversation (regle : on ne lit une conversation que si la
# personne la partage). Jamais le contenu des messages dans le signalement lui-meme.
# Envoi : webhook n8n « ustack-alertes » (workflow « Alertes de la stack » -> Telegram, champ « texte »). Chaque
# signalement est aussi ajoute a data/open-webui/signalements.jsonl, que n8n reponde ou non.

import json
import os
import time
from typing import Optional

import httpx
from pydantic import BaseModel, Field

ICONE = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' "
    "stroke='currentColor' stroke-width='1.6'><path stroke-linecap='round' stroke-linejoin='round' "
    "d='M3 3v1.5M3 21v-6m0 0 2.77-.693a9 9 0 0 1 6.208.682l.108.054a9 9 0 0 0 6.086.71l3.114-.732a48.524 "
    "48.524 0 0 1-.005-10.499l-3.11.732a9 9 0 0 1-6.085-.711l-.108-.054a9 9 0 0 0-6.208-.682L3 4.5M3 15V4.5'/></svg>"
)
JOURNAL = "/app/backend/data/signalements.jsonl"


class Action:
    class Valves(BaseModel):
        WEBHOOK_URL: str = Field(default="http://alertes-relais:8080/ustack-alertes", description="Webhook n8n des alertes (vide : journal local seulement)")
        INSTANCE: str = Field(default="principale", description="Nom de l'instance, repris dans le signalement")
        URL_PUBLIQUE: str = Field(default="", description="Adresse publique d'Open WebUI, pour le lien de partage (ex. https://chat-ai.exemple.fr)")

    def __init__(self):
        self.valves = self.Valves()
        self.icon = ICONE

    async def _demander(self, __event_call__, donnees: dict):
        try:
            return await __event_call__(donnees)
        except Exception:
            return None

    async def _notifier(self, emetteur, genre: str, texte: str):
        if emetteur:
            await emetteur({"type": "notification", "data": {"type": genre, "content": texte}})

    async def action(self, body: dict, __user__: Optional[dict] = None, __event_emitter__=None, __event_call__=None, **kwargs):
        user = __user__ or {}
        chat_id = body.get("chat_id") or kwargs.get("__chat_id__") or ""
        message_id = body.get("id") or kwargs.get("__message_id__") or ""
        if __event_call__ is None:
            return

        rep = await self._demander(__event_call__, {"type": "input", "data": {
            "title": "Signaler un problème",
            "message": "Que s'est-il passé ? (facultatif : une phrase suffit)",
            "placeholder": "Ex. : l'image ne correspond pas, la réponse s'est arrêtée, message d'erreur…"}})
        if rep is None or rep is False:
            return  # annule
        description = (rep.get("value") if isinstance(rep, dict) else rep if isinstance(rep, str) else "") or ""
        description = description.strip()[:1500]

        joindre = await self._demander(__event_call__, {"type": "confirmation", "data": {
            "title": "Joindre la conversation ?",
            "message": "L'administrateur pourra lire cette conversation grâce à un lien de partage, pour comprendre le "
                       "problème. Vous pourrez supprimer ce partage ensuite (menu de la conversation > Partager). "
                       "Sans cela, seul votre message ci-dessus est transmis."}})
        joindre = joindre is True or (isinstance(joindre, dict) and joindre.get("value") is True)

        agent, erreur, lien = body.get("model") or "", "", ""
        try:
            from open_webui.models.chats import Chats
            chat = await Chats.get_chat_by_id(chat_id) if chat_id else None
            if chat and chat.user_id == user.get("id"):
                msg = ((chat.chat or {}).get("history") or {}).get("messages", {}).get(message_id) or {}
                agent = msg.get("modelName") or msg.get("model") or agent
                err = msg.get("error")
                erreur = (err.get("content") if isinstance(err, dict) else str(err or ""))[:800]
                if joindre:
                    share_id = chat.share_id
                    if share_id:
                        # deja partagee : le partage est un instantane, on le met a jour pour qu'il montre la suite
                        try:
                            await Chats.update_shared_chat_by_chat_id(chat_id)
                        except Exception:
                            pass
                    else:
                        # renvoie la conversation d'origine (son id n'est PAS celui du partage) : lire share_id
                        partage = await Chats.insert_shared_chat_by_chat_id(chat_id)
                        share_id = (getattr(partage, "share_id", "") or "") if partage else ""
                    if share_id:
                        lien = (self.valves.URL_PUBLIQUE.rstrip("/") or "") + "/s/" + share_id
            elif chat:
                joindre = False  # la conversation n'est pas a lui : on ne partage rien
        except Exception as e:
            erreur = erreur or ("(lecture de la conversation impossible : %s)" % e)[:300]

        lignes = ["📣 Signalement — instance « %s »" % self.valves.INSTANCE,
                  "Par : %s" % (user.get("name") or "utilisateur"),
                  "Agent : %s" % (agent or "?"),
                  "Description : %s" % (description or "(aucune)")]
        if erreur:
            lignes.append("Erreur affichée : %s" % erreur)
        lignes.append("Conversation : %s" % (lien or ("non jointe" if not joindre else "partage impossible")))
        corps = {"instance": self.valves.INSTANCE, "type": "signalement", "texte": "\n".join(lignes),
                 "date": time.strftime("%Y-%m-%d %H:%M:%S"), "utilisateur_id": user.get("id"), "chat_id": chat_id,
                 "message_id": message_id, "agent": agent, "description": description, "erreur": erreur, "lien": lien}

        envoye = False
        if self.valves.WEBHOOK_URL:
            try:
                async with httpx.AsyncClient(timeout=15) as c:
                    r = await c.post(self.valves.WEBHOOK_URL, json=corps)
                    envoye = r.status_code < 300
            except Exception:
                envoye = False
        corps["n8n"] = "envoye" if envoye else "non envoye"
        note = False
        try:
            with open(JOURNAL, "a", encoding="utf-8") as f:
                f.write(json.dumps(corps, ensure_ascii=False) + "\n")
            os.chmod(JOURNAL, 0o600)
            note = True
        except Exception:
            pass
        if envoye or note:
            await self._notifier(__event_emitter__, "success", "Merci, votre signalement a bien été transmis à l'administrateur.")
        else:
            await self._notifier(__event_emitter__, "error", "Le signalement n'a pas pu être enregistré. Prévenez l'administrateur directement.")
