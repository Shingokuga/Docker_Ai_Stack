# Étiquettes énergie (DPE) des logements d'une commune

Pour : « répartition des DPE à Villeurbanne », « combien de passoires thermiques », « part des logements F et G ».

## Appels (2 appels)

1. `code_commune(nom, departement)`.
2. `lire_lignes("83713035-9e89-44b7-a148-7fa378c6ba91", "code_insee = <code>")` : une ligne par commune avec `nb_dpe`, `nb_a`…`nb_g`, `part_a`…`part_g`, `part_passoires_f_g`, et le repère départemental `part_passoires_departement`.

Jeu : « Performance énergétique du parc de logements par commune (DPE) » (**tiers : Terralyse, d'après la base ADEME des DPE**), `6a9bea1e50326fc16ecb5bc7`. Dis-le tiers, source officielle d'origine : ADEME.

## Pièges

- Le fichier compte les logements **qui ont un DPE**, pas tout le parc.
- Les parts sont déjà calculées : ne les recalcule pas.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

Villeurbanne (69266) : 50 388 DPE ; C 25 355 (50,3 %), D 14 618 ; passoires F+G 5,5 % contre 6,6 % dans le Rhône.
