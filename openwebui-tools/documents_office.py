"""
title: Documents Office (Word)
author: Stack Universelle AI
version: 1.0.0
description: Cree un document Word (.docx) a partir d'un contenu Markdown (titres, listes, tableaux, gras, italique), avec les images de la conversation et leurs legendes, et le joint a la reponse pour telechargement.
requirements: python-docx, pydantic
"""

# Journal des versions
# 1.0.0 : creer_document_word. Le fichier est enregistre dans les fichiers d'Open WebUI et attache a la
#         reponse (evenement chat:message:files), comme une image generee : il reste dans la conversation.
#         Les actions d'export (bouton Word sous un message) ne sont pas appelables par le modele : cet outil
#         est la seule facon pour un agent de produire lui-meme un document Word.

import asyncio
import inspect
import io
import re
from datetime import datetime

from pydantic import BaseModel, Field

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RE_IMAGE = re.compile(r"^\s*!\[([^\]]*)\]\(\s*image\s*:\s*(-?\d+)\s*\)\s*$", re.I)
RE_INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")


# ---------------------------------------------------------------- Markdown -> Word
def _texte_riche(paragraphe, texte: str):
    """Gras (**x**), italique (*x*) et code (`x`) dans un paragraphe."""
    for morceau in RE_INLINE.split(texte):
        if not morceau:
            continue
        if morceau.startswith("**") and morceau.endswith("**") and len(morceau) > 4:
            paragraphe.add_run(morceau[2:-2]).bold = True
        elif morceau.startswith("`") and morceau.endswith("`") and len(morceau) > 2:
            r = paragraphe.add_run(morceau[1:-1])
            r.font.name = "Consolas"
        elif morceau.startswith("*") and morceau.endswith("*") and len(morceau) > 2:
            paragraphe.add_run(morceau[1:-1]).italic = True
        else:
            paragraphe.add_run(morceau)


def _cellules(ligne: str) -> list:
    return [c.strip() for c in ligne.strip().strip("|").split("|")]


def construire_docx(titre: str, contenu: str, images: list) -> tuple:
    """images : [(nom, octets)] dans l'ordre de la conversation. Renvoie (octets du .docx, nb images inserees, avertissements)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches

    doc = Document()
    if titre:
        doc.add_heading(titre, level=0)
    lignes = (contenu or "").replace("\r\n", "\n").split("\n")
    inserees, avertissements, i = 0, [], 0
    while i < len(lignes):
        ligne = lignes[i]
        brut = ligne.strip()
        m = RE_IMAGE.match(ligne)
        if m:
            legende, n = m.group(1).strip(), int(m.group(2))
            idx = n - 1 if n > 0 else len(images) + n
            if 0 <= idx < len(images):
                try:
                    doc.add_picture(io.BytesIO(images[idx][1]), width=Inches(6))
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    if legende:
                        p = doc.add_paragraph(legende, style="Caption")
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    inserees += 1
                except Exception as e:
                    avertissements.append("image " + str(n) + " illisible (" + type(e).__name__ + ")")
            else:
                avertissements.append("image " + str(n) + " absente (" + str(len(images)) + " image(s) dans la conversation)")
            i += 1
            continue
        if brut.startswith("|") and i + 1 < len(lignes) and re.match(r"^\s*\|?\s*:?-{3,}", lignes[i + 1]):
            entete = _cellules(ligne)
            corps, i = [], i + 2
            while i < len(lignes) and lignes[i].strip().startswith("|"):
                corps.append(_cellules(lignes[i]))
                i += 1
            table = doc.add_table(rows=1 + len(corps), cols=len(entete))
            table.style = "Table Grid"
            for c, t in enumerate(entete):
                cell = table.rows[0].cells[c]
                cell.text = ""
                cell.paragraphs[0].add_run(t.replace("**", "")).bold = True
            for r, rang in enumerate(corps, 1):
                for c in range(len(entete)):
                    cell = table.rows[r].cells[c]
                    cell.text = ""
                    _texte_riche(cell.paragraphs[0], rang[c] if c < len(rang) else "")
            doc.add_paragraph("")
            continue
        titre_md = re.match(r"^(#{1,6})\s+(.*)$", brut)
        if titre_md:
            doc.add_heading(titre_md.group(2).strip(), level=min(len(titre_md.group(1)), 4))
        elif re.match(r"^[-*+]\s+", brut):
            _texte_riche(doc.add_paragraph(style="List Bullet"), re.sub(r"^[-*+]\s+", "", brut))
        elif re.match(r"^\d+[.)]\s+", brut):
            _texte_riche(doc.add_paragraph(style="List Number"), re.sub(r"^\d+[.)]\s+", "", brut))
        elif brut.startswith(">"):
            _texte_riche(doc.add_paragraph(style="Quote"), brut.lstrip("> "))
        elif brut in ("---", "***", "___"):
            doc.add_paragraph("")
        elif brut:
            _texte_riche(doc.add_paragraph(), brut)
        i += 1
    sortie = io.BytesIO()
    doc.save(sortie)
    return sortie.getvalue(), inserees, avertissements


# ---------------------------------------------------------------- Open WebUI
async def _attendre(x):
    return await x if inspect.isawaitable(x) else x


def _id_fichier(f: dict):
    if f.get("id"):
        return f["id"]
    m = re.search(r"/api/v1/files/([^/]+)/content", str(f.get("url") or ""))
    return m.group(1) if m else None


async def images_de_la_conversation(chat_id: str) -> list:
    """[(nom, octets)] des images jointes ou generees dans la conversation, dans l'ordre chronologique."""
    from open_webui.models.chats import Chats
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    chat = await _attendre(Chats.get_chat_by_id(chat_id))
    if not chat:
        return []
    messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
    ordonnes = sorted(messages.values(), key=lambda m: m.get("timestamp") or 0)
    ids, vus = [], set()
    for m in ordonnes:
        for f in m.get("files") or []:
            if not isinstance(f, dict):
                continue
            type_f = f.get("type") or ""
            ct = str(f.get("content_type") or (f.get("file") or {}).get("meta", {}).get("content_type") or "")
            fid = _id_fichier(f)
            if fid and fid not in vus and (type_f == "image" or ct.startswith("image/")):
                vus.add(fid)
                ids.append(fid)
    images = []
    for fid in ids:
        modele = await _attendre(Files.get_file_by_id(fid))
        if not modele or not getattr(modele, "path", None):
            continue
        chemin = await asyncio.to_thread(Storage.get_file, modele.path)

        def lire(c=chemin):
            with open(c, "rb") as h:
                return h.read()

        images.append((getattr(modele, "filename", "") or fid, await asyncio.to_thread(lire)))
    return images


async def joindre_fichier(request, user: dict, octets: bytes, nom: str, mime: str, chat_id, message_id, emetteur) -> dict:
    """Enregistre le fichier dans Open WebUI et l'attache au message. Renvoie {id, url, name}."""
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


def _nom_fichier(titre: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", titre or "document", flags=re.U).strip().replace(" ", "-")[:60] or "document"
    return base + "-" + datetime.now().strftime("%Y%m%d-%H%M") + ".docx"


class Tools:
    class Valves(BaseModel):
        MAX_IMAGES: int = Field(default=30, description="Nombre maximal d'images lues dans la conversation")

    def __init__(self):
        self.valves = self.Valves()

    async def creer_document_word(
        self,
        titre: str,
        contenu: str,
        __request__=None,
        __user__: dict = None,
        __chat_id__: str = None,
        __message_id__: str = None,
        __metadata__: dict = None,
        __event_emitter__=None,
    ) -> str:
        """
        Cree un document Word (.docx) et le joint a la reponse pour que l'utilisateur le telecharge. A utiliser
        des que l'utilisateur demande un document Word, un .docx, un rapport ou un compte rendu « en Word ».
        Le contenu s'ecrit en Markdown : # titres, listes (- ou 1.), tableaux | a | b |, **gras**, *italique*.
        Pour inserer une image de la conversation (generee ou jointe), une ligne seule : ![legende](image:N)
        avec N = numero de l'image dans la conversation (1 = la premiere, -1 = la derniere, -2 = l'avant-derniere).

        :param titre: Le titre du document (aussi utilise pour le nom du fichier).
        :param contenu: Le corps du document en Markdown, images comprises avec ![legende](image:N).
        :return: Le nom et le lien du fichier joint, ou un message d'erreur.
        """
        meta = __metadata__ or {}
        chat_id = __chat_id__ or meta.get("chat_id")
        message_id = __message_id__ or meta.get("message_id")
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Creation du document Word...", "done": False}})
        try:
            images = []
            if RE_IMAGE.search(contenu or "") or re.search(r"\(\s*image\s*:", contenu or "", re.I):
                if not chat_id:
                    return "Impossible d'inserer des images : pas de conversation enregistree. Enleve les lignes ![...](image:N)."
                images = (await images_de_la_conversation(chat_id))[: self.valves.MAX_IMAGES]
            octets, n_images, avertissements = await asyncio.to_thread(construire_docx, titre, contenu, images)
            if __request__ is None or not __user__:
                return "Document construit mais impossible de le joindre (contexte Open WebUI absent)."
            nom = _nom_fichier(titre)
            entree = await joindre_fichier(__request__, __user__, octets, nom, MIME_DOCX, chat_id, message_id, __event_emitter__)
        except Exception as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur dans creer_document_word (" + type(e).__name__ + " : " + str(e)[:300] + "). Dis-le tel quel a l'utilisateur."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Document Word pret", "done": True}})
        reponse = ("Le document Word est joint a ta reponse (fichier « " + nom + " », " + str(n_images) + " image(s) inseree(s)). "
                   "Donne a l'utilisateur ce lien de telechargement : [" + nom + "](" + entree["url"] + ") "
                   "et resume en une ou deux phrases ce que contient le document.")
        if avertissements:
            reponse += " Signale aussi : " + " ; ".join(avertissements) + "."
        return reponse
