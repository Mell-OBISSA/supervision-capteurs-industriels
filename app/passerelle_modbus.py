"""Passerelle Modbus vers MQTT.

Elle interroge l'automate du circuit de refroidissement toutes les deux
secondes, convertit les registres en vraies unités, puis publie les mesures
sur le broker MQTT au même format que les capteurs des pompes. Le collecteur
les traite donc exactement comme les autres.

C'est le seul programme branché à la fois sur le réseau terrain (automate)
et sur le réseau de supervision (broker) : c'est le point de passage
contrôlé entre les deux zones.
"""

import json
import time
from datetime import datetime, timezone

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from commun import connecter_mqtt, lire_variable

AUTOMATE_HOTE = lire_variable("AUTOMATE_HOTE", "automate")
AUTOMATE_PORT = int(lire_variable("AUTOMATE_PORT", "5020"))
NOM_MACHINE = lire_variable("NOM_AUTOMATE", "refroidissement-01")
PERIODE = float(lire_variable("PERIODE_SECONDES", "2"))


def main():
    mqtt = connecter_mqtt("passerelle")
    mqtt.loop_start()
    modbus = ModbusTcpClient(AUTOMATE_HOTE, port=AUTOMATE_PORT, timeout=3)

    while True:
        if not modbus.connected and not modbus.connect():
            print("[passerelle] automate injoignable, nouvel essai dans 3 s")
            time.sleep(3)
            continue
        try:
            reponse = modbus.read_holding_registers(0, count=4, slave=1)
        except ModbusException as erreur:
            print(f"[passerelle] erreur Modbus : {erreur}")
            modbus.close()
            time.sleep(3)
            continue
        if reponse.isError():
            print(f"[passerelle] l'automate a répondu une erreur : {reponse}")
            time.sleep(PERIODE)
            continue

        brut_debit, brut_temp, etat_pompe, defauts = reponse.registers
        horodatage = datetime.now(timezone.utc).isoformat()
        mesures = {
            "debit": (brut_debit / 10, "m³/h"),
            "temperature_eau": (brut_temp / 10, "°C"),
        }
        for capteur, (valeur, unite) in mesures.items():
            message = {"capteur": capteur, "valeur": valeur, "unite": unite,
                       "horodatage": horodatage}
            mqtt.publish(f"usine/{NOM_MACHINE}/{capteur}", json.dumps(message), qos=1)
        if etat_pompe == 0:
            print("[passerelle] attention : pompe de circulation à l'arrêt")
        time.sleep(PERIODE)


if __name__ == "__main__":
    main()
