# Artisans ou entreprises d'un métier dans une commune

Pour : « les plombiers d'Annecy », « agences immobilières à Lyon 6e », « liste d'experts-comptables du 74 ».

## Appels (2 appels)

1. `code_commune(nom, departement)` (ou seulement le département).
2. `entreprises(code_commune=<code>, code_activite=<code APE>)`. Plusieurs codes : séparés par des virgules. `departement="74"` sans commune. `page=2` pour la suite.

Le code APE vient de l'utilisateur, ou d'une sortie d'outil. Codes déjà utilisés : 43.22A (plomberie, chauffage), 68.31Z (agences immobilières), 69.20Z (expertise comptable). N'en déduis aucun autre de mémoire : si tu ne le connais pas, demande-le ou cherche la nomenclature NAF avec `datagouv_search_datasets("nomenclature NAF")`.

## Ce que tu en dis

- Le total, puis la page lue ; propose la page suivante au lieu de tout lire.
- L'outil **retire les entreprises qui refusent la prospection commerciale** et dit combien : rappelle-le, ne les remets jamais.
- Le code APE est l'activité **principale déclarée** : un artisan peut exercer sous un autre code.
- Jamais de dirigeants, jamais de recherche d'une personne.
- N'écris pas ce que recouvre un code APE si l'outil ne le donne pas.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Annecy (74010), 43.22A : 164 entreprises actives ; 7 retirées pour refus de prospection.

## Lien

Fiche d'une entreprise : `https://annuaire-entreprises.data.gouv.fr/entreprise/<SIREN>`
