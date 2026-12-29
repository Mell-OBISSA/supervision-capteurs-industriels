"""Automate simulé du circuit d'eau de refroidissement, joignable en
Modbus TCP (protocole qu'on retrouve sur la plupart des automates).

Registres de maintien (holding registers) exposés :
  0 : débit d'eau, en dixièmes de m³/h  (500 = 50,0 m³/h)
  1 : température de l'eau, en dixièmes de °C (280 = 28,0 °C)
  2 : état de la pompe de circulation (1 = marche, 0 = arrêt)
  3 : compteur de défauts depuis le démarrage

Modbus ne transporte que des entiers sur 16 bits, d'où les dixièmes.
Modbus n'a ni mot de passe ni chiffrement : c'est pour ça que l'automate
reste sur un réseau Docker isolé (reseau_terrain) que seule la passerelle
peut joindre.
"""

import asyncio
import random

from pymodbus.datastore import ModbusSequentialDataBlock, ModbusServerContext, ModbusSlaveContext
from pymodbus.server import StartAsyncTcpServer

PORT = 5020
CODE_HOLDING = 3   # code fonction Modbus des registres de maintien


async def faire_vivre_le_circuit(contexte):
    """Met à jour les registres chaque seconde, avec de temps en temps un
    encrassement du filtre (le débit baisse et l'eau chauffe)."""
    debit, temperature, defauts = 50.0, 28.0, 0
    encrassement = 0
    while True:
        if encrassement == 0 and random.random() < 0.005:
            encrassement = 60
            defauts += 1
            print("[automate] début d'encrassement du filtre")
        if encrassement > 0:
            debit -= 0.4
            temperature += 0.2
            encrassement -= 1
            if encrassement == 0:
                print("[automate] filtre nettoyé")
        else:
            debit += (50.0 - debit) * 0.1
            temperature += (28.0 - temperature) * 0.1

        mesure_debit = max(0.0, debit + random.gauss(0, 0.3))
        mesure_temp = temperature + random.gauss(0, 0.1)
        registres = [round(mesure_debit * 10), round(mesure_temp * 10), 1, defauts]
        contexte[0].setValues(CODE_HOLDING, 0, registres)
        await asyncio.sleep(1)


async def main():
    bloc = ModbusSequentialDataBlock(0, [0] * 10)
    contexte = ModbusServerContext(slaves=ModbusSlaveContext(hr=bloc), single=True)
    asyncio.create_task(faire_vivre_le_circuit(contexte))
    print(f"[automate] serveur Modbus TCP en écoute sur le port {PORT}")
    await StartAsyncTcpServer(context=contexte, address=("0.0.0.0", PORT))


if __name__ == "__main__":
    asyncio.run(main())
