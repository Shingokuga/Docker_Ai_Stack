"""
title: Tracabilite pseudonymisee
author: Stack Universelle AI
version: 1.0.0
description: Ajoute a chaque appel au modele un identifiant d'utilisateur pseudonymise (empreinte), pour des statistiques par utilisateur dans LiteLLM et Langfuse sans nom ni e-mail.
"""

# Open WebUI ne transmet pas l'utilisateur a LiteLLM (sauf avec ENABLE_FORWARD_USER_INFO_HEADERS, qui envoie le nom
# et l'e-mail : refuse). Ce filtre global renseigne le champ standard « user » du corps de la requete, que LiteLLM
# enregistre comme « end user » et que Langfuse affiche comme utilisateur de la trace.
# L'identifiant = empreinte SHA-256 de (sel de l'instance + identifiant du compte), 16 caracteres : stable (on suit
# un utilisateur dans le temps), non reversible sans le sel, different d'une instance a l'autre. Le sel est la
# valve SEL ; vide, l'identifiant du compte (un UUID, deja sans donnees personnelles) sert de sel.
# Limite : l'agent utilise n'apparait pas (Open WebUI n'envoie a LiteLLM que le modele de base).

import hashlib
from typing import Optional

from pydantic import BaseModel, Field


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=-100, description="Ordre d'execution (premier)")
        SEL: str = Field(default="", description="Sel de l'empreinte (propre a l'instance) ; vide = identifiant du compte seul")
        INSTANCE: str = Field(default="principale", description="Nom de l'instance, ajoute en prefixe")

    def __init__(self):
        self.valves = self.Valves()

    def pseudonyme(self, user_id: str) -> str:
        brut = (self.valves.SEL or "") + "|" + (user_id or "")
        return "%s-%s" % (self.valves.INSTANCE, hashlib.sha256(brut.encode("utf-8")).hexdigest()[:16])

    async def inlet(self, body: dict, __user__: Optional[dict] = None, **kwargs) -> dict:
        uid = (__user__ or {}).get("id")
        if uid:
            body["user"] = self.pseudonyme(uid)
        return body
