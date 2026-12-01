#!/usr/bin/env python3
"""Openverse audio for video projects: search, list, download (WAV 48 kHz), credit.

Public API, no key: https://api.openverse.org/v1/audio/
  openverse_audio.py "dark ambient pulse"                          # list the top 10 (CC0 / CC BY)
  openverse_audio.py "dark ambient pulse" --get 1,2,3 --dest audio/candidates --project .
  openverse_audio.py --id <id> --dest assets/bgm --name track --project .
Queries: 2-4 words (feel + genre or tempo, not the video's subject). Longer queries return 0 results.
Licences: --licenses cc0,by (default). Widen with by-sa or by-nc only when nothing fits, and say so.
Each download is converted to WAV 48 kHz stereo and its credit line is added to <project>/assets/CREDITS.md.
"""
import argparse, json, os, re, subprocess, sys, urllib.parse, urllib.request

API = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "studio-video/1.0"}
TIER = {"cc0": 0, "pdm": 0, "by": 0, "by-sa": 1}  # anything else (NC, ND) sorts last


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return json.load(r)


def search(query, licenses, page_size=20):
    params = {"q": query, "page_size": page_size}
    if licenses:
        params["license"] = licenses
    return get_json(API + "?" + urllib.parse.urlencode(params)).get("results", [])


def by_id(uid):
    return get_json(API + urllib.parse.quote(uid) + "/")


def dur_s(r):
    d = r.get("duration")
    return round(d / 1000, 1) if isinstance(d, (int, float)) else None


def credit(r):
    lic = (r.get("license") or "?").lower()
    ver = r.get("license_version") or ""
    name = {"cc0": "CC0", "pdm": "Public Domain Mark"}.get(lic, ("CC " + lic.upper() + " " + ver).strip())
    link = r.get("foreign_landing_url") or r.get("url") or ""
    return '"%s" by %s, %s, %s' % (r.get("title") or "?", r.get("creator") or "?", name, link)


def slug(s, n=40):
    s = re.sub(r"\.(mp3|wav|flac|ogg|aiff?|m4a)$", "", (s or "audio").strip(), flags=re.I)
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:n].strip("-") or "audio"


def download(r, dest, name, project):
    os.makedirs(dest, exist_ok=True)
    base = name or slug(r.get("title"))
    out, i = os.path.join(dest, base + ".wav"), 2
    while os.path.exists(out):
        out, i = os.path.join(dest, "%s-%d.wav" % (base, i)), i + 1
    tmp = out + ".download"
    try:
        with urllib.request.urlopen(urllib.request.Request(r["url"], headers=UA), timeout=60) as resp, open(tmp, "wb") as f:
            f.write(resp.read())
        p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", tmp, "-ar", "48000", "-ac", "2",
                            "-c:a", "pcm_s16le", out], capture_output=True, text=True)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg: " + p.stderr.strip()[:300])
    cred_dir = os.path.join(project, "assets")
    os.makedirs(cred_dir, exist_ok=True)
    cred = os.path.join(cred_dir, "CREDITS.md")
    line = "- %s: %s" % (os.path.relpath(out, project), credit(r))
    text = open(cred, encoding="utf-8").read() if os.path.exists(cred) else "# Credits\n"
    if line not in text:
        with open(cred, "w", encoding="utf-8") as f:
            f.write(text.rstrip("\n") + "\n" + line + "\n")
    return out, cred


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="?", help="2-4 words: feel + genre or tempo")
    ap.add_argument("--id", help="download this Openverse id (from a previous listing)")
    ap.add_argument("--get", help="download these list numbers, e.g. 1 or 1,2,3")
    ap.add_argument("--dest", default="assets/bgm", help="folder for the WAV files (default assets/bgm)")
    ap.add_argument("--name", help="file name without extension (single download only)")
    ap.add_argument("--project", default=".", help="project root; credits go to <project>/assets/CREDITS.md")
    ap.add_argument("--licenses", default="cc0,by", help="Openverse licence filter (default cc0,by)")
    ap.add_argument("--min-dur", type=float, default=0, help="minimum duration in seconds")
    ap.add_argument("--max-dur", type=float, default=300, help="maximum duration in seconds (default 300; 0 = no cap)")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not a.query and not a.id:
        ap.error("give a query or --id")
    try:
        if a.id:
            rows = [by_id(a.id)]
        else:
            rows = [r for r in search(a.query, a.licenses) if r.get("url")]
            if a.min_dur:
                rows = [r for r in rows if (dur_s(r) or 0) >= a.min_dur]
            if a.max_dur:
                rows = [r for r in rows if (dur_s(r) or 1e9) <= a.max_dur]
            rows.sort(key=lambda r: TIER.get((r.get("license") or "").lower(), 2))  # stable: keeps relevance
            rows = rows[: a.top]
    except Exception as e:
        print("openverse: error: %s" % e, file=sys.stderr)
        sys.exit(1)
    if not rows:
        print("openverse: 0 results: shorten the query to 2-4 words or widen --licenses", file=sys.stderr)
        sys.exit(2)
    picks = [1] if a.id else [int(x) for x in (a.get or "").split(",") if x.strip()]
    items = []
    for n, r in enumerate(rows, 1):
        it = {"n": n, "id": r.get("id"), "title": r.get("title"), "creator": r.get("creator"),
              "license": r.get("license"), "license_version": r.get("license_version"),
              "duration_s": dur_s(r), "provider": r.get("provider"), "url": r.get("url"),
              "landing": r.get("foreign_landing_url"), "credit": credit(r)}
        if n in picks:
            try:
                it["file"], it["credits_file"] = download(r, a.dest, a.name if len(picks) == 1 else None, a.project)
            except Exception as e:
                it["error"] = str(e)
        items.append(it)
    if a.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
    else:
        for it in items:
            tail = ("  -> " + it["file"]) if it.get("file") else (("  !! " + it["error"]) if it.get("error") else "")
            print("%2d. [%s] %ss  %s, %s (%s)  id=%s%s" % (it["n"], it["license"], it["duration_s"],
                  (it["title"] or "?")[:60], it["creator"], it["provider"], it["id"], tail))
    sys.exit(1 if any(it.get("error") for it in items) else 0)


if __name__ == "__main__":
    main()
