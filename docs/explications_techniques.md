# Explications techniques

Mes notes sur les choix que j'ai faits et pourquoi.

## Pourquoi MQTT pour les capteurs

Avec HTTP, chaque capteur devrait connaître l'adresse de chaque programme qui veut ses données et ouvrir une requête à chaque mesure. Avec MQTT, tout le monde parle à un seul point, le broker. Un capteur publie sur un sujet (`usine/pompe-01/temperature`) et ne sait pas qui écoute. Un programme s'abonne aux sujets qui l'intéressent et ne sait pas qui publie. On peut ajouter un capteur ou un nouvel outil sans toucher aux autres.

MQTT est aussi très léger (quelques octets d'en-tête) et garde une connexion ouverte, ce qui convient à des équipements modestes ou à des réseaux de mauvaise qualité.

Les jokers servent à s'abonner à plusieurs sujets d'un coup : `usine/+/+` veut dire « n'importe quelle machine, n'importe quel capteur ».

J'utilise la **QoS 1** : le broker accuse réception de chaque message, et l'envoi est répété s'il n'y a pas d'accusé. Un message peut arriver en double, mais pas se perdre. Pour des mesures, c'est le bon compromis. La QoS 0 peut perdre des messages, et la QoS 2 (exactement une fois) est plus lourde sans réel intérêt ici.

## Modbus

Modbus date de la fin des années 1970 et reste partout sur les automates. Le principe est simple : un client (la passerelle) demande à un serveur (l'automate) le contenu de ses registres, des cases mémoire de 16 bits numérotées. J'utilise les registres de maintien (code fonction 3).

Il n'y a ni mot de passe, ni chiffrement, ni contrôle de qui demande. N'importe qui sur le réseau peut lire et même écrire les registres. On ne peut pas corriger le protocole, donc on protège autour : réseau isolé et une seule passerelle autorisée.

Comme un registre ne contient qu'un entier, on multiplie la valeur par 10 (ou 100) côté automate et on divise côté passerelle.

## Le chiffrement TLS

Au premier lancement, le service `certificats` crée :

1. une **autorité de certification** (ma « carte d'identité racine », `ca.crt` et `ca.key`) ;
2. un **certificat pour le broker**, signé par cette autorité, valable pour les noms `mosquitto` (dans Docker) et `localhost` (depuis mon PC).

Chaque client a une copie de `ca.crt`. À la connexion, le broker présente son certificat, et le client vérifie qu'il est bien signé par mon autorité et qu'il correspond au nom qu'il a demandé. Si ce n'est pas le cas, la connexion est coupée. Ensuite, tout ce qui passe est chiffré, y compris le mot de passe MQTT.

## La détection des anomalies

**Seuil sur la moyenne glissante.** Un capteur réel a du bruit. Si j'alertais dès qu'une seule mesure passe le seuil d'attention, j'aurais des alertes au moindre pic. Je prends donc la moyenne des 10 dernières mesures. Par contre, pour le seuil critique, je réagis à la mesure seule, parce qu'il vaut mieux une fausse alerte qu'une surchauffe ratée.

**Pente pour la dérive.** Sur les 60 dernières mesures (2 minutes), je calcule la droite des moindres carrés et je regarde sa pente, en unité par minute. Une température qui gagne 1,8 °C par minute est anormale, même si elle est encore loin du seuil. C'est exactement le cas d'une usure ou d'un encrassement, qu'un simple seuil ne verrait qu'au dernier moment.

**Une alerte par changement d'état.** Le collecteur garde en mémoire le niveau de chaque capteur (normal, attention, critique). Il n'écrit une alerte que lorsque ce niveau monte, plus une ligne « retour normal » quand tout revient. Sans ça, une surchauffe de cinq minutes donnerait 150 alertes identiques.

## Les seuils choisis

| Capteur | Normal | Attention | Critique |
|---|---|---|---|
| Température palier | environ 62 °C | moyenne au-dessus de 72 °C | au-dessus de 80 °C |
| Vibrations | environ 2,4 mm/s | moyenne au-dessus de 4,5 mm/s | au-dessus de 7,1 mm/s |
| Pression | environ 6 bar | moyenne sous 5,6 ou au-dessus de 6,5 bar | sous 5 ou au-dessus de 7 bar |
| Débit d'eau | environ 50 m³/h | moyenne sous 40 m³/h | sous 30 m³/h |
| Température de l'eau | environ 28 °C | moyenne au-dessus de 35 °C | au-dessus de 40 °C |

Pour les vibrations, 4,5 et 7,1 mm/s sont des limites de zones souvent utilisées pour les machines tournantes (norme ISO 10816). Les autres valeurs sont des ordres de grandeur que j'ai fixés pour la simulation.

## Une seule image Docker

Mes quatre programmes Python utilisent les mêmes bibliothèques. Je construis donc une seule image et chaque service lance un script différent. C'est plus rapide à construire et il n'y a qu'un fichier de dépendances à tenir à jour. Dans le conteneur, les programmes tournent avec un utilisateur normal, pas en root.
