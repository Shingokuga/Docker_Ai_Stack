"""
title: Reflexion adaptative
author: Stack Universelle AI
version: 1.0.0
description: Coupe la phase de reflexion du modele pour les messages courts et simples (salutation, question rapide) : la reponse part tout de suite. Les demandes de travail gardent la reflexion.
"""

# Le modele de chat « reflechit » avant de repondre (reasoning) : precieux pour un compte rendu, un calcul, une
# recherche, inutile pour « bonjour » ou « c'est quoi un SIRET ? » (plusieurs secondes d'attente pour rien).
# Ce filtre global ajoute chat_template_kwargs.enable_thinking = false (transmis par Open WebUI puis LiteLLM au
# serveur de modele) seulement si TOUT est vrai : message court, aucun fichier joint, aucun mot de travail
# (creer, chercher, analyser, calculer, rediger, image, document...), aucune consigne deja posee.
# Reglable en Espace admin > Fonctions > Reflexion adaptative (roue dentee) ; ACTIF = non pour tout desactiver.

import re
from typing import Optional

from pydantic import BaseModel, Field

MOTS = (r"cr[ée]e|g[ée]n[èe]re|fabrique|fais|faire|[ée]cris|r[ée]dige|compte.?rendu|analys|calcul|compar|r[ée]sum|"
        r"traduis|corrige|programme|code|script|tableau|devis|facture|contrat|plan\b|strat[ée]gie|propose|"
        r"cherche|recherche|trouve|v[ée]rifie|explique.{0,12}(en d[ée]tail|pourquoi)|pourquoi|comment|"
        r"image|photo|vid[ée]o|word|excel|pdf|powerpoint|document|fichier|workflow|n8n|calendrier|mail|e-?mail")


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=10, description="Ordre d'execution (apres les filtres de contexte)")
        ACTIF: bool = Field(default=True, description="Oui = reflexion coupee pour les messages simples")
        LONGUEUR_MAX: int = Field(default=160, description="Au-dela de ce nombre de caracteres, le message n'est plus « simple »")
        MOTS_DE_TRAVAIL: str = Field(default=MOTS, description="Expression reguliere : un de ces mots garde la reflexion")

    def __init__(self):
        self.valves = self.Valves()

    def simple(self, body: dict) -> bool:
        messages = body.get("messages") or []
        dernier = next((m for m in reversed(messages) if m.get("role") == "user"), None)
        if not dernier:
            return False
        contenu = dernier.get("content")
        if not isinstance(contenu, str):  # image ou piece jointe : contenu en liste
            return False
        texte = contenu.strip()
        if not texte or len(texte) > self.valves.LONGUEUR_MAX or "<texte>" in texte:
            return False
        if body.get("files") or body.get("tool_ids") or body.get("chat_template_kwargs") is not None:
            return False
        if re.search(self.valves.MOTS_DE_TRAVAIL, texte, re.IGNORECASE):
            return False
        return True

    async def inlet(self, body: dict, __user__: Optional[dict] = None, **kwargs) -> dict:
        if self.valves.ACTIF and self.simple(body):
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body
