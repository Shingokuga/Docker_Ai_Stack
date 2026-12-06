# Contrat de sous-traitance (RGPD, article 28) — modèle

> **Modèle de départ, à faire relire par un juriste avant de le signer.** Il décrit ce que la stack fait réellement (voir `docs/RGPD.md`). Les passages entre [crochets] sont à compléter pour chaque client.

**Entre** [Nom du client], [adresse], représenté par [nom, fonction] — ci-après « le Responsable de traitement »,
**et** [Votre société], [adresse], représentée par [nom, fonction] — ci-après « le Sous-traitant ».

## 1. Objet et durée
Le Sous-traitant met à disposition du Responsable de traitement un espace de travail d'intelligence artificielle (assistant, agents, génération d'images, lecture de documents, transcription) hébergé sur ses serveurs, dans une instance dédiée au Responsable de traitement, et en assure la maintenance. Le contrat dure aussi longtemps que le service : [durée], reconductible.

## 2. Nature et finalité du traitement
Hébergement et traitement automatisé des contenus que les utilisateurs du Responsable de traitement saisissent ou déposent (conversations, fichiers, enregistrements audio, images), pour répondre à leurs demandes. Aucune autre finalité : le Sous-traitant n'utilise pas ces données pour son propre compte et ne les utilise pas pour entraîner un modèle.

## 3. Données et personnes concernées
- Personnes : les utilisateurs désignés par le Responsable de traitement et les personnes dont les données figurent dans leurs contenus.
- Données : identité et adresse de messagerie des utilisateurs, contenus des conversations et des fichiers, mémoires de l'assistant. Le Responsable de traitement s'interdit d'y déposer des données sensibles au sens de l'article 9 sans le prévenir ; l'outil avertit l'utilisateur lorsqu'il en détecte (santé, IBAN, sécurité sociale, carte bancaire).

## 4. Obligations du Sous-traitant
1. **Instructions** : traiter les données uniquement sur instruction documentée du Responsable de traitement (le présent contrat et ses demandes écrites).
2. **Confidentialité** : les personnes autorisées sont tenues à la confidentialité. L'administrateur de l'instance **n'a pas accès aux conversations des utilisateurs** ; il ne les voit que si l'utilisateur les partage ou les joint à un signalement.
3. **Sécurité** : instance et base de données dédiées, aucun secret du Sous-traitant dans l'instance, accès par comptes nominatifs sur invitation, chiffrement des échanges, sauvegardes avec rotation de 28 jours, mises à jour par vagues avec retour arrière.
4. **Sous-traitants ultérieurs** : [liste : hébergeur, fournisseur de sauvegarde, éventuellement fournisseur de messagerie d'alerte]. Les contenus des utilisateurs ne sont envoyés à aucun fournisseur d'IA externe : les modèles tournent sur le serveur du Sous-traitant. Toute modification de cette liste est notifiée avec [30] jours de préavis ; le Responsable de traitement peut s'y opposer.
5. **Droits des personnes** : le Sous-traitant aide le Responsable de traitement à y répondre (export et suppression d'un compte par `./stack exporter-compte` et `./stack supprimer-compte`, sous [5] jours ouvrés).
6. **Violation de données** : notification au Responsable de traitement dans les meilleurs délais et au plus tard [48] heures après en avoir eu connaissance, avec les informations dont il dispose.
7. **Assistance** : aide pour les analyses d'impact et les consultations de l'autorité de contrôle, dans la mesure utile.
8. **Registre** : tenue d'un registre des traitements effectués pour le compte du Responsable de traitement.
9. **Audit** : mise à disposition des informations nécessaires pour démontrer le respect du contrat, audits à la charge du Responsable de traitement, préavis de [30] jours.

## 5. Durée de conservation
Conversations inactives depuis 6 mois supprimées (sauf épinglées) ; images générées supprimées après 30 jours ; traces d'usage sans contenu conservées [durée]. Sauvegardes : 28 jours au plus.

## 6. Fin du contrat
À la fin du contrat, au choix du Responsable de traitement : restitution des données (export) puis suppression de l'instance et de toutes ses données (`./stack client supprimer`), ou suppression directe, sous [30] jours. Les sauvegardes disparaissent par rotation dans les 28 jours suivants. Une attestation de suppression est remise sur demande.

## 7. Responsabilité, droit applicable
[À compléter : plafond de responsabilité, droit français, tribunal compétent.]

Fait à [lieu], le [date], en deux exemplaires.

Pour le Responsable de traitement : [nom, signature]    Pour le Sous-traitant : [nom, signature]
