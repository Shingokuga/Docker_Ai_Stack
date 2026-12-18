# Prix de l'immobilier d'une commune et son évolution

Pour : « prix au m² à Annecy », « évolution des prix à Lyon 6e », « combien de ventes de maisons à Rennes cette année ».

## Appels, dans l'ordre (2 à 3 appels)

1. `code_commune(nom, departement)`. Paris, Lyon, Marseille : code d'arrondissement si un arrondissement est demandé, sinon code de la ville (75056, 69123, 13055).
2. Chiffres sur 5 ans : `lire_lignes("851d342f-9c96-41c1-924a-11a7a7aae8a6", "code_geo = <code>")` (Statistiques DVF « totales » : `nb_ventes_whole_appartement`, `med_prix_m2_whole_appartement`, idem `_maison`, `_apt_maison`).
3. Évolution mois par mois : `lire_lignes("03fba98d-885b-43c0-8986-d299cabc29da", "code_geo = <code> ; annee_mois >= 2025-01", "annee_mois,nb_ventes_appartement,med_prix_m2_appartement,nb_ventes_maison,med_prix_m2_maison", "annee_mois")`.

Jeu : Statistiques DVF (**data.gouv.fr, public**, d'après DGFiP), `64998de5926530ebcecc7b15`. Vérifie sa date avec `datagouv_get_dataset_info`.

## Pièges

- Un mois avec peu de ventes donne une médiane instable : signale les mois sous 10 ventes.
- Une moyenne de médianes mensuelles n'est pas une médiane annuelle : n'en calcule pas ; donne le chiffre « totales » ou les mois un par un.
- Évolution : calcul sur deux valeurs lues, calcul montré.
- Pour une rue précise : fiche « Prix de l'immobilier dans une rue ou un quartier ».

## Lien à donner

`https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=<code commune>&niveau=commune`
