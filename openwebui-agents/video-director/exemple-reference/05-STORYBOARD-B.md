---
format: 1920x1080
fps: 30
duration: 45s (scènes 5-8, t = 40 → 85 s du film)
message: Une équipe d'agents chez vous, simple à tenir à jour, à demander en démonstration
arc: Agents → Usages → Sérénité → Promesse + CTA
audience: dirigeants de TPE/PME francophones
mode: autonomous
---
> ⚠️ **Exemple, à ne pas recopier.** Timings de la v2 (85 s), jugée trop rapide à lire : multiplier les durées par 1,5 au minimum.
> Reprendre la méthode (beats chronométrés, mouvements, eases, sons), pas les textes ni les dessins. Voir INSPIRATION.md.

# STORYBOARD B — scènes 5 à 8 (40–85 s)
Temps = secondes **absolues du film** (sous-composition : soustraire l'offset de la scène). ~120 BPM : 1 temps = 0,5 s ; gros cuts sur 2 s. Aucun plan fixe > 2,5 s. Fond #0B1020→#121A33 ; indigo #6366F1, cyan #22D3EE, magenta #EC4899, ambre #F59E0B, vert #10B981, blanc #F8FAFC. Sans-serif système. Icônes = SVG/CSS maison, aucune marque. Zone sûre 90 %, texte clé 80 %.
Ease par défaut : entrées `back.out(1.6)` / `expo.out`, sorties `power3.in`, compteurs `power2.out`. Toute durée « d » en s.

## Scène 5 — Les agents (40–55 s) · transition_in : cut sec sur le temps fort de 40,0
reads : l'accueil au centre (40-42) ; 6 spécialistes arrivent par paires (42-48) ; 7 agents (48-50) ; 59 méthodes (50-52) ; 9 bases (52-53,5) ; ils préparent, vous décidez (53,5-55).
| Beat | t | d | Texte écran (exact) | Visuel / mouvement | SFX |
|---|---|---|---|---|---|
| 5.1 | 40,0 | 2,0 | « Orchestrateur » + sous-titre « L'agent d'accueil : il fait le simple, il répartit le reste » | Disque indigo r=110 au centre (dégradé indigo→cyan), 2 anneaux concentriques qui pulsent (scale 1→1,25, opacity .5→0, `sine.out`, boucle finie sur 4 temps). Entrée `scale .5→1 back.out(1.8)` 0,5 s. Compteur coin haut-droit « 1 » (cyan). Grille de points en parallaxe lente (x -40 px sur 2 s). | hit grave 40,0 ; tick 40,5 |
| 5.2 | 42,0 | 2,0 | « Commercial » · « Marketing » | 2 cartes arrondies 360×150 (glass sombre, liseré ambre / magenta, icône SVG : poignée de main stylisée / mégaphone) arrivent de gauche et de droite, `x ±600→0 expo.out`, 0,6 s, décalage 0,5 s. Flèche SVG centre→carte qui se trace (`strokeDashoffset` 1→0, 0,4 s). Compteur 1→2 à 42,2 puis 3 à 42,7 (chiffre qui « flip » y +30→0). Léger shake caméra 4 px au 2e impact. | whoosh 42,0 · pop 42,2 · pop 42,7 |
| 5.3 | 44,0 | 2,0 | « Juridique » · « Compte rendu » | Idem 5.2, liseré cyan / vert, icônes balance stylisée / bloc-notes + micro. Arrivées par haut et bas (`y ∓400→0`). Compteur 4 (44,2) puis 5 (44,7). Hub tourne de 15° (`power2.inOut`) pour accompagner. | whoosh 44,0 · pop 44,2 · pop 44,7 |
| 5.4 | 46,0 | 2,0 | « Directeur artistique » · « Vidéo » | Cartes en diagonales (liseré violet #8B5CF6 / magenta), icônes pinceau-palette / clap. Compteur 6 (46,2), 7 (46,7) avec flash blanc 0,1 s sur le disque et onde de choc (anneau scale 1→4, `power2.out`). Les 6 cartes forment un cercle complet autour du hub. | whoosh 46,0 · pop 46,2 · pop 46,7 · impact 46,7 |
| 5.5 | 48,0 | 2,0 | « **7** agents prêts à travailler » | Zoom arrière (scale .78, `power2.inOut` 0,6 s). Le « 7 » géant (260 px, blanc, halo cyan) claque au-dessus du cercle (`scale 2→1 expo.out` 0,4 s). Chaque carte s'allume en ondulation (stagger 0,15 s, point vert « prêt » qui apparaît). | hit 48,0 · tick ×7 (stagger 0,15) |
| 5.6 | 50,0 | 2,0 | « **59** méthodes de travail intégrées » | Chaque carte projette 2-3 puces (chips) qui s'éparpillent puis se rangent en étiquettes sous la carte (`back.out`, stagger 0,05). Compteur géant 0→59 en 1,6 s (`power2.out`), arrondi entier, tabulaire. Barre cyan qui se remplit en parallèle (sans graduation). | riser 50,0→51,6 · hit 51,6 |
| 5.7 | 52,0 | 1,5 | « **9** bases de connaissances » · « vos documents, consultables par vos agents » | Cut de composition : le cercle glisse à gauche (`x -500`, 0,4 s) ; à droite 9 cylindres-livres SVG (grille 3×3) se remplissent un à un (0,15 s chacun) par des documents qui y volent depuis le bas ; compteur 0→9 par paliers. | tick ×9 (0,15 s) · chime 53,4 |
| 5.8 | 53,5 | 1,5 | « Ils préparent le travail. **Vous décidez.** » | Cartes et bases se resserrent en ligne douce (opacity .35) ; texte 2 lignes, mot « Vous décidez » en ambre qui se souligne (scaleX 0→1, 0,4 s). Sortie : tout glisse vers la gauche 54,7→55,0 (`power3.in`) = whoosh de raccord. | whoosh 54,7 |

## Scène 6 — Voix, documents, recherche (55–65 s) · transition_in : push horizontal (plan précédent sort à gauche) calé sur 55,0
Bandeau fixe en haut (hauteur 72 px) : « Images · documents · voix · recherche » ; le terme actif s'allume en cyan à chaque beat (0,2 s), les autres à 40 %. Chaque plan = flux « entrée → traitement → résultat » en 3 icônes reliées.
| Beat | t | d | Texte écran | Visuel / mouvement | SFX |
|---|---|---|---|---|---|
| 6.1 | 55,0 | 2,0 | « Parlez. Le compte rendu s'écrit. » | Micro SVG (magenta) pulse ; onde sonore (12 barres, `sine.inOut`, amplitudes décalées) 55,3-56,1 ; les barres se transforment en lignes de texte qui se déposent sur une feuille « Compte rendu » (lignes qui s'écrivent, scaleX 0→1 stagger 0,12). Pastille verte « prêt » 56,8. | clic 55,3 · tick ×5 · chime 56,8 |
| 6.2 | 57,0 | 2,0 | « Un PDF en entrée, un résumé en sortie. » | Cut au temps fort 57,0 : feuille « PDF » (rouge-ambre, coin plié) tombe (`y -300→0 bounce.out`) ; faisceau cyan la balaie de haut en bas (0,6 s) ; 3 puces-résumé jaillissent à droite (stagger 0,2). Flèche entre les 2 se trace. | thud 57,0 · scan 57,4 · pop ×3 |
| 6.3a | 59,0 | 1,5 | « Une question ? L'IA cherche. » | Globe SVG filaire (méridiens qui tournent via rotation de groupes, 1,5 s) ; 3 points lumineux s'allument sur la surface (cyan, stagger 0,2). | whoosh 59,0 · ping ×3 |
| 6.3b | 60,5 | 1,5 | « Sources citées. » | Du globe sortent 3 cartes-sources (favicons génériques cercle/carré, titre en barres grises) qui s'empilent à droite ; numéros [1] [2] [3] en ambre apparaissent. Mention discrète bas d'écran, 22 px, blanc à 55 % : « Seules les recherches web sortent du bureau, anonymisées. » (fade 0,3 s, tient jusqu'à 62,0). | pop ×3 61,0/61,2/61,4 |
| 6.4a | 62,0 | 1,5 | « Elle ouvre un site… » | Fenêtre navigateur dessinée (barre d'adresse vide générique « exemple.fr », pastilles), page factice (bandeau + 2 blocs) qui se charge en 0,6 s (barre de chargement cyan). Curseur oversize ambre arrive en courbe et clique un lien. | clic 62,8 · whoosh 62,0 |
| 6.4b | 63,5 | 1,5 | « …et vous dit ce qu'elle voit. » | Flash d'obturateur (blanc 0,08 s) → capture = cadre qui rétrécit et glisse vers l'icône œil (cyan) ; 3 lignes de résumé s'écrivent à droite. Texte fixe discret « Elle voit ce qu'elle fait ». Sortie : cadre zoome (scale 1→6) vers le blanc 64,8-65,0 → raccord sur scène 7 (seam : le blanc devient le fond clair de la barre). | shutter 63,5 · chime 64,3 · riser 64,5→65,0 |

## Scène 7 — Sérénité (65–75 s) · transition_in : sortie du zoom de 6.4b, fond revient #0B1020 en 0,2 s (pas de flash résiduel)
Aucune valeur chiffrée (ni %, ni version). Seul chiffre : « 1 commande ».
| Beat | t | d | Texte écran | Visuel / mouvement | SFX |
|---|---|---|---|---|---|
| 7.1 | 65,0 | 2,0 | « Mise à jour en **1** commande » | Pastille-terminal arrondie (fond #0F172A, liseré cyan) : une seule ligne générique « ▸ mettre à jour » qui se tape (curseur clignotant, 14 caractères/s) ; appui sur Entrée 66,2 (la pastille « enfonce » scale .96). Compteur « 1 » en cyan flotte au-dessus. | type ×8 · enter 66,2 |
| 7.2 | 67,0 | 2,0 | Étapes : « Sauvegarde » → « Nouvelle version » → « Vérification » | Barre de progression large (1100×28, rayon 14, fond #1E293B) ; remplissage vert #10B981 de 0 à ~75 % de la longueur en 1,6 s (`power1.inOut`), avec reflet qui court. Trois pastilles-étapes s'activent tour à tour (coche verte `back.out`) à 67,3 / 67,9 / 68,5. | tick ×3 · pad montant |
| 7.3 | 69,0 | 2,0 | « Et si ça se passe mal ? » | La barre se bloque à ~75 %, devient ambre puis rouge doux #EF4444 (0,3 s), vibre (x ±8 ×4, 0,25 s) ; icône « ! » claque ; décor se désature de 30 %. Question en 64 px, entrée `y 40→0`. Plan court et tendu, tenue max 1,2 s avant 70,2. | buzz grave 69,3 · thud 69,3 |
| 7.4 | 70,5 | 1,5 | « Retour arrière **automatique** » | Grande flèche circulaire (cyan→vert) se trace en sens anti-horaire (`strokeDashoffset`, 0,6 s) autour de la barre ; la barre repart à reculons jusqu'au début (`power2.inOut`, 0,8 s) pendant que les étapes se décochent en sens inverse. | rewind swoosh 70,5→71,3 |
| 7.5 | 72,0 | 3,0 | « **Mis à jour sans risque.** » (72,0) puis « Votre IA reste prête. » (73,6) | 72,0 : barre repasse tout en vert, plein ; bouclier SVG vert se dessine autour (trait 0,5 s) avec coche centrale `back.out(2)`. 73,6 : texte de 72,0 remonte, 2e ligne arrive ; fond s'éclaircit en dégradé vert→indigo 0,8 s. Sortie 74,6-75,0 : tout se contracte vers un point blanc central (scale→0, `power3.in`) = raccord vers scène 8. | chime 72,3 · hit doux 73,6 · suck 74,6 |

## Scène 8 — Promesse + appel à l'action (75–85 s) · transition_in : le point blanc de 75,0 explose en onde (scale 0→30, 0,4 s) révélant fond sombre
| Beat | t | d | Texte écran | Visuel / mouvement | SFX |
|---|---|---|---|---|---|
| 8.1 | 75,0 | 2,0 | « **Votre IA.** » | 150 px, blanc, gras, centré ; entrée mot à mot : « Votre » `y 60→0 expo.out`, « IA. » `scale 3→1 back.out` à 75,5 avec halo indigo. Fines particules cyan/magenta convergent vers le centre (24 points, 0,8 s). | hit 75,0 · hit 75,5 |
| 8.2 | 77,0 | 2,0 | « **Chez vous.** » | « Votre IA. » monte à y -120 (opacity .5) ; « Chez vous. » en dégradé cyan→indigo claque dessous (`expo.out`). Silhouette de petit bureau + serveur en SVG (traits fins) se dessine derrière, une lueur verte s'allume dans le serveur 78,2. | whoosh 77,0 · hit 77,5 · chime 78,2 |
| 8.3 | 79,0 | 2,0 | Logotype « Consulting-ai » (96 px) + « par KM Consult » (36 px, ambre) | Les 2 phrases se compressent et fondent (0,3 s) ; le logotype se compose lettre à lettre (stagger 0,03 s, `back.out`), tiret « - » indigo qui s'allume, « ai » en dégradé cyan→indigo ; ligne de lumière qui le balaie 79,8 ; « par KM Consult » fade-up 79,9. Pas de pictogramme inventé : un simple point d'accent ambre. | type-sweep 79,0→79,8 · chime 79,8 |
| 8.4 | 81,0 | 2,0 | Bouton « Demandez une démonstration » | Logotype remonte à y -160 (scale .8) ; bouton pilule indigo→magenta 760×110 monte (`y 120→0 back.out`) ; pulsation douce (scale 1→1,04, 0,5 s, 2 cycles) ; reflet qui traverse le bouton 81,8. Réservé : zone vide 1100×64 sous le bouton, `id="contact-slot"`, **non affichée tant que Kévin n'a pas fourni de coordonnées** (aucun texte placeholder visible). | pop 81,0 · click-glow 81,8 |
| 8.5 | 83,0 | 2,0 | (même écran) | Hold animé : particules en lente dérive, halo respirant ; fondu du tout vers #0B1020 de 84,5 à 85,0 (`sine.in`) ; musique fait sa queue (fade-out 83,5→85,0). Dernier cadre propre = logotype + bouton, jamais vide. | tail doux 83,0 · silence 85,0 |

## Récapitulatif des chiffres autorisés utilisés
| Chiffre | Scène / beat | Source (BRIEF règle 6) |
|---|---|---|
| 7 agents | 5.2-5.5 | ✔ 7 agents |
| 59 méthodes | 5.6 | ✔ 59 méthodes |
| 9 bases de connaissances | 5.7 | ✔ 9 bases |
| 1 commande (mise à jour) | 7.1 | ✔ 1 commande pour mettre à jour |
| Compteur 1→7 (orchestrateur + 6 spécialistes) | 5.1-5.4 | dérivé de « 7 agents » |
| Numéros de sources [1] [2] [3] | 6.3b | repères visuels, pas des statistiques |
| Aucun % · aucune version · aucun prix · aucune coordonnée | 7, 8 | règles 5, 6, 10 |

## Points à signaler à Kévin
- Emplacement coordonnées (8.4) réservé et masqué ; à remplir quand fournies.
- Mention « seules les recherches web sortent, anonymisées » (6.3b) volontairement discrète mais lisible (≥ 22 px).
- Aucun nom technique ni marque ; icônes et logotype dessinés en SVG/CSS.
