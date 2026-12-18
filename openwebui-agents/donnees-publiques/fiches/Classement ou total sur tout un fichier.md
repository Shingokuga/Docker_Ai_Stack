# Classement ou total sur tout un fichier

Pour : « les essences d'arbres les plus présentes », « top 10 », « combien par type », « total ou moyenne par catégorie ».

## Appels (2 à 3 appels)

1. Aperçu pour lire les noms exacts des colonnes : `datagouv_query_resource_data(resource_id, page_size=3)`.
2. `compter_par_categorie(resource_id, colonne, filtres, mesure, calcul, nombre)` :
   - nombre de lignes par catégorie : sans `mesure` ;
   - total d'une colonne par catégorie : `mesure="<colonne>"` (somme) ; moyenne : `calcul="moyenne"`.
   - L'outil lit tout le fichier, trie, donne les parts, les lignes sans valeur et les « autres catégories ».

## Pièges

- **Jamais** de classement à partir de 50 lignes lues : un classement se fait uniquement avec cette fonction.
- Garde la ligne « sans valeur » et les catégories « autres » dans la réponse.
- Les noms de colonnes s'écrivent tels quels, espaces et accents compris.
- Pas de recopie de chiffres dans `execute_code` pour faire un total : `mesure` le fait.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Arbres de la Ville de Grenoble (**Ville de Grenoble, public**, jeu `6580df0285028c86b575059e`, fichier `17fff084-3e54-4add-8d00-e2d31676fdec`, 31 670 arbres), `colonne="genre_bota"` : Acer 5 026, Platanus 4 416, Pinus 1 904, Tilia 1 752, Fraxinus 1 530 ; 122 genres ; 811 sans genre.
