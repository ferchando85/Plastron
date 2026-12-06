import subprocess
import sys
from pathlib import Path

import plastron
import pytest
from plastron.config import Config

RACINE = Path(__file__).resolve().parents[1]


def test_version():
    assert plastron.__version__


def test_maintelien_importable():
    from maintelien.fiches import servir_fiche  # noqa: F401


def test_copie_maintelien_intacte():
    r = subprocess.run([sys.executable, "scripts/synchroniser_maintelien.py", "--verifier"],
                       cwd=RACINE, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_nuage_desactive_par_defaut():
    assert Config.depuis_environnement({}).dorsal == "cpu"
    with pytest.raises(PermissionError):
        Config.depuis_environnement({"PLASTRON_DORSAL": "nuage"})
    assert Config.depuis_environnement({"PLASTRON_DORSAL": "nuage", "PLASTRON_NUAGE_ACCEPTE": "1"}).dorsal == "nuage"


def test_dorsal_inconnu():
    with pytest.raises(ValueError):
        Config.depuis_environnement({"PLASTRON_DORSAL": "quantique"})
