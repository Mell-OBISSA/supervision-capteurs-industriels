# Analyse de risques

J'ai fait cette analyse pour savoir contre quoi je protège la chaîne et ce qui reste ouvert. Je me suis appuyé sur deux idées qu'on retrouve dans les guides de l'ANSSI sur les systèmes industriels et dans la norme IEC 62443 : découper le système en zones qui ne se font pas confiance, et ne donner à chaque élément que les droits dont il a besoin.

## Ce qu'il faut protéger

- **Les mesures**, parce qu'on prend des décisions dessus. Une fausse mesure peut cacher une panne ou faire arrêter une machine pour rien.
- **La disponibilité de la supervision.** Si plus rien n'arrive et que personne ne s'en rend compte, on surveille dans le vide.
- **Les accès** (mots de passe, clés), parce qu'avec eux, on peut tout le reste.

## Les menaces et ce que j'ai mis en place

| Menace | Conséquence | Ce que j'ai fait | Ce qui reste |
|---|---|---|---|
| Écoute du réseau | Lecture des mesures, vol des mots de passe MQTT | TLS sur tout le trafic MQTT, aucun port en clair | Le Modbus entre l'automate et la passerelle reste en clair (le protocole ne sait pas faire autrement), d'où le réseau isolé |
| Faux broker | Les capteurs envoient leurs données et leurs mots de passe à un attaquant | Chaque client vérifie le certificat du broker avec mon autorité | |
| Connexion d'un inconnu au broker | Publication de fausses mesures | Pas d'anonyme, un compte et un mot de passe par programme | Un mot de passe peut fuiter : des certificats client seraient plus solides |
| Compte compromis | Selon le compte, fausses mesures ou fausses alertes | Droits par sujet (ACL) : chaque compte n'écrit que ses propres sujets | |
| Fausses mesures avec un compte valide | Panne cachée ou fausse alerte | Le collecteur rejette les valeurs impossibles, les capteurs inconnus, les sujets incohérents | Une fausse valeur plausible passe : il faudrait comparer plusieurs capteurs entre eux |
| Rejeu d'anciens messages | Faire croire que tout va bien pendant une panne | Rejet des messages dont l'horodatage est trop loin de l'heure actuelle | Un attaquant qui réécrit l'horodatage passe ce contrôle |
| Accès direct à l'automate | Lecture ou modification des registres, Modbus n'ayant aucune authentification | Automate sur un réseau Docker interne, joignable seulement par la passerelle | |
| Accès direct à la base | Modification ou suppression de l'historique | Aucun port ouvert, compte collecteur limité à l'ajout, compte Grafana en lecture seule | |
| Coupure (capteur, broker, collecteur) | Plus de supervision sans qu'on le voie | Indicateur « dernière mesure reçue il y a » et nombre de capteurs actifs sur le tableau de bord, reconnexion automatique partout | Pas encore de notification si la coupure dure |
| Mots de passe dans le code | Fuite dès que le projet est publié | Tout est dans `.env`, exclu de Git, avec un modèle `.env.exemple` | |
| Interfaces exposées sur le réseau | Attaque depuis une autre machine | Grafana et le broker écoutent seulement sur 127.0.0.1 | |

## Les traces

- Mosquitto journalise chaque connexion, avec l'adresse et le compte utilisé, et chaque refus.
- Le collecteur journalise chaque mesure rejetée avec la raison.
- Les alertes restent dans la table `alertes`, avec l'heure, la machine, le capteur et la valeur.

On voit tout avec `docker compose logs mosquitto` et `docker compose logs collecteur`.

## Limites que j'assume

C'est un projet de démonstration sur une seule machine. Sur un vrai site, il faudrait en plus :

- une vraie gestion des certificats (renouvellement, révocation) ;
- des pare-feux entre les zones, et pas seulement des réseaux Docker ;
- une rotation des mots de passe et un coffre à secrets au lieu d'un fichier `.env` ;
- une centralisation des journaux (un SIEM) pour croiser les événements.
