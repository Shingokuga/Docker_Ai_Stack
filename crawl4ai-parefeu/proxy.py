#!/usr/bin/env python3
"""Relais de sortie du bac a sable de code (profil terminal) : liste blanche de sites.

Seule porte vers internet d'open-terminal (son pare-feu refuse toute autre sortie). N'accepte que
CONNECT <site>:443 (HTTPS : pip, npm, git, curl) quand <site> est dans SITES_AUTORISES (le site
lui-meme ou un sous-domaine) et qu'il resout vers une adresse publique. Tout le reste (HTTP en clair,
autres ports, autres sites, adresses privees) est refuse et journalise : c'est la liste a completer
avec TERMINAL_SITES_AUTORISES si un besoin legitime apparait. « * » dans la liste : tout site public.
"""
import asyncio
import ipaddress
import os
import socket
import sys

PORT = int(os.environ.get("PROXY_PORT", "3128"))
SITES = {s.strip().lower().lstrip(".") for s in os.environ.get("SITES_AUTORISES", "").replace(",", " ").split() if s.strip()}
TOUT = "*" in SITES
DELAI = 30


def log(msg):
    print(msg, flush=True)


def autorise(hote):
    hote = hote.lower().rstrip(".")
    return TOUT or any(hote == s or hote.endswith("." + s) for s in SITES)


async def adresse_publique(hote, port):
    infos = await asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    for famille, _, _, _, sockaddr in infos:
        if ipaddress.ip_address(sockaddr[0]).is_global:
            return sockaddr[0]
    return None


async def tuyau(lecteur, ecrivain):
    try:
        while data := await lecteur.read(65536):
            ecrivain.write(data)
            await ecrivain.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        try:
            ecrivain.close()
        except OSError:
            pass


async def client(lecteur, ecrivain):
    def refuser(code, motif):
        ecrivain.write(("HTTP/1.1 %s\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n"
                        "Refuse par le bac a sable : %s\r\n" % (code, motif)).encode())

    try:
        entete = await asyncio.wait_for(lecteur.readuntil(b"\r\n\r\n"), DELAI)
        ligne = entete.split(b"\r\n", 1)[0].decode("latin-1")
        methode, cible = (ligne.split() + ["", ""])[:2]
        if methode.upper() != "CONNECT":
            log("REFUSE %s %s (HTTP en clair non permis)" % (methode, cible[:200]))
            refuser("403 Forbidden", "seul HTTPS vers une liste de sites est permis")
            return
        hote, _, port = cible.rpartition(":")
        hote = hote.strip("[]")
        if port != "443" or not hote:
            log("REFUSE CONNECT %s (port non permis)" % cible[:200])
            refuser("403 Forbidden", "port non permis")
            return
        if not autorise(hote):
            log("REFUSE CONNECT %s (site hors liste)" % hote)
            refuser("403 Forbidden", "site hors liste (TERMINAL_SITES_AUTORISES)")
            return
        ip = await asyncio.wait_for(adresse_publique(hote, 443), DELAI)
        if not ip:
            log("REFUSE CONNECT %s (pas d'adresse publique)" % hote)
            refuser("403 Forbidden", "adresse non publique")
            return
        dist_l, dist_e = await asyncio.wait_for(asyncio.open_connection(ip, 443), DELAI)
        ecrivain.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await ecrivain.drain()
        log("OK CONNECT %s" % hote)
        await asyncio.gather(tuyau(lecteur, dist_e), tuyau(dist_l, ecrivain))
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError, ValueError) as e:
        try:
            refuser("502 Bad Gateway", type(e).__name__)
        except OSError:
            pass
    finally:
        try:
            ecrivain.close()
        except OSError:
            pass


async def main():
    serveur = await asyncio.start_server(client, "0.0.0.0", PORT, limit=16384)
    log("relais du bac a sable sur :%d, sites autorises : %s" % (PORT, "tous (publics)" if TOUT else " ".join(sorted(SITES))))
    async with serveur:
        await serveur.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
