"""Périphérique BLE SIMULÉ : annonce le service GATT de Plastron et notifie les lectures du capteur à ultrasons
simulé (scénario de dix points de mesure, données synthétiques). Le téléphone s'y connecte par le bouton « Capteur ».

Dépendance facultative : `pip install bless`. Non exécuté dans l'intégration continue ; le chemin radio
(ce script → Web Bluetooth du téléphone → serveur) n'a pas encore été mesuré (voir docs/capteurs.md).

  python scripts/peripherique_ultrason_simule.py [--periode 5]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.capteurs import ble  # noqa: E402
from plastron.capteurs.ultrason_simule import REPERES, UltrasonSimule  # noqa: E402

SERVICE = "5a1e0001-8c6f-4b3e-9d1a-706c61737472"
MESURE = "5a1e0002-8c6f-4b3e-9d1a-706c61737472"


async def principal(periode: float) -> None:
    from bless import BlessServer, GATTAttributePermissions, GATTCharacteristicProperties

    serveur = BlessServer(name="Plastron-US-SIMULE")
    await serveur.add_new_service(SERVICE)
    await serveur.add_new_characteristic(
        SERVICE, MESURE, GATTCharacteristicProperties.read | GATTCharacteristicProperties.notify, None,
        GATTAttributePermissions.readable)
    await serveur.start()
    capteur = UltrasonSimule()
    capteur.connecter()
    print("Périphérique SIMULÉ annoncé : Plastron-US-SIMULE", flush=True)
    sequence = 0
    while True:
        for n in REPERES:
            capteur.positionner(n)
            sequence += 1
            serveur.get_characteristic(MESURE).value = bytearray(ble.encoder(capteur.lire(), sequence))
            serveur.update_value(SERVICE, MESURE)
            print(f"point de mesure {n} : trame {sequence} notifiée (simulée)", flush=True)
            await asyncio.sleep(periode)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--periode", type=float, default=5.0)
    asyncio.run(principal(a.parse_args().periode))
