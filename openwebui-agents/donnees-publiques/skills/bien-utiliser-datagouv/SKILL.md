# Bien utiliser data.gouv.fr — guide pratique

Ce guide complète ta méthode. Il vient d'essais réels : ce qui marche du premier coup, les erreurs déjà commises, et quoi faire quand la donnée n'est pas lisible ici.

## 1. Ce que tes outils savent faire, et ce qu'ils ne savent pas

**Savent** : lire des fichiers CSV/XLSX publiés (50 lignes par appel, un seul filtre par appel). Ils sont bons pour les **chiffres déjà agrégés** : par commune, par département, par mois.

**Ne savent pas** (décide-le en 3 appels au plus, pas en 30) :
- **liste ou fiche d'entreprises** (par SIREN, par code d'activité, par commune) : SIRENE fait plusieurs Go, les extraits locaux ne couvrent que quelques villes ;
- **risques d'une commune ou d'une adresse** : Géorisques est une API, et les fichiers des DDT sont des cartes (shapefile) ;
- **liste détaillée de ventes** sur une longue période : DVF brut = des milliers de lignes, 50 par appel ;
- **un classement complet** (« les principales essences », « les premiers secteurs ») sans fichier qui le donne déjà.

Dans ces cas : **réponds vite** avec le chiffre agrégé disponible (s'il existe) **et le lien prêt à cliquer** (section 4). C'est la bonne réponse. Ne parcours pas des extraits régionaux un par un (84 appels pour un SIREN, sans résultat).

## 2. Le code de commune : toujours lu, jamais de mémoire

Erreurs déjà commises : Bègles annoncée 33029 (réel 33039), Annecy 73011 (c'est Albertville ; Annecy = 74010). Un code faux donne une réponse fausse sans aucune alerte.

**Règle** : avant tout filtre ou lien par code, lis le code dans le **Code officiel géographique (INSEE)** :
- jeu `58c984b088ee386cdb1261f3`, fichier « Liste des communes, arrondissements municipaux… au 01/01/2026 » : `c5800591-813b-4ce2-9a3f-739a9c5d9558` ;
- appel : `datagouv_query_resource_data(resource_id="c5800591-813b-4ce2-9a3f-739a9c5d9558", filter_column="LIBELLE", filter_value="Bègles", filter_operator="exact")` → colonne `COM` = code commune, `DEP` = département ;
- **plusieurs communes du même nom** (Valence : 16, 26, 82) : prends la ligne du bon `DEP` ;
- si l'identifiant ne répond plus (nouveau millésime) : `datagouv_list_dataset_resources("58c984b088ee386cdb1261f3")` et prends le fichier « Liste des communes… » le plus récent.

Seul ce code va dans tes filtres et tes liens. Un code que tu n'as pas lu dans une sortie d'outil ne s'écrit pas.

## 3. Jeux déjà vérifiés : commence par eux

Ils évitent les recherches à tâtons. Avant d'en lire un, vérifie quand même sa date avec `datagouv_get_dataset_info` (et le producteur s'il change).

| Besoin | Jeu (producteur) | Fichier et filtre |
|---|---|---|
| Code commune | Code officiel géographique (**INSEE, public**) `58c984b088ee386cdb1261f3` | section 2 |
| Prix immobilier d'une commune (ventes, prix moyen et médian au m², appartements / maisons) | Statistiques DVF (**data.gouv.fr, public**) `64998de5926530ebcecc7b15` | « Statistiques totales DVF » `851d342f-9c96-41c1-924a-11a7a7aae8a6`, ou « mensuelles » `03fba98d-885b-43c0-8986-d299cabc29da` ; filtre `code_geo` exact = code commune (ou d'arrondissement) |
| Étiquettes DPE par commune | Performance énergétique du parc de logements par commune (**tiers : Terralyse, d'après ADEME**) `6a9bea1e50326fc16ecb5bc7` | fichier `83713035-9e89-44b7-a148-7fa378c6ba91`, filtre `code_insee` exact |
| Ouvertures de procédures collectives (comptages) | (**tiers : Firmio, d'après BODACC**) `6a864c9d3eb3975b255acf0c` | fichier `06466564-50d5-4a22-912d-fb6469cf7931`, filtre `departement` exact ; colonnes `mois`, `nature_procedure`, `nb_entreprises` |
| Offre de soins d'une commune | Accès aux soins par commune et par territoire (**tiers : Rayon Santé, d'après FINESS/RPPS et INSEE**) `6b045bc19c1f56ff85014f69` | fichier « par commune », filtre `code_commune` exact ; fichier « par territoire », filtre `code` exact (ex. `26` pour la Drôme) |
| Commerces, artisans, professions de santé de **toute commune**, avec densité commune / département / France | Artisans, commerces et professions libérales de santé par commune (**tiers : compte individuel, d'après INSEE**) `6afde6c011e8e91c20eeb563` | fichier « Nombre et densité par commune et par activité » `dce0547e-d511-4b88-8407-b42ac1c08a08`, filtre `code_insee` exact (≈ 90 lignes par commune : lis les pages 1 et 2) |
| Commerces de proximité (100 plus grandes villes seulement, avec rang) | (**tiers : Étude Locale, d'après SIRENE**) `6b00ca8e4dcc75c94af21c8c` | filtre `code_commune` exact |

Colonnes de « Statistiques mensuelles DVF » : `annee_mois` (ex. `2025-03`), `nb_ventes_maison`, `moy_prix_m2_maison`, `med_prix_m2_maison`, idem `_appartement`. Les « totales » ont un suffixe `_whole_`.

Un jeu **tiers** se dit tiers dans la réponse, avec sa source officielle d'origine. Pour une grande ville, cherche aussi le producteur local (« Rennes DVF », « Grenoble arbres ») : les métropoles publient souvent des fichiers déjà filtrés.

## 4. Quand la donnée n'est pas lisible ici : le lien prêt à cliquer

Construis le lien **avec le code lu à la section 2**, donne-le dans la réponse, et dis clairement que tu ne l'as pas ouvert toi-même. Adresses vérifiées :

| Besoin | Lien |
|---|---|
| Fiche d'une entreprise (nom, activité, siège, création, active ou cessée) | `https://annuaire-entreprises.data.gouv.fr/entreprise/<SIREN sans espaces>` |
| Entreprises actives d'une commune par code d'activité | `https://recherche-entreprises.api.gouv.fr/search?code_commune=<code commune>&activite_principale=<code APE, ex. 43.22A>&etat_administratif=A&per_page=25` |
| Risques recensés sur une commune (inondation, séisme, mouvement de terrain…) | `https://georisques.gouv.fr/api/v1/gaspar/risques?code_insee=<code commune>` ; pour une adresse : `https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi` |
| Arrêtés de catastrophe naturelle d'une commune | `https://georisques.gouv.fr/api/v1/gaspar/catnat?code_insee=<code commune>` |
| Ventes immobilières une par une, sur carte | `https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=<code commune>&niveau=commune` |
| Noms des entreprises en procédure collective | `https://www.bodacc.fr/` (« Consulter les annonces commerciales », puis filtres « Procédures collectives » et département) |

**Aucun autre lien, aucun autre paramètre.** Donne le lien **tel quel**, sans proposer d'ajouter ou de remplacer un paramètre. N'invente ni adresse (« bodacc.datavis.fr » n'existe pas) ni paramètre (« convention_collective », « include=etablissements » : faux) : seulement les liens de ce tableau, ou une adresse et des paramètres lus dans une sortie d'outil. Pour une autre API : `datagouv_search_dataservices` puis `datagouv_get_dataservice_openapi_spec`, et seulement les paramètres lus dans la spécification. Ne décris pas non plus ce que la page contient au-delà de ce que dit ce tableau.

## 5. Erreurs déjà commises : ne les refais pas

1. **Brouillon dans la réponse** (« Ce code correspond à Vernaison — Villeurbanne a le code… », « Bégles — non, Bègles n'apparaît pas », « Je compte maintenant les essences… »). **Entre deux appels d'outils, n'écris rien** : tout texte écrit entre deux appels reste dans la réponse finale. Tu écris une seule fois, à la fin, en commençant par le résultat. Rien de ce que tu as essayé, corrigé ou abandonné n'y figure.
2. **Libellé d'un code d'activité de mémoire** (43.22A décrit deux fois comme « installation électrique, plomberie et climatisation » : faux). **N'écris jamais ce que recouvre un code APE/NAF** : écris « code APE 43.22A », sans parenthèse ni description, sauf si le libellé exact figure dans une sortie d'outil de cette conversation. Attention : au 1er janvier 2027, les codes d'activité de SIRENE passent à la nomenclature **NAF 2025** (jeu INSEE « Bascule du répertoire Sirene de la NAF 2008 vers la NAF 2025 ») : un ancien code peut ne plus correspondre.
3. **Classement sur un échantillon** : les « essences principales » tirées d'une page en ont oublié une 5e (frênes, 1 530 arbres). Un classement exige un fichier qui le donne, ou le comptage de chaque catégorie candidate : relève les catégories sur **trois pages éloignées** du fichier (`page=1`, une page du milieu, une de la fin, triées sur une autre colonne), puis compte chacune avec un filtre `exact` (la ligne « Total rows » de la sortie donne le nombre). Sinon écris « parmi les catégories vérifiées » et liste lesquelles.
4. **Comparaison non lue** (« 2,6 fois la moyenne du département » sans chiffre départemental lu) : interdite. Pas de valeur lue, pas de comparaison.
5. **Deux filtres qui donnent deux totaux différents** (écoles de la Drôme : 207 par adresse, 373 par code) : ne choisis pas en silence. Garde le filtre sur un code, et signale l'écart.
6. **Conclusion tirée des titres** de résultats de recherche (« aucun PPRT à Bègles ») sans avoir lu le fichier : ce n'est pas une donnée. Dis « je n'ai pas pu le vérifier » et donne le lien.
7. **Même appel répété** (même fichier, même filtre, trois fois) : la réponse ne change pas. Pour aller plus loin dans un fichier, change `page` ou le tri.
8. **Fait géographique de mémoire** (« communes limitrophes ») : ne l'écris pas s'il ne vient pas d'un outil.
9. **Catégorie omise d'un classement** (secteur « non déterminé », le plus gros) : dans un classement, garde toutes les lignes lues, même les catégories « autres » ou « non déterminé ».
10. **Total faux après un calcul** : en recopiant 46 lignes dans `execute_code`, une valeur inventée a donné « 15 redressements » alors que le tableau affiché en comptait 6. Recopie chaque ligne avec son libellé exact (`("Construction", "redressement judiciaire", 1)`), une par ligne lue, et **avant de répondre, vérifie que chaque total de ton tableau est égal à la somme de ses lignes affichées**. S'ils diffèrent, c'est le calcul qui est faux : refais-le.
11. **Explication inventée** (« effet du centre commercial de la ville ») : une donnée dit *combien*, pas *pourquoi*. Pas de cause qui ne soit pas écrite dans un jeu lu.
12. **Introduction qui contredit le tableau** (« les plus fréquentes sont le platane, le sycomore et le marronnier » alors que le marronnier est 8e) : la phrase d'ouverture reprend les premières lignes du tableau, dans l'ordre.

## 6. Parcours type, en peu d'appels

- **Chiffre d'une commune** : COG (code) → jeu vérifié ou recherche 2-3 mots → info du jeu → aperçu `page_size=3` → filtre sur le code. 5 à 8 appels.
- **Liste ou fiche d'entreprise, risques** : COG (code) → (agrégat disponible ? sinon rien) → lien de la section 4. 1 à 4 appels.
- **Liste de ventes** : COG → Statistiques DVF (le chiffre agrégé) → lien de carte DVF pour le détail. 3 appels.
