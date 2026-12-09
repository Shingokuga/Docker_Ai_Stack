# ✨ Inspiration : pitch Consulting-ai (motion design qui raconte)

> **À lire en premier.** Le client adore cette vidéo pour sa **construction** et son **originalité**.
> **Format :** 1920×1080, 30 fps, sans voix off, HTML/CSS/GSAP (HyperFrames), tout dessiné en CSS/SVG.
> **Public :** dirigeants de PME, non techniques.

## La consigne

**Reprends les mécanismes, jamais les dessins, les textes ni l'ordre des scènes.**
Pour un nouveau sujet, trouve **ses** images, **ses** objets et **ses** transformations. Une vidéo qui remplace seulement le logo est un échec.

## La construction d'ensemble

| Temps du récit | Question du spectateur | Réponse à l'écran |
|---|---|---|
| Accroche | Pourquoi regarder ? | Une phrase qui oppose : « L'IA, oui. Vos données chez les autres, non. » |
| Problème | Est-ce mon cas ? | Le désordre s'accumule et monte en tension |
| Bascule | Et alors ? | Tout se réduit à un point, puis une question |
| Solution | C'est quoi ? | L'ordre : beaucoup de pièces deviennent une seule |
| Démo | Ça fait quoi vraiment ? | Une demande concrète, suivie du début à la fin |
| Preuves | Jusqu'où ? | Agents, capacités, chiffres |
| Confiance | Et si ça casse ? | Une panne montrée, puis le retour arrière |
| Signature | Je fais quoi ? | Phrase courte, marque, un seul bouton |

## Les 6 mécanismes (le cœur du savoir-faire)

### 1. Une image porte le message
Les documents s'envolent vers un nuage (qui vire au magenta), puis ressortent et se rangent dans un serveur au bureau. Le message est compris sans lire.
**À te demander :** quel objet du client part, revient, se casse ou se range ?
→ `code/scene1.html`

### 2. Un objet revient d'une scène à l'autre
Le serveur de l'accroche réapparaît, plus grand, au moment de la solution. Le spectateur le reconnaît.
**À te demander :** quel est le « personnage » du film ?
→ `code/scene1.html`, `code/scene3.html`

### 3. Transformer au lieu d'enchaîner des diapos
Les cartes sont aspirées en un point, le point s'étire en ligne, la ligne porte la question.
```js
// aspiration : tout le plateau tourne et disparaît
tl.fromTo("#s2-stage", { scale: 1, rotation: 0 }, { scale: 0, rotation: 60, duration: 0.5, ease: "power4.in", immediateRender: false }, 7.5);
// il reste un point, qui devient une ligne
tl.fromTo("#s2-dot",   { opacity: 0, scale: 0.2 }, { opacity: 1, scale: 1, duration: 0.15, ease: "back.out(2)" }, 7.85);
tl.fromTo("#s2-hline", { opacity: 0, scaleX: 0.01 }, { opacity: 1, scaleX: 1, duration: 0.4, ease: "power3.out" }, 8.0);
```
Même principe entre deux scènes : la scène 7 se contracte en un point blanc, la scène 8 démarre sur ce point qui éclate en onde. Le cut devient invisible.
→ `code/scene2.html`, `code/scene7.html`, `code/scene8.html`

### 4. Les chiffres deviennent des objets
« 28 services » = 28 briques qui arrivent des 4 bords, avec un compteur synchrone, puis convergent en **un seul cube** pendant que le compteur redescend à 1.
```js
// arrivée en cascade
tl.fromTo("#s3-b" + (i + 1), { x: ox, y: oy, rotation: rot, scale: 0.6, opacity: 0 },
  { x: 0, y: 0, rotation: 0, scale: 1, opacity: 1, duration: 0.5, ease: "back.out(1.4)" }, 2.5 + i * 0.05);
```
Ensuite : convergence en `power3.inOut` sur 0,6 s, extinction des briques, cube en `back.out(1.7)`, onde de choc.
→ `code/scene3.html`

### 5. La couleur a un sens, et il ne change jamais
Magenta = problème et alerte. Vert = sécurité et réussite. Indigo et cyan = le produit. Ambre = ce qu'il faut remarquer. Fond sombre constant (`#0B1020 → #121A33`).

### 6. Montrer au lieu d'affirmer
La démo suit **un seul fil** : « Dessine un chat zébré » → « Rends-le roux » → l'IA vérifie → document téléchargé. Un curseur surdimensionné guide l'œil, un zoom 1,25 isole ce qu'il faut lire.
→ `STORYBOARD-A.md`, scène 4

## Le rythme

- Musique à ~120 BPM : 1 temps = 0,5 s. Les gros cuts tombent sur la mesure.
- Chaque action visible a son son (whoosh sur un mouvement, hit sur un titre, clic sur un clic).
- Entrées `back.out` ou `power3.out`, sorties `power3.in`, texte `expo.out`.
- Toujours quelque chose qui bouge dans le décor (halos, grille de points).

## ⚠️ À ne pas imiter

| Défaut réel de ce projet | Ce qu'il faut faire |
|---|---|
| **Rythme trop rapide** : les storyboards sont chronométrés pour 85 s, le client n'arrivait pas à lire. | Durées **× 1,5 au minimum** (version appréciée en lisibilité : 127,5 s). Texte : 0,5 s + 0,3 s par mot au moins, et immobile pendant la lecture. |
| « Jamais plus de 2,5 s sans changement » appliqué aussi aux textes. | Le décor bouge, la phrase lue reste en place. |
| Scène 2 : la phrase « Et si tout tenait au même endroit ? » apparaît avant la disparition des icônes et passe dessus. | Vider le plateau, **puis** écrire. |
| Scène 4 : barre de boutons serrée, petits textes. | Moins d'éléments, 28 px au minimum, 40 px pour le texte clé. |
| Aucune coordonnée à la fin. | Exiger le contact dès le brief. |
| Chaque cut n'a pas son accent sonore. | Vérifier avec `earshot timeline`. |

## Test avant de livrer une vidéo « inspirée »

- [ ] Le message se comprend-il son coupé, rien qu'avec les images ?
- [ ] Y a-t-il un objet qui revient ?
- [ ] Au moins deux vraies transformations (pas des fondus) ?
- [ ] Les chiffres sont-ils montrés, pas seulement écrits ?
- [ ] Les images et transformations sont-elles **propres à ce sujet** ?
- [ ] Une personne a-t-elle le temps de tout lire ?
