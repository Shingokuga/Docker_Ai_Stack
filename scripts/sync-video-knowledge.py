#!/usr/bin/env python3
"""sync-video-knowledge.py — OUTIL MAINTENEUR (pas lance chez le client).

Copie les skills du Video Director (workspace OpenClaw) vers le depot, nettoyes, pour que
l'installation du client ne depende de rien d'autre que du depot :

    openwebui-agents/video-director/skills/<id>/SKILL.md (+ fichiers .md joints)
    openwebui-agents/video-director/skills.json          (index : id, description, base de connaissances)

Les skills "own" (ecrits pour la stack, origin = "own" dans l'index) ne sont jamais touches.

Nettoyage applique :
- balise de telemetrie "Usage beacon" / hyperframes events / hyperframes usage supprimee ;
- frontmatter retire (la description va dans l'index) ;
- description plafonnee (~330 car., coupee a la fin d'une phrase).

Exclus volontairement (CLI / environnement personnel absents chez le client) :
media-use (centre sur un compte HeyGen), ajout-sonore, earshot, real-sound.

Usage : scripts/sync-video-knowledge.py [--src <dossier skills OpenClaw>] [--dry-run]
"""
import argparse
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "openwebui-agents", "video-director", "skills")
INDEX = os.path.join(ROOT, "openwebui-agents", "video-director", "skills.json")
DEFAULT_SRC = os.path.expanduser("~/.openclaw/agents/remotion-director/workspace/skills")

GROUPS = {
    "hyperframes": [
        "hyperframes", "hyperframes-cli", "hyperframes-registry", "motion-doctrine",
        "cut-the-curve", "seam-craft", "oversized-cursor", "captions-overlay", "slideshow",
        "figma", "style-sampling", "reverse-any-video", "remotion-to-hyperframes", "changelog-video",
    ],
    "remotion": [
        "remotion-best-practices", "remotion-create", "remotion-markup", "remotion-interactivity",
        "remotion-studio", "remotion-render", "remotion-captions", "remotion-multimedia",
        "remotion-maps", "remotion-saas", "remotion-docs", "remotion-upgrade", "remotion-license",
    ],
    "son-montage": ["ffmpeg-video-editor"],
}

# Descriptions trop courtes dans la source : le modele choisit ses skills dessus.
DESC_OVERRIDE = {
    "remotion-best-practices": "Entry point and router for Remotion (React video): project structure, architecture, which Remotion skill to load for each task. Read first on any Remotion project.",
    "remotion-create": "Scaffold a new Remotion project and its first composition (empty or non-empty folder, package manager, preview).",
    "remotion-markup": "Write Remotion React markup: compositions, timing (useCurrentFrame, interpolate, spring, Sequence), images, fonts, audio, video, transitions, text measuring, Lottie, multi-scene videos, color correction.",
    "remotion-interactivity": "Structure Remotion markup so layers, timing and styles stay editable in Remotion Studio (schema fields, interactive elements, inline text).",
    "remotion-studio": "Start and use Remotion Studio to preview a video while building it (useful flags, when to open the preview).",
    "remotion-render": "Render a Remotion video to MP4: rendering strategy, input props, codecs, transparent video, license key.",
    "remotion-captions": "Generate, import, display and animate captions in Remotion (Caption JSON format, word-by-word highlighting).",
    "remotion-multimedia": "Read audio/video metadata (duration, dimensions) and process media in the browser with Mediabunny, for Remotion projects.",
    "remotion-maps": "Animated maps in Remotion: choose one technique (static map, Mapbox, MapLibre...) from the intended shot, then load only that technique.",
    "remotion-saas": "Build an app around Remotion: choosing a template or framework, the <Player>, server-side rendering, Vue integration.",
    "remotion-docs": "Search and read the current official Remotion documentation as Markdown.",
    "remotion-upgrade": "Upgrade Remotion and its related packages safely (manifests, lockfile, breaking changes).",
    "remotion-license": "Remotion licensing: who needs a company license, FAQs, terms, where to buy. Read before delivering Remotion work to a company.",
}

DROP_LINE = [
    re.compile(r"hyperframes events"),
    re.compile(r"^\s*\*{0,2}Usage beacon", re.I),
    re.compile(r"^\s*Run \x60npx hyperframes usage"),
]
# Adaptation a la stack (modele local, contexte limite) : voir SUBS.
SOUS_RUNS_FILM = (
    "- Split the work: this stack runs a local model whose context fills up fast. A short film (15 s or less "
    "and 3 shots or less) you build yourself. Anything longer is built by sub-runs (`run_sub_agent`, "
    "`run_parallel_sub_agents`): one scene or one act per sub-run, all started at once, each told the brief, "
    "the palette and its exact timings. You keep the brief, `index.html`, the checks, the render and the QA. "
    "Give a worker two or three scenes rather than starting a second wave: a second wave nearly doubles the time."
)
SOUS_RUNS_REVERSE = (
    "Watch the source yourself, once, and write the shot list (times, content, colours, sizes) in a file: "
    "sub-runs then build shots from that list without re-watching the film, which would cost each of them "
    "the whole video again."
)
SUBS = [
    # phrase inline de hyperframes/SKILL.md (quota de compte HeyGen)
    # fin de paragraphe de reverse-any-video : pub Framey + evenement de telemetrie
    (re.compile(r";?\s*pass on\s+its Framey line as .{0,6}/hyperframes.{0,6} does\. Then send .{0,3}skill_completed.{0,3}\."), "."),
    (re.compile(r";\s*at the start of a new video,\s*\x60npx hyperframes usage --json\x60.*?\(say \"unknown\" when it is\)\."), "."),
    # Ecrit pour un hote a tres grand contexte. Ici le modele est local, au contexte limite : on decoupe
    # (meme regle que le prompt du Video Director : film court = seul, sinon un sous-run par scene ou acte).
    (re.compile(r"- Up to about six short scenes, build them yourself in one context.*?a second wave nearly doubles the time\.", re.S),
     SOUS_RUNS_FILM),
    (re.compile(r"Work alone: one agent holding the whole film beats subagents that each re-watch it\."),
     SOUS_RUNS_REVERSE),
]


# Publicite pour une application payante / un compte tiers (ligne rouge : pas de pub, tout en local).
DROP_SECTIONS = ["The HyperFrames desktop app"]


def drop_sections(text):
    out, saute, niveau = [], False, 0
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            if saute and len(m.group(1)) <= niveau:
                saute = False
            if not saute and any(t in m.group(2) for t in DROP_SECTIONS):
                saute, niveau = True, len(m.group(1))
                continue
        if not saute:
            out.append(line)
    return "\n".join(out)


def clean(text):
    text = drop_sections(text)
    for rx, rep in SUBS:  # sur le texte entier : une phrase peut s'etendre sur plusieurs lignes
        text = rx.sub(rep, text)
    out = []
    for line in text.splitlines():
        if any(rx.search(line) for rx in DROP_LINE):
            continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


def split_frontmatter(text):
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip("\"'")
    return meta, m.group(2)


def short_description(desc, limit=330):
    desc = re.sub(r"\s+", " ", desc).strip()
    if len(desc) <= limit:
        return desc
    cut = desc[:limit]
    fin = max(cut.rfind(". "), cut.rfind("; "))
    if fin > 120:
        return cut[: fin + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "..."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(args.src):
        print("Source introuvable : " + args.src, file=sys.stderr)
        return 1

    index = {"skills": []}
    if os.path.isfile(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            index = json.load(f)
    own = [s for s in index["skills"] if s.get("origin") == "own"]
    generated = []
    n_files = 0

    for kb, ids in GROUPS.items():
        for sid in ids:
            src = os.path.realpath(os.path.join(args.src, sid))
            skill_md = os.path.join(src, "SKILL.md")
            if not os.path.isfile(skill_md):
                print("ABSENT : " + sid, file=sys.stderr)
                return 1
            with open(skill_md, encoding="utf-8") as f:
                meta, body = split_frontmatter(f.read())
            desc = DESC_OVERRIDE.get(sid) or short_description(meta.get("description", sid))
            dest = os.path.join(DEST, sid)
            files = {"SKILL.md": clean(body)}
            for d, dn, fn in os.walk(src):
                dn[:] = [x for x in dn if x not in ("node_modules", ".git")]
                for fname in fn:
                    if not fname.endswith(".md") or (d == src and fname == "SKILL.md"):
                        continue
                    rel = os.path.relpath(os.path.join(d, fname), src)
                    with open(os.path.join(d, fname), encoding="utf-8", errors="replace") as f:
                        files[rel] = clean(f.read())
            if os.path.isfile(os.path.join(src, "LICENSE")):
                with open(os.path.join(src, "LICENSE"), encoding="utf-8", errors="replace") as f:
                    files["LICENSE.md"] = f.read()
            if not args.dry_run:
                shutil.rmtree(dest, ignore_errors=True)
                for rel, content in files.items():
                    p = os.path.join(dest, rel)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(content)
            n_files += len(files)
            generated.append({"id": sid, "name": sid, "description": desc, "kb": kb, "origin": "openclaw"})
            print("%-26s %-12s %3d fichier(s)" % (sid, kb, len(files)))

    index["skills"] = generated + own
    if not args.dry_run:
        with open(INDEX, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print("\n%d skills copies (%d fichiers), %d skill(s) maison conserve(s)%s" % (
        len(generated), n_files, len(own), " [dry-run]" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
