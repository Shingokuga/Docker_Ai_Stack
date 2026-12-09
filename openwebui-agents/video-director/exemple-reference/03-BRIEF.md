> **Exemple de brief** (version v1 du projet ; la durée finale est passée de 85 à 127,5 s).

# BRIEF — Pitch de démo Consulting-ai (KM Consult)

FRAMEWORK: HyperFrames (HTML/CSS/GSAP). Pourquoi : outillage complet testé ici, motion design pur (pas de données variables).

## But
Donner envie à un dirigeant de PME de **demander une démonstration** d'une IA privée complète installée chez lui.
Vidéo de démo commerciale pour **Consulting-ai** (marque) / **KM Consult** (société). Pas de site web pour l'instant, **pas de prix**.

## Public
Dirigeants de TPE/PME francophones. Non techniques. Doivent comprendre l'intérêt (confidentialité, un seul outil au lieu de cinq abonnements, des agents qui travaillent, simple à installer et mettre à jour).

## Format
- 1920×1080, 30 fps, français.
- Durée cible **~85 s** (brief source : 60 à 90 s).
- **Pas de voix off** (omnivoice local hors ligne ; v2 possible si Kévin le veut). Le récit passe par le motion, les textes courts à l'écran, la musique et les SFX.
- Ambiance : dynamique, coloré, jamais statique. Graphiques animés, chiffres qui comptent, transitions rythmées sur la musique. On « valse » le client.

## Source de vérité
Un brief de vente fourni par le client (non inclus). Rien d'autre ne doit être affirmé.

## Règles de contenu (impératives)
1. **Zéro nom technique à l'écran** : aucun nom de modèle, d'outil ou de brique logicielle. Uniquement des fonctionnalités et bénéfices métier.
2. **Aucune marque tierce** (OpenAI, ChatGPT, Microsoft, Word/Excel/PowerPoint comme marques, Google, Gmail, Midjourney…). Dire « document texte », « tableur », « présentation », « PDF » ; icônes génériques dessinées en CSS/SVG.
3. **Interface** : une **interface de chat illustrée, originale** (dessinée en CSS/SVG, sans logo ni nom d'un produit existant). Ne jamais dire « interface développée par nous ». Pas de capture d'une interface tierce (nom + licence).
4. **Aucune image générée par IA** (licence). Le chat zébré / roux = illustration vectorielle SVG dessinée dans le code.
5. **Pas de prix, pas de montant en €.** Le compteur de coûts de la scène 2 compte des **abonnements empilés** (× utilisateurs × mois), sans chiffre en euros.
6. **Chiffres autorisés (vérifiés)** : 7 agents · 59 méthodes · 9 bases de connaissances · 4 formats de documents (texte, PDF, tableur, présentation) · 5 boutons d'outils · 1 commande pour installer · 1 commande pour mettre à jour · 28 services assemblés. Aucun autre chiffre inventé. Les graphiques qualitatifs (courbe qui monte vs ligne plate) n'ont **pas** de valeurs d'axe chiffrées.
7. **Formulations interdites** : « aucune donnée ne sort jamais », « fonctionne sur n'importe quel PC », « installé en 5 minutes », « remplace votre avocat/comptable », « 100 % open source », « illimité », « tout est libre de droits », « aucune image interdite ne peut sortir ». Pas de comparaison nominative.
8. **Honnêteté** : seules les recherches web sortent (anonymisées) → mention discrète en scène 6. Les agents « préparent le travail », ils ne remplacent personne. Pas de promesse de vitesse de rendu ni de capacité non prouvée (§13).
9. Option automatisation = jamais dans le récit principal.
10. Rien de privé : pas d'adresse serveur, mot de passe, donnée client réelle. Exemples fictifs (contrat « Société Exemple »…).

## Identité visuelle (hypothèse, à valider)
- Wordmark « Consulting-ai » + « par KM Consult » dessinés en CSS (pas de logo fourni).
- Fond sombre #0B1020 → #121A33, accents : indigo #6366F1, cyan #22D3EE, magenta #EC4899, ambre #F59E0B, vert #10B981, blanc #F8FAFC.
- Typo : sans-serif système/locale (aucun chargement réseau de polices au rendu).

## Structure (voir STORYBOARD.md pour le chrono exact)
1. 0–6 s « L'IA, oui. Vos données chez les autres, non. » Documents → nuage, puis retour dans un serveur au bureau.
2. 6–15 s Problème : abonnements empilés, données dispersées. Icônes génériques qui s'accumulent, compteur d'abonnements.
3. 15–22 s Solution : une IA complète chez vous. Serveur, une commande, briques qui s'assemblent (28 services → 1).
4. 22–40 s Démo : boutons Image → Modifier → Document. Chat zébré → « rends-le roux » → l'IA regarde et confirme → document téléchargé.
5. 40–55 s 7 agents métier : orchestrateur au centre, 6 cartes autour (Commercial, Marketing, Juridique, Compte rendu, Directeur artistique, Vidéo).
6. 55–65 s Voix, documents, recherche : micro → compte rendu ; PDF → résumé ; globe → sources ; navigateur → capture → résumé.
7. 65–75 s Sérénité : mise à jour, barre verte, retour arrière automatique.
8. 75–85 s « Votre IA. Chez vous. » + Consulting-ai · KM Consult + « Demandez une démonstration ». Pas de coordonnées (non fournies) ; emplacement réservé et signalé à Kévin.

## Son
- Musique : Openverse (CC0 / CC BY), énergique, tech/corporate, ≥ 85 s, crédit dans `assets/CREDITS.md`. Aucune synthèse en code.
- SFX : banque earshot (kit `crisp` ou `launch`), peu et exacts, calés sur `audio/cues.json`.
- Cible -16 à -14 LUFS, true peak ≤ -1 dBTP.

## Hypothèses à confirmer par Kévin
- Pas de voix off en v1. - Palette ci-dessus. - CTA sans coordonnées. - Pas de logo fourni.

## Livrable
`renders/consulting-ai-pitch-demo-v1.mp4` (+ log), vérifié (DoD AGENTS.md §7).
