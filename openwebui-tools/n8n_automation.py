"""
title: Automatisations (n8n)
author: Stack Universelle AI
version: 1.0.0
description: Liste les workflows n8n, les active ou desactive, consulte les executions en echec et declenche un webhook.
requirements: httpx, pydantic
"""

from typing import Optional

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://n8n:5678", description="URL interne de n8n")
        API_KEY: str = Field(default="", description="Cle API n8n (en-tete X-N8N-API-KEY)", json_schema_extra={"input": {"type": "password"}})
        TIMEOUT: float = Field(default=30.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _api(self, methode: str, chemin: str, **kw):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.request(
                methode, self.valves.BASE_URL.rstrip("/") + "/api/v1" + chemin,
                headers={"X-N8N-API-KEY": self.valves.API_KEY}, **kw,
            )
            r.raise_for_status()
            return r.json()

    def _ok(self) -> Optional[str]:
        return None if self.valves.API_KEY else "Configuration manquante : renseigne API_KEY dans les Valves de l'outil n8n."

    async def lister_workflows(self, actifs_seulement: bool = False, __event_emitter__=None) -> str:
        """
        Liste les workflows d'automatisation n8n avec leur etat (actif ou non).
        A utiliser quand l'utilisateur demande quelles automatisations existent.

        :param actifs_seulement: Si vrai, ne montre que les workflows actifs.
        :return: Une ligne par workflow (id, nom, etat) ou un message d'erreur.
        """
        if self._ok():
            return self._ok()
        params = {"limit": 100}
        if actifs_seulement:
            params["active"] = "true"
        try:
            d = await self._api("GET", "/workflows", params=params)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur n8n : " + str(e)
        wf = d.get("data", [])
        return "\n".join(
            "- [" + ("actif" if w.get("active") else "inactif") + "] " + str(w.get("name")) + " (id " + str(w.get("id")) + ")" for w in wf
        ) or "Aucun workflow."

    async def changer_etat_workflow(self, identifiant: str, activer: bool, __event_emitter__=None) -> str:
        """
        Active ou desactive un workflow n8n. A utiliser uniquement sur demande explicite de l'utilisateur.

        :param identifiant: L'id du workflow (obtenu via lister_workflows).
        :param activer: Vrai pour activer, faux pour desactiver.
        :return: Le nouvel etat ou un message d'erreur.
        """
        if self._ok():
            return self._ok()
        try:
            await self._api("POST", "/workflows/" + identifiant + ("/activate" if activer else "/deactivate"))
        except httpx.HTTPStatusError as e:
            return "Impossible de modifier le workflow (" + str(e.response.status_code) + ") : " + e.response.text[:200]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur n8n : " + str(e)
        return "Workflow " + identifiant + " " + ("active" if activer else "desactive") + "."

    async def dernieres_executions(self, statut: str = "", limite: int = 10, __event_emitter__=None) -> str:
        """
        Liste les dernieres executions de workflows. Utile pour reperer les echecs.

        :param statut: Filtre : error, success, waiting, ou vide pour tout.
        :param limite: Nombre d'executions a afficher (1 a 50).
        :return: Une ligne par execution (id, workflow, statut, date).
        """
        if self._ok():
            return self._ok()
        params = {"limit": max(1, min(int(limite), 50))}
        if statut:
            params["status"] = statut
        try:
            d = await self._api("GET", "/executions", params=params)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur n8n : " + str(e)
        ex = d.get("data", [])
        return "\n".join(
            "- execution " + str(e.get("id")) + " | workflow " + str(e.get("workflowId")) + " | " + str(e.get("status")) + " | " + str(e.get("startedAt", ""))[:19]
            for e in ex
        ) or "Aucune execution."

    async def declencher_webhook(self, chemin: str, donnees: Optional[dict] = None, __event_emitter__=None) -> str:
        """
        Declenche un workflow n8n expose par un noeud Webhook (workflow actif). A utiliser quand l'utilisateur
        demande de lancer une automatisation dont il connait le chemin de webhook.

        :param chemin: Le chemin du webhook, sans le prefixe (par exemple 'mon-flux').
        :param donnees: Les donnees JSON a envoyer au workflow.
        :return: La reponse du workflow ou un message d'erreur.
        """
        url = self.valves.BASE_URL.rstrip("/") + "/webhook/" + chemin.strip("/")
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(url, json=donnees or {})
        except httpx.HTTPError as e:
            return "Erreur n8n : " + str(e)
        if r.status_code == 404:
            return "Webhook '" + chemin + "' introuvable : le workflow doit etre actif et le chemin exact."
        return "Reponse (" + str(r.status_code) + ") : " + r.text[:800]
