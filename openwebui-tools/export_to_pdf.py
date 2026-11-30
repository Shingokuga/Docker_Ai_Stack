"""openwebui-pdf-export: vector PDF export for Open WebUI notes and chats.

The browser sends only the kind (note/chat), the ID and the user's token.
The service fetches the note or chat from Open WebUI with exactly that token
(so Open WebUI enforces permissions), builds HTML and renders it to PDF with
WeasyPrint and the selected stylesheet.
"""

import html
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import quote, unquote, urlparse
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response
from markdown_it import MarkdownIt
from pydantic import BaseModel
from weasyprint import CSS, HTML
from weasyprint.text.fonts import FontConfiguration
from weasyprint.urls import URLFetcher

VERSION = "1.1.0"

OWUI_URL = os.environ.get("OPENWEBUI_URL", "http://open-webui:8080").rstrip("/")
OWUI_PUBLIC_URL = os.environ.get("OPENWEBUI_PUBLIC_URL", "").rstrip("/")
STYLE_DIR = Path(os.environ.get("STYLE_DIR", "/app/styles")).resolve()
CLIENT_SCRIPT = Path(os.environ.get("CLIENT_SCRIPT", Path(__file__).with_name("pdf-export.js")))
PDF_LANG = os.environ.get("PDF_LANG", "en")
TZ = ZoneInfo(os.environ.get("TZ", "UTC"))
ALLOW_EXTERNAL_IMAGES = os.environ.get("ALLOW_EXTERNAL_IMAGES", "false").lower() == "true"

TEXTS = {
    "en": {
        "updated": "Updated {date}",
        "chat_from": "Chat from {date}",
        "user": "User",
        "assistant": "Assistant",
        "default_style": "Default",
        "untitled_note": "Note",
        "untitled_chat": "Chat",
        "date": "%Y-%m-%d",
        "datetime": "%Y-%m-%d %H:%M",
    },
    "de": {
        "updated": "Stand: {date}",
        "chat_from": "Chat vom {date}",
        "user": "Nutzer",
        "assistant": "Assistent",
        "default_style": "Standard",
        "untitled_note": "Notiz",
        "untitled_chat": "Chat",
        "date": "%d.%m.%Y",
        "datetime": "%d.%m.%Y, %H:%M",
    },
}
T = TEXTS.get(PDF_LANG.split("-")[0].lower(), TEXTS["en"])
CHAT_USER_LABEL = os.environ.get("CHAT_USER_LABEL") or T["user"]
CHAT_ASSISTANT_LABEL = os.environ.get("CHAT_ASSISTANT_LABEL") or T["assistant"]

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
Kind = Literal["note", "chat"]

log = logging.getLogger("pdf-export")
logging.basicConfig(level=logging.INFO)
# WeasyPrint logs every layout step at INFO; keep warnings (e.g. missing images) only.
logging.getLogger("weasyprint.progress").setLevel(logging.WARNING)
app = FastAPI(title="openwebui-pdf-export", version=VERSION, docs_url=None, redoc_url=None)

# CommonMark + tables copes well with typical LLM Markdown (lists without a
# blank line before them, 2-space indentation). Raw HTML is shown as text.
MD = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
# User messages: every line break counts, as in the chat window.
MD_USER = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"])


class RenderRequest(BaseModel):
    kind: Kind = "note"
    id: str
    style: str | None = None


# --------------------------------------------------------------------------
# Loading images and fonts
# --------------------------------------------------------------------------
class Fetcher(URLFetcher):
    """Loads only what is safe: data: URLs, files inside STYLE_DIR (fonts,
    logos), resources from Open WebUI (with the user's token) and, only if
    allowed, external images. Everything else is skipped."""

    def __init__(self, auth: str, **kwargs):
        super().__init__(timeout=15, **kwargs)
        self._auth = auth

    def fetch(self, url, headers=None):
        if url.startswith("data:"):
            return super().fetch(url, headers)
        if url.startswith("file:"):
            path = Path(unquote(urlparse(url).path)).resolve()
            if path.is_relative_to(STYLE_DIR):
                return super().fetch(url, headers)
            raise ValueError(f"file outside STYLE_DIR: {url}")
        if url.startswith(OWUI_URL + "/"):
            return super().fetch(url, {**(headers or {}), "Authorization": self._auth})
        if ALLOW_EXTERNAL_IMAGES and url.startswith(("http://", "https://")):
            return super().fetch(url, headers)
        raise ValueError(f"blocked URL: {url}")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def to_seconds(ts) -> int | None:
    if not ts:
        return None
    try:
        ts = int(float(ts))
    except (TypeError, ValueError):
        return None
    # Notes use nanoseconds, chats use seconds.
    while ts > 1e11:
        ts //= 1000
    return ts


def fmt_date(ts, with_time=False) -> str:
    s = to_seconds(ts)
    if s is None:
        return ""
    return datetime.fromtimestamp(s, TZ).strftime(T["datetime"] if with_time else T["date"])


def internal_urls(body: str) -> str:
    """Point absolute public URLs at the internal Open WebUI host."""
    if OWUI_PUBLIC_URL:
        body = body.replace(OWUI_PUBLIC_URL + "/", OWUI_URL + "/")
    return body


def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def page_shell(kind: str, title: str, meta: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{esc(PDF_LANG)}">
<head>
  <meta charset="utf-8">
  <title>{esc(title)}</title>
  <meta name="generator" content="openwebui-pdf-export {VERSION}">
</head>
<body class="export-{kind}">
  <header class="doc-header">
    <h1 class="doc-title">{esc(title)}</h1>
    <p class="doc-meta">{meta}</p>
  </header>
  {body}
</body>
</html>"""


# --------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------
def note_content_html(content: dict | None) -> str:
    content = content or {}
    if content.get("html"):
        return content["html"]
    return MD.render(content.get("md") or "")


def ordered_pages(note: dict) -> list[tuple[dict, str]]:
    """Sub-pages in tab-bar order, with their path as title
    (mirrors tabRows() in the Open WebUI frontend)."""
    data = note.get("data") or {}
    pages = data.get("pages") or [
        {"id": "main", "title": note.get("title", ""), "content": data.get("content")}
    ]
    for p in pages:
        if p.get("id") == "main" and p.get("inherit_note_title") is not False:
            p["title"] = note.get("title", "")
    children: dict = {}
    for p in pages:
        children.setdefault(p.get("parent_id"), []).append(p)
    rows, stack = [], [(p, p.get("title", "")) for p in reversed(children.get(None, []))]
    seen = set()
    while stack:
        page, path = stack.pop()
        if page["id"] in seen:
            continue
        seen.add(page["id"])
        rows.append((page, path))
        for child in reversed(children.get(page["id"], [])):
            stack.append((child, f"{path} / {child.get('title', '')}"))
    return rows


def note_fix_images(body: str, files: list) -> str:
    # Images embedded by the editor as data://<file-id>
    by_id = {f.get("id"): f.get("url", "") for f in files or [] if isinstance(f, dict)}
    return re.sub(
        r'src="data://([^"]+)"',
        lambda m: f'src="{esc(by_id.get(m.group(1), ""))}"',
        body,
    )


def build_note_html(note: dict) -> tuple[str, str]:
    data = note.get("data") or {}
    rows = ordered_pages(note)
    multi = len(rows) > 1
    sections = []
    for page, path in rows:
        # The main page already carries the large document title.
        show = multi and page.get("id") != "main"
        heading = f'<h2 class="page-title">{esc(path)}</h2>' if show else ""
        body = note_content_html(page.get("content"))
        body = note_fix_images(body, page.get("files") or data.get("files"))
        sections.append(f'<section class="note-page">{heading}{internal_urls(body)}</section>')

    title = note.get("title") or T["untitled_note"]
    meta = esc(T["updated"].format(date=fmt_date(note.get("updated_at"))))
    return title, page_shell("note", title, meta, "".join(sections))


# --------------------------------------------------------------------------
# Chats
# --------------------------------------------------------------------------
DETAILS_RE = re.compile(r"<details\b[^<>]*>(?:(?!<details\b).)*?</details>", re.S | re.I)
BR_RE = re.compile(r"&lt;br\s*/?&gt;", re.I)


def chat_messages(chat: dict) -> list[dict]:
    """The visible conversation: from the current branch back to the first
    message (mirrors createMessagesList() in the frontend)."""
    c = chat.get("chat") or {}
    history = c.get("history") or {}
    msgs = history.get("messages") or {}
    if not isinstance(msgs, dict):
        msgs = {}
    current = history.get("currentId") or chat.get("current_message_id") or c.get("currentId")
    out, seen = [], set()
    while current and current in msgs and current not in seen:
        seen.add(current)
        out.append(msgs[current])
        current = msgs[current].get("parentId")
    if out:
        return list(reversed(out))
    return [m for m in c.get("messages") or [] if isinstance(m, dict)]


def message_text(m: dict) -> str:
    output = m.get("output")
    if isinstance(output, list):
        parts = []
        for item in output:
            if isinstance(item, dict) and item.get("type") == "message":
                parts.append("".join(
                    str(p.get("text") or "") for p in item.get("content") or [] if isinstance(p, dict)
                ))
        text = "\n".join(p for p in parts if p.strip())
        if text.strip():
            return text
    content = m.get("content") or ""
    if isinstance(content, list):  # OpenAI format with text and image parts
        content = "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
    return str(content)


def render_message_markdown(text: str, user: bool = False) -> str:
    # Reasoning, tool calls etc. are stored as <details> blocks: leave them out.
    previous = None
    while previous != text:
        previous, text = text, DETAILS_RE.sub("", text)
    rendered = (MD_USER if user else MD).render(text.strip())
    return BR_RE.sub("<br>", rendered)  # <br> inside tables is common in LLM answers


def message_files_html(m: dict) -> str:
    images, others = [], []
    for f in m.get("files") or []:
        if not isinstance(f, dict):
            continue
        url = f.get("url") or ""
        is_image = f.get("type") == "image" or str(f.get("content_type", "")).startswith("image/")
        if is_image and url:
            images.append(f'<img class="message-image" src="{esc(url)}" alt="">')
        else:
            name = f.get("name") or (f.get("file") or {}).get("filename") or "file"
            others.append(f'<span class="message-file">{esc(name)}</span>')
    out = ""
    if others:
        out += f'<div class="message-files">{"".join(others)}</div>'
    if images:
        out += f'<div class="message-images">{"".join(images)}</div>'
    return out


def build_chat_html(chat: dict) -> tuple[str, str]:
    articles, models = [], []
    for m in chat_messages(chat):
        role = m.get("role")
        if role not in ("user", "assistant"):
            continue
        if role == "assistant":
            label = m.get("modelName") or m.get("model") or CHAT_ASSISTANT_LABEL
            if label not in models:
                models.append(label)
        else:
            label = CHAT_USER_LABEL
        when = fmt_date(m.get("timestamp"), with_time=True)
        body = render_message_markdown(message_text(m), user=role == "user")
        articles.append(
            f'<article class="message message-{role}">'
            f'<div class="message-head"><span class="message-role">{esc(label)}</span>'
            f'<span class="message-time">{esc(when)}</span></div>'
            f"{message_files_html(m)}"
            f'<div class="message-content">{internal_urls(body)}</div>'
            f"</article>"
        )

    title = chat.get("title") or T["untitled_chat"]
    meta = esc(T["chat_from"].format(date=fmt_date(chat.get("created_at"))))
    if models:
        meta += " · " + esc(", ".join(models))
    return title, page_shell("chat", title, meta, "".join(articles))


# --------------------------------------------------------------------------
# Styles
# --------------------------------------------------------------------------
STYLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
STYLE_NAME_RE = re.compile(r"/\*\s*@name:\s*(.+?)\s*\*/")
STYLE_FOR_RE = re.compile(r"/\*\s*@for:\s*(.+?)\s*\*/")


def style_header(path: Path) -> tuple[str | None, set[str]]:
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:1000]
    except OSError:
        return None, {"note", "chat"}
    name = STYLE_NAME_RE.search(head)
    scope = STYLE_FOR_RE.search(head)
    kinds = {"note", "chat"}
    if scope:
        words = {w.strip().lower().rstrip("s") for w in re.split(r"[,\s]+", scope.group(1)) if w.strip()}
        kinds = (words & {"note", "chat"}) or kinds
    return (name.group(1) if name else None), kinds


def list_styles(kind: str) -> list[dict]:
    """Default for notes: styles/print.css. Default for chats: styles/chat.css
    if present, else print.css. More styles: styles/themes/<id>.css, limited
    with /* @for: notes */ or /* @for: chats */. Files starting with _ are
    building blocks and are not listed. Re-read on every call."""
    styles = []
    default = STYLE_DIR / ("chat.css" if kind == "chat" else "print.css")
    if not default.exists():
        default = STYLE_DIR / "print.css"
    if default.exists():
        name, _ = style_header(default)
        styles.append({"id": "default", "name": name or T["default_style"], "file": default})
    themes = STYLE_DIR / "themes"
    if themes.is_dir():
        for f in sorted(themes.glob("*.css")):
            sid = f.stem.lower()
            if sid == "default" or not STYLE_ID_RE.match(sid):
                continue
            name, kinds = style_header(f)
            if kind in kinds:
                styles.append({"id": sid, "name": name or sid.capitalize(), "file": f})
    return styles


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"ok": True, "version": VERSION}


@app.get("/pdf-export.js")
def client_script():
    """The browser part. Open WebUI loads it through a small stub in its
    /static/loader.js, so updates arrive with the image."""
    return FileResponse(
        CLIENT_SCRIPT,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/styles")
def styles(kind: Kind = Query("note")):
    return [
        {"id": s["id"], "name": s["name"], "default": i == 0}
        for i, s in enumerate(list_styles(kind))
    ]


def safe_filename(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "export").strip()
    return (name or "export")[:150] + ".pdf"


@app.post("/render")
def render(req: RenderRequest, authorization: str = Header(default="")):
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing token")
    if not ID_RE.match(req.id):
        raise HTTPException(400, "invalid id")

    path = "notes" if req.kind == "note" else "chats"
    try:
        r = httpx.get(
            f"{OWUI_URL}/api/v1/{path}/{req.id}",
            headers={"Authorization": authorization, "Accept": "application/json"},
            timeout=15,
        )
    except httpx.HTTPError as e:
        log.error("Open WebUI not reachable: %s", e)
        raise HTTPException(502, "Open WebUI not reachable")
    if r.status_code != 200:
        raise HTTPException(r.status_code, "content not available")
    data = r.json()
    if not isinstance(data, dict):
        raise HTTPException(404, "content not available")

    title, document = build_note_html(data) if req.kind == "note" else build_chat_html(data)

    fetcher = Fetcher(authorization)
    # Requested style, otherwise the default. Unknown styles are not an error.
    available = list_styles(req.kind)
    style = next((s for s in available if s["id"] == req.style), None) or (
        available[0] if available else None
    )
    # Without a shared FontConfiguration WeasyPrint ignores @font-face in
    # external stylesheets, so custom fonts would silently not load.
    font_config = FontConfiguration()
    stylesheets = (
        [CSS(filename=str(style["file"]), url_fetcher=fetcher, font_config=font_config)]
        if style else []
    )
    pdf = HTML(string=document, base_url=OWUI_URL + "/", url_fetcher=fetcher).write_pdf(
        stylesheets=stylesheets, font_config=font_config, presentational_hints=True
    )

    log.info(
        "PDF created: %s=%s, style=%s, %d bytes",
        req.kind, req.id, style["file"].name if style else "-", len(pdf),
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_filename(title))}",
            "Cache-Control": "no-store",
        },
    )
