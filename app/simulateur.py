"""Simulateur de capteurs installés sur des pompes industrielles.

Chaque pompe a trois capteurs : température du palier, vibrations et
pression de refoulement. Les valeurs suivent un comportement normal avec un
peu de bruit, et de temps en temps je déclenche une anomalie pour tester la
détection :
  - surchauffe : la température monte vite ;
  - dérive : la température monte très lentement (usure, encrassement) ;
  - balourd : les vibrations augmentent ;
  - fuite : la pression chute.

Les mesures partent sur le broker MQTT, une par capteur, sur le sujet
usine/<pompe>/<capteur>.
"""

import json
import random
import time
from datetime import datetime, timezone

from commun import connecter_mqtt, lire_variable

PERIODE = float(lire_variable("PERIODE_SECONDES", "2"))
POMPES = lire_variable("POMPES", "pompe-01,pompe-02").split(",")
PROBA_ANOMALIE = float(lire_variable("PROBA_ANOMALIE", "0.01"))

# Valeur normale, bruit (écart type) et unité de chaque capteur
CAPTEURS = {
    "temperature": {"normale": 62.0, "bruit": 0.4, "unite": "°C"},
    "vibrations": {"normale": 2.4, "bruit": 0.15, "unite": "mm/s"},
    "pression": {"normale": 6.0, "bruit": 0.05, "unite": "bar"},
}

# Pour chaque anomalie : le capteur touché, combien elle ajoute à chaque
# mesure, et sa durée (en nombre de mesures)
ANOMALIES = {
    "surchauffe": {"capteur": "temperature", "pas": 0.8, "duree": 40},
    "derive": {"capteur": "temperature", "pas": 0.06, "duree": 250},
    "balourd": {"capteur": "vibrations", "pas": 0.12, "duree": 50},
    "fuite": {"capteur": "pression", "pas": -0.04, "duree": 45},
}


class Pompe:
    def __init__(self, nom):
        self.nom = nom
        self.ecarts = {capteur: 0.0 for capteur in CAPTEURS}
        self.anomalie = None
        self.reste = 0

    def peut_etre_une_anomalie(self):
        """Démarre une anomalie au hasard, ou fait avancer celle en cours."""
        if self.anomalie is None:
            if random.random() < PROBA_ANOMALIE:
                self.anomalie = random.choice(list(ANOMALIES))
                self.reste = ANOMALIES[self.anomalie]["duree"]
                print(f"[simulateur] {self.nom} : début d'anomalie « {self.anomalie} »")
            else:
                # Pas d'anomalie : les écarts reviennent doucement vers 0,
                # comme une machine qu'on a réparée ou qui refroidit
                for capteur in self.ecarts:
                    self.ecarts[capteur] *= 0.95
            return

        infos = ANOMALIES[self.anomalie]
        self.ecarts[infos["capteur"]] += infos["pas"]
        self.reste -= 1
        if self.reste <= 0:
            print(f"[simulateur] {self.nom} : fin d'anomalie « {self.anomalie} »")
            self.anomalie = None

    def mesurer(self):
        self.peut_etre_une_anomalie()
        mesures = {}
        for capteur, infos in CAPTEURS.items():
            valeur = infos["normale"] + self.ecarts[capteur] + random.gauss(0, infos["bruit"])
            mesures[capteur] = round(valeur, 2)
        return mesures


def main():
    client = connecter_mqtt("simulateur")
    client.loop_start()
    pompes = [Pompe(nom.strip()) for nom in POMPES]
    print(f"[simulateur] {len(pompes)} pompes, une mesure toutes les {PERIODE} s")

    while True:
        horodatage = datetime.now(timezone.utc).isoformat()
        for pompe in pompes:
            for capteur, valeur in pompe.mesurer().items():
                message = {
                    "capteur": capteur,
                    "valeur": valeur,
                    "unite": CAPTEURS[capteur]["unite"],
                    "horodatage": horodatage,
                }
                client.publish(f"usine/{pompe.nom}/{capteur}", json.dumps(message), qos=1)
        time.sleep(PERIODE)


if __name__ == "__main__":
    main()
