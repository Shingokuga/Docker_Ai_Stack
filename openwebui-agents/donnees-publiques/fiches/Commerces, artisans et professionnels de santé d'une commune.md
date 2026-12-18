# Commerces, artisans et professionnels de santé d'une commune

Pour : « combien de médecins généralistes à Valence », « boulangeries pour 1 000 habitants », « la commune est-elle bien équipée par rapport au département ».

## Appels (2 à 3 appels, aucune recherche)

1. `code_commune(nom, departement)`.
2. `lire_lignes("dce0547e-d511-4b88-8407-b42ac1c08a08", "code_insee = <code>", "type_activite,nombre_2025,nombre_pour_1000_habitants,departement_pour_1000_habitants,france_pour_1000_habitants,population_municipale_2023", "", 1, 50)` puis `page=2` (environ 90 activités par commune). Une activité précise : ajoute `; type_activite = Pharmacie`.
3. Santé, deuxième source (praticiens RPPS) : jeu « Accès aux soins par commune et par territoire » `6b045bc19c1f56ff85014f69`, fichier « par commune » (filtre `code_commune`), fichier « par territoire » (filtre `code`, ex. `26`). Liste ses fichiers avec `datagouv_list_dataset_resources`.

Jeux **tiers** : commerces et santé par commune (compte individuel, d'après INSEE/SIRENE), `6afde6c011e8e91c20eeb563` ; accès aux soins (Rayon Santé, d'après FINESS/RPPS et INSEE).

## Pièges

- Le fichier donne déjà les densités de la commune, du département et de la France : compare sur ces colonnes, sans recalculer.
- Deux sources qui donnent deux nombres (62 généralistes d'après SIRENE, 78 d'après le RPPS) : donne les deux avec leur source, sans trancher ni inventer d'explication.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Valence (26362) : 62 médecins généralistes (0,96 pour 1 000 habitants ; Drôme 0,797 ; France 0,899), 25 pharmacies, 116 magasins de vêtements (1,80 contre 0,807 dans la Drôme).
