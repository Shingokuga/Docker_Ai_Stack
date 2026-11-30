#!/usr/bin/env python3
"""Garde-fou sur le test de demarrage (test-stack.sh) :

Le controle du backend de chat (et ceux de docling-serve / comfyui) cherche un service
parmi les lignes TAB-separated produites par parse_containers(). Historiquement, la
recherche utilisait grep avec un motif contenant un antislash-t ; en expression
reguliere de base, antislash-t designe la LETTRE t, pas une tabulation. La
correspondance etait donc impossible et le test echouait meme avec le backend de chat
parfaitement fonctionnel. C etait invisible : la CI tourne en mode --no-gpu, ou ce
controle est saute, et il n existe pas de runner GPU.

Ce test verifie que la recherche trouve bien un service dans une donnee reellement
tabulée, et qu elle ne confond pas un service avec un autre de prefixe proche.

Usage : python3 scripts/test-test-stack.py
"""

import os
import re
import subprocess
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_STACK = os.path.join(RACINE, "test-stack.sh")
TAB = chr(9)
NL = chr(10)
DQ = chr(34)

ECHECS = []


def ok(msg):
    print("OK  " + msg)


def ko(msg):
    print("KO  " + msg)
    ECHECS.append(msg)


def executer(fonction, lignes, services):
    """Execute service_present() sur des lignes tabulees et rend le resultat."""
    donnee = NL.join(lignes)
    script = "CONTAINER_DATA=" + chr(39) + donnee + chr(39) + NL
    script += fonction + NL
    script += "for s in " + " ".join(services) + "; do" + NL
    script += "  echo " + DQ + "$s=$(service_present $s)" + DQ + NL
    script += "done"
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    if res.returncode != 0:
        return None, res.stderr.strip()[:200]
    resultat = {}
    for ligne in res.stdout.strip().splitlines():
        if "=" in ligne:
            cle, val = ligne.split("=", 1)
            resultat[cle] = val
    return resultat, ""


with open(TEST_STACK, encoding="utf-8") as f:
    source = f.read()

# 1. plus aucun motif grep fragile (antislash-t) sur CONTAINER_DATA.
fragiles = []
for ligne in source.splitlines():
    if "grep" in ligne and "CONTAINER_DATA" in ligne and chr(92) + "t" in ligne:
        fragiles.append(ligne.strip())
if fragiles:
    for l in fragiles:
        ko("test-stack.sh utilise encore un motif grep avec un antislash-t : " + l)
else:
    ok("aucun motif grep fragile sur CONTAINER_DATA")

# 2. le helper existe et est utilise partout.
if "service_present()" not in source:
    ko("test-stack.sh ne definit pas le helper service_present()")
else:
    ok("helper service_present() defini")

if source.count("service_present") < 5:
    ko("service_present() est utilise moins de 5 fois : " + str(source.count("service_present")))
else:
    ok("service_present() utilise partout : " + str(source.count("service_present")) + " occurrences")

# 3. comportement reel du helper sur une donnee reellement tabulee.
fonction = re.search(r"service_present\(\) \{.*?\n\}", source, re.S)
if not fonction:
    ko("impossible d extraire la fonction service_present()")
else:
    corps = fonction.group(0)
    lignes = [
        TAB.join(["vllm", "ustack-vllm-1", "running", "healthy", "0"]),
        TAB.join(["comfyui", "comfyui", "running", "healthy", "0"]),
        TAB.join(["docling-serve", "ustack-docling-serve-1", "running", "healthy", "0"]),
        TAB.join(["llama-server", "ustack-llama-server-1", "running", "healthy", "0"]),
        TAB.join(["vllm-b12x", "ustack-vllm-b12x-1", "running", "healthy", "0"]),
    ]
    services = ["vllm", "comfyui", "docling-serve", "llama-server", "vllm-b12x", "absent-service"]
    resultat, err = executer(corps, lignes, services)
    if resultat is None:
        ko("service_present() plante : " + err)
    else:
        attendus = {
            "vllm": "1",
            "comfyui": "1",
            "docling-serve": "1",
            "llama-server": "1",
            "vllm-b12x": "1",
            "absent-service": "0",
        }
        for service, attendu in attendus.items():
            obtenu = resultat.get(service)
            if obtenu != attendu:
                ko("service_present(\"" + service + "\") = " + str(obtenu) + " (attendu " + attendu + ")")
            else:
                ok("service_present(\"" + service + "\") = " + obtenu)

    # un service absent ne doit pas etre confondu avec un service de prefixe proche
    resultat2, err2 = executer(corps, [TAB.join(["vllm-b12x", "x", "running", "healthy", "0"])], ["vllm"])
    if resultat2 is None:
        ko("service_present() plante sur le test de prefixe : " + err2)
    elif resultat2.get("vllm") != "0":
        ko("service_present(\"vllm\") a confondu vllm-b12x avec vllm")
    else:
        ok("service_present ne confond pas vllm et vllm-b12x")

# 4. le compteur TOTAL doit etre incremente dans le cas succes du backend de chat.
if "has_chat=$(service_present" in source:
    bloc = re.search(r"has_chat=\$\(service_present.*?\n\s*\}\n", source, re.S)
    if bloc and "TOTAL=$((TOTAL + 1))" not in bloc.group(0):
        ko("TOTAL n est pas incremente dans le cas succes du backend de chat")
    else:
        ok("TOTAL est incremente dans le cas succes du backend de chat")

print("")
if ECHECS:
    print("%d controle(s) en echec" % len(ECHECS))
    sys.exit(1)
print("Tous les controles du test de demarrage sont valides")