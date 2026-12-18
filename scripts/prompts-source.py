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


def fiche(intro, champs, livrables, fin=SANS_INVENTION):
    """Gabarit commun : intro, champs a remplir (libelle, exemple[, 'long'] ou (libelle, 'choix', options)), livrables."""
    lignes = []
    for c in champs:
        nom, ex = c[0], c[1]
        if len(c) > 2 and c[2] == "choix":
            lignes.append("%s : %s" % (nom.replace("-", " "), choix(nom, *ex)))
        elif len(c) > 2 and c[2] == "long":
            lignes.append("%s :\n%s" % (nom.replace("-", " "), long(nom, ex)))
        else:
            lignes.append("%s : %s" % (nom.replace("-", " "), t(nom, ex)))
    return intro + "\n\n" + "\n".join(lignes) + "\n\nLivrables : " + livrables + "\n" + fin


PRO = "À faire relire par un professionnel avant tout usage officiel. " + SANS_INVENTION

# Sections reprises de la bibliotheque « 105 prompts » (7 categories), reecrites et adaptees en francais :
# redaction, marketing et ventes, recherche et analyse, strategie, reseaux sociaux, productivite.
# Le tag sert de section dans la liste deroulante.
NOUVEAUX = [
    # --- redaction
    ("article-blog", "Article de blog", ["rédaction"],
     fiche("Rédige un article de blog optimisé pour le référencement.",
           [("Sujet", "ex. comment choisir sa pompe à chaleur"), ("Public", "ex. propriétaires de maison, 40-60 ans"),
            ("Mot-clé", "ex. pompe à chaleur prix"), ("Ton", ("cordial", "expert", "pédagogue"), "choix")],
           "3 titres au choix, introduction accrocheuse, 5 à 7 intertitres, 1 200 à 1 500 mots, exemples concrets, "
           "conclusion avec appel à l'action, méta-description de 155 caractères.")),
    ("newsletter", "Newsletter", ["rédaction", "marketing"],
     fiche("Rédige une newsletter qui se lit jusqu'au bout.",
           [("Sujet", "ex. le point du mois sur nos chantiers"), ("Public", "ex. clients et prospects"),
            ("Contenu", "Les infos, actualités ou offres à y mettre", "long")],
           "5 objets d'e-mail au choix, accroche, 3 blocs courts, un appel à l'action unique, phrase d'aperçu.")),
    ("page-de-vente", "Page de vente", ["rédaction", "vente"],
     fiche("Rédige une page de vente qui convainc sans survendre.",
           [("Offre", "ex. formation de 2 jours à la gestion du stress"), ("Client-idéal", "ex. managers de PME"),
            ("Bénéfices", "Les résultats concrets pour le client", "long"), ("Prix", "ex. 890 € HT")],
           "titre et sous-titre, problème du client, solution, bénéfices, objections et réponses, garanties, "
           "appel à l'action. Aucun témoignage ni chiffre inventé : laisse des emplacements [à compléter].")),
    ("script-video", "Script de vidéo", ["rédaction", "réseaux-sociaux"],
     fiche("Écris le script d'une vidéo.",
           [("Sujet", "ex. 3 erreurs avant de rénover une salle de bain"), ("Durée", "ex. 5 minutes"),
            ("Public", "ex. particuliers"), ("Ton", ("direct", "pédagogue", "léger"), "choix")],
           "3 accroches possibles, script complet avec indications de plan, découpage par minute, appel à l'action final, "
           "titre et description pour la mise en ligne.")),
    ("communique-presse", "Communiqué de presse", ["rédaction", "marketing"],
     fiche("Rédige un communiqué de presse.",
           [("Annonce", "ex. ouverture de notre deuxième agence à Nantes"), ("Entreprise", "ex. nom, activité, ville"),
            ("Faits", "Dates, chiffres, citations autorisées", "long")],
           "titre, chapô, corps en pyramide inversée, citation à valider [à compléter], « à propos » de l'entreprise, contact presse.")),
    ("etude-de-cas", "Étude de cas client", ["rédaction", "vente"],
     fiche("Rédige une étude de cas client.",
           [("Client", "ex. boulangerie Martin, Lyon"), ("Problème", "Situation de départ du client", "long"),
            ("Solution", "Ce que vous avez mis en place", "long"), ("Résultats", "Résultats réels et chiffrés si disponibles", "long")],
           "titre, contexte, défi, solution, résultats, citation client à faire valider, conclusion. Utilise uniquement "
           "les résultats fournis.")),
    ("texte-publicite", "Textes de publicité", ["rédaction", "marketing"],
     fiche("Écris des textes de publicité en ligne.",
           [("Produit", "ex. cours de yoga en entreprise"), ("Public", "ex. DRH de PME"),
            ("Plateforme", ("Google", "Facebook/Instagram", "LinkedIn"), "choix")],
           "5 variantes : titre, texte principal, appel à l'action, en respectant les limites de caractères de la plateforme, "
           "avec l'angle de chaque variante (gain, problème, preuve, urgence honnête, curiosité).")),
    ("sequence-bienvenue", "Séquence d'e-mails de bienvenue", ["rédaction", "mail"],
     fiche("Écris une séquence de 5 e-mails de bienvenue pour un nouvel abonné ou client.",
           [("Entreprise", "ex. cabinet de conseil en gestion"), ("Objectif", "ex. obtenir un premier rendez-vous"),
            ("Ton", ("chaleureux", "professionnel", "décontracté"), "choix")],
           "pour chaque e-mail : jour d'envoi, objet, texte de 100 à 150 mots, un seul appel à l'action.")),
    ("dossier-subvention", "Dossier de demande de subvention", ["rédaction", "finance"],
     fiche("Aide-moi à rédiger un dossier de demande de subvention ou d'appel à projets.",
           [("Projet", "ex. équiper l'atelier d'une machine moins énergivore"), ("Financeur", "ex. Région, Bpifrance, ADEME"),
            ("Montant", "ex. 40 000 € demandés sur 120 000 € de budget"), ("Éléments", "Objectifs, calendrier, impact attendu", "long")],
           "résumé du projet, contexte et besoin, objectifs mesurables, plan d'action et calendrier, budget, impact, "
           "indicateurs de suivi, points à vérifier dans le règlement du financeur.", PRO)),
    ("bio-presentation", "Présentation professionnelle", ["rédaction"],
     fiche("Rédige ma présentation professionnelle.",
           [("Nom", "ex. Léa Martin"), ("Parcours", "Métier, expériences, réalisations réelles", "long"),
            ("Usage", ("site web", "LinkedIn", "conférence"), "choix")],
           "3 versions (courte de 50 mots, moyenne de 120 mots, longue de 250 mots) à la 1re et à la 3e personne.")),

    # --- marketing et ventes
    ("positionnement-marque", "Positionnement de marque", ["marketing", "stratégie"],
     fiche("Formule le positionnement de ma marque.",
           [("Entreprise", "ex. bureau d'études thermiques à Toulouse"), ("Cible", "ex. constructeurs de maisons"),
            ("Concurrents", "ex. 3 acteurs locaux et ce qu'ils promettent"), ("Atouts", "Ce que vous faites mieux, preuves à l'appui", "long")],
           "déclaration de positionnement en une phrase, proposition de valeur, 3 piliers de message, ton de voix, "
           "ce qu'il faut éviter de dire, 3 slogans possibles.")),
    ("persona-client", "Portrait du client idéal", ["marketing"],
     fiche("Construis le portrait détaillé de mon client idéal (persona).",
           [("Activité", "ex. cabinet d'architecture"), ("Clients-actuels", "Qui achète déjà, pourquoi, ce qu'ils disent", "long")],
           "profil, objectifs, frustrations, objections à l'achat, où il s'informe, mots qu'il emploie, déclencheurs d'achat, "
           "3 questions à lui poser pour valider ce portrait. Signale ce qui est une hypothèse.")),
    ("strategie-contenu", "Stratégie de contenu", ["marketing"],
     fiche("Construis une stratégie de contenu sur 3 mois.",
           [("Activité", "ex. cabinet comptable pour artisans"), ("Cible", "ex. artisans du bâtiment"),
            ("Objectif", "ex. 20 demandes de rendez-vous par mois"), ("Temps-disponible", "ex. 3 heures par semaine")],
           "piliers de contenu, formats et canaux adaptés au temps disponible, calendrier des 12 semaines, 20 idées de sujets, "
           "indicateurs de suivi.")),
    ("analyse-concurrents", "Analyse de la concurrence", ["marketing", "stratégie"],
     fiche("Analyse mes concurrents à partir des informations que je fournis (et de ta recherche web si elle est disponible).",
           [("Activité", "ex. location de salles de séminaire à Bordeaux"), ("Concurrents", "Noms et sites, un par ligne", "long")],
           "tableau comparatif (offre, prix, positionnement, points forts, faiblesses), espaces non occupés, 3 façons de se différencier, "
           "risques. Cite la source de chaque information et signale ce qui n'a pas pu être vérifié.")),
    ("lead-magnet", "Contenu gratuit pour capter des contacts", ["marketing"],
     fiche("Imagine un contenu gratuit (guide, checklist, modèle) qui donne envie de laisser ses coordonnées.",
           [("Public", "ex. gérants de restaurants"), ("Problème", "ex. maîtriser le coût matière"),
            ("Format", ("checklist", "guide PDF", "modèle à copier", "mini-vidéo"), "choix")],
           "5 idées classées, plan détaillé de la meilleure, titre, texte de la page de téléchargement, e-mail de livraison, "
           "3 e-mails de suite.")),
    ("campagne-google-ads", "Campagne Google Ads", ["marketing"],
     fiche("Prépare une campagne Google Ads.",
           [("Offre", "ex. dépannage plomberie 24 h/24 à Lille"), ("Zone", "ex. Lille et métropole"),
            ("Budget-mensuel", "ex. 600 €")],
           "groupes d'annonces, mots-clés (exacts, expression) et mots-clés à exclure, 3 annonces par groupe (titres et descriptions "
           "aux bonnes longueurs), extensions, enchères conseillées, indicateurs à suivre.")),
    ("parrainage", "Programme de parrainage", ["marketing", "vente"],
     fiche("Conçois un programme de parrainage client.",
           [("Activité", "ex. cabinet dentaire"), ("Panier-moyen", "ex. 450 €"), ("Marge", "ex. 40 %")],
           "mécanisme et récompense (cohérente avec la marge), règles, message pour proposer le parrainage, texte de la page, "
           "suivi, risques à éviter.")),
    ("lancement-produit", "Lancement de produit ou d'offre", ["marketing", "projet"],
     fiche("Prépare le lancement d'un produit ou d'une offre.",
           [("Offre", "ex. nouveau contrat de maintenance annuel"), ("Date", "ex. 15 mars"),
            ("Canaux", "ex. e-mail, LinkedIn, appels clients")],
           "plan jour par jour (3 semaines avant, jour J, 2 semaines après), messages par canal, liste de tâches avec responsable "
           "[à compléter], indicateurs, plan B.")),
    ("demande-temoignage", "Demande de témoignage client", ["vente", "mail"],
     fiche("Écris des messages pour obtenir un témoignage ou un avis client.",
           [("Client", "ex. M. Petit, satisfait de la rénovation de sa cuisine"), ("Canal", ("e-mail", "SMS", "WhatsApp"), "choix")],
           "message initial, relance, 3 questions simples qui donnent un bon témoignage, texte de remerciement.")),
    ("reactivation-clients", "Réactivation de clients dormants", ["vente", "mail"],
     fiche("Écris une campagne pour réveiller d'anciens clients.",
           [("Activité", "ex. garage automobile"), ("Inactivité", "ex. clients sans visite depuis 12 mois"),
            ("Offre", "ex. contrôle gratuit, ou laisser vide")],
           "3 messages (rappel, valeur, dernière chance honnête) avec objets, ton adapté, critères pour segmenter la liste, "
           "mesure du résultat.")),
    ("strategie-prix", "Stratégie de prix", ["vente", "stratégie"],
     fiche("Aide-moi à fixer ou revoir mes prix.",
           [("Offre", "ex. forfait d'entretien de jardin"), ("Coûts", "Coût de revient, temps passé, marge visée", "long"),
            ("Marché", "Prix des concurrents connus")],
           "méthodes possibles (coût, valeur, marché), 3 scénarios de prix avec marge, offre à 3 niveaux, arguments pour justifier "
           "le prix, tests à faire. Calcule à partir de mes chiffres seulement.")),
    ("audit-marketing", "Audit marketing", ["marketing"],
     fiche("Fais l'audit de mon marketing actuel.",
           [("Activité", "ex. cabinet de kinésithérapie"), ("Existant", "Site, réseaux, annonces, e-mails, résultats connus", "long")],
           "points forts, points faibles, 10 actions classées par effort et impact, les 3 à lancer cette semaine, "
           "indicateurs à installer.")),

    # --- recherche et analyse
    ("rapport-recherche", "Rapport de recherche", ["recherche"],
     fiche("Rédige un rapport de recherche structuré sur un sujet. Utilise la recherche web si elle est disponible et cite tes sources.",
           [("Sujet", "ex. réglementation sur les bornes de recharge en copropriété"), ("Usage", "ex. décision interne, client")],
           "synthèse de 200 mots, contexte, état des lieux chiffré et sourcé, tendances, risques et opportunités, recommandations, "
           "liste des sources avec liens. Indique le niveau de confiance de chaque affirmation.")),
    ("analyse-donnees", "Analyse de données", ["recherche", "finance"],
     fiche("Analyse ces données et dis-m'en l'essentiel.",
           [("Données", "Collez le tableau ou joignez le fichier", "long"), ("Question", "ex. quels produits perdent de la marge ?")],
           "tendances et écarts repérés, chiffres clés recalculés, graphiques conseillés, conséquences pour l'activité, "
           "3 hypothèses à vérifier, problèmes de qualité des données.")),
    ("etude-marche", "Étude de marché", ["recherche", "stratégie"],
     fiche("Réalise une étude de marché. Utilise la recherche web si disponible et cite tes sources.",
           [("Marché", "ex. services à domicile pour seniors en Bretagne"), ("Projet", "ex. ouvrir une agence")],
           "taille et croissance, segments de clients, besoins, concurrents, canaux de distribution, réglementation, obstacles à "
           "l'entrée, indicateurs à suivre, questions à poser lors d'enquêtes.")),
    ("questionnaire-etude", "Questionnaire et guide d'entretien", ["recherche"],
     fiche("Conçois un questionnaire et un guide d'entretien.",
           [("Objectif", "ex. comprendre pourquoi des clients ne reviennent pas"), ("Public", "ex. anciens clients")],
           "questionnaire de 15 à 20 questions variées (échelles, choix, questions ouvertes), guide d'entretien de 10 questions "
           "avec relances, critères pour choisir les participants, grille d'analyse des réponses.")),
    ("verifier-affirmation", "Vérifier une affirmation", ["recherche"],
     fiche("Vérifie cette affirmation comme un journaliste. Utilise la recherche web si disponible.",
           [("Affirmation", "L'affirmation ou le chiffre à vérifier", "long")],
           "ce qu'il faut prouver, signaux d'alerte, sources fiables qui confirmeraient ou démentiraient (avec liens), "
           "formulations trompeuses fréquentes, niveau de confiance de 1 à 5, verdict motivé.")),
    ("resume-etude", "Résumé d'une étude ou d'un article", ["recherche"],
     fiche("Explique cette étude ou cet article à un lecteur non spécialiste.",
           [("Texte", "Collez le texte ou joignez le document", "long")],
           "résumé en 200 mots, pourquoi cela compte, méthode en termes simples, résultats principaux, limites, questions sans réponse, "
           "degré de confiance selon la méthode.")),
    ("swot", "Analyse SWOT", ["stratégie", "recherche"],
     fiche("Fais une analyse SWOT approfondie.",
           [("Sujet", "ex. mon entreprise, un produit ou un projet"), ("Éléments", "Ce que tu sais : marché, équipe, finances, concurrence", "long")],
           "forces, faiblesses, opportunités, menaces (6 à 8 points précis chacun), croisements (forces-opportunités, etc.), "
           "matrice de priorités, 3 enseignements, actions à 30, 60 et 90 jours.")),
    ("tendances-secteur", "Tendances d'un secteur", ["recherche", "stratégie"],
     fiche("Analyse les tendances de mon secteur pour les 3 prochaines années. Utilise la recherche web si disponible et cite tes sources.",
           [("Secteur", "ex. artisanat du bâtiment en France")],
           "5 grandes tendances, évolutions technologiques et réglementaires, comportement des clients, nouveaux modèles économiques, "
           "compétences à développer, conséquences concrètes pour une petite entreprise.")),
    ("analyse-presse", "Analyse d'une couverture médiatique", ["recherche"],
     fiche("Analyse la façon dont les médias traitent ce sujet. Utilise la recherche web si disponible.",
           [("Sujet", "ex. la hausse des prix de l'énergie")],
           "diversité des sources, sources primaires ou secondaires, angles et cadrages, ce qui manque, différences entre médias, "
           "compléments à chercher pour se faire un avis.")),
    ("question-recherche", "Préciser une question d'étude", ["recherche"],
     fiche("Aide-moi à transformer un sujet vague en question d'étude précise.",
           [("Sujet", "ex. le télétravail dans les PME")],
           "5 formulations de la question (du large au précis), évaluation de chacune (faisabilité, intérêt, originalité), "
           "hypothèse, méthode, limites du périmètre.")),

    # --- strategie et gestion
    ("business-plan", "Business plan", ["stratégie", "finance"],
     fiche("Prépare la structure d'un business plan.",
           [("Projet", "ex. atelier de réparation de vélos électriques"), ("Éléments", "Marché, clientèle, ressources, financement envisagé", "long")],
           "résumé, problème et solution, marché, modèle économique, concurrence, plan commercial, organisation, prévisions sur 3 ans "
           "(hypothèses à valider), besoin de financement, risques.", PRO)),
    ("objectifs-okr", "Objectifs et résultats clés (OKR)", ["stratégie"],
     fiche("Construis des OKR (objectifs et résultats clés).",
           [("Périmètre", "ex. entreprise de 12 personnes"), ("Période", "ex. trimestre prochain"),
            ("Priorités", "Ce qui compte le plus sur la période", "long")],
           "3 objectifs d'entreprise, 3 à 4 résultats clés mesurables chacun, déclinaison par équipe, méthode de notation, "
           "rythme de suivi, erreurs courantes à éviter.")),
    ("modele-financier", "Trame de prévisionnel financier", ["finance", "stratégie"],
     fiche("Prépare la trame d'un prévisionnel financier.",
           [("Activité", "ex. cabinet de coaching"), ("Hypothèses", "Prix, volumes, charges déjà connus", "long")],
           "hypothèses de revenus, structure des coûts, compte de résultat prévisionnel, plan de trésorerie, seuil de rentabilité, "
           "indicateurs clés, variables à tester en scénarios.", PRO)),
    ("pitch-investisseurs", "Présentation pour investisseurs ou banquier", ["stratégie", "finance"],
     fiche("Prépare le plan d'une présentation de financement.",
           [("Projet", "ex. nom et activité"), ("Besoin", "ex. 150 000 € pour 3 ans"), ("Interlocuteur", ("investisseur", "banquier", "partenaire"), "choix")],
           "plan diapositive par diapositive (problème, solution, marché, modèle, traction, équipe, concurrence, finances, demande), "
           "message clé, données à fournir et ce qu'attend l'interlocuteur à chaque étape.")),
    ("procedure-sop", "Procédure interne", ["stratégie", "projet"],
     fiche("Rédige une procédure opérationnelle claire.",
           [("Tâche", "ex. traiter une réclamation client"), ("Entreprise", "ex. magasin de bricolage, 8 salariés"),
            ("Déroulé-actuel", "Comment cela se passe aujourd'hui", "long")],
           "titre et responsable, objectif, déclencheur, étapes numérotées avec verbes d'action, cas particuliers, outils nécessaires, "
           "points de contrôle, erreurs fréquentes, date de révision.")),
    ("proposition-commerciale", "Proposition commerciale", ["vente", "rédaction"],
     fiche("Rédige une proposition commerciale complète.",
           [("Client", "ex. SARL Dupont, négoce de matériaux"), ("Situation", "Son besoin et son contexte", "long"),
            ("Prestation", "Ce que vous proposez"), ("Prix", "ex. 4 200 € HT")],
           "résumé, compréhension de la situation, solution, périmètre détaillé, méthode, calendrier avec jalons, investissement avec options, "
           "références à ajouter [à compléter], conditions et prochaines étapes.")),
    ("ordre-du-jour", "Ordre du jour et suivi de réunion", ["réunion"],
     fiche("Prépare l'ordre du jour et le suivi d'une réunion.",
           [("Réunion", "ex. point hebdomadaire de l'équipe commerciale"), ("Durée", "ex. 45 minutes"), ("Sujets", "Ce qu'il faut traiter", "long")],
           "ordre du jour minuté avec responsables et préparation demandée, conseils d'animation, trame de relevé de décisions, "
           "tableau des actions, e-mail de suivi.")),
    ("plan-de-crise", "Plan de communication de crise", ["stratégie", "rédaction"],
     fiche("Prépare un plan de communication de crise.",
           [("Entreprise", "ex. restaurant de 30 couverts"), ("Crise", "ex. intoxication alimentaire signalée, avis négatifs en ligne")],
           "protocole des 24 premières heures, liste des publics à informer par priorité, 3 versions de message d'attente, "
           "script interne, réponses aux réseaux sociaux, questions probables des médias, reconstruction de la confiance.", PRO)),
    ("accord-partenariat", "Trame d'accord de partenariat", ["juridique", "stratégie"],
     fiche("Établis la trame d'un accord de partenariat.",
           [("Partie-A", "ex. notre société"), ("Partie-B", "ex. le partenaire"), ("Objet", "ex. vente conjointe d'une offre")],
           "objet et durée, rôles de chacun, répartition des revenus ou des coûts, propriété intellectuelle, confidentialité, indicateurs de "
           "performance, sortie, règlement des différends, points sensibles à négocier.", PRO)),
    ("parcours-client", "Parcours d'accueil d'un nouveau client", ["vente", "projet"],
     fiche("Conçois le parcours d'accueil d'un nouveau client.",
           [("Offre", "ex. abonnement de maintenance informatique"), ("Délai-de-valeur", "ex. première intervention sous 7 jours")],
           "jour 1, première semaine, premier mois, relances automatiques et interventions humaines, 6 e-mails d'accueil, "
           "indicateurs (délai avant première valeur, taux d'activation), enquête de satisfaction.")),
    ("preparation-negociation", "Préparation d'une négociation", ["vente", "stratégie"],
     fiche("Prépare-moi à une négociation.",
           [("Interlocuteur", "ex. mon principal fournisseur"), ("Sujet", "ex. baisse de 8 % sur le contrat annuel"),
            ("Contexte", "Rapports de force, historique, alternatives", "long")],
           "ma meilleure alternative et la sienne, objectif et limites, ouverture, concessions échelonnées, objections probables avec réponses, "
           "échanges gagnant-gagnant, ce que je ne céderai pas, conclusion et trace écrite.")),
    ("audit-croissance-ca", "Audit des leviers de chiffre d'affaires", ["stratégie", "finance"],
     fiche("Audite mes leviers de croissance du chiffre d'affaires.",
           [("Activité", "ex. cabinet d'expertise comptable"), ("Chiffre-affaires", "ex. 650 000 € par an"), ("Chiffres", "Clients, panier moyen, fidélité", "long")],
           "sources de revenus actuelles et possibles, optimisation des prix, coût d'acquisition, fidélisation, ventes complémentaires, "
           "gains rapides sous 90 jours, chantiers de 6 à 12 mois, simulation d'objectif. Calcule à partir de mes chiffres uniquement.")),
    ("plan-cession", "Préparer la cession de son entreprise", ["stratégie", "finance"],
     fiche("Aide-moi à préparer la cession ou la transmission de mon entreprise.",
           [("Activité", "ex. imprimerie de 15 salariés"), ("Horizon", "ex. dans 3 ans")],
           "options (vente, transmission familiale, reprise par les salariés), méthodes de valorisation, leviers de valeur à renforcer, "
           "remise en ordre financière, documents à préparer, calendrier, recherche de repreneurs, points fiscaux à voir avec un expert.", PRO)),

    # --- reseaux sociaux
    ("accroches-linkedin", "Accroches pour post LinkedIn", ["réseaux-sociaux"],
     fiche("Écris des accroches de première ligne pour un post LinkedIn.",
           [("Sujet", "ex. la hausse des délais de livraison"), ("Cible", "ex. responsables achats")],
           "20 accroches de styles variés (affirmation à contre-courant, chiffre fourni, retour d'expérience, question, liste), "
           "le style de chacune, et les 5 meilleures avec explication. Aucun chiffre inventé.")),
    ("thread-x", "Fil de messages X (Twitter)", ["réseaux-sociaux"],
     fiche("Écris un fil de 10 à 12 messages.",
           [("Sujet", "ex. 7 erreurs en rénovation énergétique")],
           "message 1 accroche, un enseignement par message (280 caractères maximum), message de synthèse, message d'appel à l'action ; "
           "phrases courtes, chaque message compréhensible seul.")),
    ("carrousel-instagram", "Carrousel Instagram ou LinkedIn", ["réseaux-sociaux"],
     fiche("Écris un carrousel de 10 diapositives.",
           [("Sujet", "ex. préparer son jardin pour l'hiver"), ("Public", "ex. particuliers")],
           "diapositive 1 accroche, 2 à 8 un conseil chacune (titre, 2 lignes, idée visuelle), 9 résumé, 10 appel à l'action ; "
           "légende de 150 mots, 10 hashtags, texte de la couverture.")),
    ("script-reel", "Script de vidéo courte (Reels, TikTok, Shorts)", ["réseaux-sociaux"],
     fiche("Écris un script de vidéo courte de 45 à 60 secondes.",
           [("Sujet", "ex. astuce pour éviter les factures de chauffage trop élevées"), ("Public", "ex. propriétaires")],
           "accroche (0-3 s), problème, 3 conseils rapides, appel à l'action, plans à tourner, texte à l'écran, type de musique.")),
    ("idees-videos-courtes", "25 idées de vidéos courtes", ["réseaux-sociaux"],
     fiche("Trouve 25 idées de vidéos courtes.",
           [("Activité", "ex. boulangerie artisanale")],
           "pour chaque idée : concept, accroche des 2 premières secondes, format, intérêt estimé ; organisées par thème ; "
           "3 idées de série récurrente.")),
    ("titres-youtube", "Titres et miniature YouTube", ["réseaux-sociaux"],
     fiche("Propose des titres et une miniature pour une vidéo.",
           [("Sujet", "ex. comment isoler ses combles seul")],
           "5 titres de styles différents (curiosité, chiffre, bénéfice, émotion), brief de miniature pour le meilleur (mise en page, "
           "texte de 4 mots maximum, expression, couleurs), variante pour test, ce qu'il faut éviter.")),
    ("calendrier-reseaux", "Calendrier de réseaux sociaux sur 30 jours", ["réseaux-sociaux", "marketing"],
     fiche("Prépare un calendrier de publication sur 30 jours.",
           [("Marque", "ex. cabinet vétérinaire de Rouen"), ("Réseaux", "ex. Instagram et Facebook"), ("Temps-disponible", "ex. 2 heures par semaine")],
           "thème de chaque semaine, publication quotidienne ou adaptée au temps disponible, répartition (conseil, coulisses, offre, preuve), "
           "modèle de légende par type, activités d'échange, meilleurs horaires.")),
    ("animer-communaute", "Animer une communauté", ["réseaux-sociaux"],
     fiche("Conçois un plan d'animation de communauté.",
           [("Marque", "ex. club d'entrepreneurs locaux"), ("Plateformes", "ex. LinkedIn et WhatsApp")],
           "positionnement et valeurs, accueil des nouveaux, rendez-vous hebdomadaires, contenus des membres, reconnaissance, règles de modération, "
           "indicateurs de vitalité, calendrier d'événements.")),
    ("message-collaboration", "Messages pour proposer une collaboration", ["réseaux-sociaux", "vente"],
     fiche("Écris des messages pour proposer une collaboration.",
           [("Activité", "ex. studio de photographie culinaire"), ("Partenaire-visé", "ex. restaurateurs et traiteurs")],
           "premier message court qui apporte de la valeur, relance après 5 jours, proposition détaillée, réponses aux oui, non et peut-être, "
           "comment trouver des partenaires, critères d'un bon partenaire.")),
    ("hashtags", "Stratégie de hashtags", ["réseaux-sociaux"],
     fiche("Établis une stratégie de hashtags.",
           [("Activité", "ex. fleuriste"), ("Plateforme", ("Instagram", "LinkedIn", "TikTok"), "choix")],
           "5 niveaux de popularité, 10 hashtags par niveau, 3 jeux prêts à l'emploi, hashtags à éviter, suivi des résultats. "
           "Précise que la popularité est à vérifier sur la plateforme.")),
    ("preuve-sociale", "Campagne de preuve sociale", ["réseaux-sociaux", "marketing"],
     fiche("Conçois une campagne de preuve sociale.",
           [("Offre", "ex. salon de coiffure"), ("Matière-disponible", "Avis, photos avant/après autorisées, témoignages", "long")],
           "contenus clients, modèles de publication avant/après, réutilisation des avis en visuels, série « client du mois », "
           "calendrier, indicateurs. Rappelle de demander l'accord des clients.")),
    ("optimiser-profils", "Optimiser ses profils en ligne", ["réseaux-sociaux"],
     fiche("Optimise mes profils de réseaux sociaux.",
           [("Nom", "ex. Léa Martin ou nom de la marque"), ("Activité", "ex. architecte d'intérieur"), ("Réseaux", "ex. Instagram, LinkedIn")],
           "pour chaque réseau : texte de présentation à la bonne longueur avec mots-clés et appel à l'action, nom d'utilisateur, conseils de photo, "
           "section « à la une » ou « stories à la une », lien unique, bannière.")),
    ("reagir-tendance", "Rebondir sur une tendance", ["réseaux-sociaux"],
     fiche("Aide-moi à rebondir sur une tendance sans paraître opportuniste.",
           [("Tendance", "Décrivez la tendance ou le sujet du moment"), ("Marque", "ex. épicerie fine")],
           "lien avec mon activité, 5 angles pertinents, légendes types, à faire et à ne pas faire, bon moment pour publier, "
           "comment rester naturel. Dis si la tendance est mauvaise pour la marque.")),
    ("plan-live", "Plan d'un live", ["réseaux-sociaux"],
     fiche("Prépare un direct (live).",
           [("Marque", "ex. cave à vins"), ("Plateforme", "ex. Instagram ou LinkedIn"), ("Thème", "ex. dégustation de 3 vins de saison")],
           "avant : posts d'annonce sur 3 jours, titre ; trame minutée, matériel, interactions toutes les 10 minutes, appels à l'action ; "
           "gestion des commentaires négatifs ; après : extraits, légendes, suite à donner.")),

    # --- productivite personnelle
    ("planning-journee", "Organisation de ma journée", ["productivité"],
     fiche("Conçois un système d'organisation quotidienne adapté à ma situation.",
           [("Situation", "Métier, contraintes, ce qui me fait perdre du temps", "long"), ("Type-de-travail", "ex. bureau, terrain, mixte")],
           "routine du matin, rituel de planification de 15 minutes, blocs de temps, matrice urgent/important, gestion de l'énergie, "
           "bilan du soir, point hebdomadaire, indicateurs simples.")),
    ("objectifs-personnels", "Fixer des objectifs", ["productivité"],
     fiche("Transforme mes envies en objectifs réalisables.",
           [("Période", "ex. 12 prochains mois"), ("Domaines", "ex. carrière, santé, finances")],
           "pour chaque domaine : objectif au format SMART, raison profonde (5 pourquoi), jalons à 90 jours, plan hebdomadaire, habitude "
           "quotidienne, obstacles et parades, suivi.")),
    ("plan-apprentissage", "Plan d'apprentissage", ["productivité"],
     fiche("Crée un plan pour apprendre plus vite.",
           [("Sujet", "ex. maîtriser un tableur pour la gestion"), ("Durée", "ex. 3 mois"), ("Temps-par-semaine", "ex. 4 heures")],
           "découpage en compétences, ressources classées, pratique délibérée, révisions espacées, projets par étapes, boucle de retour, "
           "tests de connaissance, pièges courants.")),
    ("aide-decision", "Aide à la décision", ["productivité", "stratégie"],
     fiche("Aide-moi à prendre une décision.",
           [("Décision", "Décrivez-la avec les options", "long"), ("Délai", "ex. d'ici vendredi")],
           "analyse à 10 minutes, 10 mois et 10 ans, scénario d'échec imaginé à l'avance, coût d'opportunité, cohérence avec mes valeurs, "
           "décision réversible ou non, informations manquantes, biais possibles, recommandation argumentée.")),
    ("plan-carriere", "Plan de carrière", ["rh", "productivité"],
     fiche("Établis un plan de carrière sur 2 ans.",
           [("Poste-actuel", "ex. responsable d'atelier"), ("Poste-visé", "ex. directeur de site"), ("Secteur", "ex. industrie")],
           "écart de compétences, compétences prioritaires par trimestre, réseau à construire, projets visibles à porter, mentors, "
           "marque personnelle, moment pour négocier sa rémunération, jalons.")),
    ("systeme-habitudes", "Construire une habitude", ["productivité"],
     fiche("Conçois un système pour installer une habitude durable.",
           [("Objectif", "ex. faire du sport 3 fois par semaine"), ("Contraintes", "ex. horaires décalés")],
           "habitudes à enchaîner avec ma routine, boucle signal-routine-récompense, aménagement de l'environnement, version minimale les "
           "jours difficiles, suivi, plan en cas de rupture, progression à 30, 60 et 90 jours.")),
    ("reseau-professionnel", "Développer son réseau professionnel", ["productivité", "vente"],
     fiche("Construis ma stratégie de réseau professionnel.",
           [("Métier", "ex. consultant en organisation"), ("Objectif", "ex. trouver 5 clients dans la région")],
           "cartographie des relations utiles, messages d'approche (réseau chaud ou froid), façon d'apporter d'abord de la valeur, "
           "suivi des contacts, événements et communautés, calendrier d'entretien du réseau.")),
    ("audit-temps", "Audit de mon temps", ["productivité"],
     fiche("Mène un audit de mon temps.",
           [("Poste", "ex. dirigeant d'une PME de 10 personnes"), ("Difficultés", "ex. trop de réunions, interruptions", "long")],
           "grille de relevé sur 7 jours, méthode d'analyse, sources de perte de temps, tâches à forte et à faible valeur, matrice de "
           "délégation, questions pour auditer les réunions, inventaire des distractions numériques, plan de réinvestissement du temps gagné.")),
    ("budget-perso", "Budget personnel", ["finance", "productivité"],
     fiche("Aide-moi à construire un budget personnel (conseils généraux, pas de conseil en investissement personnalisé).",
           [("Revenus", "ex. 2 400 € net par mois"), ("Objectif", "ex. constituer 6 mois d'épargne de précaution"),
            ("Dépenses", "Postes principaux", "long")],
           "répartition du budget (50/30/20 ou autre), épargne de précaution, remboursement des dettes, automatisation de l'épargne, "
           "outils de suivi, bilan annuel. Pour un conseil personnalisé : voir un conseiller agréé.")),
    ("prise-de-parole", "Préparer une prise de parole", ["productivité", "rédaction"],
     fiche("Prépare-moi à une prise de parole.",
           [("Sujet", "ex. présentation des résultats annuels"), ("Public", "ex. 40 salariés"), ("Durée", "ex. 15 minutes")],
           "trame, 3 accroches possibles, 3 messages clés avec exemples, transitions, gestion du trac, 10 questions probables avec réponses, "
           "gestuelle, répétition sur 7 jours, conseils pour les diapositives.")),
    ("journal-guide", "Journal guidé sur 30 jours", ["productivité"],
     fiche("Crée un programme d'écriture personnelle de 30 jours.",
           [("Intention", ("clarté", "croissance", "créativité", "apaisement"), "choix")],
           "semaine 1 connaissance de soi (7 questions), semaine 2 valeurs et vision, semaine 3 obstacles et état d'esprit, semaine 4 passage à l'action ; "
           "conseils matin ou soir, modèle de bilan. Ce n'est pas un suivi thérapeutique.")),
    ("activite-complementaire", "Lancer une activité complémentaire", ["productivité", "stratégie"],
     fiche("Aide-moi à lancer une activité complémentaire en parallèle de mon emploi.",
           [("Domaine", "ex. conseil en rénovation, graphisme"), ("Temps-disponible", "ex. 6 heures par semaine")],
           "3 idées classées (coût de départ, temps, revenu possible), plan de lancement à 30 jours pour la meilleure, trois premiers clients, "
           "tarification, outils gratuits, bases juridiques et fiscales à vérifier, organisation du temps.", PRO)),
    ("suivi-lectures", "Système de lecture et de mémorisation", ["productivité"],
     fiche("Conçois un système pour retenir ce que je lis et apprends.",
           [("Objectif", "ex. monter en compétence en gestion d'équipe")],
           "critères de choix des lectures, méthode de prise de notes, fiche de synthèse (idées et actions), révisions espacées, "
           "organisation des notes (Notion, Obsidian ou papier), mise en pratique, bilan mensuel.")),
    ("retrouver-equilibre", "Retrouver son équilibre (stress, surcharge)", ["productivité"],
     fiche("Propose un plan pour sortir d'une période de stress ou de surcharge (ce n'est pas un avis médical).",
           [("Situation", "Décrivez ce qui se passe", "long")],
           "actions de soulagement cette semaine, repérage de ce qui épuise, temps de repos non négociables, phrases pour poser ses limites "
           "au travail et en privé, renégociation de la charge, habitudes de récupération, aménagement durable ; ressources "
           "professionnelles à envisager (médecin du travail, médecin traitant).")),
    ("marque-personnelle", "Marque personnelle", ["productivité", "marketing"],
     fiche("Construis ma stratégie de marque personnelle.",
           [("Nom", "ex. Léa Martin"), ("Parcours", "Ce qui me distingue", "long"), ("Expertise", "ex. conseil en achats industriels"),
            ("Public", "ex. directeurs de PME")],
           "positionnement, promesse unique, 4 piliers de contenu, histoire personnelle, choix des plateformes, parcours contenu-vers-client, "
           "sujets à incarner, plan de visibilité sur 90 jours, charte de cohérence.")),
]
PROMPTS += NOUVEAUX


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
