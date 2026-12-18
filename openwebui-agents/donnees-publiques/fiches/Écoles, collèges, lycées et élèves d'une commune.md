# Écoles, collèges, lycées et élèves d'une commune

Pour : « combien d'écoles à Valence », « collèges publics et privés », « nombre d'élèves en primaire ».

## Appels (3 à 4 appels, aucune recherche)

1. `code_commune(nom, departement)`.
2. Établissements par nature : `compter_par_categorie("b3b26ad1-a143-4651-afd6-dde3908196fc", "Libellé de la nature de l'UAI", "Code INSEE de la commune = <code> ; Libellé de l'état de l'établissement = OUVERT")`. Public / privé : même appel avec `colonne="Secteur"`. Département : filtre `Code INSEE du département ou de la collectivité = 026` (3 chiffres).
3. Noms : `lire_lignes("b3b26ad1-a143-4651-afd6-dde3908196fc", "Code INSEE de la commune = <code> ; Libellé de la nature de l'UAI = COLLEGE", "Appellation officielle,Secteur")`.
4. Élèves des écoles (maternelle et élémentaire seulement) : `compter_par_categorie("8a0b8d35-fea2-4c8d-9af1-fb25edb16980", "Secteur", "Commune = VALENCE ; Département = DROME ; Rentrée scolaire = 2023", "Nombre total d'élèves")`. Ce fichier n'a **pas de code commune** : le département écarte les homonymes. Dernière rentrée : `compter_par_categorie(…, "Rentrée scolaire")`.

Jeux (**Éducation nationale, public**) : « Adresse et géolocalisation des établissements des premier et second degrés » `5889d042a3a72974cbf0d5b8` ; « Effectifs d'élèves par école » `606d2e53a6b3c9d4089baccd`.

## Pièges

- Recopie les libellés tels quels. Une SEGPA (« SECTION ENSEIGNT GEN. ET PROF. ADAPTE ») est une section de collège : ce n'est **pas un lycée** ; ne la compte dans aucun regroupement.
- « Écoles » = « ECOLE MATERNELLE », « ECOLE MATERNELLE D APPLICATION », « ECOLE DE NIVEAU ELEMENTAIRE ». « Lycées » = les libellés qui commencent par « LYCEE ».

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Valence (26362), établissements ouverts : 67 (élémentaires 29, maternelles 15 + 1 d'application, collèges 8, lycées professionnels 6, généraux 4, polyvalents 2, technologique 1, SEGPA 1) ; 49 publics, 18 privés. Drôme : 570. Élèves des écoles à la rentrée 2023 : 6 111 (public 4 723, privé 1 388).
