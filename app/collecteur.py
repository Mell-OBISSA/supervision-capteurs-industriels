"""Collecteur : il écoute toutes les mesures publiées sur le broker, les
contrôle, les range dans PostgreSQL et déclenche les alertes.

Contrôles faits sur chaque message (une mesure qui ne passe pas est rejetée
et notée dans les logs) :
  - le sujet doit avoir la forme usine/<machine>/<capteur> ;
  - le JSON doit être lisible et contenir une valeur numérique ;
  - le capteur doit être connu (présent dans la table des seuils) ;
  - la valeur doit rester dans les limites physiques du capteur ;
  - l'horodatage ne doit pas être trop loin de l'heure actuelle.

Détection des anomalies, pour chaque couple machine/capteur :
  - niveau « critique » dès qu'une mesure dépasse le seuil critique ;
  - niveau « attention » quand la moyenne des dernières mesures dépasse le
    seuil d'attention (la moyenne évite d'alerter sur un simple pic de bruit) ;
  - « dérive » quand la pente sur les dernières minutes est trop forte, même
    si on est encore sous les seuils : c'est ce qui permet de voir une usure
    avant la panne.
Une alerte est enregistrée seulement quand le niveau change, pour ne pas
remplir la table avec la même alerte toutes les deux secondes.
"""

import json
import math
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import psycopg

from commun import connecter_mqtt, lire_variable

TAILLE_MOYENNE = 10       # nombre de mesures pour la moyenne glissante
TAILLE_PENTE = 60         # nombre de mesures pour calculer la tendance
ECART_HORAIRE_MAX = timedelta(minutes=5)

ORDRE_NIVEAUX = {"normal": 0, "attention": 1, "critique": 2}


def connecter_base():
    while True:
        try:
            connexion = psycopg.connect(
                host=lire_variable("PG_HOTE", "postgres"),
                dbname=lire_variable("PG_BASE"),
                user=lire_variable("PG_UTILISATEUR"),
                password=lire_variable("PG_MOT_DE_PASSE"),
                autocommit=True,
            )
            print("[collecteur] connecté à PostgreSQL")
            return connexion
        except psycopg.OperationalError as erreur:
            print(f"[collecteur] base injoignable ({erreur}), je réessaie dans 3 s")
            time.sleep(3)


def charger_seuils(connexion):
    """Les seuils sont dans la base, comme ça je peux les modifier sans
    toucher au code."""
    with connexion.cursor() as curseur:
        curseur.execute("""
            SELECT capteur, minimum_physique, maximum_physique,
                   attention_min, attention_max, critique_min, critique_max, pente_max
            FROM seuils
        """)
        colonnes = [c.name for c in curseur.description]
        return {ligne[0]: dict(zip(colonnes, ligne)) for ligne in curseur.fetchall()}


def pente_par_minute(points):
    """Pente de la droite des moindres carrés, en unité par minute.
    points = liste de (temps en secondes, valeur)."""
    n = len(points)
    moy_t = sum(t for t, _ in points) / n
    moy_v = sum(v for _, v in points) / n
    num = sum((t - moy_t) * (v - moy_v) for t, v in points)
    den = sum((t - moy_t) ** 2 for t, _ in points)
    if den == 0:
        return 0.0
    return num / den * 60


def depasse(valeur, mini, maxi):
    return (mini is not None and valeur < mini) or (maxi is not None and valeur > maxi)


class Collecteur:
    def __init__(self):
        self.base = connecter_base()
        self.seuils = charger_seuils(self.base)
        self.seuils_charges_le = time.time()
        self.historique = defaultdict(lambda: deque(maxlen=TAILLE_PENTE))
        self.niveaux = defaultdict(lambda: "normal")
        self.derive_en_cours = defaultdict(bool)
        self.client = None
        print(f"[collecteur] seuils chargés pour : {', '.join(sorted(self.seuils))}")

    # ---- contrôle du message -------------------------------------------

    def rejeter(self, sujet, raison):
        print(f"[collecteur] mesure rejetée sur {sujet} : {raison}")

    def lire_mesure(self, sujet, contenu):
        morceaux = sujet.split("/")
        if len(morceaux) != 3 or morceaux[0] != "usine":
            return self.rejeter(sujet, "sujet inattendu")
        _, machine, capteur = morceaux

        try:
            donnees = json.loads(contenu)
            valeur = float(donnees["valeur"])
        except (ValueError, KeyError, TypeError):
            return self.rejeter(sujet, "message illisible")
        if not math.isfinite(valeur):
            return self.rejeter(sujet, "valeur non numérique")

        if donnees.get("capteur", capteur) != capteur:
            return self.rejeter(sujet, "le capteur du message ne correspond pas au sujet")
        seuil = self.seuils.get(capteur)
        if seuil is None:
            return self.rejeter(sujet, f"capteur inconnu « {capteur} »")
        if depasse(valeur, seuil["minimum_physique"], seuil["maximum_physique"]):
            return self.rejeter(sujet, f"valeur impossible physiquement ({valeur})")

        maintenant = datetime.now(timezone.utc)
        try:
            horodatage = datetime.fromisoformat(donnees["horodatage"])
            if horodatage.tzinfo is None:
                horodatage = horodatage.replace(tzinfo=timezone.utc)
        except (KeyError, ValueError, TypeError):
            horodatage = maintenant
        if abs(maintenant - horodatage) > ECART_HORAIRE_MAX:
            return self.rejeter(sujet, "horodatage trop éloigné de l'heure actuelle (rejeu ?)")

        return machine, capteur, valeur, donnees.get("unite", ""), horodatage

    # ---- enregistrement et alertes -------------------------------------

    def enregistrer_mesure(self, machine, capteur, valeur, unite, horodatage):
        with self.base.cursor() as curseur:
            curseur.execute(
                "INSERT INTO mesures (horodatage, machine, capteur, valeur, unite) "
                "VALUES (%s, %s, %s, %s, %s)",
                (horodatage, machine, capteur, valeur, unite),
            )

    def lever_alerte(self, machine, capteur, niveau, valeur, message):
        print(f"[collecteur] ALERTE {niveau} {machine}/{capteur} : {message}")
        with self.base.cursor() as curseur:
            curseur.execute(
                "INSERT INTO alertes (machine, capteur, niveau, valeur, message) "
                "VALUES (%s, %s, %s, %s, %s)",
                (machine, capteur, niveau, valeur, message),
            )
        alerte = {"machine": machine, "capteur": capteur, "niveau": niveau,
                  "valeur": valeur, "message": message}
        self.client.publish(f"alertes/{machine}/{capteur}", json.dumps(alerte), qos=1)

    def analyser(self, machine, capteur, valeur, horodatage):
        cle = (machine, capteur)
        seuil = self.seuils[capteur]
        historique = self.historique[cle]
        historique.append((horodatage.timestamp(), valeur))

        dernieres = [v for _, v in list(historique)[-TAILLE_MOYENNE:]]
        moyenne = sum(dernieres) / len(dernieres)

        if depasse(valeur, seuil["critique_min"], seuil["critique_max"]):
            niveau = "critique"
        elif len(dernieres) == TAILLE_MOYENNE and depasse(moyenne, seuil["attention_min"], seuil["attention_max"]):
            niveau = "attention"
        else:
            niveau = "normal"

        ancien = self.niveaux[cle]
        if niveau != ancien:
            self.niveaux[cle] = niveau
            if ORDRE_NIVEAUX[niveau] > ORDRE_NIVEAUX[ancien]:
                self.lever_alerte(machine, capteur, niveau, valeur,
                                  f"{capteur} hors seuil (mesure {valeur}, moyenne {moyenne:.2f})")
            elif niveau == "normal":
                self.lever_alerte(machine, capteur, "retour normal", valeur,
                                  f"{capteur} revenu dans les seuils")

        # Tendance : seulement si un seuil de pente existe pour ce capteur
        # et qu'il y a assez de points pour que la pente veuille dire quelque chose
        if seuil["pente_max"] is not None and len(historique) == TAILLE_PENTE:
            pente = pente_par_minute(list(historique))
            if abs(pente) > seuil["pente_max"] and not self.derive_en_cours[cle]:
                self.derive_en_cours[cle] = True
                self.lever_alerte(machine, capteur, "derive", valeur,
                                  f"{capteur} évolue de {pente:+.2f} par minute")
            elif abs(pente) <= seuil["pente_max"] / 2:
                self.derive_en_cours[cle] = False

    # ---- boucle MQTT ----------------------------------------------------

    def a_la_reception(self, client, userdata, message):
        # Je recharge les seuils une fois par minute
        if time.time() - self.seuils_charges_le > 60:
            self.seuils = charger_seuils(self.base)
            self.seuils_charges_le = time.time()

        mesure = self.lire_mesure(message.topic, message.payload)
        if mesure is None:
            return
        machine, capteur, valeur, unite, horodatage = mesure
        try:
            self.enregistrer_mesure(machine, capteur, valeur, unite, horodatage)
            self.analyser(machine, capteur, valeur, horodatage)
        except psycopg.OperationalError as erreur:
            print(f"[collecteur] perte de la base ({erreur}), reconnexion")
            self.base = connecter_base()

    def lancer(self):
        self.client = connecter_mqtt("collecteur", on_message=self.a_la_reception,
                                     abonnements=["usine/+/+"])
        self.client.loop_forever()


if __name__ == "__main__":
    Collecteur().lancer()
