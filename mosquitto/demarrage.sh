#!/bin/sh
# Prépare les fichiers de sécurité de Mosquitto puis lance le broker.
# Les mots de passe viennent du fichier .env : je ne les écris jamais en dur.
set -e
mkdir -p /mosquitto/securite
FICHIER=/mosquitto/securite/passwd
rm -f "$FICHIER"
touch "$FICHIER"

ajouter() {
    if [ -z "$2" ]; then
        echo "Mot de passe manquant pour le compte $1 (voir le fichier .env)"
        exit 1
    fi
    mosquitto_passwd -b "$FICHIER" "$1" "$2"
}

ajouter simulateur  "$MDP_MQTT_SIMULATEUR"
ajouter passerelle  "$MDP_MQTT_PASSERELLE"
ajouter collecteur  "$MDP_MQTT_COLLECTEUR"
ajouter superviseur "$MDP_MQTT_SUPERVISEUR"

cp /mosquitto/config/acl /mosquitto/securite/acl
chown -R mosquitto:mosquitto /mosquitto/securite
chmod 700 /mosquitto/securite
chmod 600 /mosquitto/securite/*

exec mosquitto -c /mosquitto/config/mosquitto.conf
