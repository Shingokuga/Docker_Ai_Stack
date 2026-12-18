# Défaillances et procédures collectives d'un département

Pour : « combien de liquidations dans le Rhône le mois dernier », « défaillances par secteur ».

## Appels (2 à 3 appels)

1. Dernier mois du fichier : `compter_par_categorie("06466564-50d5-4a22-912d-fb6469cf7931", "mois", "departement = 69", "nb_entreprises")`. Le dernier mois est souvent **incomplet** : compare son total aux précédents et prends le dernier mois complet.
2. Par type : `compter_par_categorie("06466564-50d5-4a22-912d-fb6469cf7931", "nature_procedure", "departement = 69 ; mois = 2026-09", "nb_entreprises")`.
3. Par secteur, si demandé : même appel avec `colonne="section_libelle"`.

Jeu : « Ouvertures de procédures collectives… par département, secteur et mois » (**tiers : Firmio, d'après les annonces BODACC**), `6a864c9d3eb3975b255acf0c`.

## Pièges

- Ce sont des comptages, pas des noms : les annonces une par une sont sur bodacc.fr (lien ci-dessous). N'en fais pas une liste de prospection.
- La somme se fait avec `mesure="nb_entreprises"` : pas de recopie de lignes.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Rhône, septembre 2026 : 136 liquidations judiciaires, 24 redressements, 1 sauvegarde, 1 non qualifiée.

## Lien

`https://www.bodacc.fr/` (« Consulter les annonces commerciales », filtres « Procédures collectives » et département).
