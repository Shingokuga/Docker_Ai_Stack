"""
title: Studio video (HyperFrames, son, rendu, controle)
author: Stack Universelle AI
version: 1.1.0
description: Fabrique une video jusqu'au MP4 dans le service studio-video : projet HyperFrames, fichiers, commandes (hyperframes, earshot, ffmpeg, ffprobe, Openverse), voix off francaise locale, apercus et images du film montres au modele, rendu, controle et livraison du MP4 dans la conversation.
requirements: httpx, pydantic
"""

# Pourquoi cet outil. Dans un chat, l'agent Video Director n'a pas de terminal : il ecrivait les fichiers puis
# donnait les commandes a l'utilisateur. Le service studio-video execute ces commandes (liste fermee, pas de
# shell, chemins limites au projet) : l'agent enchaine brief -> composition -> controle -> son -> rendu -> QA
# -> livraison comme un agent avec terminal. Projets par utilisateur : /projets/<id utilisateur>/<projet>/.

import asyncio
import base64
import io
import json
import shlex
import time
from typing import Optional

import httpx
from pydantic import BaseModel, Field

PROGRAMMES = ("hyperframes", "earshot", "ffmpeg", "ffprobe", "openverse")

# Garde-fou anti-boucle. Le 16/12/2026 un agent a renvoye 10 700 fois la meme commande ffmpeg (qui echouait avec la
# meme erreur) pendant 2 h 30 : le contexte etait compacte toutes les 80 appels et il ne s'en souvenait plus.
# On garde donc ICI, hors du contexte du modele, la derniere commande par (utilisateur, projet), le nombre de fois
# qu'elle a rendu EXACTEMENT le meme resultat, et on refuse de la relancer au-dela de MAX_IDENTIQUES. Toute ecriture
# de fichier, import ou voix off remet le compteur a zero (le resultat peut alors changer).
MAX_IDENTIQUES = 3
_PEREMPTION_S = 900
_DERNIERE = {}  # (utilisateur, projet) -> {"cle", "sortie", "n", "t"}


# Operateurs de shell : executer_video n'a PAS de shell, la commande part telle quelle au programme. Un « | head »
# ou un « 2>&1 » arrivait donc a ffmpeg comme des options, avec une erreur incomprehensible qui relancait l'agent.
_OPERATEURS_SHELL = {"|", "||", "&&", ";", "&", ">", ">>", "<", "<<", "2>", "2>>", "&>", "2>&1", "1>&2"}


def _operateur_shell(args: list):
    for a in args:
        if a in _OPERATEURS_SHELL or a.startswith(("2>", ">>", "&>")) or a.endswith("2>&1"):
            return a
    return None


def _oublier_repetitions(utilisateur: str, projet: str) -> None:
    _DERNIERE.pop((utilisateur, projet), None)


def _refus_boucle(utilisateur: str, projet: str, cle: str):
    """Texte de refus si cette commande a deja rendu MAX_IDENTIQUES fois le meme resultat, sinon None."""
    e = _DERNIERE.get((utilisateur, projet))
    if not e or e["cle"] != cle or time.time() - e["t"] > _PEREMPTION_S or e["n"] < MAX_IDENTIQUES:
        return None
    return ("STOP : cette commande a deja ete lancee %d fois avec EXACTEMENT le meme resultat ; elle n'a pas ete relancee. "
            "Relancer ne changera rien. Change d'approche (autre commande, ou lis le fichier avec lire_fichier_video), "
            "corrige un fichier du projet, ou arrete-toi et explique a l'utilisateur ce qui bloque et ce que tu as essaye." % e["n"])


def _noter_resultat(utilisateur: str, projet: str, cle: str, sortie: str) -> None:
    e = _DERNIERE.get((utilisateur, projet))
    if e and e["cle"] == cle and e["sortie"] == sortie and time.time() - e["t"] <= _PEREMPTION_S:
        e["n"] += 1
        e["t"] = time.time()
    else:
        _DERNIERE[(utilisateur, projet)] = {"cle": cle, "sortie": sortie, "n": 1, "t": time.time()}


def _resolution(valeur) -> str:
    """'landscape' ou 'portrait' a partir des ecritures courantes (16:9, 1920x1080, paysage, vertical...). '' si inconnu."""
    v = str(valeur or "landscape").strip().lower().replace(" ", "").replace("×", "x")
    if v in ("landscape", "paysage", "horizontal", "16:9", "1920x1080", "1080p", "widescreen"):
        return "landscape"
    if v in ("portrait", "vertical", "9:16", "1080x1920", "story", "reel", "short"):
        return "portrait"
    return ""


def _resume(r: dict, limite: int = 6000) -> str:
    """Texte compact d'un resultat de commande pour le modele."""
    lignes = ["$ " + r.get("commande", "") + "  -> code " + str(r.get("code_sortie")) + " (" + str(r.get("duree_s")) + " s)"]
    sortie = r.get("sortie") or ""
    if len(sortie) > limite:  # le debut (resume, JSON) et la fin (erreurs, bilan) comptent : on garde les deux
        sortie = sortie[: limite // 3] + "\n[... " + str(len(sortie) - limite) + " caracteres omis ...]\n" + sortie[-(limite - limite // 3):]
    if sortie:
        lignes.append(sortie)
    if r.get("erreurs") and r["erreurs"].strip():
        lignes.append("--- erreurs ---\n" + r["erreurs"][-limite // 2:])
    if r.get("tronque"):
        lignes.append("(sortie tronquee : seule la fin est montree)")
    return "\n".join(lignes)


async def _joindre(request, user: dict, octets: bytes, nom: str, mime: str, chat_id, message_id, emetteur) -> dict:
    """Enregistre le fichier dans Open WebUI et l'attache au message (comme documents_office)."""
    from fastapi import UploadFile
    from open_webui.models.chats import Chats
    from open_webui.models.users import UserModel
    from open_webui.routers.files import upload_file_handler

    utilisateur = UserModel(**{k: v for k, v in (user or {}).items() if k != "valves"})
    fichier = UploadFile(file=io.BytesIO(octets), filename=nom, headers={"content-type": mime})
    item = await upload_file_handler(request, file=fichier, metadata={}, process=False, user=utilisateur)
    url = "/api/v1/files/" + item.id + "/content"
    entree = {"type": "file", "id": item.id, "url": url, "name": nom, "content_type": mime, "size": len(octets)}
    fichiers = [entree]
    if chat_id and message_id and not str(chat_id).startswith("local:"):
        enregistres = await Chats.add_message_files_by_id_and_message_id(chat_id, message_id, fichiers)
        if enregistres is not None:
            fichiers = enregistres
    if emetteur:
        await emetteur({"type": "chat:message:files", "data": {"files": fichiers}})
    return entree


async def _fichier_owui(fid: str, user: dict):
    """(nom, octets, type) d'un fichier d'Open WebUI, s'il appartient a l'utilisateur (ou s'il est admin)."""
    import inspect
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    modele = Files.get_file_by_id(fid)
    modele = await modele if inspect.isawaitable(modele) else modele
    if not modele or not getattr(modele, "path", None):
        raise ValueError("aucun fichier avec l'identifiant " + fid)
    if (user or {}).get("role") != "admin" and modele.user_id != (user or {}).get("id"):
        raise ValueError("ce fichier appartient a un autre utilisateur")
    chemin = await asyncio.to_thread(Storage.get_file, modele.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    ct = ((getattr(modele, "meta", None) or {}).get("content_type")) or "application/octet-stream"
    return (getattr(modele, "filename", "") or fid, await asyncio.to_thread(lire), ct)


async def _images_conversation(chat_id) -> list:
    """Identifiants des images jointes ou generees dans la conversation, dans l'ordre."""
    import inspect
    import re
    from open_webui.models.chats import Chats

    chat = Chats.get_chat_by_id(chat_id)
    chat = await chat if inspect.isawaitable(chat) else chat
    if not chat:
        return []
    messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
    ids = []
    for m in sorted(messages.values(), key=lambda m: m.get("timestamp") or 0):
        for f in m.get("files") or []:
            if not isinstance(f, dict):
                continue
            fid = f.get("id")
            if not fid:
                r = re.search(r"/api/v1/files/([^/]+)/content", str(f.get("url") or ""))
                fid = r.group(1) if r else None
            ct = str(f.get("content_type") or ((f.get("file") or {}).get("meta") or {}).get("content_type") or "")
            if fid and fid not in ids and (f.get("type") == "image" or ct.startswith("image/")):
                ids.append(fid)
    return ids


class Tools:
    class Valves(BaseModel):
        STUDIO_URL: str = Field(default="http://studio-video:8000", description="URL interne du service studio-video")
        STUDIO_CLE: str = Field(default="", description="Cle du studio (STUDIO_VIDEO_CLE du .env)", json_schema_extra={"input": {"type": "password"}})
        DELAI_RENDU: int = Field(default=1900, description="Temps maximal d'un rendu ou d'un controle (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    # ------------------------------------------------------------------ acces au studio
    async def _appel(self, chemin: str, corps: dict, delai: float = 120.0) -> dict:
        async with httpx.AsyncClient(timeout=delai) as c:
            r = await c.post(self.valves.STUDIO_URL.rstrip("/") + chemin, json=corps,
                             headers={"Authorization": "Bearer " + self.valves.STUDIO_CLE})
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = r.text[:300]
            raise RuntimeError(str(detail))
        return r.json()

    async def _brut(self, utilisateur: str, projet: str, chemin: str) -> bytes:
        async with httpx.AsyncClient(timeout=300.0) as c:
            r = await c.get(self.valves.STUDIO_URL.rstrip("/") + "/brut",
                            params={"utilisateur": utilisateur, "projet": projet, "chemin": chemin},
                            headers={"Authorization": "Bearer " + self.valves.STUDIO_CLE})
        if r.status_code >= 400:
            raise RuntimeError("fichier illisible : " + chemin)
        return r.content

    async def _commande(self, utilisateur: str, projet: str, programme: str, args: list, delai: float = 960.0) -> dict:
        return await self._appel("/commande", {"utilisateur": utilisateur, "projet": projet, "outil": programme, "args": args}, delai)

    @staticmethod
    def _uid(user) -> str:
        return str((user or {}).get("id") or "")

    @staticmethod
    async def _statut(emetteur, texte, fini=False):
        if emetteur:
            await emetteur({"type": "status", "data": {"description": texte, "done": fini}})

    # ------------------------------------------------------------------ projets et fichiers
    async def projets_video(self, __user__: dict = None) -> str:
        """
        Liste les projets video de l'utilisateur dans le studio (nom, date de modification, dernier rendu).
        :return: La liste des projets.
        """
        try:
            r = await self._appel("/projets", {"utilisateur": self._uid(__user__)})
        except Exception as e:
            return "Studio video indisponible : " + str(e)
        if not r["projets"]:
            return "Aucun projet video. Cree-en un avec creer_projet_video."
        return "\n".join("- " + p["projet"] + " | modifie " + p["modifie"] + " | dernier rendu : " + str(p["dernier_rendu"]) for p in r["projets"])

    async def creer_projet_video(self, projet: str, format_video: str = "landscape", exemple: str = "blank",
                                 __user__: dict = None, __event_emitter__=None) -> str:
        """
        Cree un nouveau projet HyperFrames dans le studio (hyperframes init). A faire une fois par video, avant
        d'ecrire les fichiers.
        :param projet: Nom court du projet : minuscules, chiffres et tirets (ex. koala-vie).
        :param format_video: 'landscape' (1920x1080, par defaut) ou 'portrait' (1080x1920 : story, reel, short).
        :param exemple: Point de depart HyperFrames : 'blank' (vide, par defaut), 'warm-grain', 'swiss-grid'...
        :return: La sortie de hyperframes init et la liste des fichiers crees.
        """
        resolution = _resolution(format_video)
        if not resolution:
            return ("Format inconnu : « " + str(format_video) + " ». Utilise 'landscape' (16:9, 1920x1080) ou "
                    "'portrait' (9:16, 1080x1920).")
        await self._statut(__event_emitter__, "Creation du projet " + projet + "...")
        try:
            r = await self._commande(self._uid(__user__), projet, "hyperframes",
                                     ["init", "--example", exemple, "--resolution", resolution], 360)
            if r.get("code_sortie"):  # init a echoue : montrer SA sortie, pas un « projet introuvable » trompeur
                return "Creation impossible :\n" + _resume(r, 2500)
            f = await self._appel("/fichiers", {"utilisateur": self._uid(__user__), "projet": projet})
        except Exception as e:
            return "Creation impossible : " + str(e)
        await self._statut(__event_emitter__, "Projet " + projet + " cree", True)
        return _resume(r, 2500) + "\n\nFichiers : " + ", ".join(x["chemin"] for x in f["fichiers"][:60])

    async def fichiers_video(self, projet: str, __user__: dict = None) -> str:
        """
        Liste les fichiers d'un projet video (chemin et taille).
        :param projet: Nom du projet.
        :return: La liste des fichiers.
        """
        try:
            f = await self._appel("/fichiers", {"utilisateur": self._uid(__user__), "projet": projet})
        except Exception as e:
            return "Impossible : " + str(e)
        return "\n".join(x["chemin"] + " (" + str(x["octets"]) + " o)" for x in f["fichiers"]) or "(projet vide)"

    async def lire_fichier_video(self, projet: str, chemin: str, __user__: dict = None) -> str:
        """
        Lit un fichier texte du projet (index.html, composition, STORYBOARD.md, journal de rendu...).
        :param projet: Nom du projet.
        :param chemin: Chemin relatif au projet (ex. compositions/intro.html).
        :return: Le contenu du fichier.
        """
        try:
            r = await self._appel("/lire", {"utilisateur": self._uid(__user__), "projet": projet, "chemin": chemin})
        except Exception as e:
            return "Lecture impossible : " + str(e)
        return r["contenu"] + ("\n(fichier tronque)" if r.get("tronque") else "")

    async def ecrire_fichier_video(self, projet: str, chemin: str, contenu: str, __user__: dict = None) -> str:
        """
        Ecrit (ou remplace) un fichier texte du projet : BRIEF.md, STORYBOARD.md, index.html, compositions/*.html,
        audio/cues.json, assets/CREDITS.md, REVIEW.md... Toujours le fichier COMPLET.
        :param projet: Nom du projet.
        :param chemin: Chemin relatif au projet.
        :param contenu: Contenu complet du fichier.
        :return: Confirmation avec la taille ecrite.
        """
        try:
            r = await self._appel("/ecrire", {"utilisateur": self._uid(__user__), "projet": projet, "chemin": chemin, "contenu": contenu})
        except Exception as e:
            return "Ecriture impossible : " + str(e)
        _oublier_repetitions(self._uid(__user__), projet)
        return "Ecrit : " + r["chemin"] + " (" + str(r["octets"]) + " octets)."

    async def importer_dans_video(self, projet: str, chemin: str, image: int = 0, fichier_id: str = "",
                                  __user__: dict = None, __chat_id__: str = None, __metadata__: dict = None) -> str:
        """
        Copie dans le projet une image de la conversation (generee avec generer_image, modifiee, ou jointe) ou un
        fichier d'Open WebUI (identifiant donne par chercher_fichiers : image, musique, enregistrement...).
        :param projet: Nom du projet.
        :param chemin: Destination relative au projet (ex. assets/koala.png, assets/bgm/track.mp3).
        :param image: Numero de l'image dans la conversation : -1 la plus recente, -2 l'avant-derniere, 1 la premiere. 0 = utiliser fichier_id.
        :param fichier_id: Identifiant d'un fichier d'Open WebUI (chercher_fichiers).
        :return: Confirmation.
        """
        try:
            fid = (fichier_id or "").strip()
            if not fid:
                if not image:
                    return "Donne image (-1 = la plus recente) ou fichier_id."
                chat_id = __chat_id__ or (__metadata__ or {}).get("chat_id")
                ids = await _images_conversation(chat_id) if chat_id else []
                if not ids:
                    return "Aucune image dans cette conversation."
                idx = image - 1 if image > 0 else image
                if not -len(ids) <= idx < len(ids):
                    return "Il n'y a que " + str(len(ids)) + " image(s) dans la conversation."
                fid = ids[idx]
            nom, octets, ct = await _fichier_owui(fid, __user__)
            r = await self._appel("/ecrire", {"utilisateur": self._uid(__user__), "projet": projet, "chemin": chemin,
                                              "base64": base64.b64encode(octets).decode()})
        except Exception as e:
            return "Import impossible : " + str(e)
        _oublier_repetitions(self._uid(__user__), projet)
        return "Copie : " + nom + " -> " + r["chemin"] + " (" + str(r["octets"]) + " octets, " + ct + ")."

    # ------------------------------------------------------------------ commandes
    async def executer_video(self, projet: str, programme: str, commande: str, __user__: dict = None,
                             __event_emitter__=None) -> str:
        """
        Execute une commande dans le dossier du projet. Programmes : hyperframes (lint, check --json, snapshot,
        timeline --json, catalog --json, add <bloc>, beats, audio, transcribe, tts, normalize-audio, inspect...),
        earshot (measure, timeline, rank, kit init/render/check, sfx list/render, realness), ffmpeg, ffprobe,
        openverse (musique libre : "<2-4 mots>" --min-dur N, puis --id <id> --dest assets/bgm --name track).
        Chemins relatifs au projet uniquement ; pas d'adresse web (sauf hyperframes capture).
        :param projet: Nom du projet.
        :param programme: hyperframes, earshot, ffmpeg, ffprobe ou openverse.
        :param commande: Les arguments, sans le nom du programme (ex. "check --json", "measure renders/x.mp4").
        :return: Le code de sortie et la fin de la sortie.
        """
        programme = (programme or "").strip().lower()
        if programme not in PROGRAMMES:
            return "Programme inconnu : " + programme + ". Possibles : " + ", ".join(PROGRAMMES) + "."
        try:
            args = shlex.split(commande or "")
        except ValueError as e:
            return "Commande mal formee : " + str(e)
        if args and args[0] == programme:
            args = args[1:]
        uid = self._uid(__user__)
        cle = programme + "\0" + "\0".join(args)
        refus = _refus_boucle(uid, projet, cle)
        if refus:
            await self._statut(__event_emitter__, "Commande identique refusee", True)
            return refus
        op = _operateur_shell(args)
        if op:
            texte = ("Commande NON lancee : « %s » est un operateur de shell, et cet outil n'a pas de shell (pas de pipe, "
                     "de redirection, de grep, de head ni de &&). La commande part telle quelle au programme, qui la "
                     "prendrait pour une option. Lance UNE seule commande, sans operateur. Pour lire un fichier "
                     "(rapport JSON de hyperframes check, journal...), utilise lire_fichier_video(projet, chemin), "
                     "y compris pour .hyperframes/artifacts/checks/<id>.json." % op)
            _noter_resultat(uid, projet, cle, texte)
            return texte
        await self._statut(__event_emitter__, programme + " " + " ".join(args[:3]) + "...")
        try:
            r = await self._commande(uid, projet, programme, args, self.valves.DELAI_RENDU)
        except Exception as e:
            await self._statut(__event_emitter__, "Echec", True)
            texte = "Commande refusee ou impossible : " + str(e)
            _noter_resultat(uid, projet, cle, texte)
            return texte
        await self._statut(__event_emitter__, programme + " termine (code " + str(r["code_sortie"]) + ")", True)
        texte = _resume(r)
        _noter_resultat(uid, projet, cle, texte)
        return texte

    async def voix_off(self, projet: str, texte: str, fichier: str, voix: str = "juliette", __user__: dict = None,
                       __event_emitter__=None) -> str:
        """
        Genere une voix off francaise locale (NeuTTS) et l'enregistre dans le projet en WAV. Une ligne de voix par
        fichier (assets/voice/l01.wav, l02.wav...) pour la caler scene par scene.
        :param projet: Nom du projet.
        :param texte: Le texte a dire, en francais.
        :param fichier: Chemin du WAV dans le projet (ex. assets/voice/l01.wav).
        :param voix: Voix de reference (defaut juliette).
        :return: Le fichier cree et sa duree en secondes (a reporter dans le storyboard).
        """
        await self._statut(__event_emitter__, "Voix off : " + fichier + "...")
        try:
            r = await self._appel("/voix", {"utilisateur": self._uid(__user__), "projet": projet, "texte": texte,
                                            "fichier": fichier, "voix": voix}, 700)
        except Exception as e:
            await self._statut(__event_emitter__, "Voix off impossible", True)
            return "Voix off impossible : " + str(e)
        await self._statut(__event_emitter__, "Voix off prete", True)
        _oublier_repetitions(self._uid(__user__), projet)
        return "Voix enregistree : " + r["fichier"] + " (" + str(r["duree_s"]) + " s, voix " + r["voix"] + ")."

    # ------------------------------------------------------------------ voir
    async def apercu_video(self, projet: str, instants: str = "", __user__: dict = None, __event_emitter__=None) -> str:
        """
        Capture des images de la composition AVANT le rendu (hyperframes snapshot) et te les montre en une
        planche. Sans instants : le jeu de revue (debut et milieu de chaque scene). Sert a verifier mise en page,
        lisibilite, debordements.
        :param projet: Nom du projet.
        :param instants: Secondes separees par des virgules (ex. "1,6.5,12"), ou vide pour la revue automatique.
        :return: L'image de la planche (tu la vois) ou l'erreur de capture.
        """
        uid = self._uid(__user__)
        args = ["snapshot", "-o", ".qa/snapshots"] + (["--at", instants.replace(" ", "")] if instants.strip() else ["--review"])
        await self._statut(__event_emitter__, "Captures de la composition...")
        try:
            r = await self._commande(uid, projet, "hyperframes", args, 700)
            if r["code_sortie"] != 0:
                await self._statut(__event_emitter__, "Capture en echec", True)
                return "Capture en echec :\n" + _resume(r, 3000)
            p = await self._appel("/planche", {"utilisateur": uid, "projet": projet, "dossier": ".qa/snapshots"})
        except Exception as e:
            return "Apercu impossible : " + str(e)
        await self._statut(__event_emitter__, "Apercu pret", True)
        if not p.get("planche_base64"):
            return "Aucune capture produite :\n" + _resume(r, 2000)
        return "data:image/png;base64," + p["planche_base64"]

    async def voir_video(self, projet: str, video: str = "", instants: str = "", __user__: dict = None,
                         __event_emitter__=None) -> str:
        """
        Te montre des images du MP4 rendu (planche de 4 images par defaut, ou aux instants demandes) : QA finale,
        a comparer au storyboard.
        :param projet: Nom du projet.
        :param video: Chemin du MP4 dans le projet (vide = le dernier rendu).
        :param instants: Secondes separees par des virgules (ex. "2,10,20,35"), vide = 10 %, 35 %, 60 %, 90 %.
        :return: L'image de la planche (tu la vois).
        """
        uid = self._uid(__user__)
        try:
            video = video or await self._dernier_rendu(uid, projet)
            if not video:
                return "Aucun rendu dans ce projet : lance rendre_video d'abord."
            t = [float(x) for x in instants.replace(" ", "").split(",") if x] if instants.strip() else []
            p = await self._appel("/images", {"utilisateur": uid, "projet": projet, "video": video, "instants": t}, 300)
        except Exception as e:
            return "Images impossibles : " + str(e)
        if not p.get("planche_base64"):
            return "Aucune image extraite de " + video + "."
        return "data:image/png;base64," + p["planche_base64"]

    async def _dernier_rendu(self, uid: str, projet: str) -> str:
        f = await self._appel("/fichiers", {"utilisateur": uid, "projet": projet})
        mp4 = [x["chemin"] for x in f["fichiers"] if x["chemin"].startswith("renders/") and x["chemin"].endswith(".mp4")]
        return sorted(mp4, key=lambda c: (len(c), c))[-1] if mp4 else ""

    # ------------------------------------------------------------------ rendu, controle, livraison
    async def rendre_video(self, projet: str, qualite: str = "delivery", joindre: bool = True, __user__: dict = None,
                           __request__=None, __chat_id__: str = None, __message_id__: str = None,
                           __metadata__: dict = None, __event_emitter__=None) -> str:
        """
        Rend la video en MP4 (hyperframes render) dans renders/<projet>-v<N>.mp4, journal a cote, controle le
        journal (cibles GSAP absentes, fichiers 404), le fichier (ffprobe) et le son (earshot), puis JOINT le MP4
        a ta reponse tout de suite si le rendu est propre : l'utilisateur le voit sans attendre la fin de ta QA.
        A lancer apres un check sans erreur. Environ 1,2 fois la duree du film.
        :param projet: Nom du projet.
        :param qualite: 'delivery' (livraison, par defaut) ou 'draft' (essai rapide, non joint).
        :param joindre: True (defaut) = joindre le MP4 des que le rendu est propre ; False = ne pas le joindre.
        :return: Le resultat du rendu, du controle, et si le MP4 a ete joint.
        """
        uid = self._uid(__user__)
        await self._statut(__event_emitter__, "Rendu en cours (environ 1,2 x la duree du film)...")
        try:
            r = await self._commande(uid, projet, "hyperframes", ["render", "--quality", qualite], self.valves.DELAI_RENDU)
        except Exception as e:
            await self._statut(__event_emitter__, "Rendu impossible", True)
            return "Rendu impossible : " + str(e)
        if r["code_sortie"] != 0:
            await self._statut(__event_emitter__, "Rendu en echec", True)
            return "RENDU EN ECHEC :\n" + _resume(r, 4000)
        await self._statut(__event_emitter__, "Rendu termine, controle...", False)
        controle = await self.controler_video(projet, "", __user__, None)
        sortie = "Rendu termine en " + str(r["duree_s"]) + " s.\n" + controle
        propre = "codec_type=video" in controle and "ERREURS DANS LE JOURNAL" not in controle
        if joindre and qualite != "draft" and propre:
            livre = await self.livrer_video(projet, "", __user__, __request__, __chat_id__, __message_id__,
                                            __metadata__, __event_emitter__)
            if livre.startswith("La video"):
                sortie += "\n\nMP4 JOINT A TA REPONSE (l'utilisateur le voit deja) : " + livre + \
                          " Ne rappelle pas livrer_video pour ce rendu. Fais ta QA (voir_video) ; si tu re-rends, le nouveau MP4 sera joint aussi."
            else:
                sortie += "\n\nMP4 NON JOINT (" + livre + ") : essaie livrer_video apres ta QA."
        elif joindre and qualite != "draft":
            sortie += "\n\nMP4 NON JOINT : corrige les erreurs ci-dessus et re-rends."
        await self._statut(__event_emitter__, "Rendu termine", True)
        return sortie

    async def controler_video(self, projet: str, video: str = "", __user__: dict = None, __event_emitter__=None) -> str:
        """
        Controle un MP4 rendu (Definition of Done) : flux et duree (ffprobe), erreurs du journal de rendu
        (« not found », 404), loudness (earshot measure : viser -16 a -14 LUFS, true peak <= -1 dBTP).
        :param projet: Nom du projet.
        :param video: Chemin du MP4 (vide = le dernier rendu).
        :return: Le rapport de controle, avec les chiffres.
        """
        uid = self._uid(__user__)
        try:
            video = video or await self._dernier_rendu(uid, projet)
            if not video:
                return "Aucun rendu a controler."
            sonde = await self._commande(uid, projet, "ffprobe", ["-v", "error", "-show_entries",
                                         "stream=codec_type,codec_name,width,height:format=duration,size", "-of", "compact=p=0", video], 120)
            journal_nom = video[:-4] + ".log"
            try:
                journal = (await self._appel("/lire", {"utilisateur": uid, "projet": projet, "chemin": journal_nom}))["contenu"]
                lignes = journal.splitlines()
                cibles = [l for l in lignes if "not found" in l.lower() and "status of 404" not in l]
                n404 = sum(1 for l in lignes if "status of 4" in l)
                # Chaque session de navigateur (calibration + un par worker) fait une requete 404 sans adresse au
                # demarrage : normal. Plus de 404 que de sessions = un fichier du projet ne charge pas.
                sessions = journal.count('"phase":"session_init"') + journal.count("Calibration session ready")
                fautes = cibles + ([l for l in lignes if "status of 4" in l] if n404 > sessions else [])
                info_404 = (str(n404) + " requete(s) 404 non bloquante(s) pour " + str(sessions) +
                            " session(s) de navigateur : celle que chaque navigateur fait au demarrage, normal.") if n404 and n404 <= sessions else ""
            except Exception:
                fautes, info_404 = None, ""
            mesure = await self._commande(uid, projet, "earshot", ["measure", video], 600)
        except Exception as e:
            return "Controle impossible : " + str(e)
        sortie = ["Video : " + video, "ffprobe : " + sonde["sortie"].strip()]
        if "codec_type=audio" not in sonde["sortie"]:
            sortie.append("ATTENTION : pas de piste audio.")
        if fautes is None:
            sortie.append("Journal de rendu introuvable (" + journal_nom + ").")
        elif fautes:
            sortie.append("ERREURS DANS LE JOURNAL (a corriger avant livraison) :\n" + "\n".join(fautes[:15]))
        else:
            sortie.append("Journal : aucune cible GSAP absente, aucun fichier du projet en 404." + (" (" + info_404 + ")" if info_404 else ""))
        sortie.append("earshot measure (mesure, pas ecoute) :\n" + (mesure["sortie"] or mesure["erreurs"])[-2500:])
        return "\n".join(sortie)

    async def livrer_video(self, projet: str, video: str = "", __user__: dict = None, __request__=None,
                           __chat_id__: str = None, __message_id__: str = None, __metadata__: dict = None,
                           __event_emitter__=None) -> str:
        """
        Joint un MP4 a ta reponse dans la conversation. rendre_video le fait deja apres un rendu propre : sers-t'en
        seulement pour renvoyer un ancien rendu ou un rendu non joint.
        :param projet: Nom du projet.
        :param video: Chemin du MP4 (vide = le dernier rendu).
        :return: Confirmation (le fichier est attache sous ta reponse).
        """
        uid = self._uid(__user__)
        meta = __metadata__ or {}
        try:
            video = video or await self._dernier_rendu(uid, projet)
            if not video:
                return "Aucun rendu a livrer."
            await self._statut(__event_emitter__, "Envoi de " + video + "...")
            octets = await self._brut(uid, projet, video)
            if __request__ is None:
                return "Livraison impossible ici (pas de contexte Open WebUI)."
            f = await _joindre(__request__, __user__, octets, video.split("/")[-1], "video/mp4",
                               __chat_id__ or meta.get("chat_id"), __message_id__ or meta.get("message_id"), __event_emitter__)
        except Exception as e:
            await self._statut(__event_emitter__, "Livraison impossible", True)
            return "Livraison impossible : " + str(e)
        await self._statut(__event_emitter__, "Video jointe", True)
        return ("La video " + video + " (" + str(round(len(octets) / 1e6, 1)) + " Mo) est jointe a ta reponse. Lien : "
                + f["url"] + ".")
