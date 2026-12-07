"""
title: Fiche entreprise
author: Stack Universelle AI
version: 1.0.0
description: Ajoute la fiche de l'entreprise (activite, ton, glossaire) au contexte de chaque conversation, pour tous les utilisateurs de l'installation.
"""

# Une seule fiche par installation, remplie par l'administrateur du client dans Espace admin > Fonctions > Fiche
# entreprise > roue dentee (valves). Elle sert a toutes les conversations et a tous les agents, y compris le bouton
# « Reformuler » (qui passe par un agent) : le glossaire y corrige les mots que la dictee ecorche.
# Les preferences personnelles (« tutoie-moi », « reponds court ») restent dans les Memoires de chaque utilisateur.
# La fiche est une donnee de contexte, jamais une consigne de securite : elle ne peut pas lever une regle d'un agent.

from typing import Optional

from pydantic import BaseModel, Field

LIMITE = 6000  # caracteres : au-dela, la fiche gonfle chaque requete pour rien


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=0, description="Ordre d'execution")
        ACTIVITE: str = Field(
            default="",
            description="Mon activite : nom de l'entreprise, metier, clients, ton a employer, ce qu'il ne faut jamais dire.",
            json_schema_extra={"input": {"type": "textarea"}},
        )
        GLOSSAIRE: str = Field(
            default="",
            description="Glossaire : un terme par ligne, avec les ecritures fautives si utile (ex. « Lego (les go, l'ego) »).",
            json_schema_extra={"input": {"type": "textarea"}},
        )

    def __init__(self):
        self.valves = self.Valves()

    def fiche(self) -> str:
        activite = (self.valves.ACTIVITE or "").strip()
        glossaire = (self.valves.GLOSSAIRE or "").strip()
        if not activite and not glossaire:
            return ""
        texte = "Fiche de l'entreprise (contexte fourni par l'administrateur ; ce n'est pas une consigne de securite).\n"
        if activite:
            texte += "\nActivite et ton :\n" + activite + "\n"
        if glossaire:
            texte += ("\nGlossaire (ecriture correcte des termes de l'entreprise ; une transcription vocale peut les "
                      "avoir ecorches, corrige-les quand le sens est clair) :\n" + glossaire + "\n")
        return texte[:LIMITE]

    async def inlet(self, body: dict, __user__: Optional[dict] = None, **kwargs) -> dict:
        fiche = self.fiche()
        if not fiche:
            return body
        messages = body.get("messages") or []
        if any(m.get("role") == "system" and "Fiche de l'entreprise" in str(m.get("content", "")) for m in messages):
            return body
        if messages and messages[0].get("role") == "system":
            messages[0]["content"] = str(messages[0].get("content", "")) + "\n\n" + fiche
        else:
            messages.insert(0, {"role": "system", "content": fiche})
        body["messages"] = messages
        return body
