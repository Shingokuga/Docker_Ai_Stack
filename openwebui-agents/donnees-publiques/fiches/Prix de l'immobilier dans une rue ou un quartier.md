# Prix de l'immobilier dans une rue ou un quartier

Pour : « quel prix au m² rue X à Y », « combien se vendent les appartements avenue Z ». Une adresse avec un numéro (un bien précis) : fiche « Dossier d'une adresse précise, risques et prix autour ».

## Appels, dans l'ordre (2 appels)

1. `code_commune(nom, departement)` → code INSEE. Paris, Lyon, Marseille : prends le code de l'**arrondissement** (75101…75120, 69381…69389, 13201…13216) ; si l'arrondissement n'est pas dit, demande-le.
2. `prix_rue(code_commune, rue)` avec le nom de la voie **tel que l'utilisateur l'a écrit** (« rue de Ferran », « av de Lodève ») : l'outil retrouve la voie dans les ventes.
   - `type_bien="Appartement"` ou `"Maison"` si la question le précise.
   - Si la rue a moins de 5 ventes, l'outil ajoute seul les ventes dans un rayon de 200 m. `rayon_m=300` (50 à 1000) pour élargir sur demande.

## Ce que l'outil renvoie et ce que tu en dis

- Médiane du prix au m² par type de bien, la fourchette où se trouve la moitié des ventes, le détail par année, les dernières ventes (date, numéro, pièces, surface, prix), et la médiane de la commune comme repère.
- **Voie différente** : si l'outil écrit « ATTENTION : aucune voie ne s'appelle… », dis-le en première ligne (« Je n'ai pas trouvé de rue de Ferrand ; la voie la plus proche dans les ventes est l'avenue du Val de Montferrand »).
- **Plusieurs voies possibles** : l'outil les liste ; demande laquelle, sans choisir.
- **Peu de ventes** : moins de 5 ventes, ne présente pas de médiane comme un prix de marché. Mets en avant les ventes de la rue une par une, puis le chiffre du rayon autour.
- Période : juillet 2021 à juin 2026, prix de l'acte hors frais de notaire. Une cave ou un parking vendu avec le logement est compris dans le prix.
- Ne parle jamais des vendeurs ou des acheteurs.

## Contrôle de méthode (exemple daté, jamais à citer : relis toujours la donnée)

`prix_rue("34172", "rue de Ferran")` à Montpellier : 5 ventes dans la rue (3 terrains sans logement), 1 appartement de 110 m² vendu 465 000 € en octobre 2022 (4 227 €/m²). Dans un rayon de 200 m : 40 appartements, médiane 4 303 €/m², la moitié entre 4 088 et 4 546 €/m². Médiane de Montpellier : 3 351 €/m².

## Lien à donner

Carte des ventes : `https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=<code commune>&niveau=commune`
