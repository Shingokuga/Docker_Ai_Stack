"""
title: Administration Docker (Portainer)
author: Stack Universelle AI
version: 1.0.0
description: Liste les conteneurs, lit leurs journaux, affiche images et volumes, et redemarre un conteneur via l'API Portainer.
requirements: httpx, pydantic
"""

from typing import Optional

import httpx
from pydantic import BaseModel, Field

PROTEGES = ("postgres", "portainer", "caddy", "open-webui")


def _demux(donnees: bytes) -> str:
    """Les journaux Docker sont multiplexes (en-tete de 8 octets par bloc) sauf conteneur en TTY."""
    if len(donnees) >= 8 and donnees[0] in (0, 1, 2) and donnees[1:4] == b"\x00\x00\x00":
        sortie, i = [], 0
        while i + 8 <= len(donnees):
            taille = int.from_bytes(donnees[i + 4 : i + 8], "big")
            sortie.append(donnees[i + 8 : i + 8 + taille].decode("utf-8", "replace"))
            i += 8 + taille
        return "".join(sortie)
    return donnees.decode("utf-8", "replace")


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://portainer:9000", description="URL interne de Portainer")
        API_KEY: str = Field(default="", description="Jeton d'acces Portainer (en-tete X-API-Key)", json_schema_extra={"input": {"type": "password"}})
        ENDPOINT_ID: int = Field(default=0, description="Id de l'environnement Docker (0 = le premier trouve)")
        TIMEOUT: float = Field(default=30.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _api(self, methode: str, chemin: str, brut: bool = False, **kw):
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.request(
                methode, self.valves.BASE_URL.rstrip("/") + "/api" + chemin, headers={"X-API-Key": self.valves.API_KEY}, **kw
            )
            r.raise_for_status()
            if brut:
                return r.content
            return r.json() if r.content else {}

    async def _env(self) -> int:
        if self.valves.ENDPOINT_ID:
            return self.valves.ENDPOINT_ID
        eps = await self._api("GET", "/endpoints")
        if not eps:
            raise ValueError("aucun environnement Docker declare dans Portainer")
        return int(eps[0]["Id"])

    def _cle(self) -> Optional[str]:
        return None if self.valves.API_KEY else "Configuration manquante : renseigne API_KEY dans les Valves de l'outil Portainer."

    async def lister_conteneurs(self, tous: bool = True, __event_emitter__=None) -> str:
        """
        Liste les conteneurs Docker de la stack avec leur etat. A utiliser pour savoir quels services tournent
        ou lesquels sont arretes ou en erreur.

        :param tous: Si vrai, inclut les conteneurs arretes.
        :return: Une ligne par conteneur (nom, image, etat) ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            env = await self._env()
            cs = await self._api("GET", "/endpoints/" + str(env) + "/docker/containers/json", params={"all": "true" if tous else "false"})
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Portainer : " + str(e)
        return "\n".join(
            "- " + (c.get("Names") or ["?"])[0].lstrip("/") + " | " + str(c.get("Image", "?"))[:50] + " | " + str(c.get("State")) + " (" + str(c.get("Status")) + ")"
            for c in sorted(cs, key=lambda x: (x.get("Names") or ["?"])[0])
        ) or "Aucun conteneur."

    async def journaux_conteneur(self, nom: str, lignes: int = 50, __event_emitter__=None) -> str:
        """
        Lit les dernieres lignes de journal d'un conteneur. A utiliser pour diagnostiquer un service en erreur.

        :param nom: Le nom du conteneur (voir lister_conteneurs).
        :param lignes: Nombre de lignes a lire (1 a 300).
        :return: Les dernieres lignes du journal, ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        lignes = max(1, min(int(lignes), 300))
        try:
            env = await self._env()
            brut = await self._api(
                "GET", "/endpoints/" + str(env) + "/docker/containers/" + nom + "/logs",
                brut=True, params={"stdout": 1, "stderr": 1, "tail": lignes},
            )
        except httpx.HTTPStatusError as e:
            return "Conteneur '" + nom + "' introuvable. Utilise lister_conteneurs." if e.response.status_code == 404 else "Erreur Portainer : " + str(e)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Portainer : " + str(e)
        texte = _demux(brut).strip()
        return texte[-6000:] if texte else "Journal vide."

    async def redemarrer_conteneur(self, nom: str, __event_emitter__=None) -> str:
        """
        Redemarre un conteneur. Action qui interrompt le service quelques secondes : ne l'utiliser que sur
        demande explicite de l'utilisateur. Les services critiques (base de donnees, Portainer, Caddy,
        Open WebUI) sont proteges et ne peuvent pas etre redemarres depuis le chat.

        :param nom: Le nom du conteneur a redemarrer.
        :return: Le resultat de l'operation.
        """
        if self._cle():
            return self._cle()
        if any(p in nom for p in PROTEGES):
            return "Refus : '" + nom + "' est un service critique, redemarre-le depuis le terminal (./stack restart)."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Redemarrage de " + nom + "...", "done": False}})
        try:
            env = await self._env()
            await self._api("POST", "/endpoints/" + str(env) + "/docker/containers/" + nom + "/restart")
        except httpx.HTTPStatusError as e:
            return "Conteneur '" + nom + "' introuvable." if e.response.status_code == 404 else "Echec du redemarrage : " + str(e)
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Portainer : " + str(e)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Redemarre", "done": True}})
        return "Conteneur '" + nom + "' redemarre."

    async def espace_docker(self, __event_emitter__=None) -> str:
        """
        Resume l'espace disque utilise par Docker : images, conteneurs, volumes.

        :return: Les tailles par categorie, ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            env = await self._env()
            d = await self._api("GET", "/endpoints/" + str(env) + "/docker/system/df")
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Portainer : " + str(e)
        go = lambda n: "%.1f Go" % (n / 1024 ** 3)
        images = sum(i.get("Size", 0) for i in d.get("Images", []))
        volumes = sum((v.get("UsageData") or {}).get("Size", 0) for v in d.get("Volumes", []) if (v.get("UsageData") or {}).get("Size", 0) > 0)
        return "Images : " + go(images) + " (" + str(len(d.get("Images", []))) + ")\nVolumes : " + go(volumes) + " (" + str(len(d.get("Volumes", []))) + ")"
