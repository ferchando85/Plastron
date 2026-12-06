"""Compile le micrologiciel de la broche (PlatformIO) et enregistre la taille du binaire et la mémoire utilisée.

Compilation seulement : aucune carte n'a été achetée, rien n'est flashé ni mesuré sur le matériel.
Les dossiers de PlatformIO vont hors du dépôt (variables PLATFORMIO_CORE_DIR et PLATFORMIO_WORKSPACE_DIR).

  python scripts/compiler_broche.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
PROJET = RACINE / "firmware" / "broche"


def main() -> int:
    t0 = time.perf_counter()
    r = subprocess.run(["pio", "run"], cwd=PROJET, capture_output=True, text=True)
    sortie = r.stdout + r.stderr
    if r.returncode != 0:
        print(sortie[-3000:])
        raise SystemExit("compilation échouée")
    ram = re.search(r"RAM:.*used (\d+) bytes from (\d+) bytes", sortie)
    flash = re.search(r"Flash:.*used (\d+) bytes from (\d+) bytes", sortie)
    cadre = re.search(r"framework-arduinoespressif32 @ (\S+)", sortie)
    plateforme = re.search(r"platform: espressif32@([\d.]+)", sortie)
    construction = Path(os.environ.get("PLATFORMIO_WORKSPACE_DIR", PROJET / ".pio")) / "build" / "xiao_esp32s3"
    binaire = construction / "firmware.bin"
    resume = {
        "nature": "compilation seulement, sans matériel (aucune carte achetée, rien flashé)",
        "date": time.strftime("%Y-%m-%d"),
        "carte": "XIAO ESP32-S3 Sense (seeed_xiao_esp32s3)",
        "plateforme": f"espressif32 {plateforme.group(1)}" if plateforme else None,
        "cadre_arduino": cadre.group(1) if cadre else None,
        "avertissements": sortie.count("warning:"),
        "ram_statique_octets": int(ram.group(1)), "ram_totale_octets": int(ram.group(2)),
        "flash_octets": int(flash.group(1)), "flash_totale_octets": int(flash.group(2)),
        "ram_pourcent": round(100 * int(ram.group(1)) / int(ram.group(2)), 1),
        "flash_pourcent": round(100 * int(flash.group(1)) / int(flash.group(2)), 1),
        "binaire_octets": binaire.stat().st_size if binaire.is_file() else None,
        "binaire_sha256": hashlib.sha256(binaire.read_bytes()).hexdigest() if binaire.is_file() else None,
        "duree_s": round(time.perf_counter() - t0, 1),
    }
    dest = RACINE / "resultats" / "broche"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "compilation.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
