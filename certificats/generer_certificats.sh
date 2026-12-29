#!/bin/sh
# Génère ma petite autorité de certification et le certificat du broker.
# Lancé automatiquement par docker compose avant Mosquitto. Si les fichiers
# existent déjà dans le volume, je ne refais rien.
set -e
cd /certs

if [ -f ca.crt ] && [ -f serveur.crt ]; then
    echo "Certificats déjà présents, rien à faire."
    exit 0
fi

echo "Création de l'autorité de certification..."
openssl req -x509 -new -nodes -newkey rsa:2048 -days 825 \
    -keyout ca.key -out ca.crt -subj "/CN=Autorite supervision capteurs"

echo "Création du certificat du broker..."
openssl req -new -nodes -newkey rsa:2048 \
    -keyout serveur.key -out serveur.csr -subj "/CN=mosquitto"

# Les noms sous lesquels on joint le broker : dans Docker (mosquitto) et
# depuis mon PC (localhost)
cat > extensions.cnf <<FIN
subjectAltName = DNS:mosquitto, DNS:localhost, IP:127.0.0.1
extendedKeyUsage = serverAuth
FIN

openssl x509 -req -in serveur.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out serveur.crt -days 825 -extfile extensions.cnf

rm -f serveur.csr extensions.cnf ca.srl
# La clé du broker n'est lisible que par l'utilisateur mosquitto (uid 1883)
chown 1883:1883 serveur.key
chmod 600 serveur.key ca.key
chmod 644 ca.crt serveur.crt
echo "Certificats créés."
