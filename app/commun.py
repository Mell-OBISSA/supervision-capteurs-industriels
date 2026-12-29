"""Fonctions partagées par mes programmes : lecture de la configuration
et connexion sécurisée au broker MQTT."""

import os
import ssl
import time

import paho.mqtt.client as mqtt


def lire_variable(nom, defaut=None):
    """Lit une variable d'environnement. Si elle manque et qu'il n'y a pas
    de valeur par défaut, j'arrête le programme tout de suite plutôt que de
    tourner avec une configuration incomplète."""
    valeur = os.environ.get(nom, defaut)
    if valeur is None:
        raise SystemExit(f"Variable d'environnement manquante : {nom}")
    return valeur


def connecter_mqtt(identifiant, on_message=None, abonnements=()):
    """Crée un client MQTT connecté au broker en TLS, avec utilisateur et
    mot de passe. Les abonnements sont refaits à chaque reconnexion."""
    hote = lire_variable("MQTT_HOTE", "mosquitto")
    port = int(lire_variable("MQTT_PORT", "8883"))

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identifiant)
    client.username_pw_set(lire_variable("MQTT_UTILISATEUR"), lire_variable("MQTT_MOT_DE_PASSE"))

    # Le client vérifie le certificat du broker avec le certificat de mon
    # autorité (ca.crt). Sans ça, n'importe qui pourrait se faire passer
    # pour le broker et récupérer les mesures.
    client.tls_set(ca_certs=lire_variable("MQTT_CA", "/certs/ca.crt"),
                   tls_version=ssl.PROTOCOL_TLS_CLIENT)

    def a_la_connexion(cl, userdata, flags, code, properties):
        if code.is_failure:
            print(f"[{identifiant}] connexion refusée par le broker : {code}")
            return
        print(f"[{identifiant}] connecté à {hote}:{port}")
        for sujet in abonnements:
            cl.subscribe(sujet, qos=1)

    def a_la_deconnexion(cl, userdata, flags, code, properties):
        print(f"[{identifiant}] déconnecté ({code}), nouvelle tentative automatique")

    client.on_connect = a_la_connexion
    client.on_disconnect = a_la_deconnexion
    if on_message:
        client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    # Au démarrage le broker n'est pas forcément prêt, donc j'essaie en boucle
    while True:
        try:
            client.connect(hote, port, keepalive=30)
            return client
        except (OSError, ssl.SSLError) as erreur:
            print(f"[{identifiant}] broker injoignable ({erreur}), je réessaie dans 3 s")
            time.sleep(3)
