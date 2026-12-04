#!/usr/bin/env python3
"""Mesure la vitesse de génération d'un serveur OpenAI-compatible (vLLM, SGLang) sur du vrai texte.

Usage : python3 scripts/bench-vitesse.py SERVICE PORT MODELE [PASSES]
  SGLang : python3 scripts/bench-vitesse.py sglang-qwen4 8003 qwen4-35b-a3b
  vLLM   : python3 scripts/bench-vitesse.py vllm-qwen4 8002 qwen4-35b-a3b
  Inkling: python3 scripts/bench-vitesse.py vllm-inkling 8001 inkling
"""
import json
import statistics
import subprocess
import sys
import time
import urllib.request

PROMPTS = {
    "code": "Écris en Python un serveur HTTP asynchrone avec aiohttp : routes CRUD pour des tâches, "
            "validation, tests pytest et explications détaillées.",
    "prose": "Écris une longue nouvelle de science-fiction en français sur un phare au fond de l'océan, "
             "avec des dialogues et une chute.",
}


def ip_du_service(service):
    cid = subprocess.check_output(["docker", "compose", "ps", "-q", service], text=True).strip()
    if not cid:
        sys.exit(f"Service {service} non démarré.")
    fmt = "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}"
    return subprocess.check_output(["docker", "inspect", "-f", fmt, cid], text=True).split()[0]


def mesurer(url, modele, prompt, max_tokens):
    corps = json.dumps({
        "model": modele,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }).encode()
    req = urllib.request.Request(url, corps, {"Content-Type": "application/json"})
    debut = time.time()
    premier = None
    usage = None
    with urllib.request.urlopen(req) as r:
        for ligne in r:
            ligne = ligne.decode().strip()
            if not ligne.startswith("data: ") or ligne == "data: [DONE]":
                continue
            d = json.loads(ligne[6:])
            if d.get("usage"):
                usage = d["usage"]
            choix = d.get("choices")
            if choix and premier is None:
                delta = choix[0].get("delta", {})
                if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                    premier = time.time() - debut
    total = time.time() - debut
    sortie = usage["completion_tokens"]
    return premier, sortie / (total - premier)


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    service, port, modele = sys.argv[1], sys.argv[2], sys.argv[3]
    passes = int(sys.argv[4]) if len(sys.argv) > 4 else 5
    url = f"http://{ip_du_service(service)}:{port}/v1/chat/completions"

    mesurer(url, modele, "Dis bonjour.", 50)  # chauffe (compilation des kernels), non comptée
    for nom, prompt in PROMPTS.items():
        vitesses, ttfts = [], []
        for _ in range(passes):
            ttft, v = mesurer(url, modele, prompt, 1500)
            ttfts.append(ttft)
            vitesses.append(v)
            print(f"  {nom:5} {v:6.1f} tok/s  (TTFT {ttft:.2f}s)", flush=True)
        print(f"{nom:5} MOYENNE {statistics.mean(vitesses):6.1f} tok/s  "
              f"min {min(vitesses):.0f}  max {max(vitesses):.0f}  TTFT moyen {statistics.mean(ttfts):.2f}s\n")


if __name__ == "__main__":
    main()
