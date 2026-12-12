"""
title: Conseil d'experts
author: Stack Universelle AI
version: 1.1.1
description: Protocole « conseil » en trois etages (inspire de karpathy/llm-council) : N personas du modele repondent a la question en parallele (limite de mots), puis se notent anonymement (Reponse A/B/C, ordre melange, chacun ne classe QUE les reponses qu'il n'a pas ecrites), puis un President synthetise la reponse finale avec verdict impose (vote majoritaire si la question propose des options). Option TOUR_REVISION : un tour de revision borne avant la revue. Reserve aux questions de jugement (strategie, arbitrage, revue) : coute N+N+1 appels modele (+N si revision), lent.
requirements: httpx, pydantic
"""

# Pourquoi cet outil : la stack n'a qu'un seul LLM (modele « chat »). Le depot karpathy/llm-council
# regroupe N modeles DISTINCTS via OpenRouter ; ici la diversite vient des personas (system prompts et
# temperatures differents) du meme modele. La valeur est dans le protocole : opinions -> revue
# anonymisee -> president. L'anonymisation est le point crucial du design original : sans elle chaque
# membre favorise sa propre reponse.
# Tout passe par LiteLLM (http://litellm:4000/v1, cle d'instance) : rien ne sort de la stack, et
# chaque appel est trace par Langfuse (jetons, latence ; contenu coupe, conforme RGPD).
# Backend agnostique : « chat » est servi par sglang (Qwen4-35B, batchage continu) ou llama-server
# selon LLM_API_BASE du .env ; l'outil ne voit que la passerelle LiteLLM.

import asyncio
import random
import re
from collections import Counter

import httpx
from pydantic import BaseModel, Field

_PERSONAS = [
    {"nom": "Analyste prudent", "temperature": 0.2,
     "consigne": ("Tu es l'Analyste prudent d'un conseil d'experts. Tu reponds avec methode : tu separles les faits "
                  "etablis, les hypotheses et les incertitudes ; tu nommes ce que tu ne sais pas ; tu ne prends "
                  "aucun risque que les donnees ne justifient pas. Sois rigoureux, pas brillant.")},
    {"nom": "Critique exigeant", "temperature": 0.5,
     "consigne": ("Tu es le Critique exigeant d'un conseil d'experts. Ton role : trouver les failles du raisonnement "
                  "habituel, les contre-arguments, les angles morts, ce que la question evade. Remets en cause chaque "
                  "affirmation confortable. Sois dur sur le fond, jamais sur la forme.")},
    {"nom": "Pragmatique", "temperature": 0.8,
     "consigne": ("Tu es le Pragmatique d'un conseil d'experts. Tu convertis la question en options concretes : "
                  "chemins possibles, compromis assumés, recommandation claire avec ce qu'elle coute. Tu tranches "
                  "les faux dilemmes.")},
    {"nom": "Vulgarisateur", "temperature": 0.6,
     "consigne": ("Tu es le Vulgarisateur d'un conseil d'experts. Tu reformules la question simplement, tu expliques "
                  "avec des analogies justes, tu verifies que chaque etape du raisonnement tient pour un lecteur "
                  "non specialiste.")},
]

_PROMOT_REVISION = """Tu participes a un conseil d'experts. Voici TA reponse a la question :

{ma_reponse}

Et les reponses anonymes des autres experts :

{reponses_autres}

Reécris ta réponse en tenant compte des autres : corrige ce qui est faux ou fragile, integre les
angles morts qu'ils ont releves, mais ne renonce a ta position que si leurs arguments sont plus
forts. Ne change pas de persona. Reponds en {limite} mots maximum. Ta reponse revisee :"""

_PROMOT_RANG = """Tu evalues des reponses a la question suivante :

Question : {question}

Voici des reponses anonymes issues d'autres experts (tu n'as pas ecrit celles-ci) :

{reponses}

Ta tache :
1. Evalue chaque reponse separement : pour chacune, dis ce qu'elle fait de bien et ce qu'elle fait de mal.
2. Puis, tout a la fin de ta reponse, donne ton classement final : classe les {n} reponses presents,
   de la meilleure a la pire. Toutes doivent apparaitre, aucune ne doit etre omise.

NB : les labels « Reponse A », « Reponse B »... designent UNIQUEMENT les reponses anonymes ci-dessus.
Ils n'ont rien a voir avec d'eventuelles options (A, B, C...) que la question pourrait mentionner :
ne classe jamais les options de la question, classe uniquement les reponses.

IMPORTANT : ton classement final doit être formate EXACTEMENT ainsi :
- Commence par la ligne « CLASSEMENT FINAL : » (en majuscules, avec les deux-points)
- Puis liste les reponses de la meilleure a la pire, en liste numerotee
- Chaque ligne : le numero, un point, un espace, puis UNIQUEMENT le label (ex. « 1. Reponse A »)
- N'ajoute aucun autre texte ni explication dans la section du classement

Exemple du format attendu pour TOUTE ta reponse :

Reponse A apporte du bon detail sur X mais passe sous silence Y...
Reponse B est exacte mais manque de profondeur sur Z...

CLASSEMENT FINAL :
1. Reponse B
2. Reponse A

Maintenant, ton evaluation et ton classement :"""

_PROMPT_RELANCE_CLASSEMENT = """Classe les reponses suivantes de la meilleure a la pire.

{reponses}

Reponds UNIQUEMENT par :
CLASSEMENT FINAL :
1. Reponse <label de la meilleure>
2. Reponse <label de la suivante>
(un numero par reponse presentee, chaque label exact, rien d'autre)"""

_PROMOT_CHAIRMAN = """Tu es le President d'un conseil d'experts. Plusieurs experts ont repondu a la question d'un
utilisateur, puis ont classe anonymement les reponses des autres.

Question d'origine : {question}

ETAGE 1 - Reponses individuelles :
{reponses}

ETAGE 2 - Classements des pairs :
{classements}

Ta tache de President : synthetiser le tout en UNE reponse finale, claire et bien argumentee, a la question
d'origine. Prends en compte :
- les reponses individuelles et leur angle
- les classements des pairs et ce qu'ils revelent sur la qualite
- les convergences et desaccords entre experts
{vote_note}
Rends compte de la synthese EXACTEMENT sous ces cinq titres de section, dans cet ordre, sans en
ajouter ni en renommer. LES CINQ SONT OBLIGATOIRES : ta reponse doit contenir litteralement le
titre « ## Verdict » en dernier. Une synthese sans cette section sera rejetee et perdue :
## Synthèse
(la reponse finale, argumentee)
## Accords et desaccords
(ce que le conseil tient pour solide, ce sur quoi les experts divergent)
## Confiance
(elevee, moyenne ou faible, et pourquoi)
## Angles morts restants
(ce que le conseil n'a pas pu trancher, a verifier par ailleurs)
## Verdict
(UNE ligne : la recommandation finale ; puis UNE ligne : le risque principal a surveiller)"""


def _parse_classement(texte: str) -> list:
    """Labels « Reponse A/B/C... » dans l'ordre du classement final (format impose au modele).
    Repli : labels nus numerotes (« 1. B ») quand le modele omet le mot « Reponse »."""
    section = texte
    m = re.search(r"CLASSEMENT\s+FINAL\s*:", texte or "", re.I)
    if m:
        section = texte[m.end():]
    coups = re.findall(r"[Rr][eé]ponse\s+([A-Z])", section)
    if not coups:
        coups = re.findall(r"(?:^|\n)\s*\d+[.)]\s*([A-E])\b", section)
    return coups


class Tools:
    class Valves(BaseModel):
        LLM_URL: str = Field(default="http://litellm:4000/v1", description="Passerelle OpenAI-compatible (LiteLLM)")
        LLM_CLE: str = Field(default="", description="Cle LiteLLM de l'instance")
        MODELE: str = Field(default="chat", description="Modele interroge (un seul LLM dans la stack)")
        NB_MEMBRES: int = Field(default=3, description="Nombre de personas du conseil (1 a 4)")
        TOUR_REVISION: bool = Field(default=False, description="Tour de revision borne : chaque expert revoit sa reponse apres avoir lu les autres (+N appels modele)")
        LIMITE_MOTS_EXPERT: int = Field(default=400, description="Nombre de mots maximum par reponse d'expert")
        TIMEOUT: float = Field(default=600.0, description="Delai maximal d'UN appel modele (secondes)")
        MAX_CARACTERES_PAR_REPONSE: int = Field(default=6000, description="Troncature d'une reponse avant l'eta 2 (contexte partage)")

    def __init__(self):
        self.valves = self.Valves()

    async def _statut(self, emit, texte: str, fini: bool = False):
        if emit:
            await emit({"type": "status", "data": {"description": texte, "done": fini}})

    async def _appel(self, messages: list, temperature: float, max_tokens: int = 2000) -> str:
        # Le modele « chat » est un modele de raisonnement : les jetons de reflexion comptent dans
        # max_tokens. Un budget trop petit rend un contenu VIDE (finish_reason=length, tout part en
        # reasoning_content) : d'ou des budgets eleves et, si la reponse est vide, un retry avec le
        # budget double (la reflexion variait d'un appel a l'autre).
        entetes = {"Authorization": "Bearer " + self.valves.LLM_CLE} if self.valves.LLM_CLE else {}
        texte = ""
        for budget in (max_tokens, max_tokens * 2):
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(self.valves.LLM_URL.rstrip("/") + "/chat/completions", headers=entetes, json={
                    "model": self.valves.MODELE, "messages": messages,
                    "max_tokens": budget, "temperature": temperature})
                r.raise_for_status()
                texte = r.json()["choices"][0]["message"].get("content") or ""
            texte = re.sub(r"(?s)<think>.*?</think>", "", texte).strip()
            if texte:
                return texte
        return ""

    async def conseil(self, question: str, __event_emitter__=None) -> str:
        """
        Fait deliberer un conseil d'experts sur une question de JUGEMENT (strategie, arbitrage, revue
        d'orientation, choix entre options). Le conseil : N experts repondent en paralle (limite de
        mots), se classent anonymement les reponses DES AUTRES (jamais la leur), puis un President
        rend une synthese argumentee concluant par un verdict. Si la question propose des options
        explicites, le verdict est un vote majoritaire. Valve TOUR_REVISION : un tour de revision
        borne avant la revue (+N appels modele).

        A réserver aux questions ou l'angle compte (aucune reponse evidente) : lente (N+N+1 appels modele,
        plusieurs minutes) et couteuse en jetons. Ne pas l'utiliser pour du factuel, du calcul, du texte a
        rediger ou une tache delegable a un agent specialise.

        :param question: La question de jugement, formulée completement (le conseil n'a aucun autre contexte).
        :return: La synthese du president, puis le detail des reponses et des classements.
        """
        question = (question or "").strip()
        if len(question) < 40:
            return ("Le conseil d'experts est réservé aux vraies questions de jugement : formule une question plus "
                    "complète (au moins une phrase entière) ou pose-la directement, plus simple et plus rapide.")
        n = max(1, min(4, int(self.valves.NB_MEMBRES)))
        personas = _PERSONAS[:n]

        await self._statut(__event_emitter__, "Conseil : %d experts consultés en parallèle…" % n)
        contrainte = ("\n\nReponds en %d mots maximum, sans preambule : ton texte sera lu par les autres "
                      "experts." % self.valves.LIMITE_MOTS_EXPERT)
        taches = [self._appel([{"role": "system", "content": p["consigne"]},
                               {"role": "user", "content": question + contrainte}], p["temperature"])
                  for p in personas]
        brut = await asyncio.gather(*taches, return_exceptions=True)
        opinions = [(p, t) for p, t in zip(personas, brut) if isinstance(t, str) and t.strip()]
        if not opinions:
            await self._statut(__event_emitter__, "Conseil impossible", True)
            erreur = next((t for t in brut if isinstance(t, Exception)), None)
            return "Le conseil n'a pas pu se tenir : aucun expert n'a répondu (%s)." % (str(erreur)[:160] or "modèle injoignable")

        # Tour de revision borne (optionnel) : chaque expert voit les reponses anonymisees des autres
        # et peut corriger la sienne. Preuve : « deliberate -> synthesize » surpasse le classement
        # seul (etude governance MMLU-Pro Math : +3,7 pts vs -1,0 pt). Un seul tour, pas de boucle.
        if self.valves.TOUR_REVISION and len(opinions) > 1:
            await self._statut(__event_emitter__, "Conseil : tour de révision…")

            def _prompt_reviser(i: int, texte_proprie: str) -> str:
                autres = [(p, t) for j, (p, t) in enumerate(opinions) if j != i]
                ordre = list(range(len(autres)))
                random.shuffle(ordre)
                labels = [chr(65 + j) for j in range(len(autres))]
                texte = "\n\n".join("Réponse %s :\n%s" % (labels[k], autres[ordre[k]][1][: self.valves.MAX_CARACTERES_PAR_REPONSE])
                                    for k in range(len(autres)))
                return _PROMOT_REVISION.format(ma_reponse=texte_proprie[: self.valves.MAX_CARACTERES_PAR_REPONSE],
                                               reponses_autres=texte, limite=self.valves.LIMITE_MOTS_EXPERT)

            prepares_rev = [_prompt_reviser(i, t) for i, (_, t) in enumerate(opinions)]
            sorties_rev = await asyncio.gather(*(self._appel([{"role": "user", "content": p}], 0.3)
                                                for p in prepares_rev), return_exceptions=True)
            opinions = [(opinions[i][0], (sorties_rev[i] if isinstance(sorties_rev[i], str) and sorties_rev[i]
                                          else opinions[i][1]))
                        for i in range(len(opinions))]

        # Etage 2 : revue anonymisee, en parallele. Ordre des labels melange independamment par expert
        # (le depot original garde le meme ordre pour tous : un expert qui lit « Reponse A » en premier
        # est deja biaisé). Un expert ne classe QUE les reponses qu'il n'a pas ecrites : avec un seul
        # modele, les personas sont identifiables, et un expert classait sa propre reponse en 1re
        # position (observe sur llm-council-cc).
        await self._statut(__event_emitter__, "Conseil : revue croisée anonyme…")

        def _prompt_revue(i: int) -> tuple:
            autres = [(p, t) for j, (p, t) in enumerate(opinions) if j != i]
            ordre = list(range(len(autres)))
            random.shuffle(ordre)
            labels = [chr(65 + j) for j in range(len(autres))]
            mapping = {labels[j]: opinions[ordre[j]][0]["nom"] for j in range(len(autres))}
            texte = "\n\n".join("Réponse %s :\n%s" % (labels[j], autres[ordre[j]][1][: self.valves.MAX_CARACTERES_PAR_REPONSE])
                                for j in range(len(autres)))
            return opinions[i][0], mapping, texte, _PROMOT_RANG.format(
                question=question, reponses=texte, n=len(autres))

        def _conforme(classement: list, mapping: dict) -> bool:
            # Classement conforme = non vide, sans doublon, et uniquement des labels qui ont ete
            # presentés (les cles du mapping).
            return bool(classement) and len(set(classement)) == len(classement) and set(classement) <= set(mapping)

        prepares = [_prompt_revue(i) for i in range(len(opinions))]
        sorties = await asyncio.gather(*(self._appel([{"role": "user", "content": p}], 0.2, max_tokens=3000)
                                         for _, _, _, p in prepares), return_exceptions=True)
        revues = []
        a_relancer = []
        for idx, ((p, mapping, texte, _), sortie) in enumerate(zip(prepares, sorties)):
            classement = _parse_classement(sortie) if isinstance(sortie, str) else []
            if _conforme(classement, mapping):
                revues.append({"expert": p["nom"], "texte": sortie, "classement": classement, "mapping": mapping})
            elif isinstance(sortie, str) and sortie:
                # Classement illisible : le modele a parfois classe les OPTIONS de la question au lieu
                # des labels de reponse. Une relance minimale (classement seul) corrige casi toujours.
                a_relancer.append((idx, p, mapping, texte))
        if a_relancer:
            await self._statut(__event_emitter__, "Conseil : clarification des classements…")
            relances = await asyncio.gather(*(
                self._appel([{"role": "user", "content": _PROMPT_RELANCE_CLASSEMENT.format(reponses=texte)}],
                            0.2, max_tokens=400)
                for _, _, _, texte in a_relancer), return_exceptions=True)
            for (idx, p, mapping, _), sortie2 in zip(a_relancer, relances):
                classement2 = _parse_classement(sortie2) if isinstance(sortie2, str) else []
                if _conforme(classement2, mapping):
                    revues.append({"expert": p["nom"], "texte": sorties[idx], "classement": classement2,
                                   "mapping": mapping})

        # Agrégat : moyenne des positions par label de CHAQUE revue, remise au vrai nom via son mapping.
        positions: dict = {}
        for r in revues:
            for pos, label in enumerate(r["classement"], start=1):
                nom = r["mapping"].get(label)
                if nom:
                    positions.setdefault(nom, []).append(pos)
        agregat = sorted(((nom, sum(v) / len(v), len(v)) for nom, v in positions.items()), key=lambda x: x[1])

        await self._statut(__event_emitter__, "Conseil : le président synthétise…")
        reponses_texte = "\n\n".join("Expert « %s » :\n%s" % (p["nom"], t[: self.valves.MAX_CARACTERES_PAR_REPONSE])
                                     for p, t in opinions)
        classements_texte = "\n\n".join("%s a classé : %s" % (r["expert"], " > ".join(r["classement"]) or "(illisible)")
                                        for r in revues) or "Aucun classement exploitable."
        # Vote majoritaire si la question propose des options explicites : le vote est la structure la
        # plus fiable sur taches verifiables (+5,1 pts, etude governance), sans juge LLM supplementaire.
        options_explicites = re.search(
            r"(?im)(?:^|\n)\s*[-*]?\s*[A-E][.)]\s|\boptions?\s*:?\s*[A-E]\b|\b(?:choix|voie)\s*:?\s*[A-E]\b"
            r"|\b[A-E]\s*/\s*[A-E]\b|\boui\s+ou\s+non\b|\bchoisi[s]?z?\s+entre\b"
            # options enumerees SUR UNE LIGNE (« A. ... ; B. ... ; C. ... »), forme que prend la question quand l'agent la reformule
            r"|(?s:\bA[.)]\s+\S.{2,400}?[;,.]\s*B[.)]\s+\S)", question)
        vote_note = ("""
- La question propose des options explicites. Dans la section « Verdict », commence par le vote :
  une ligne par expert indiquant l'option qu'il recommande d'apres sa reponse, puis une derniere
  ligne « Verdict majoritaire : <option> ». """ if options_explicites else "")
        try:
            synthese = await self._appel([{"role": "user", "content": _PROMOT_CHAIRMAN.format(
                question=question, reponses=reponses_texte, classements=classements_texte,
                vote_note=vote_note)}], 0.3, max_tokens=4000)
            if not synthese:
                # Contenu vide malgre le doublement de budget interne : une seconde chance avec un
                # prompt compact (reponses tronquees plus court).
                await self._statut(__event_emitter__, "Conseil : nouvelle tentative de synthèse…")
                reponses_courtes = "\n\n".join("Expert « %s » :\n%s" % (p["nom"], t[:2000])
                                               for p, t in opinions)
                synthese = await self._appel([{"role": "user", "content": _PROMOT_CHAIRMAN.format(
                    question=question, reponses=reponses_courtes, classements=classements_texte,
                    vote_note=vote_note)}], 0.3, max_tokens=4000)
            # Le modele omet parfois le titre « ## Verdict », ou reformule la ligne de vote (« vote
            # », «unanime »…) : quand la question propose des options explicites, l'OUTIL compte les
            # voix lui-meme (il ne demande au modele que le label d'option par expert, puis assemble
            # la ligne majoritaire de facon deterministe).
            verdict_manquant = (not synthese) or ("## Verdict" not in synthese) or \
                               (options_explicites and "Verdict majoritaire" not in synthese)
            if synthese and verdict_manquant:
                await self._statut(__event_emitter__, "Conseil : mise en forme du verdict…")
                bloc_vote = ""
                if options_explicites and "Verdict majoritaire" not in synthese:
                    experts_courts = "\n\n".join("Expert « %s » :\n%s" % (p["nom"], t[:1500])
                                                 for p, t in opinions)
                    demande_vote = ("Voici les reponses de %d experts a une question qui propose des options "
                                    "explicites. Pour chaque expert, indique l'option qu'il recommande.\n\n%s\n\n"
                                    "Reponds exactement dans ce format : une ligne par expert, « Nom : option », "
                                    "rien d'autre. Exemple de format (remplace par les vrais noms et les vraies "
                                    "options) :\n<expert> : <option>\n<expert> : <option>\n<expert> : <option>"
                                    % (len(opinions), experts_courts))
                    pairs = []
                    for _ in range(2):
                        votes_texte = await self._appel([{"role": "user", "content": demande_vote}],
                                                        0.2, max_tokens=400)
                        pairs = re.findall(r"(?im)^\s*(?:[-*•]\s*)?(?:\d+[.)]\s*)?(.+?)\s*[:=]\s*(?:option\s+|l'option\s+|reponse\s+)?([A-E])\b",
                                           votes_texte or "")
                        if pairs:
                            break
                    if pairs:
                        comptes = Counter(opt for _, opt in pairs)
                        lignes = ["- %s : option %s" % (nom_exp, opt) for nom_exp, opt in pairs]
                        meilleur = comptes.most_common()
                        if len(meilleur) > 1 and meilleur[0][1] == meilleur[1][1]:
                            ligne_majoritaire = "Verdict majoritaire : égalité entre %s et %s (%d voix chacun)" % (
                                meilleur[0][0], meilleur[1][0], meilleur[0][1])
                        else:
                            ligne_majoritaire = "Verdict majoritaire : %s (%d voix sur %d)" % (
                                meilleur[0][0], meilleur[0][1], sum(comptes.values()))
                        bloc_vote = "\n".join(lignes) + "\n\n" + ligne_majoritaire + "\n"
                demande = ("Voici la synthese du conseil d'experts :\n\n" + synthese +
                           "\n\nA partir de cette synthese, redige UNIQUEMENT la section « ## Verdict » : "
                           "une premiere ligne avec la recommandation finale, une deuxieme ligne avec le "
                           "risque principal a surveiller. Nul autre texte, nul autre titre." +
                           ("" if bloc_vote else
                            (" Comme la question propose des options explicites, ajoute avant ces deux lignes "
                             "le vote : une ligne par expert (l'option qu'il recommande d'apres sa reponse), "
                             "puis une ligne qui commence litteralement par « Verdict majoritaire : » suivi de "
                             "l'option retenue — pas « Vote majoritaire », pas de reformulation."
                             if options_explicites else "")))
                verdict = await self._appel([{"role": "user", "content": demande}], 0.3, max_tokens=800)
                if options_explicites and not bloc_vote and verdict and "Verdict majoritaire" not in verdict:
                    # Le modele a reformule la ligne : une relance qui exige le mot exact.
                    verdict = await self._appel([{"role": "user", "content": demande +
                                                  "\n\nRAPPEL OBLIGATOIRE : ta reponse doit contenir une ligne "
                                                  "qui commence exactement par « Verdict majoritaire : ». "
                                                  "Reformule, n'invente pas."}], 0.3, max_tokens=800)
                if verdict:
                    verdict = re.sub(r"(?is)^.*?##\s*verdict\s*", "", verdict).strip()
                base = synthese
                if "## Verdict" in base:
                    base = base[:base.index("## Verdict")].rstrip()
                if verdict or bloc_vote:
                    # Le vote compte par l'outil (bloc_vote) prime sur la prose du modele.
                    synthese = base + "\n\n## Verdict\n" + bloc_vote + ((verdict + "\n") if verdict else "")
            if not synthese:
                # Vide apres la seconde tentative : mieux vaut rendre les reponses brutes qu'une
                # synthese vide presentee comme un verdict.
                await self._statut(__event_emitter__, "Conseil : synthèse impossible", True)
                return ("Les experts ont répondu mais le président n'a pas pu synthétiser (réponse vide "
                        "après deux tentatives). Réponses brutes disponibles ci-dessous.\n\n%s" % reponses_texte)
        except Exception as e:
            synthese = ""
            await self._statut(__event_emitter__, "Conseil : synthèse impossible", True)
            if not synthese:
                return ("Les experts ont répondu mais le président n'a pas pu synthétiser (%s). Réponses brutes "
                        "disponibles ci-dessous.\n\n%s" % (str(e)[:120], reponses_texte))

        await self._statut(__event_emitter__, "Conseil terminé", True)
        rejets = len(opinions) - len(revues)
        note_rejets = ("\n(%d classement(s) non conforme(s) écarté(s) malgré une relance ; chaque expert "
                       "n'a classé que les réponses des autres)" % rejets) if rejets > 0 else ""
        if agregat:
            tableau = "\n".join("- %s : rang moyen %.1f sur %d revues" % (nom, moyenne, nb) for nom, moyenne, nb in agregat)
            tableau += note_rejets
        else:
            tableau = "(classements illisibles)" + note_rejets
        detail = "\n\n".join("<details>\n<summary>Réponse de « %s »</summary>\n\n%s\n\n</details>" % (p["nom"], t)
                             for p, t in opinions)
        return ("## Synthèse du conseil\n\n%s\n\n## Classement des réponses\n\n%s\n\n<details>\n"
                "<summary>Détail des %d réponses individuelles</summary>\n\n%s\n\n</details>" % (synthese, tableau, len(opinions), detail))