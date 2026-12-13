#!/bin/sh
# Regles de sortie appliquees dans l'espace reseau partage avec crawl4ai (et open-terminal, profil terminal). Les reponses aux requetes
# entrantes (Open WebUI -> crawl4ai:11235) restent permises (connexions etablies).
# PAREFEU_RELAIS_PORT (open-terminal) : en plus, AUCUNE sortie directe vers internet ; seul le relais (proxy.py,
# compte « relais », dans ce conteneur, joint par 127.0.0.1) sort, et seulement vers la liste SITES_AUTORISES.
set -eu
PRIVES4="10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10 127.0.0.0/8 0.0.0.0/8 224.0.0.0/4 240.0.0.0/4"
PRIVES6="fc00::/7 fe80::/10 ::1/128 ff00::/8"
RELAIS="${PAREFEU_RELAIS_PORT:-}"
for t in iptables ip6tables; do
  $t -F OUTPUT
  $t -A OUTPUT -o lo -j ACCEPT
  $t -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
done
for r in $PRIVES4; do iptables -A OUTPUT -d "$r" -j REJECT; done
for r in $PRIVES6; do ip6tables -A OUTPUT -d "$r" -j REJECT; done
if [ -n "$RELAIS" ]; then
  # le relais seul sort (adresses publiques, les privees sont refusees juste au-dessus) ; tout le reste est refuse
  uid=$(id -u relais)
  for t in iptables ip6tables; do
    $t -A OUTPUT -m owner --uid-owner "$uid" -j ACCEPT
    $t -A OUTPUT -j REJECT
  done
  echo "pare-feu ${PAREFEU_NOM:-crawl4ai} actif : rien de prive, internet seulement par le relais (liste de sites)"
else
  echo "pare-feu ${PAREFEU_NOM:-crawl4ai} actif : sorties vers les adresses privees refusees"
fi
iptables -S OUTPUT
if [ -n "$RELAIS" ]; then
  # Relais relance sur place s'il s'arrete (pendant ce temps, aucune sortie : echec ferme). On ne fait PAS
  # redemarrer ce conteneur : open-terminal partage son reseau et resterait coupe jusqu'a sa recreation.
  ( while :; do PROXY_PORT="$RELAIS" su -s /bin/sh relais -c 'exec python3 /proxy.py' || true
      echo "relais arrete : relance dans 2 s" >&2; sleep 2; done ) &
fi
trap 'exit 0' TERM INT
while :; do sleep 3600 & wait $!; done
