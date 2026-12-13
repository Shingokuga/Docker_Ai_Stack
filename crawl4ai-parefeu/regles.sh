#!/bin/sh
# Regles de sortie appliquees dans l'espace reseau partage avec crawl4ai (et open-terminal, profil terminal). Les reponses aux requetes
# entrantes (Open WebUI -> crawl4ai:11235) restent permises (connexions etablies).
set -eu
PRIVES4="10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10 127.0.0.0/8 0.0.0.0/8 224.0.0.0/4 240.0.0.0/4"
PRIVES6="fc00::/7 fe80::/10 ::1/128 ff00::/8"
for t in iptables ip6tables; do
  $t -F OUTPUT
  $t -A OUTPUT -o lo -j ACCEPT
  $t -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
done
for r in $PRIVES4; do iptables -A OUTPUT -d "$r" -j REJECT; done
for r in $PRIVES6; do ip6tables -A OUTPUT -d "$r" -j REJECT; done
echo "pare-feu ${PAREFEU_NOM:-crawl4ai} actif : sorties vers les adresses privees refusees"
iptables -S OUTPUT
trap 'exit 0' TERM INT
while :; do sleep 3600 & wait $!; done
