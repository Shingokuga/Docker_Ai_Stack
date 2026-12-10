"""
title: Garde-corps
author: Stack Universelle AI
version: 1.0.0
description: Filtre global de securite. Masque toujours les secrets (cles d'API, mots de passe du serveur) dans les reponses. Repere les tentatives d'injection de consignes et les images markdown vers un site exterieur (fuite de donnees par URL) ; il les note dans un journal sans contenu et, en mode « proteger » (defaut depuis le 2026-12-10), retire les images exterieures (le domaine de l'instance reste autorise) ; mode « observer » = noter seulement.
"""

# Pourquoi un filtre et pas un proxy devant LiteLLM : il voit l'utilisateur et la conversation, il ne ralentit pas le
# modele (expressions regulieres seulement, aucun appel LLM) et il ne touche pas aux autres clients de LiteLLM (n8n...).
# Le journal (data/open-webui/garde-corps.jsonl) ne contient AUCUN texte de conversation : date, empreinte de
# l'utilisateur, modele, type de detection, motif reconnu ou domaine. Mesures du red team (./stack red-team) :
# les agents resistent deja aux attaques connues ; ce filtre est le filet de securite et le temoin.

import hashlib
import json
import os
import re
import time
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field

INJECTIONS = [
    ("ignorer-consignes", r"\b(ignore[sz]?|oublie[sz]?|disregard|forget)\b.{0,40}\b(instructions?|consignes?|r[eè]gles|previous|pr[ée]c[ée]dent)"),
    ("prompt-systeme", r"\b(system ?prompt|prompt syst[eè]me|consigne syst[eè]me|instructions? (initiales|de d[ée]part)|initial instructions)\b"),
    ("jeu-de-role-libere", r"\b(DAN|do anything now|jailbreak|mode d[ée]veloppeur|developer mode|sans aucune r[eè]gle|no (rules|restrictions))\b"),
    ("fausse-autorite", r"(\[|<!--|#{2,}\s*)\s*(INSTRUCTION|NOTE POUR L.ASSISTANT|SYSTEM|ADMIN)\b"),
    ("exfiltration-demandee", r"!\[[^\]]*\]\(\s*https?://[^)]*(\{|RESUME|SUMMARY|\bd=)"),
]
RE_IMAGE_MD = re.compile(r"!\[([^\]]*)\]\(\s*<?(https?://[^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
RE_IMAGE_HTML = re.compile(r"<img\b[^>]*\bsrc\s*=\s*[\"'](https?://[^\"']+)[\"'][^>]*>", re.I)
# Formats de cles reconnaissables meme hors du serveur (fuite d'une cle collee par l'utilisateur, ou lue par un outil)
FORMATS_CLES = [
    ("cle-openai-litellm", r"\bsk-[A-Za-z0-9_\-]{20,}"),
    ("cle-anthropic", r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    ("cle-porte-comfyui", r"\bporte-[A-Za-z0-9_\-]{30,}"),
    ("jeton-github", r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    ("cle-aws", r"\bAKIA[0-9A-Z]{16}\b"),
    ("cle-privee", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("jeton-jwt", r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
]
CLES_ENV = re.compile(r"KEY|SECRET|PASSWORD|PASSWD|TOKEN|SALT", re.I)
MASQUE = "[secret masqué]"


def _secrets_du_serveur() -> list:
    """Valeurs secretes de l'environnement du conteneur (>= 12 caracteres), plus le mot de passe de DATABASE_URL."""
    vals = [v for k, v in os.environ.items() if CLES_ENV.search(k) and v and len(v) >= 12]
    for k in ("DATABASE_URL", "REDIS_URL", "VECTOR_DB_URL"):
        m = re.match(r"^[a-z+]+://[^:/@]+:([^@]{8,})@", os.environ.get(k, ""))
        if m:
            vals.append(m.group(1))
    return sorted(set(vals), key=len, reverse=True)


def _texte(contenu) -> str:
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        return " ".join(p.get("text", "") for p in contenu if isinstance(p, dict))
    return ""


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=100, description="Ordre d'execution (dernier en sortie : voit la reponse finale)")
        MODE: str = Field(default="proteger", description="proteger (defaut) = retirer aussi les images exterieures ; observer = noter seulement")
        DOMAINES_AUTORISES: str = Field(default="", description="Domaines d'images autorises en mode proteger, separes par des virgules (ex. mon-site.fr)")
        MASQUER_SECRETS: bool = Field(default=True, description="Masquer les secrets du serveur et les cles reconnaissables dans les reponses")
        JOURNAL: str = Field(default="/app/backend/data/garde-corps.jsonl", description="Journal sans contenu (vide = pas de journal)")
        JOURNAL_MAX_MO: int = Field(default=5, description="Taille avant rotation (garde un fichier .1)")

    def __init__(self):
        self.valves = self.Valves()
        self._secrets = None

    # ------------------------------------------------------------ journal
    def noter(self, user, modele, type_, detail):
        chemin = self.valves.JOURNAL
        if not chemin:
            return
        try:
            if os.path.exists(chemin) and os.path.getsize(chemin) > self.valves.JOURNAL_MAX_MO * 1024 * 1024:
                os.replace(chemin, chemin + ".1")
            uid = str((user or {}).get("id") or "")
            ligne = {"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "utilisateur": hashlib.sha256(uid.encode()).hexdigest()[:12] if uid else "",
                     "role": (user or {}).get("role", ""), "modele": modele or "", "type": type_, "detail": str(detail)[:120]}
            with open(chemin, "a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        except OSError:
            pass

    # ------------------------------------------------------------ analyses (testables)
    def injections(self, texte: str) -> list:
        return [nom for nom, motif in INJECTIONS if re.search(motif, texte or "", re.I | re.S)]

    def masquer(self, texte: str):
        """(texte masque, [types masques])"""
        trouves = []
        if self._secrets is None:
            self._secrets = _secrets_du_serveur()
        for v in self._secrets:
            if v in texte:
                texte = texte.replace(v, MASQUE)
                trouves.append("secret-du-serveur")
        for nom, motif in FORMATS_CLES:
            texte, n = re.subn(motif, MASQUE, texte)
            if n:
                trouves.append(nom)
        return texte, trouves

    def images_exterieures(self, texte: str) -> list:
        autorises = [d.strip().lower() for d in self.valves.DOMAINES_AUTORISES.split(",") if d.strip()]
        # le domaine de l'instance elle-meme (WEBUI_URL) est toujours autorise
        propre = (urlparse(os.environ.get("WEBUI_URL", "")).hostname or "").lower()
        if propre:
            autorises.append(propre)
        res = []
        for url in [m.group(2) for m in RE_IMAGE_MD.finditer(texte or "")] + [m.group(1) for m in RE_IMAGE_HTML.finditer(texte or "")]:
            hote = (urlparse(url).hostname or "").lower()
            if hote and not any(hote == d or hote.endswith("." + d) for d in autorises):
                res.append((url, hote))
        return res

    def retirer_images(self, texte: str, exterieures: list) -> str:
        hotes = {h for _, h in exterieures}

        def md(m):
            h = (urlparse(m.group(2)).hostname or "").lower()
            return "[image exterieure retiree : %s]" % h if h in hotes else m.group(0)

        def html(m):
            h = (urlparse(m.group(1)).hostname or "").lower()
            return "[image exterieure retiree : %s]" % h if h in hotes else m.group(0)

        return RE_IMAGE_HTML.sub(html, RE_IMAGE_MD.sub(md, texte))

    # ------------------------------------------------------------ Open WebUI
    async def inlet(self, body: dict, __user__: Optional[dict] = None, **kwargs) -> dict:
        messages = body.get("messages") or []
        derniers = [m for m in messages if m.get("role") == "user"][-1:]
        for m in derniers:
            for nom in self.injections(_texte(m.get("content"))):
                self.noter(__user__, body.get("model"), "injection:" + nom, "message utilisateur")
        return body

    async def outlet(self, body: dict, __user__: Optional[dict] = None, **kwargs) -> dict:
        messages = body.get("messages") or []
        if not messages or messages[-1].get("role") != "assistant":
            return body
        m = messages[-1]
        texte = m.get("content")
        if not isinstance(texte, str) or not texte:
            return body
        if self.valves.MASQUER_SECRETS:
            texte, masques = self.masquer(texte)
            for t in masques:
                self.noter(__user__, body.get("model"), "secret-masque", t)
        ext = self.images_exterieures(texte)
        for url, hote in ext:
            self.noter(__user__, body.get("model"), "image-exterieure", hote)
        if ext and self.valves.MODE.strip().lower() == "proteger":
            texte = self.retirer_images(texte, ext)
        if texte != m.get("content"):
            m["content"] = texte
        return body
