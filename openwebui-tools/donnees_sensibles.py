"""
title: Donnees sensibles
author: Stack Universelle AI
version: 1.0.0
description: Avertit l'utilisateur quand son message ou un document joint contient un IBAN, un numero de securite sociale, une carte bancaire ou des donnees de sante. Ne bloque rien, ne conserve rien.
"""

# Filtre global (inlet). Les controles sont des vrais calculs (cle IBAN modulo 97, cle du numero de securite sociale,
# Luhn des cartes), pas seulement un motif : un numero quelconque de 15 chiffres ne declenche pas l'avertissement.
# Les donnees de sante sont reperees par des mots (diagnostic, ordonnance, pathologie...) : indicatif seulement.
# Le contenu n'est ni enregistre ni transmis : seul un message d'avertissement est affiche a l'utilisateur.

import re
from typing import Optional

from pydantic import BaseModel, Field

RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
RE_NIR = re.compile(r"\b[12][ ]?\d{2}[ ]?(?:0[1-9]|1[0-2]|[2-9]\d)[ ]?(?:\d{2}|2[AB])[ ]?\d{3}[ ]?\d{3}(?:[ ]?\d{2})?\b")
RE_CARTE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
MOTS_SANTE = re.compile(
    r"\b(ordonnance|diagnostic|pathologie|compte[- ]rendu m[eé]dical|dossier m[eé]dical|arr[eê]t maladie|"
    r"traitement m[eé]dical|s[eé]ropositi|atteint d[e'u]|cancer|chimioth[eé]rapie|handicap reconnu|maladie)\b",
    re.IGNORECASE)


def iban_valide(texte: str) -> bool:
    s = re.sub(r"\s", "", texte).upper()
    if not 15 <= len(s) <= 34:
        return False
    r = s[4:] + s[:4]
    n = "".join(str(int(c, 36)) for c in r)
    return int(n) % 97 == 1


def nir_valide(texte: str) -> bool:
    s = re.sub(r"\s", "", texte).upper()
    if len(s) != 15:
        return False
    corps, cle = s[:13], s[13:]
    corps = corps.replace("2A", "19").replace("2B", "18")
    if not (corps.isdigit() and cle.isdigit()):
        return False
    return 97 - (int(corps) % 97) == int(cle)


def luhn_valide(texte: str) -> bool:
    chiffres = [int(c) for c in re.sub(r"\D", "", texte)]
    if not 13 <= len(chiffres) <= 19:
        return False
    total = 0
    for i, c in enumerate(reversed(chiffres)):
        if i % 2 == 1:
            c *= 2
            if c > 9:
                c -= 9
        total += c
    return total % 10 == 0


def detecter(texte: str) -> list:
    trouves = []
    if any(iban_valide(m.group(0)) for m in RE_IBAN.finditer(texte)):
        trouves.append("un IBAN")
    if any(nir_valide(m.group(0)) for m in RE_NIR.finditer(texte)):
        trouves.append("un numéro de sécurité sociale")
    if any(luhn_valide(m.group(0)) for m in RE_CARTE.finditer(texte)):
        trouves.append("un numéro de carte bancaire")
    if len(MOTS_SANTE.findall(texte)) >= 2:
        trouves.append("des données de santé")
    return trouves


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=-50, description="Ordre d'execution")
        ACTIF: bool = Field(default=True, description="Afficher l'avertissement")

    def __init__(self):
        self.valves = self.Valves()

    def _textes(self, body: dict) -> str:
        morceaux = []
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                c = m.get("content")
                morceaux.append(c if isinstance(c, str) else " ".join(p.get("text", "") for p in (c or []) if isinstance(p, dict)))
                break
        for f in (body.get("files") or []) + ((body.get("metadata") or {}).get("files") or []):
            data = ((f.get("file") or {}).get("data") or {}) if isinstance(f, dict) else {}
            if isinstance(data.get("content"), str):
                morceaux.append(data["content"][:200000])
        return "\n".join(morceaux)

    async def inlet(self, body: dict, __user__: Optional[dict] = None, __event_emitter__=None, **kwargs) -> dict:
        if not self.valves.ACTIF or __event_emitter__ is None:
            return body
        trouves = detecter(self._textes(body))
        if trouves:
            await __event_emitter__({"type": "notification", "data": {"type": "warning", "content":
                "Ce message contient " + ", ".join(trouves) + ". Vérifiez que vous avez le droit de l'envoyer à "
                "l'assistant ; retirez ces informations si elles ne sont pas nécessaires."}})
        return body
