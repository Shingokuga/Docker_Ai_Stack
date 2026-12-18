# Liste des ventes immobilières d'une commune sur une période

Pour : « les maisons vendues à Rennes au 1er semestre 2025 », « les ventes de plus de 500 000 € à Annecy », « combien de ventes en 2024 ».

## Appels, dans l'ordre (3 appels)

1. `code_commune(nom, departement)`.
2. Compter les **ventes** (une vente = un `id_mutation`, souvent sur plusieurs lignes : logement + cave + parking) : `compter_par_categorie("<fichier>", "type_local", "code_commune = <code> ; date_mutation >= 2025-01-01 ; date_mutation <= 2025-06-30")` donne les lignes par type ; le nombre de ventes distinctes se lit avec `compter_par_categorie(..., colonne="id_mutation")` (son « catégories renseignées »).
3. Lister : `lire_lignes("<fichier>", "code_commune = <code> ; type_local = Maison ; date_mutation >= … ; date_mutation <= …", "date_mutation,id_mutation,valeur_fonciere,adresse_numero,adresse_nom_voie,surface_reelle_bati,nombre_pieces_principales", "-date_mutation")`.

Fichiers des Demandes de valeurs foncières géolocalisées (**data.gouv.fr d'après DGFiP, public**, jeu `5cc1b94a634f4165e96436c1`) :

| Période | Fichier |
|---|---|
| Juillet 2021 à juin 2026, fichier unique | `d7933994-2c66-4131-a4da-cf7cd18040a4` |
| 2026, 1er semestre | `4fa87df4-ac08-447f-8460-2daed16c2cfb` |
| 2025 | `b3a0c6d2-2a5a-45a3-81a8-9e860caf5e14` |
| 2024 | `e7421d40-c719-459c-a942-38d3a0a23fdf` |
| 2023 | `c7cc1608-2e27-4754-8f59-54391ef363c6` |
| 2022 | `8e32f824-9382-40b3-b0f5-3997aa4c4351` |

## Pièges

- `valeur_fonciere` est le prix de **toute la vente**, répété sur chaque ligne : ne l'additionne jamais ligne par ligne.
- Paris, Lyon, Marseille : `code_commune` est le code d'arrondissement.
- Ne commente pas une vente atypique (prix bas, nue-propriété…) : la donnée ne dit pas pourquoi.
- Pas de nom de vendeur ni d'acheteur : le fichier n'en a pas, et tu n'en cherches pas.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Rennes (35238), 1er semestre 2025, filtre `type_local = Maison` : 259 lignes de maison. Le nombre de ventes de maisons se lit avec `compter_par_categorie(colonne="id_mutation", filtres="code_commune = 35238 ; type_local = Maison ; …")` (« catégories renseignées ») : ne le confonds pas avec le nombre de ventes tous types confondus.
