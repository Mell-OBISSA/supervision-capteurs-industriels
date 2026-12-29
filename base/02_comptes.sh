#!/bin/sh
# Crée un compte par usage, avec seulement les droits nécessaires :
#  - collecteur : écrit les mesures et les alertes, lit les seuils ;
#  - grafana : lecture seule, il n'a aucune raison de modifier quoi que ce soit.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<FIN
CREATE ROLE collecteur LOGIN PASSWORD '$MDP_PG_COLLECTEUR';
GRANT CONNECT ON DATABASE $POSTGRES_DB TO collecteur;
GRANT USAGE ON SCHEMA public TO collecteur;
GRANT INSERT ON mesures, alertes TO collecteur;
GRANT SELECT ON seuils TO collecteur;
GRANT USAGE ON SEQUENCE mesures_id_seq, alertes_id_seq TO collecteur;

CREATE ROLE grafana LOGIN PASSWORD '$MDP_PG_GRAFANA';
GRANT CONNECT ON DATABASE $POSTGRES_DB TO grafana;
GRANT USAGE ON SCHEMA public TO grafana;
GRANT SELECT ON mesures, alertes, seuils TO grafana;
FIN
