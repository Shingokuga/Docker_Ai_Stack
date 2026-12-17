"""
title: Lancer un agent specialise
author: Stack Universelle AI
version: 1.0.0
description: Confie un chantier a un agent specialise de la stack (Video Director, Juridique...) dans sa propre conversation, avec SES outils. Remplace delegate_task d'Open WebUI, qui donne a l'agent lance les outils du delegant et dont l'agent est facultatif.
requirements:
"""

# Pourquoi cet outil (Open WebUI 0.13.5) :
# - delegate_task copie les tool_ids du DELEGANT dans l'agent lance (utils/subagents.py) : un Video Director lance par
#   l'orchestrateur n'avait pas le studio, et portait a chaque appel les 86 fonctions de l'orchestrateur (~15 000 tokens
#   de descriptions, Fileshed compris) au lieu de ses 33 (~5 500) ;
# - model_id y est facultatif et vient en dernier : le modele l'oubliait environ 4 fois sur 10 et se deleguait a lui-meme.
# Ici, l'agent est le PREMIER parametre et il est obligatoire ; on appelle le meme moteur (conversation a part, lien,
# rapport qui revient seul) en remplacant seulement les outils par ceux du modele de l'agent.
# Les memes controles que delegate_task : sous-agents actives, permission features.subagents, pas de recursion.

import inspect
from typing import Optional

PARAMETRES_DELEGATE = {"title", "file_ids", "model_id", "request", "user_data", "metadata", "parent_chat_id",
                       "parent_message_id"}


async def _attendre(valeur):
    return await valeur if inspect.isawaitable(valeur) else valeur


def _meta(modele) -> dict:
    """meta d'un modele, qu'il vienne de request.app.state.MODELS (dict) ou de la base (objet)."""
    if modele is None:
        return {}
    if isinstance(modele, dict):
        return (modele.get("info") or {}).get("meta") or modele.get("meta") or {}
    meta = getattr(modele, "meta", None)
    if meta is None:
        return {}
    return meta if isinstance(meta, dict) else (meta.model_dump() if hasattr(meta, "model_dump") else {})


class Tools:
    def __init__(self):
        pass

    async def lancer_agent(
        self,
        agent: str,
        tache: str,
        contexte: str = "",
        titre: str = "",
        fichiers: Optional[list[str]] = None,
        __request__=None,
        __user__: Optional[dict] = None,
        __metadata__: Optional[dict] = None,
        __model__: Optional[dict] = None,
        __chat_id__: Optional[str] = None,
        __message_id__: Optional[str] = None,
    ) -> str:
        """
        Confie un vrai chantier a un agent specialise de la stack. Il travaille dans sa propre conversation, avec ses
        outils et ses methodes ; son rapport revient tout seul dans cette conversation. Donne ensuite a l'utilisateur le
        lien vers la conversation de l'agent (subagent_chat_id).

        :param agent: Identifiant exact de l'agent a lancer (obligatoire) : video-director, directeur-artistique, automatisation-n8n, compte-rendu-reunion, commercial, marketing, juridique ou donnees-publiques.
        :param tache: La tache complete et autonome a confier : l'agent ne voit pas cette conversation.
        :param contexte: Ce que l'agent doit savoir : demande exacte de l'utilisateur, contraintes, decisions deja prises, identifiants de fichiers d'autres conversations.
        :param titre: Titre court de la tache, 3 a 6 mots.
        :param fichiers: Identifiants des fichiers joints a cette conversation dont l'agent a besoin (images, documents).
        :return: L'identifiant de la conversation ouverte pour l'agent (subagent_chat_id), ou l'erreur a corriger.
        """
        agent = (agent or "").strip()
        if not (tache or "").strip():
            return "Erreur : tache vide. Decris le travail complet a confier a l'agent, puis rappelle lancer_agent."

        meta_parent = _meta(__model__) or _meta((__metadata__ or {}).get("model"))
        autorises = list(((meta_parent.get("subagents") or {}).get("model_ids")) or [])
        if agent not in autorises:
            return ("Erreur : agent " + (("« " + agent + " » inconnu") if agent else "manquant") + ". Agents disponibles : "
                    + (", ".join(autorises) if autorises else "aucun (relancer ./stack agents)")
                    + ". Rappelle lancer_agent avec l'un de ces identifiants exacts.")

        if __request__ is None or not (__user__ or {}).get("id") or not __chat_id__:
            return "Erreur : contexte de conversation indisponible (lancer_agent ne s'appelle que depuis une conversation)."
        if getattr(__request__.state, "internal", False) is True or getattr(__request__.state, "subagent", False):
            return "Erreur : un agent lance ne peut pas en lancer un autre. Fais le travail toi-meme ou avec run_sub_agent."

        try:
            from open_webui.models.config import Config
            from open_webui.utils.subagents import delegate
        except ImportError as e:
            return "Erreur : cette version d'Open WebUI n'a plus utils.subagents.delegate (" + str(e) + ") : outil lancer_agent a adapter."
        manquants = PARAMETRES_DELEGATE - set(inspect.signature(delegate).parameters)
        if manquants:
            return ("Erreur : la fonction delegate() d'Open WebUI a change (parametres absents : " + ", ".join(sorted(manquants))
                    + ") : outil lancer_agent a adapter a cette version.")

        if not await Config.get("subagents.enable"):
            return "Erreur : les sous-agents sont desactives (Reglages admin > Sous-agents). Relancer ./stack agents."
        if __user__.get("role") != "admin":
            from open_webui.utils.access_control import has_permission
            if not await _attendre(has_permission(__user__["id"], "features.subagents", await Config.get("user.permissions"))):
                return "Erreur : ton compte n'a pas la permission de lancer des agents. Demande-la a l'administrateur."

        # Les outils du modele de l'agent, comme s'il etait ouvert directement (et non ceux de l'orchestrateur).
        modele = (getattr(__request__.app.state, "MODELS", None) or {}).get(agent)
        if not modele:
            try:
                from open_webui.models.models import Models
                modele = await _attendre(Models.get_model_by_id(agent))
            except Exception:  # base indisponible : on garde les outils du delegant plutot que d'echouer
                modele = None
        metadata = dict(__metadata__ or {})
        if modele is not None:
            metadata["tool_ids"] = list(_meta(modele).get("toolIds") or [])

        return await delegate(
            tache,
            contexte or "",
            title=titre or "",
            file_ids=fichiers or None,
            model_id=agent,
            request=__request__,
            user_data=__user__,
            metadata=metadata,
            parent_chat_id=__chat_id__,
            parent_message_id=__message_id__,
        )
