"""
title: Plafond d'appels d'outils
author: Stack Universelle AI
version: 1.0.0
description: Limite, agent par agent, le nombre de tours d'appels d'outils d'une reponse. Une fois le plafond atteint, le modele doit repondre avec ce qu'il a deja. Sans plafond declare, rien ne change.
"""

# Open WebUI plafonne les tours d'appels d'outils a 1024 par reponse (reglage global CHAT_RESPONSE_MAX_TOOL_CALL_ITERATIONS)
# et ne coupe que deux appels IDENTIQUES ECHOUES de suite : un modele qui relance sans fin la meme recherche (reponse
# identique, donc pas d'echec) peut tourner des dizaines de minutes et consommer des millions de jetons.
# Ce filtre global lit le plafond declare par l'agent (manifest : max_appels_outils, pose dans meta.max_tool_calls du
# modele) et le transmet a Open WebUI pour CETTE reponse seulement (request.state.max_tool_call_iterations, le mecanisme que
# les sous-agents d'Open WebUI utilisent eux-memes). Au plafond, Open WebUI demande la reponse finale avec ce qui a ete lu.
# Un agent sans plafond (Video Director...) n'est jamais touche. PLAFOND_PAR_DEFAUT permet a un administrateur d'en
# imposer un a tous les agents sans plafond propre (0 = aucun, comportement d'Open WebUI).

from typing import Optional

from pydantic import BaseModel, Field


def _meta(modele) -> dict:
    if not isinstance(modele, dict):
        return {}
    info = modele.get("info") if isinstance(modele.get("info"), dict) else {}
    meta = info.get("meta") if isinstance(info.get("meta"), dict) else modele.get("meta")
    return meta if isinstance(meta, dict) else {}


def _entier(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=5, description="Ordre d'execution")
        ACTIF: bool = Field(default=True, description="Non = les plafonds d'agent sont ignores")
        PLAFOND_PAR_DEFAUT: int = Field(default=0, description="Tours d'appels d'outils pour les agents sans plafond propre ; 0 = aucun (reglage d'Open WebUI)")

    def __init__(self):
        self.valves = self.Valves()

    def plafond(self, modele) -> int:
        return _entier(_meta(modele).get("max_tool_calls")) or _entier(self.valves.PLAFOND_PAR_DEFAUT)

    async def inlet(self, body: dict, __request__=None, __model__: Optional[dict] = None, **kwargs) -> dict:
        if not self.valves.ACTIF or __request__ is None:
            return body
        n = self.plafond(__model__)
        if n:
            try:
                __request__.state.max_tool_call_iterations = n
            except Exception:
                pass
        return body
