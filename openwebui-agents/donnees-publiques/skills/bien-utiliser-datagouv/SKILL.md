# Bien utiliser data.gouv.fr — guide pratique

Ce guide complète ta méthode. Il vient d'essais réels : ce qui marche du premier coup, les erreurs déjà commises, et quoi faire quand la donnée n'est pas lisible ici.

## 1. Quel outil pour quelle question

Tu as deux familles d'outils :
- **`datagouv_…`** (serveur data.gouv.fr) : chercher un jeu, connaître son producteur, lister ses fichiers, voir un aperçu. Lecture limitée : 50 lignes et **un seul filtre** par appel.
- **les fonctions Données publiques** (`code_commune`, `compter_par_categorie`, `lire_lignes`, `entreprises`, `fiche_entreprise`, `risques_commune`) : elles **calculent sur tout le fichier**, acceptent **plusieurs filtres**, et interrogent les services publics d'entreprises et de risques.

| Question | Outil |
|---|---|
| Code d'une commune | `code_commune` (toujours en premier quand un territoire est nommé) |
| Chiffre déjà publié pour une commune ou un département | `datagouv_…` pour trouver le fichier, puis `lire_lignes` filtré sur le code (`datagouv_query_resource_data` seulement pour l'aperçu de 3 lignes) |
| « Les principales… », classement, « combien par… », total ou moyenne par catégorie | `compter_par_categorie` sur le fichier (avec `mesure` pour additionner ou moyenner une colonne) |
| Lignes avec plusieurs conditions (commune + type + période) | `lire_lignes` |
| Entreprises d'une commune ou d'un département par code d'activité | `entreprises` |
| Une entreprise par son SIREN ou SIRET | `fiche_entreprise` (un seul appel, rien d'autre) |
| Risques d'une commune (risques recensés, sismicité, radon, catastrophes naturelles, sites industriels) | `risques_commune` |

**Toujours hors de portée** : le zonage des risques **à une adresse précise**, la liste nominative des procédures collectives (BODACC), les fichiers Parquet, ZIP ou très gros sans API tabulaire. Décide-le en 3 appels au plus, puis donne le lien de la section 4.

## 2. Le code de commune : toujours lu, jamais de mémoire

Erreurs déjà commises : Bègles annoncée 33029 (réel 33039), Annecy 73011 (c'est Albertville ; Annecy = 74010). Un code faux donne une réponse fausse sans aucune alerte.

**Règle** : avant tout filtre, toute fonction ou tout lien par code, appelle `code_commune(nom, departement)`.
- **Homonymes** (Valence : 16, 26, 82) : passe le département, ou prends la ligne du bon département.
- **Commune déléguée** (Annecy-le-Vieux, Seynod…) : elle fait partie de sa commune de rattachement ; ce n'est pas une commune voisine.
- Si la fonction est indisponible : Code officiel géographique (INSEE), jeu `58c984b088ee386cdb1261f3`, fichier `c5800591-813b-4ce2-9a3f-739a9c5d9558`, filtre `LIBELLE` exact → colonnes `COM` (code), `DEP`.

Seul un code lu va dans tes filtres et tes liens.

## 3. Jeux déjà vérifiés : commence par eux

Ils évitent les recherches à tâtons. Vérifie quand même leur date avec `datagouv_get_dataset_info`.

| Besoin | Jeu (producteur) | Fichier et filtre |
|---|---|---|
| Prix immobilier d'une commune (nombre de ventes, prix moyen et médian au m², appartements / maisons) | Statistiques DVF (**data.gouv.fr, public**) `64998de5926530ebcecc7b15` | « Statistiques totales DVF » `851d342f-9c96-41c1-924a-11a7a7aae8a6`, ou « mensuelles » `03fba98d-885b-43c0-8986-d299cabc29da` ; filtre `code_geo` = code commune (ou d'arrondissement) ; colonnes mensuelles `annee_mois`, `nb_ventes_maison`, `moy_prix_m2_maison`, `med_prix_m2_maison`, idem `_appartement` (les « totales » ont `_whole_`) |
| Ventes une par une (adresse, prix, surface) | Demandes de valeurs foncières géolocalisées (**data.gouv.fr d'après DGFiP, public**) `5cc1b94a634f4165e96436c1` | un fichier par année : 2025 `b3a0c6d2-2a5a-45a3-81a8-9e860caf5e14`, 2024 `e7421d40-c719-459c-a942-38d3a0a23fdf`, 1er semestre 2026 `4fa87df4-ac08-447f-8460-2daed16c2cfb` ; `lire_lignes` avec `code_commune = … ; type_local = Maison ; date_mutation >= … ; date_mutation <= …` ; **une vente = un `id_mutation`**, qui peut occuper plusieurs lignes : compte les ventes avec `compter_par_categorie(colonne="id_mutation")` |
| Étiquettes DPE par commune | (**tiers : Terralyse, d'après ADEME**) `6a9bea1e50326fc16ecb5bc7` | fichier `83713035-9e89-44b7-a148-7fa378c6ba91`, filtre `code_insee` |
| Ouvertures de procédures collectives (comptages) | (**tiers : Firmio, d'après BODACC**) `6a864c9d3eb3975b255acf0c` | fichier `06466564-50d5-4a22-912d-fb6469cf7931` ; `compter_par_categorie(colonne="nature_procedure", filtres="departement = 69 ; mois = 2026-09", mesure="nb_entreprises")` ; le dernier mois du fichier est souvent incomplet |
| Offre de soins d'une commune | (**tiers : Rayon Santé, d'après FINESS/RPPS et INSEE**) `6b045bc19c1f56ff85014f69` | fichier « par commune », filtre `code_commune` ; « par territoire », filtre `code` (ex. `26`) |
| Commerces, artisans, professions de santé de **toute commune**, densité commune / département / France | (**tiers : compte individuel, d'après INSEE**) `6afde6c011e8e91c20eeb563` | fichier `dce0547e-d511-4b88-8407-b42ac1c08a08`, filtre `code_insee` (≈ 90 lignes par commune) |
| Commerces de proximité (100 plus grandes villes, avec rang) | (**tiers : Étude Locale, d'après SIRENE**) `6b00ca8e4dcc75c94af21c8c` | filtre `code_commune` |
| Établissements scolaires d'une commune (écoles, collèges, lycées ; public / privé ; adresses) | Adresse et géolocalisation des établissements des premier et second degrés (**Éducation nationale, public**) `5889d042a3a72974cbf0d5b8` | fichier `b3b26ad1-a143-4651-afd6-dde3908196fc` ; `compter_par_categorie(colonne="Libellé de la nature de l'UAI", filtres="Code INSEE de la commune = 26362 ; Libellé de l'état de l'établissement = OUVERT")` (et `colonne="Secteur"`) ; département : `Code INSEE du département ou de la collectivité = 026` (3 chiffres) ; noms : `lire_lignes(colonnes="Appellation officielle,Secteur")` |
| Élèves et classes des écoles (maternelles, élémentaires) | Effectifs d'élèves par école (**Éducation nationale, public**) `606d2e53a6b3c9d4089baccd` | fichier `8a0b8d35-fea2-4c8d-9af1-fb25edb16980` ; **pas de code commune** : filtre `Commune = VALENCE ; Département = DROME ; Rentrée scolaire = 2023` (le département écarte les homonymes) ; total : `compter_par_categorie(colonne="Secteur", mesure="Nombre total d'élèves")` ; la dernière rentrée se lit avec `compter_par_categorie(colonne="Rentrée scolaire")` |
| Exemple de jeu local : arbres de la Ville de Grenoble | (**Ville de Grenoble, public**) `6580df0285028c86b575059e` | fichier `17fff084-3e54-4add-8d00-e2d31676fdec` (≈ 31 700 arbres) ; `compter_par_categorie(colonne="genre_bota")` |

Un jeu **tiers** se dit tiers dans la réponse, avec sa source officielle d'origine. Pour une grande ville, cherche aussi le producteur local (« Grenoble arbres ») : les villes publient souvent des fichiers déjà filtrés.

**Choix du jeu** : entre deux jeux qui conviennent, prends celui du producteur le plus proche (la ville plutôt que la métropole pour une question sur la ville) et le plus récent. Avant d'écrire qu'un fichier « n'est pas interrogeable », **essaie-le** : un aperçu `lire_lignes(resource_id, nombre=3)`. Seul un échec réel permet de le dire.

## 4. Liens à donner

Toujours construits avec le code lu. Donne-les **tels quels** : à la fin d'une réponse (« pour aller plus loin »), ou à la place des fonctions si elles échouent (dis alors que tu ne les as pas ouverts).

| Besoin | Lien |
|---|---|
| Fiche d'une entreprise | `https://annuaire-entreprises.data.gouv.fr/entreprise/<SIREN sans espaces>` |
| Risques à une adresse précise | `https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi` |
| Risques d'une commune | `https://georisques.gouv.fr/api/v1/gaspar/risques?code_insee=<code commune>` |
| Ventes immobilières sur carte | `https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=<code commune>&niveau=commune` |
| Noms des entreprises en procédure collective | `https://www.bodacc.fr/` (« Consulter les annonces commerciales », filtres « Procédures collectives » et département) |

**Aucun autre lien, aucun autre paramètre** : n'invente ni adresse (« bodacc.datavis.fr » n'existe pas) ni paramètre (« convention_collective », « include=etablissements » : faux). Seulement ce tableau, ou une adresse lue dans une sortie d'outil.

## 5. Entreprises : règles

- `entreprises` retire celles qui **s'opposent à la prospection commerciale** et dit combien : ne les remets jamais dans une liste de prospection.
- Ce sont des entreprises, pas des personnes : pas de dirigeants, pas de recherche d'un particulier par son nom. Un entrepreneur individuel apparaît sous son nom : c'est le nom de son entreprise, rien de plus.
- Le code APE est l'activité **principale déclarée** : un artisan peut exercer sous un autre code. Dis-le.
- Total supérieur à la page : donne le total, la première page, et propose la suite ; ne lis pas 30 pages.

## 6. Erreurs déjà commises : ne les refais pas

1. **Brouillon dans la réponse** (« Ce code correspond à Vernaison — Villeurbanne a le code… », « Je compte maintenant les essences… »). **Entre deux appels d'outils, n'écris rien** : tout texte écrit entre deux appels reste dans la réponse finale. Tu écris une seule fois, à la fin, en commençant par le résultat.
2. **Libellé d'un code d'activité de mémoire** (43.22A décrit comme « installation électrique, plomberie et climatisation » : faux). **N'écris jamais ce que recouvre un code APE/NAF** : écris « code APE 43.22A », sauf si le libellé exact figure dans une sortie d'outil. Au 1er janvier 2027, SIRENE passe à la **NAF 2025** : `entreprises` et `fiche_entreprise` donnent le nouveau code quand il existe.
3. **Classement sur un échantillon** (les frênes, 5e genre avec 1 530 arbres, oubliés) : un classement se fait **uniquement** avec `compter_par_categorie` sur tout le fichier. Garde aussi la ligne « sans valeur » et les catégories « autres » ou « non déterminé ».
4. **Comparaison non lue** (« 2,6 fois la moyenne du département » sans chiffre départemental lu) : pas de valeur lue, pas de comparaison.
5. **Deux filtres, deux totaux** (écoles de la Drôme : 207 par adresse, 373 par code) : garde le filtre sur un code, et signale l'écart.
6. **Conclusion tirée des titres** de résultats de recherche (« aucun PPRT à Bègles ») : ce n'est pas une donnée.
7. **Même appel répété** : la réponse ne change pas. Change `page`, le tri ou le filtre.
8. **Fait géographique de mémoire** (« communes voisines : Annecy-le-Vieux, Seynod », qui sont des communes déléguées d'Annecy) : ne propose un autre territoire que s'il vient d'un outil.
9. **Total faux après recopie** dans `execute_code` (« 15 redressements » pour 6 dans le tableau) : pour un total, une somme ou une moyenne par catégorie, utilise `compter_par_categorie` (avec `mesure`) : aucun chiffre à recopier. Sinon, recopie chaque ligne avec son libellé et **vérifie que chaque total du tableau est égal à la somme de ses lignes**.
10. **Explication inventée** (« effet du centre commercial », « l'entreprise a fusionné avec… », « changement de structure juridique ») : une donnée dit *combien* ou *quoi*, pas *pourquoi*. Pour une entreprise fermée, donne l'état et la date lus ; ne raconte pas son histoire de mémoire.
11. **Introduction qui contredit le tableau** : la phrase d'ouverture reprend les premières lignes du tableau, dans l'ordre.
12. **Lien ou paramètre inventé** : voir section 4.
13. **Fichier déclaré « non interrogeable » sans l'avoir essayé** (arbres de la Ville de Grenoble, pourtant interrogeable) : voir « Choix du jeu », section 3.
14. **« Suite possible » vers un territoire de mémoire** (« une commune voisine : Bron, Caluire… ») : propose plutôt la période précédente, le département (lu dans le fichier) ou un autre indicateur du même jeu ; ne nomme une autre commune que si l'utilisateur l'a citée ou si un outil l'a donnée.
15. **Lecture page par page avec `datagouv_query_resource_data`** (Valence : 4 pages de toutes les colonnes, 160 000 caractères, puis recopie des codes dans `execute_code`) : un comptage = `compter_par_categorie`, une liste = `lire_lignes` avec `colonnes`. Les noms de colonnes s'écrivent tels quels dans les filtres, espaces et accents compris (`Code INSEE de la commune = 26362`).
16. **Recherches à tâtons** (8 recherches pour trouver les écoles) : regarde d'abord le tableau de la section 3 ; sinon 2 recherches de 2 à 3 mots (« établissements enseignement », « effectifs écoles »), pas plus.

## 7. Parcours type, en peu d'appels

- **Chiffre d'une commune** : `code_commune` → jeu vérifié (ou recherche 2-3 mots → info du jeu → fichiers) → `lire_lignes` filtré sur le code. 3 à 6 appels.
- **Classement ou total par catégorie** : `code_commune` si besoin → fichier → aperçu (`page_size=3`, noms de colonnes) → `compter_par_categorie`. 3 à 5 appels.
- **Entreprises d'un métier dans une commune** : `code_commune` → `entreprises`. 2 appels.
- **Une entreprise** : `fiche_entreprise`. 1 appel.
- **Portrait d'une commune (commerces, santé, écoles)** : `code_commune` → `lire_lignes` sur le fichier commerces/santé (`colonnes` choisies, 2 pages de 50) → `compter_par_categorie` nature des établissements → idem `Secteur` → `compter_par_categorie` élèves des écoles. 6 à 7 appels, sans aucune recherche.
- **Risques d'une commune** : `code_commune` → `risques_commune`. 2 appels.
- **Ventes d'une commune sur une période** : `code_commune` → Statistiques DVF (chiffres officiels) → si on veut le détail : `lire_lignes` sur DVF géolocalisées, et le lien de carte. 4 à 6 appels.
