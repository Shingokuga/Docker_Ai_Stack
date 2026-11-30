"""
title: Bouton d'outil
author: Stack Universelle AI
version: 1.0.0
description: Filtre activable derriere un bouton de la barre de saisie (openwebui-ui/loader.js). Allume pour un message, il ajoute l'outil au message (quel que soit l'agent) et impose au modele d'appeler sa fonction.
"""

# Un meme fichier, installe plusieurs fois sous des identifiants differents (bouton_image, bouton_word...),
# chacun avec ses valves : voir openwebui-tools/manifest.json. Le bouton de la barre de saisie ajoute
# l'identifiant du filtre a « filter_ids » du message envoye, puis s'eteint : l'outil est impose pour CE
# message seulement. Sans les boutons (loader.js absent ou casse par une mise a jour d'Open WebUI), les memes
# filtres restent activables dans le menu « + » > Integrations.
#
# Ordre verifie dans Open WebUI 0.13.5 (utils/middleware.py, process_chat_payload) : les filtres « inlet »
# passent AVANT la lecture de « features » et de « tool_ids » : l'outil et la fonctionnalite ajoutes ici
# sont bien pris en compte pour ce message.

from typing import Optional

from pydantic import BaseModel, Field

ICONE = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' "
    "stroke='currentColor' stroke-width='1.6'><path stroke-linecap='round' stroke-linejoin='round' "
    "d='M11.42 15.17 17.25 21A2.652 2.652 0 0 0 21 17.25l-5.877-5.877M11.42 15.17l2.496-3.03c.317-.384.74-.626 "
    "1.208-.766M11.42 15.17l-4.655 5.653a2.548 2.548 0 1 1-3.586-3.586l6.837-5.63m5.108-.233c.55-.164 1.163-.188 "
    "1.743-.14a4.5 4.5 0 0 0 4.486-6.336l-3.276 3.277a3.004 3.004 0 0 1-2.25-2.25l3.276-3.276a4.5 4.5 0 0 "
    "0-6.336 4.486c.091 1.076-.071 2.264-.904 2.95l-.102.085'/></svg>"
)


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=0, description="Ordre d'execution parmi les filtres")
        NOM: str = Field(default="Outil", description="Nom du bouton, repris dans la consigne au modele")
        OUTIL_ID: str = Field(default="", description="Outil Open WebUI a ajouter au message (ex. comfyui_images), vide si aucun")
        FONCTION: str = Field(default="", description="Fonction a appeler (ex. generer_image), vide si aucune")
        FONCTIONNALITE: str = Field(default="", description="Fonctionnalite native a activer (ex. code_interpreter), vide si aucune")
        CONSIGNE: str = Field(default="", description="Consigne donnee au modele pour ce message")

    def __init__(self):
        self.valves = self.Valves()
        self.toggle = True  # filtre activable : seulement quand le bouton (ou l'entree du menu Integrations) est allume
        self.icon = ICONE

    def consigne(self) -> str:
        v = self.valves
        texte = "L'utilisateur a allume le bouton « " + v.NOM + " » pour ce message."
        if v.FONCTION:
            texte += (" Tu DOIS appeler la fonction `" + v.FONCTION + "` pour y repondre, des maintenant, sans "
                      "demander de confirmation et sans passer par une autre fonction pour le meme resultat.")
        if v.CONSIGNE:
            texte += " " + v.CONSIGNE
        return texte

    async def inlet(self, body: dict, __user__: Optional[dict] = None) -> dict:
        v = self.valves
        if v.OUTIL_ID:
            ids = [i for i in (body.get("tool_ids") or []) if isinstance(i, str)]
            if v.OUTIL_ID not in ids:
                ids.append(v.OUTIL_ID)
            body["tool_ids"] = ids
        if v.FONCTIONNALITE:
            features = body.get("features") if isinstance(body.get("features"), dict) else {}
            features[v.FONCTIONNALITE] = True
            body["features"] = features
        messages = body.get("messages")
        if isinstance(messages, list):
            # Ajoutee a la fin du message systeme existant, jamais en message systeme au milieu : les modeles de
            # conversation Qwen refusent un message systeme ailleurs qu'en premiere position.
            bloc = "\n\n## Bouton allume pour le dernier message\n" + self.consigne()
            premier = messages[0] if messages and isinstance(messages[0], dict) else None
            if premier and premier.get("role") == "system" and isinstance(premier.get("content"), str):
                premier["content"] = premier["content"] + bloc
            elif premier and premier.get("role") == "system" and isinstance(premier.get("content"), list):
                premier["content"].append({"type": "text", "text": bloc})
            else:
                messages.insert(0, {"role": "system", "content": bloc.strip()})
        return body
