# Trouver un jeu de données qui n'est pas dans les fiches

Pour toute question qu'aucune autre fiche ne couvre. Budget : 2 recherches, 6 à 10 appels en tout.

## Appels, dans l'ordre

1. `datagouv_search_datasets(query)` : 2 à 3 mots précis, sans mots vides (la recherche exige tous les mots : « données », « fichier », « France » la font tomber à zéro). Sigle et nom complet (« DVF » et « valeurs foncières »). `sort="-last_update"` pour le plus récent. **Deux recherches au plus** sur un sujet ; ensuite change d'angle ou dis ce qui manque.
2. `datagouv_get_dataset_info` sur les 2 ou 3 meilleurs candidats : producteur, date, licence. Préférence : producteur public officiel (INSEE, DGFiP, ministère, collectivité) > organisme public qui retraite > tiers (dis-le tiers, avec la source d'origine). Pour une ville, le producteur le plus proche (la ville avant la métropole) et le plus récent.
3. `datagouv_list_dataset_resources` : seuls les CSV et XLSX s'interrogent. ZIP, Parquet, TXT ou très gros fichier : `datagouv_get_resource_info` dit s'il est interrogeable ; sinon donne son lien et passe à un autre fichier (souvent un fichier agrégé existe à côté).
4. Aperçu `datagouv_query_resource_data(resource_id, page_size=3)` pour les noms exacts des colonnes et le format des codes.
5. Lecture : `lire_lignes` (plusieurs filtres, colonnes choisies) ou `compter_par_categorie` (classement, total). `datagouv_query_resource_data` ne sert qu'à l'aperçu.

## Pièges

- Avant d'écrire qu'un fichier n'est pas interrogeable, **essaie-le** (aperçu de 3 lignes).
- Filtre sur un code (INSEE, département), pas sur un nom. Codes en texte, zéros gardés (`01053`, `2A004`). Départements : `01`…`95`, `2A`, `2B`, `971`…`976`.
- Une erreur « column does not exist » : relis l'aperçu, ne devine pas.
- Hors de portée : la liste nominative du BODACC, le zonage des risques à une adresse, les fichiers sans API tabulaire. Décide-le en 3 appels au plus et donne le lien.
