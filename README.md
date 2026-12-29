# Supervision de capteurs industriels sécurisée

Projet personnel. J'ai monté une petite chaîne de supervision comme on en trouve sur un site industriel. Des capteurs envoient leurs mesures, elles sont contrôlées, stockées et affichées dans un tableau de bord, et une alerte part dès qu'une machine sort de son fonctionnement normal. Comme je suis en spécialisation cybersécurité, j'ai voulu que toute la chaîne soit sécurisée et pas seulement « qui marche ».

Tout se lance en une commande avec Docker.

![Tableau de bord Grafana](docs/capture_tableau_de_bord.png)

Sur cette capture, on voit une dérive lente de température sur la pompe 2, un balourd sur la pompe 1 (les vibrations dépassent le seuil critique puis redescendent) et un encrassement du filtre sur le circuit de refroidissement (le débit chute pendant que l'eau chauffe).

## Pourquoi ce projet

En data, j'ai surtout travaillé sur des données déjà rangées dans une base. Ici, je voulais partir de la source : des mesures qui arrivent en continu depuis des équipements, avec les problèmes que ça pose (données fausses, coupures, équipements qui ne savent pas se protéger). Je voulais aussi comprendre deux protocoles qu'on rencontre partout dans l'industrie : MQTT pour l'IoT et Modbus pour les automates.

## Ce que fait la chaîne

```mermaid
flowchart LR
    subgraph terrain["Réseau terrain (isolé)"]
        A["Automate simulé<br/>circuit de refroidissement"]
    end
    subgraph supervision["Réseau supervision"]
        S["Simulateur<br/>2 pompes, 3 capteurs chacune"]
        P["Passerelle<br/>Modbus vers MQTT"]
        M["Broker Mosquitto<br/>TLS, comptes, droits"]
        C["Collecteur<br/>contrôles et alertes"]
    end
    subgraph donnees["Réseau données"]
        B[("PostgreSQL")]
        G["Grafana"]
    end
    A -- "Modbus TCP" --> P
    S -- "MQTT/TLS" --> M
    P -- "MQTT/TLS" --> M
    M -- "MQTT/TLS" --> C
    C -- "SQL" --> B
    G -- "SQL lecture seule" --> B
```

**Le simulateur** (`app/simulateur.py`) imite deux pompes. Chacune a un capteur de température du palier, un capteur de vibrations et un capteur de pression. Les valeurs ont un peu de bruit, comme de vrais capteurs, et de temps en temps je déclenche une anomalie : une surchauffe rapide, une dérive lente de la température (ce qui ressemble à de l'usure), un balourd qui fait monter les vibrations ou une fuite qui fait chuter la pression. Chaque mesure part sur le broker en JSON, sur un sujet du type `usine/pompe-01/temperature`.

**L'automate** (`app/automate_modbus.py`) simule celui d'un circuit d'eau de refroidissement. Il expose le débit et la température de l'eau dans des registres Modbus. Modbus ne transporte que des entiers de 16 bits, donc je stocke les valeurs en dixièmes (500 veut dire 50,0 m³/h). De temps en temps, le filtre « s'encrasse » : le débit baisse et l'eau chauffe.

**La passerelle** (`app/passerelle_modbus.py`) interroge l'automate toutes les deux secondes, remet les valeurs dans leur unité et les republie en MQTT au même format que les pompes. Pour le reste de la chaîne, l'automate devient donc un capteur comme les autres.

**Le broker Mosquitto** reçoit toutes les mesures et les redistribue. Je n'ai ouvert que le port chiffré 8883.

**Le collecteur** (`app/collecteur.py`) est abonné à toutes les mesures. Pour chaque message, il vérifie le format, que le capteur existe, que la valeur est physiquement possible et que l'horodatage est cohérent. Une mesure qui ne passe pas est rejetée et notée dans les logs. Les bonnes mesures vont dans PostgreSQL, puis il cherche les anomalies :

- niveau **critique** dès qu'une mesure dépasse le seuil critique ;
- niveau **attention** quand la moyenne des 10 dernières mesures dépasse le seuil d'attention, ce qui évite d'alerter sur un simple pic de bruit ;
- **dérive** quand la pente calculée sur les 2 dernières minutes est trop forte, même si on est encore sous les seuils. C'est ce qui permet de voir une usure avant qu'elle devienne une panne.

Une alerte n'est enregistrée que lorsque le niveau change, sinon la table se remplirait de la même alerte toutes les deux secondes. Les alertes sont aussi republiées sur le broker (`alertes/<machine>/<capteur>`) pour qu'un autre outil puisse s'y abonner.

Les seuils sont dans une table de la base et non dans le code : on peut les régler sans rien redéployer.

**Grafana** affiche le tableau de bord : courbes en direct avec les seuils, nombre d'alertes de la dernière heure, nombre de capteurs actifs, temps écoulé depuis la dernière mesure (s'il grimpe, quelque chose est coupé) et liste des dernières alertes.

## La sécurité

C'est la partie qui m'intéressait le plus. Le détail, avec les menaces une par une, est dans [docs/analyse_risques.md](docs/analyse_risques.md). En résumé :

- **Chiffrement** : tout le trafic MQTT passe en TLS. Je génère ma propre autorité de certification au premier lancement, et chaque programme vérifie le certificat du broker avant de lui envoyer quoi que ce soit.
- **Authentification** : pas de connexion anonyme. Chaque programme a son compte et son mot de passe, rangés dans un fichier `.env` qui n'est jamais publié.
- **Moindre privilège** : chaque compte n'a accès qu'à ses sujets (fichier `mosquitto/acl`). Le simulateur ne peut écrire que les mesures de ses deux pompes. S'il était compromis, il ne pourrait ni lire les autres mesures ni publier de fausses alertes. Côté base, c'est pareil : le collecteur peut seulement ajouter des lignes, et Grafana peut seulement lire.
- **Contrôle des données** : le collecteur ne fait pas confiance aux messages. Valeur impossible, capteur inconnu, sujet qui ne correspond pas au contenu ou vieux message rejoué : tout est rejeté.
- **Séparation des réseaux** : trois réseaux Docker, comme les zones d'un site industriel. L'automate parle Modbus, un protocole sans mot de passe ni chiffrement, donc il reste sur un réseau isolé que seule la passerelle peut joindre. La base n'a aucun port ouvert vers l'extérieur.
- **Traçabilité** : le broker journalise chaque connexion, et le collecteur chaque mesure rejetée.
- **Exposition minimale** : seuls Grafana (port 3000) et le broker (port 8883) sont accessibles, et uniquement depuis ma machine (`127.0.0.1`).

## Lancer le projet

Il faut Docker Desktop.

1. Copier `.env.exemple` en `.env` et mettre un mot de passe différent à chaque ligne.
2. Lancer toute la chaîne :

   ```
   docker compose up -d --build
   ```

3. Ouvrir http://localhost:3000 et se connecter avec `admin` et le mot de passe `MDP_GRAFANA_ADMIN` du `.env`. Le tableau de bord s'ouvre directement. Les premières anomalies arrivent au bout de quelques minutes.

Pour voir les messages passer en direct, on peut utiliser MQTT Explorer avec le compte `superviseur` (lecture seule) : hôte `localhost`, port `8883`, TLS activé, et le certificat `ca.crt` de l'autorité. Pour le récupérer :

```
docker compose cp mosquitto:/certs/ca.crt .
```

Pour suivre les logs : `docker compose logs -f collecteur`. Pour tout arrêter : `docker compose down`. Ajouter `-v` efface aussi les données et les certificats.

## Vérifier la sécurité soi-même

Quelques essais que j'ai faits (le mot de passe vient du `.env`) :

```
# Connexion anonyme : refusée
docker compose exec mosquitto mosquitto_pub -h localhost -p 8883 --cafile /certs/ca.crt -t usine/pompe-01/temperature -m test

# Port non chiffré : il n'existe pas
docker compose exec mosquitto mosquitto_pub -h localhost -p 1883 -t test -m test

# Fausse mesure avec un vrai compte : le collecteur la rejette (voir ses logs)
docker compose exec mosquitto mosquitto_pub -h localhost -p 8883 --cafile /certs/ca.crt -u simulateur -P <mot de passe> -t usine/pompe-01/temperature -m "{\"capteur\":\"temperature\",\"valeur\":999}"

# Le simulateur ne joint ni l'automate ni la base
docker compose exec simulateur python -c "import socket; socket.create_connection(('postgres', 5432), 2)"
```

## Organisation des fichiers

```
app/                     programmes Python (une seule image Docker pour tous)
  commun.py              connexion MQTT en TLS, lecture de la configuration
  simulateur.py          capteurs des pompes
  automate_modbus.py     automate du circuit de refroidissement
  passerelle_modbus.py   lecture Modbus et publication MQTT
  collecteur.py          contrôles, enregistrement, alertes
base/                    création des tables, des seuils et des comptes PostgreSQL
certificats/             script qui génère l'autorité et le certificat du broker
mosquitto/               configuration du broker, droits par compte, démarrage
grafana/                 source de données et tableau de bord chargés au démarrage
docs/                    analyse de risques et explications techniques
docker-compose.yml       toute la chaîne
```

## Ce que j'aimerais ajouter

- Des certificats client (TLS mutuel), pour qu'un capteur prouve qui il est autrement que par un mot de passe.
- TimescaleDB à la place de PostgreSQL simple, plus adapté quand les mesures se comptent en millions.
- L'envoi des alertes critiques par mail depuis Grafana.
- Une détection d'anomalies apprise sur l'historique plutôt que des seuils fixes.

## Outils

Python (paho-mqtt, psycopg, pymodbus) | MQTT avec Mosquitto | Modbus TCP | PostgreSQL | Grafana | Docker Compose | OpenSSL
