# Pare-feu de sortie de Crawl4AI : ce conteneur PORTE le reseau de crawl4ai (crawl4ai utilise
# network_mode: service:crawl4ai-reseau). Il interdit toute sortie vers les adresses privees (reseau local,
# box, autres conteneurs, metadonnees cloud) : le navigateur de Crawl4AI ne lit que l'internet public.
# S'il s'arrete, crawl4ai n'a plus de reseau du tout (echec ferme, jamais ouvert).
# Meme image pour open-terminal (terminal-reseau) : avec PAREFEU_RELAIS_PORT, internet seulement par le relais
# proxy.py (liste de sites), lance sous le compte « relais ».
FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
RUN apk add --no-cache iptables ip6tables python3 \
    && adduser -D -H -u 3128 -s /sbin/nologin relais
COPY regles.sh /regles.sh
COPY proxy.py /proxy.py
ENTRYPOINT ["sh", "/regles.sh"]
