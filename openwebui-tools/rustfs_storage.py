"""
title: Stockage de fichiers (S3 / RustFS)
author: Stack Universelle AI
version: 1.1.0
description: Liste les buckets et objets du stockage S3 local (avec pagination), lit et ecrit des fichiers texte. Signature SigV4 integree, sans dependance.
requirements: httpx, pydantic
"""

import datetime
import hashlib
import hmac
import urllib.parse
import xml.etree.ElementTree as ET

import httpx
from pydantic import BaseModel, Field


def _hm(cle: bytes, msg: str) -> bytes:
    return hmac.new(cle, msg.encode(), hashlib.sha256).digest()


def _signer(methode: str, url: str, region: str, acces: str, secret: str, corps: bytes = b"", chemin: str = None) -> dict:
    u = urllib.parse.urlsplit(url)
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    amz, jour = maintenant.strftime("%Y%m%dT%H%M%SZ"), maintenant.strftime("%Y%m%d")
    charge = hashlib.sha256(corps).hexdigest()
    requete = "&".join(
        urllib.parse.quote(k, safe="~") + "=" + urllib.parse.quote(v, safe="~")
        for k, v in sorted(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
    )
    entetes = {"host": u.netloc, "x-amz-content-sha256": charge, "x-amz-date": amz}
    signes = ";".join(sorted(entetes))
    canon_h = "".join(k + ":" + entetes[k] + "\n" for k in sorted(entetes))
    # URI canonique = quote UNE fois du chemin BRUT. Sans `chemin`, on retombe sur
    # u.path (deja encode) : idempotent pour les cles sans caractere special, mais
    # un chemin deja encode double-encoderait (espace -> %2520) et casserait la
    # signature. Les appelants `_s3` passent donc le chemin brut.
    canon_chemin = urllib.parse.quote(chemin if chemin is not None else (u.path or "/"), safe="/~")
    canon = "\n".join([methode, canon_chemin, requete, canon_h, signes, charge])
    portee = jour + "/" + region + "/s3/aws4_request"
    a_signer = "\n".join(["AWS4-HMAC-SHA256", amz, portee, hashlib.sha256(canon.encode()).hexdigest()])
    k = _hm(_hm(_hm(_hm(("AWS4" + secret).encode(), jour), region), "s3"), "aws4_request")
    signature = hmac.new(k, a_signer.encode(), hashlib.sha256).hexdigest()
    return {
        "x-amz-date": amz,
        "x-amz-content-sha256": charge,
        "Authorization": "AWS4-HMAC-SHA256 Credential=" + acces + "/" + portee + ", SignedHeaders=" + signes + ", Signature=" + signature,
    }


def _balise(el) -> str:
    return el.tag.split("}")[-1]


class Tools:
    class Valves(BaseModel):
        ENDPOINT: str = Field(default="http://s3:9000", description="URL interne de l'API S3 (RustFS)")
        ACCESS_KEY: str = Field(default="", description="Identifiant S3 (S3_ROOT_USER)")
        SECRET_KEY: str = Field(default="", description="Mot de passe S3 (S3_ROOT_PASSWORD)", json_schema_extra={"input": {"type": "password"}})
        REGION: str = Field(default="us-east-1", description="Region S3")
        MAX_LECTURE: int = Field(default=20000, description="Taille maximale lue d'un objet texte (octets)")
        TIMEOUT: float = Field(default=30.0, description="Delai maximal d'une requete (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _s3(self, methode: str, chemin: str, params: dict = None, corps: bytes = b""):
        url = self.valves.ENDPOINT.rstrip("/") + urllib.parse.quote(chemin, safe="/~")
        if params:
            url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        h = _signer(methode, url, self.valves.REGION, self.valves.ACCESS_KEY, self.valves.SECRET_KEY, corps, chemin=chemin)
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            r = await c.request(methode, url, headers=h, content=corps or None)
        r.raise_for_status()
        return r

    def _cle(self):
        if self.valves.ACCESS_KEY and self.valves.SECRET_KEY:
            return None
        return "Configuration manquante : renseigne ACCESS_KEY et SECRET_KEY dans les Valves de l'outil Stockage."

    async def lister_buckets(self, __event_emitter__=None) -> str:
        """
        Liste les buckets (espaces de stockage) disponibles sur le stockage S3 local.

        :return: Les noms des buckets, ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            r = await self._s3("GET", "/")
            noms = [e.text for e in ET.fromstring(r.text).iter() if _balise(e) == "Name"]
        except (httpx.HTTPError, ET.ParseError) as e:
            return "Erreur S3 : " + str(e)
        return "\n".join("- " + n for n in noms) or "Aucun bucket."

    async def lister_objets(self, bucket: str, prefixe: str = "", limite: int = 50, continuation: str = "", __event_emitter__=None) -> str:
        """
        Liste les fichiers d'un bucket, avec leur taille.

        :param bucket: Le nom du bucket.
        :param prefixe: Ne montre que les objets dont le nom commence par ce prefixe (dossier).
        :param limite: Nombre maximal d'objets a afficher (1 a 1000).
        :param continuation: token renvoye par un appel precedent pour afficher la page suivante (laisser vide au debut).
        :return: Une ligne par objet (cle, taille), ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            params = {"list-type": "2", "prefix": prefixe, "max-keys": str(max(1, min(int(limite), 1000)))}
            if continuation:
                params["continuation-token"] = continuation
            r = await self._s3("GET", "/" + bucket, params)
            racine = ET.fromstring(r.text)
        except httpx.HTTPStatusError as e:
            return "Bucket '" + bucket + "' introuvable." if e.response.status_code == 404 else "Erreur S3 : " + str(e)
        except (httpx.HTTPError, ET.ParseError) as e:
            return "Erreur S3 : " + str(e)
        lignes = []
        for c in [x for x in racine if _balise(x) == "Contents"]:
            d = {_balise(x): x.text for x in c}
            lignes.append("- " + str(d.get("Key")) + " (" + str(d.get("Size")) + " octets)")
        champs = {_balise(x): x.text for x in racine}
        tronque = (champs.get("IsTruncated") or "").lower() == "true"
        token = champs.get("NextContinuationToken") or ""
        if tronque and token:
            lignes.append("")
            lignes.append("[Liste tronquee : d'autres objets existent. Reprenez avec prefixe pour cibler un dossier, "
                          "limite plus grand, ou continuation=\"" + token + "\" pour la page suivante.]")
        elif tronque:
            lignes.append("")
            lignes.append("[Liste tronquee : d'autres objets existent. Precisez prefixe ou augmentez limite.]")
        return "\n".join(lignes) or "Aucun objet."

    async def lire_texte(self, bucket: str, cle: str, __event_emitter__=None) -> str:
        """
        Lit le contenu d'un fichier texte du stockage (txt, md, json, csv...). Ne convient pas aux fichiers binaires.

        :param bucket: Le nom du bucket.
        :param cle: Le chemin complet du fichier dans le bucket.
        :return: Le debut du contenu du fichier, ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            r = await self._s3("GET", "/" + bucket + "/" + cle)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return ("Fichier introuvable : " + bucket + "/" + cle + " (verifiez l'orthographe exacte de la cle, "
                        "sans espace ni caractere en trop ; une cle doit etre reprise telle quelle de lister_objets).")
            return "Erreur S3 : " + str(e)
        except httpx.HTTPError as e:
            return "Erreur S3 : " + str(e)
        try:
            texte = r.content[: self.valves.MAX_LECTURE].decode("utf-8")
        except UnicodeDecodeError:
            return "Ce fichier n'est pas du texte (binaire) : lecture impossible."
        return texte + ("\n[... tronque]" if len(r.content) > self.valves.MAX_LECTURE else "")

    async def ecrire_texte(self, bucket: str, cle: str, contenu: str, __event_emitter__=None) -> str:
        """
        Cree ou remplace un fichier texte dans le stockage. A utiliser uniquement sur demande explicite :
        un fichier existant au meme chemin est ecrase.

        :param bucket: Le nom du bucket (doit exister).
        :param cle: Le chemin du fichier a creer.
        :param contenu: Le texte a ecrire.
        :return: Une confirmation ou un message d'erreur.
        """
        if self._cle():
            return self._cle()
        try:
            await self._s3("PUT", "/" + bucket + "/" + cle, corps=contenu.encode("utf-8"))
        except httpx.HTTPStatusError as e:
            return "Bucket '" + bucket + "' introuvable." if e.response.status_code == 404 else "Echec de l'ecriture : " + str(e)
        except httpx.HTTPError as e:
            return "Erreur S3 : " + str(e)
        return "Fichier ecrit : " + bucket + "/" + cle + " (" + str(len(contenu.encode("utf-8"))) + " octets)."
