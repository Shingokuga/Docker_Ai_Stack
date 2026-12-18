# Risques naturels et industriels d'une commune

Pour : « risques à Bègles », « la commune est-elle inondable », « arrêtés de catastrophe naturelle », « sites Seveso ».

## Appels (2 appels)

1. `code_commune(nom, departement)`.
2. `risques_commune(code)` : risques recensés (GASPAR), zone sismique, potentiel radon, arrêtés de catastrophe naturelle (comptés par type, les 5 derniers), installations classées (dont Seveso).

## Pièges

- C'est la commune, pas une adresse. Pour un bien précis : `dossier_adresse(adresse)` (fiche « Dossier d'une adresse précise, risques et prix autour »).
- Les plans de prévention (PPRN, PPRT) ne sont pas lus ici : ne conclus jamais qu'il n'y en a pas.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Bègles (33039) : 5 risques recensés, sismicité 2, radon 1, 38 arrêtés de catastrophe naturelle, 35 installations classées.

## Liens à donner

- Une adresse : `https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi`
- La commune : `https://georisques.gouv.fr/api/v1/gaspar/risques?code_insee=<code commune>`
