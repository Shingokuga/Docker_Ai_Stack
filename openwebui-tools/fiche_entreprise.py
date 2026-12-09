"""
title: Fiche entreprise
author: Stack Universelle AI
version: 1.0.0
description: Ajoute la fiche de l'entreprise (activite, ton, glossaire) au contexte des conversations : fiche de l'installation, fiche par groupe d'utilisateurs, fiche personnelle.
"""

# Une seule fiche par installation, remplie par l'administrateur du client dans Espace admin > Fonctions > Fiche
# entreprise > roue dentee (valves). Elle sert a toutes les conversations et a tous les agents, y compris le bouton
# « Reformuler » (qui passe par un agent) : le glossaire y corrige les mots que la dictee ecorche.
# Les preferences personnelles (« tutoie-moi », « reponds court ») restent dans les Memoires de chaque utilisateur.
# La fiche est une donnee de contexte, jamais une consigne de securite : elle ne peut pas lever une regle d'un agent.
#
# Trois niveaux, cumules :
#   1. la fiche de l'installation (valves ACTIVITE / GLOSSAIRE). PORTEE = « tous » (defaut, une entreprise = une
#      installation : toute l'equipe la recoit) ou « administrateurs » (serveur partage : seuls les administrateurs la
#      recoivent, les invites n'en voient rien) ;
#   2. la fiche d'un GROUPE (valve FICHES_GROUPES, JSON {"Nom du groupe": {"activite": "...", "glossaire": "..."}}),
#      recue par les membres du groupe : un groupe = une equipe ou une entreprise ;
#   3. la fiche PERSONNELLE de l'utilisateur (UserValves), qu'il remplit lui-meme (carte d'accueil) : elle ne concerne que lui.

import inspect
import json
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
        PORTEE: str = Field(
            default="tous",
            description="Qui recoit la fiche ci-dessus : « tous » (toute l'installation) ou « administrateurs » (les invites des groupes n'en voient rien).",
        )
        FICHES_GROUPES: str = Field(
            default="",
            description="Fiches par groupe, en JSON : {\"Nom du groupe\": {\"activite\": \"...\", \"glossaire\": \"...\"}}. Le nom est celui du groupe dans Espace admin > Utilisateurs > Groupes.",
            json_schema_extra={"input": {"type": "textarea"}},
        )

    class UserValves(BaseModel):
        ACTIVITE: str = Field(
            default="",
            description="Ma fiche : qui je suis, mon metier, mon entreprise, le ton a employer. Ne concerne que mes conversations.",
            json_schema_extra={"input": {"type": "textarea"}},
        )
        GLOSSAIRE: str = Field(
            default="",
            description="Mes mots particuliers, un par ligne, avec les ecritures fautives si utile.",
            json_schema_extra={"input": {"type": "textarea"}},
        )

    def __init__(self):
        self.valves = self.Valves()

    @staticmethod
    def _champ(source, nom: str) -> str:
        valeur = source.get(nom) if isinstance(source, dict) else getattr(source, nom, "")
        return str(valeur or "").strip()

    async def _groupes(self, user_id: str) -> list:
        """Noms et identifiants des groupes de l'utilisateur ; liste vide si la base d'Open WebUI est inaccessible."""
        try:
            from open_webui.models.groups import Groups
            resultat = Groups.get_groups_by_member_id(user_id)
            if inspect.isawaitable(resultat):
                resultat = await resultat
            return [x for g in resultat for x in (g.name, g.id)]
        except Exception:
            return []

    async def fiche_pour(self, user: Optional[dict]) -> str:
        """Fiche de CET utilisateur : installation (selon PORTEE), groupes, fiche personnelle."""
        user = user or {}
        admin = user.get("role") == "admin"
        sources = []
        if admin or (self.valves.PORTEE or "tous").strip().lower() != "administrateurs":
            sources.append(self.valves)
        try:
            par_groupe = json.loads(self.valves.FICHES_GROUPES) if (self.valves.FICHES_GROUPES or "").strip() else {}
        except ValueError:
            par_groupe = {}
        if par_groupe and user.get("id"):
            vus = set()
            for cle in await self._groupes(user["id"]):
                f = par_groupe.get(cle)
                if isinstance(f, dict) and id(f) not in vus:
                    vus.add(id(f))
                    sources.append({"ACTIVITE": f.get("activite"), "GLOSSAIRE": f.get("glossaire")})
        perso = user.get("valves")
        if perso is not None:
            sources.append(perso)
        activite = "\n".join(t for t in (self._champ(x, "ACTIVITE") for x in sources) if t)
        glossaire = "\n".join(t for t in (self._champ(x, "GLOSSAIRE") for x in sources) if t)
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
        fiche = await self.fiche_pour(__user__)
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
