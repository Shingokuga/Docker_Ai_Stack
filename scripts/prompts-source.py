#!/usr/bin/env python3
"""prompts-source.py — source lisible de openwebui-prompts/prompts.json (le JSON est GENERE : modifier ici).

    python3 scripts/prompts-source.py && ./stack prompts

Champs a remplir (Open WebUI 0.13.5, verifie dans le navigateur le 2026-12-06) :
- le nom du champ est son libelle : majuscule, accents et tirets acceptes, ESPACE INTERDIT (le champ disparait
  sans erreur) ;
- un champ sans type passe APRES les champs types : on type donc tous les champs pour garder l'ordre ;
- types utilises : text (une ligne), textarea (texte long), select:options=[...] (liste).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def t(nom, exemple):
    return '{{%s | text:placeholder="%s"}}' % (nom, exemple)


def long(nom, exemple):
    return '{{%s | textarea:placeholder="%s"}}' % (nom, exemple)


def choix(nom, *options):
    return '{{%s | select:options=[%s]}}' % (nom, ",".join('"%s"' % o for o in options))


SANS_INVENTION = "N'invente aucun chiffre, prix, date ou fait : ce qui manque est signalé entre crochets [à compléter]."

PROMPTS = [
    # --- les 5 de depart
    ("compte-rendu", "Compte rendu de réunion", ["réunion"],
     "Rédige un compte rendu clair de cette réunion.\n\n"
     f"Date et participants : {t('Participants', 'ex. 12/11, Léa (direction), Marc (commercial)')}\n"
     f"Notes ou transcription :\n{long('Notes', 'Collez vos notes ou la transcription')}\n\n"
     "Structure : résumé en 3 lignes, décisions prises, actions (qui, quoi, pour quand), points ouverts. "
     "N'attribue à personne une décision ou une action qui n'apparaît pas dans les notes."),
    ("compte-rendu-enregistrement", "Compte rendu d'un enregistrement", ["réunion"],
     "Fais le compte rendu de l'enregistrement de réunion que je viens de joindre : transcris-le en distinguant les "
     "locuteurs.\n\n"
     f"Participants (si je les connais) : {t('Participants', 'ex. Léa (direction), Marc (commercial) — ou laissez vide')}\n\n"
     "Avant de rédiger, dis-moi qui tu crois être Locuteur 1, 2… d'après ce qui se dit (cite l'indice) et attends ma "
     "confirmation. Ensuite : résumé en 3 lignes, décisions prises, actions (qui, quoi, pour quand), points ouverts. "
     "N'invente aucun nom, aucune décision."),
    ("mail-relance", "Mail de relance", ["mail"],
     "Rédige un mail de relance courtois et direct.\n\n"
     f"Destinataire : {t('Destinataire', 'ex. M. Durand, acheteur chez Bati+')}\n"
     f"Contexte : {long('Contexte', 'Ce qui a été envoyé ou promis, et quand')}\n"
     f"Ton : {choix('Ton', 'cordial', 'formel', 'ferme')}\n\n"
     "Donne un objet et un corps de 5 lignes maximum, avec une demande précise."),
    ("devis", "Devis", ["vente"],
     "Prépare un devis.\n\n"
     f"Client : {t('Client', 'ex. SARL Martin, 12 rue des Lilas, Lyon')}\n"
     f"Prestations : {long('Prestations', 'Une par ligne, avec quantité et prix unitaire HT si connus')}\n"
     f"Délai : {t('Délai', 'ex. 3 semaines après acceptation')}\n"
     f"Paiement : {t('Paiement', 'ex. 30 % à la commande, solde à 30 jours')}\n\n"
     "Présente un tableau HT / TVA / TTC, la durée de validité de l'offre et les conditions de paiement. "
     "N'invente aucun prix : signale ce qui manque entre crochets [à compléter]."),
    ("post-linkedin", "Post LinkedIn", ["marketing"],
     "Écris un post LinkedIn.\n\n"
     f"Sujet : {t('Sujet', 'ex. notre nouvel atelier de formation')}\n"
     f"Cible : {t('Cible', 'ex. dirigeants de TPE du bâtiment')}\n"
     f"Message : {long('Message', 'Ce que le lecteur doit retenir')}\n\n"
     "Accroche en première ligne, 120 à 180 mots, un exemple concret, une question finale. "
     "Pas de jargon, 3 hashtags au plus. N'invente ni chiffre ni témoignage."),
    ("brief-image", "Brief d'image", ["image"],
     "Prépare un brief pour générer une image.\n\n"
     f"Usage : {t('Usage', 'ex. bannière de site, post Instagram, affiche A3')}\n"
     f"Sujet : {t('Sujet', 'ex. une boulangerie au lever du jour')}\n"
     f"Style : {t('Style', 'ex. photo naturelle, couleurs chaudes')}\n\n"
     "Propose le brief complet, puis génère l'image au format le plus adapté à l'usage."),

    # --- mails et vente
    ("relance-facture", "Relance de facture impayée", ["mail", "finance"],
     "Rédige une séquence de 3 e-mails de relance pour une facture impayée.\n\n"
     f"Client : {t('Client', 'ex. SARL Martin')}\n"
     f"Facture : {t('Facture', 'ex. n° 2026-114, 1 800 € TTC, échue le 15/11')}\n"
     f"Relances : {t('Relances-déjà-faites', 'ex. une relance par téléphone le 22/11')}\n\n"
     "E-mail 1 : rappel aimable (simple oubli possible). E-mail 2 : relance ferme avec une date limite. "
     "E-mail 3 : mise en demeure de payer avant contentieux, qui rappelle les pénalités de retard et l'indemnité "
     "forfaitaire pour frais de recouvrement prévues par les conditions générales ou la facture. "
     "Ton professionnel, de plus en plus ferme. Pour chaque e-mail : objet et corps."),
    ("relance-post-devis", "Relance après un devis", ["mail", "vente"],
     "Rédige une séquence de relance après l'envoi d'une proposition commerciale.\n\n"
     f"Prospect : {t('Prospect', 'ex. Mme Petit, gérante de L’Atelier Bois')}\n"
     f"Proposition : {t('Proposition', 'ex. refonte du site, 4 500 € HT, envoyée le 02/11')}\n"
     f"Silence-depuis : {t('Silence-depuis', 'ex. 10 jours')}\n\n"
     "Propose 3 relances espacées d'environ une semaine. Chacune apporte quelque chose de nouveau (un exemple de "
     "réalisation, une réponse à une objection fréquente, une précision utile) sans paraître insistante. La "
     "dernière est un message de clôture (« sans retour de votre part, je classe le dossier »). "
     "Pour chaque e-mail : objet et corps. N'invente ni client ni chiffre."),
    ("sequence-prospection", "Séquence de prospection", ["vente", "mail"],
     "Élabore une séquence de prospection sur plusieurs canaux.\n\n"
     f"Cible : {t('Poste-visé', 'ex. directeur administratif et financier')}\n"
     f"Entreprises : {t('Entreprises', 'ex. PME industrielles de 20 à 200 salariés')}\n"
     f"Offre : {long('Offre', 'Ce que vous proposez et le problème que vous réglez')}\n"
     f"Contacts : {t('Nombre-de-contacts', 'ex. 5')}\n\n"
     "Varie les canaux (e-mail, message LinkedIn, appel), apporte quelque chose à chaque contact, sans "
     "agressivité, avec un délai entre deux contacts. Chaque e-mail permet simplement de ne plus être contacté "
     "(RGPD : prospection B2B). Présente un tableau : étape, canal, délai, message."),
    ("email-pro", "E-mail professionnel", ["mail"],
     "Rédige un e-mail professionnel.\n\n"
     f"Destinataire : {t('Destinataire', 'ex. un fournisseur, un client, un partenaire')}\n"
     f"Contexte : {long('Contexte', 'La situation en quelques lignes')}\n"
     f"Objectif : {t('Objectif', 'ex. obtenir un rendez-vous, faire accepter un report')}\n"
     f"Ton : {choix('Ton', 'cordial', 'formel', 'direct')}\n\n"
     "Structure : objet court et explicite, ouverture personnalisée, corps (contexte, proposition, intérêt pour le "
     "destinataire), demande précise, formule de fin adaptée au ton. 200 mots au plus, sans formule creuse."),
    ("reco-client", "Recommandation stratégique", ["vente"],
     "Rédige une recommandation stratégique pour un client.\n\n"
     f"Client : {t('Client', 'ex. réseau de 3 salons de coiffure')}\n"
     f"Objectif : {t('Objectif', 'ex. remplir les créneaux du mardi')}\n"
     f"Diagnostic : {long('Diagnostic', 'Forces, faiblesses, ce qui a déjà été essayé')}\n"
     f"Concurrents : {t('Concurrents', 'ex. deux chaînes voisines')}\n\n"
     "Structure en 5 parties : synthèse, diagnostic, stratégie proposée avec indicateurs, plan d'action "
     "(phases, jalons, moyens), budget et retour attendu. " + SANS_INVENTION + " Termine par la prochaine étape à valider."),

    # --- juridique
    ("analyse-contrat", "Analyse d'un contrat", ["juridique"],
     "Analyse ce contrat du point de vue de notre entreprise.\n\n"
     f"Type de contrat : {t('Type-de-contrat', 'ex. contrat de sous-traitance')}\n"
     f"Notre rôle : {t('Notre-rôle', 'ex. prestataire')}\n"
     f"Contrat :\n{long('Contrat', 'Collez le texte ou joignez le fichier')}\n\n"
     "Relève les clauses déséquilibrées, les clauses importantes absentes, les ambiguïtés qui peuvent mener à un "
     "litige, les points à négocier en priorité et ce qui est acceptable en l'état. Réponds par un tableau : "
     "clause, problème, action proposée. Rappelle à la fin qu'il s'agit d'une aide à la lecture, pas d'un avis "
     "juridique : un avocat doit valider avant signature."),
    ("contrat-prestation", "Contrat de prestation de services", ["juridique"],
     "Rédige un projet de contrat de prestation de services.\n\n"
     f"Prestation : {long('Prestation', 'Ce qui est fourni, livrables, lieu')}\n"
     f"Durée : {t('Durée', 'ex. 3 mois à partir du 1er janvier')}\n"
     f"Prix-et-paiement : {t('Prix-et-paiement', 'ex. 6 000 € HT, facturation mensuelle à 30 jours')}\n"
     f"Parties : {t('Parties', 'ex. SAS Exemple (client) et Jean Dupont, EI (prestataire)')}\n\n"
     "Le contrat comprend : objet, obligations de chaque partie, conditions financières (avec pénalités de retard "
     "et indemnité forfaitaire de recouvrement), propriété intellectuelle, confidentialité, données personnelles "
     "(RGPD), responsabilité, résiliation, droit applicable et litiges. Le prestataire reste libre de "
     "l'organisation de son travail : évite toute clause qui créerait un lien de subordination (risque de "
     "requalification en contrat de travail). Éléments à compléter entre crochets, courte explication après les "
     "clauses sensibles. Indique en tête que c'est un modèle à faire valider par un avocat."),
    ("registre-rgpd", "Registre RGPD des traitements", ["juridique"],
     "Prépare le registre des activités de traitement (article 30 du RGPD).\n\n"
     f"Organisation : {t('Organisation', 'ex. Cabinet Durand, 8 salariés')}\n"
     f"Activité : {t('Activité', 'ex. expertise comptable')}\n"
     f"Traitements : {long('Traitements', 'ex. paie, fichier clients, prospection, vidéosurveillance')}\n"
     f"Contact-RGPD : {t('Contact-RGPD', 'ex. DPO externe, ou le gérant')}\n\n"
     "Pour chaque traitement, un tableau : finalité, base légale, catégories de personnes concernées, catégories "
     "de données, destinataires, transferts hors Union européenne, durée de conservation, mesures de sécurité. "
     "Ne comble pas les manques par des hypothèses : liste-les à part comme points à vérifier. "
     "Rappelle que la CNIL propose un modèle de registre."),

    # --- RH
    ("offre-emploi", "Offre d'emploi", ["rh"],
     "Rédige une offre d'emploi.\n\n"
     f"Poste : {t('Poste', 'ex. assistant(e) administratif(ve)')}\n"
     f"Entreprise : {t('Entreprise', 'ex. menuiserie de 15 salariés, Nantes')}\n"
     f"Contrat : {t('Contrat', 'ex. CDI, temps plein, rémunération 26-28 k€ brut')}\n"
     f"Missions : {long('Missions', 'Les missions principales, une par ligne')}\n\n"
     "Structure : présentation de l'entreprise, missions, profil (indispensable puis apprécié), avantages, "
     "déroulé du recrutement. Rédaction non discriminante (le poste s'adresse à toutes et tous, aucun critère "
     "d'âge, d'origine, de situation familiale…). Si la rémunération manque, écris [à compléter]. Une page au plus."),
    ("entretien-annuel", "Entretien annuel", ["rh"],
     "Prépare un entretien annuel.\n\n"
     f"Collaborateur : {t('Collaborateur', 'ex. Paul, technicien depuis 3 ans')}\n"
     f"Bilan : {long('Bilan', 'Faits marquants de l’année, objectifs atteints ou non')}\n"
     f"Situation : {t('Situation', 'ex. souhaite évoluer vers chef d’équipe')}\n\n"
     "Fournis : liste de préparation, déroulé (ouverture, bilan factuel, axes de progrès, objectifs, "
     "développement), formulations à privilégier et à éviter pour un retour difficile, trame du compte rendu. "
     "Appuie-toi sur les faits fournis, pas sur des jugements. Rappelle que l'entretien professionnel (tous les "
     "2 ans, sur les perspectives et la formation) est obligatoire et distinct, et peut se tenir à la suite."),
    ("onboarding-collab", "Accueil d'un nouveau collaborateur", ["rh"],
     "Crée un pack d'accueil pour un nouveau collaborateur.\n\n"
     f"Collaborateur : {t('Collaborateur', 'ex. Sarah, comptable')}\n"
     f"Arrivée : {t('Arrivée', 'ex. lundi 6 janvier, 9 h')}\n"
     f"Équipe : {t('Équipe', 'ex. service administratif, manager : Luc')}\n"
     f"Documents : {long('Documents', 'Ce qu’il faut lire ou découvrir la première semaine')}\n\n"
     "Produis : mot de bienvenue, planning de la première semaine, comptes et outils à ouvrir, vocabulaire "
     "interne, points de suivi avec le manager. Rends un document prêt à envoyer par e-mail."),

    # --- marketing
    ("calendrier-editorial", "Calendrier éditorial du mois", ["marketing"],
     "Crée un calendrier éditorial mensuel pour les réseaux sociaux.\n\n"
     f"Activité : {t('Activité', 'ex. fleuriste à Bordeaux')}\n"
     f"Réseaux : {t('Réseaux', 'ex. Instagram et Facebook')}\n"
     f"Rythme : {t('Rythme', 'ex. 3 publications par semaine')}\n"
     f"Thèmes : {long('Thèmes', 'Événements du mois, produits à mettre en avant')}\n\n"
     "Pour chaque semaine, propose des publications : type (conseil, témoignage, coulisses, actualité), idée en "
     "une phrase, format, jour conseillé. Varie les angles. Réponds par un tableau par semaine."),
    ("brief-campagne", "Brief de campagne", ["marketing", "projet"],
     "Rédige un brief créatif de campagne.\n\n"
     f"Thème : {t('Thème', 'ex. lancement de la gamme printemps')}\n"
     f"Public : {t('Public', 'ex. clientes 30-50 ans, région lyonnaise')}\n"
     f"Durée-et-canaux : {t('Durée-et-canaux', 'ex. 4 semaines, Instagram et newsletter')}\n"
     f"Objectif : {t('Objectif', 'ex. 200 inscriptions à l’atelier')}\n\n"
     "Le brief contient : objectif, message clé, angle créatif, contraintes de marque, livrables par canal, "
     "indicateurs de réussite et un exemple de contenu pour valider la direction. Budget : [à confirmer]. "
     "Une à deux pages."),
    ("fiche-produit", "Fiche produit", ["marketing", "vente"],
     "Rédige une fiche produit pour un site marchand.\n\n"
     f"Produit : {t('Produit', 'ex. tablier en lin lavé')}\n"
     f"Caractéristiques : {long('Caractéristiques', 'Matières, dimensions, entretien, garantie, livraison')}\n"
     f"Cible : {t('Cible', 'ex. passionnés de cuisine')}\n"
     f"Ton : {t('Ton', 'ex. chaleureux, simple')}\n\n"
     "Structure : titre, accroche, bénéfices concrets en liste, situation d'usage, détails techniques, "
     "réassurance (seulement ce qui est fourni : garantie, livraison, retours). Bon référencement sans répéter "
     "le mot-clé. N'invente ni label, ni certification, ni prix. Environ 300 mots."),
    ("programme-fidelite", "Programme de fidélité", ["marketing", "vente"],
     "Conçois un programme de fidélité.\n\n"
     f"Activité : {t('Activité', 'ex. caviste, clientèle de quartier')}\n"
     f"Panier : {t('Panier', 'ex. 35 € en moyenne, 2 achats par mois')}\n"
     f"Budget : {t('Budget', 'ex. 300 € par mois')}\n"
     f"Fidélité-actuelle : {t('Fidélité-actuelle', 'ex. 40 % des clients reviennent dans les 3 mois')}\n\n"
     "Propose : mécanique (points ou paliers), 3 niveaux avec seuils et avantages, récompenses avec leur coût, "
     "messages de lancement, effet attendu. Si une donnée manque, annonce l'hypothèse retenue et demande de la "
     "confirmer. Sections numérotées."),
    ("faq-client", "FAQ clients", ["marketing"],
     "Crée une FAQ pour réduire les demandes au support.\n\n"
     f"Produit-ou-service : {t('Produit-ou-service', 'ex. logiciel de prise de rendez-vous')}\n"
     f"Questions : {long('Questions', 'Les questions que posent vraiment les clients')}\n"
     f"Clients : {t('Clients', 'ex. kinésithérapeutes, peu à l’aise avec l’informatique')}\n"
     f"Ton : {t('Ton', 'ex. simple et rassurant')}\n\n"
     "Classe la FAQ par thèmes. Chaque question est écrite comme un client la poserait ; chaque réponse tient en "
     "3 à 5 phrases et règle le problème. Ajoute une rubrique « Avant de nous contacter » (vérifications simples). "
     "N'invente aucune fonctionnalité : ce qui n'est pas dans les informations fournies est [à vérifier]."),
    ("analyse-avis", "Analyse des avis clients", ["marketing"],
     "Analyse ces avis clients.\n\n"
     f"Produit-ou-service : {t('Produit-ou-service', 'ex. notre restaurant')}\n"
     f"Source : {t('Source', 'ex. Google, 60 derniers avis')}\n"
     f"Avis :\n{long('Avis', 'Collez les avis ou joignez le fichier')}\n\n"
     "Dégage les thèmes récurrents, les problèmes les plus graves (fréquence et ton), les attentes exprimées, avec "
     "des citations représentatives. Réponds par : synthèse, thèmes classés par nombre de mentions, actions "
     "prioritaires. Ne cite que des avis réellement fournis."),

    # --- finance
    ("analyse-tresorerie", "Analyse de trésorerie", ["finance"],
     "Analyse la trésorerie de l'entreprise.\n\n"
     f"Données : {long('Données', 'Encaissements et dépenses par mois, ou joignez le fichier')}\n"
     f"Principales-dépenses : {t('Principales-dépenses', 'ex. salaires, loyer, matières premières')}\n"
     f"Hypothèses : {long('Hypothèses', 'ex. +10 % de ventes au printemps, embauche en mars')}\n\n"
     "Donne : situation actuelle, dépense nette moyenne par mois, nombre de mois couverts par la trésorerie, "
     "tendances inquiétantes, dépenses à optimiser, projection sur 12 mois selon les hypothèses, et les dates où "
     "une décision s'impose. N'utilise que les chiffres fournis. Termine par des recommandations classées par urgence."),
    ("ecarts-budget", "Écarts budgétaires", ["finance"],
     "Analyse les écarts entre le budget et le réalisé.\n\n"
     f"Périmètre : {t('Périmètre', 'ex. atelier de production, 3e trimestre')}\n"
     f"Écarts : {long('Écarts', 'Poste, budget, réalisé, écart en € et en %')}\n"
     f"Contexte : {long('Contexte', 'Ce qui s’est passé sur la période')}\n\n"
     "Pour chaque écart important : causes possibles, part due aux prix et part due aux volumes, caractère "
     "durable ou ponctuel, actions correctives. Les causes sont des hypothèses à vérifier avec la comptabilité, "
     "pas des certitudes. Une section par écart, puis une synthèse."),

    # --- projets et réunions
    ("lancement-projet", "Réunion de lancement de projet", ["réunion", "projet"],
     "Prépare l'ordre du jour d'une réunion de lancement de projet.\n\n"
     f"Projet : {t('Projet', 'ex. nouveau site e-commerce')}\n"
     f"Participants : {t('Participants', 'ex. direction, marketing, agence web')}\n"
     f"Durée : {t('Durée', 'ex. 1 h 30')}\n"
     f"Objectifs : {long('Objectifs', 'Ce que le projet doit atteindre')}\n\n"
     "L'ordre du jour couvre : attentes de chacun, objectifs et périmètre, grandes étapes, rôles, rythme des "
     "points d'avancement, indicateurs de réussite, prochaines étapes. Pour chaque séquence : durée, animateur, "
     "résultat attendu. Réponds par un tableau."),
    ("plan-projet", "Plan de projet", ["projet"],
     "Construis un plan de projet par phases.\n\n"
     f"Projet : {t('Projet', 'ex. ouverture d’une deuxième boutique')}\n"
     f"Objectif : {t('Objectif', 'ex. ouverture avant le 1er juin')}\n"
     f"Contraintes : {long('Contraintes', 'Échéances, budget, obligations')}\n"
     f"Équipe : {t('Équipe', 'ex. 2 personnes à mi-temps')}\n\n"
     "Découpe en phases (cadrage, réalisation, lancement). Pour chacune : objectif mesurable, livrables, "
     "responsable, indicateurs, dépendances. N'invente pas de dates : appuie-toi sur les contraintes fournies et "
     "liste les dates à décider. Réponds par phase."),

    # --- images
    ("logo-minimaliste", "Pistes de logo", ["image"],
     "Propose des pistes de logo minimaliste et génère-les.\n\n"
     f"Marque : {t('Marque', 'ex. Atelier Lumen, luminaires sur mesure')}\n"
     f"Idée : {t('Idée', 'ex. artisanat, lumière douce')}\n"
     f"Couleur : {t('Couleur', 'ex. bleu nuit')}\n"
     f"À-éviter : {t('À-éviter', 'ex. ampoule, style enfantin')}\n\n"
     "Génère 3 symboles faits de formes géométriques simples, lisibles en très petit, en aplats, 2 couleurs au "
     "plus, sans dégradé, ombre ni effet 3D, chacun sur fond uni. Pour chacun, explique l'idée et où il "
     "fonctionne. Rappelle que l'image générée est une piste : le logo final doit être redessiné en vectoriel "
     "et sa disponibilité vérifiée (marques déposées)."),
    ("declinaisons-logo", "Déclinaisons d'un logo", ["image"],
     "Décline le logo joint sans changer son dessin.\n\n"
     f"Marque : {t('Marque', 'ex. Atelier Lumen')}\n"
     f"Couleurs : {t('Couleurs', 'ex. bleu nuit #1B2A41 et sable #E8D8C3')}\n"
     f"Usages : {t('Usages', 'ex. site, réseaux sociaux, tampon')}\n\n"
     "Crée : une version noire sur fond blanc, une version blanche sur fond noir, une icône simplifiée lisible "
     "à 32 pixels, un format horizontal (symbole à gauche, nom à droite) et un format carré. Une image par "
     "version, sur fond uni. Garde strictement le dessin d'origine."),
    ("photo-produit", "Photo produit", ["image", "marketing"],
     "Retouche la photo jointe pour une fiche produit.\n\n"
     f"Produit : {t('Produit', 'ex. théière en fonte')}\n"
     f"Matière : {t('Matière', 'ex. fonte noire mate')}\n"
     f"Fond : {t('Fond', 'ex. blanc uni, format carré')}\n\n"
     "Garde exactement la couleur, la forme, les proportions, les étiquettes et le logo du produit, sans masquer "
     "ses défauts réels (la photo doit rester fidèle pour l'acheteur). Remplace le fond, retire les éléments "
     "parasites, uniformise la lumière. Rends l'image et la liste des retouches faites."),
]


# Commandes renommees ou retirees : supprimees d'Open WebUI par ./stack prompts.
RETIRES = ["kickoff-projet", "analyse-cashflow"]


def main():
    vus = set()
    sortie = []
    for commande, nom, tags, contenu in PROMPTS:
        assert commande not in vus, commande
        vus.add(commande)
        sortie.append({"command": commande, "name": nom, "content": contenu, "tags": tags})
    chemin = os.path.join(ROOT, "openwebui-prompts", "prompts.json")
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump({"_doc": "GENERE par scripts/prompts-source.py (modifier la-bas). Prompts proposes a tous : taper / "
                           "dans le chat. Synchronises par ./stack prompts ; le depot fait foi.",
                   "retires": RETIRES, "prompts": sortie}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("%d prompts ecrits dans %s" % (len(sortie), os.path.relpath(chemin, ROOT)))


if __name__ == "__main__":
    main()
