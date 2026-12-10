# Brancher sa boîte mail et son agenda

Chaque personne branche SA propre boîte mail et SON propre agenda. Les réglages sont personnels : vos collègues ne voient ni votre mot de passe ni vos mails, et l'assistant ne lit que la boîte de la personne qui lui parle.

## Brancher sa boîte mail (une seule fois)
1. Dans une conversation, cliquez sur le « + » à gauche de la zone de saisie, puis sur « Outils ».
2. En face de « Boîte mail », cliquez sur l'icône des réglages (bulle « Vannes »).
3. Remplissez :
   - **Imap Serveur** : le serveur de réception de votre messagerie. Exemples : imap.gmail.com (Gmail), outlook.office365.com (Outlook / Microsoft 365), ssl0.ovh.net (OVH), mail.infomaniak.com (Infomaniak), imap.orange.fr (Orange).
   - **Imap Port** : 993 dans presque tous les cas.
   - **Imap Securite** : ssl.
   - **Imap Utilisateur** : votre adresse mail complète.
   - **Imap Mot De Passe** : de préférence un « mot de passe d'application » créé dans les réglages de sécurité de votre messagerie (obligatoire pour Gmail et Outlook avec double authentification), plutôt que votre mot de passe habituel.
   - **Dossier Brouillons** : laissez vide, il est trouvé tout seul.
   - **Signature** : facultatif, ajoutée à la fin des brouillons.
4. Cliquez sur « Enregistrer ». Testez avec : « quels sont mes mails non lus ? ».

## Ce que l'assistant fait avec vos mails
- Lister les mails non lus, chercher un mail (par expéditeur, sujet ou mot), résumer un mail ou un fil, trier par urgence.
- Préparer une réponse sous forme de **brouillon** dans votre dossier Brouillons.
- Il **n'envoie jamais rien** : vous relisez le brouillon dans votre messagerie habituelle et c'est vous qui cliquez sur « Envoyer ».

## Brancher son agenda
Même chemin : « + » > « Outils » > icône des réglages en face de « Agenda ». Renseignez l'adresse CalDAV de votre agenda, votre identifiant et un mot de passe d'application. Fonctionne avec Nextcloud, iCloud, Fastmail, Infomaniak, OVH et les agendas CalDAV. Google Agenda et Outlook ne parlent pas CalDAV : demandez à l'administrateur une automatisation.
L'assistant lit vos créneaux libres et propose un rendez-vous ; il ne l'ajoute à votre agenda qu'après votre confirmation explicite.

## Débrancher
Revenez dans les mêmes réglages et videz le mot de passe (ou changez-le / supprimez le mot de passe d'application dans votre messagerie) : l'assistant ne peut plus y accéder.

## Ça ne marche pas ?
- « La boîte mail n'est pas encore branchée » : les réglages ne sont pas remplis ou pas enregistrés.
- Erreur d'identification : vérifiez l'adresse complète et créez un nouveau mot de passe d'application.
- Gmail : l'accès IMAP doit être autorisé dans les paramètres Gmail (Transfert et POP/IMAP).
