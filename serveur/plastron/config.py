"""Réglages du serveur, lus dans l'environnement.

Le dorsal infonuagique est désactivé par défaut : il faut PLASTRON_DORSAL=nuage ET
PLASTRON_NUAGE_ACCEPTE=1 pour l'activer, car les images et l'audio quitteraient alors l'appareil.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_DATA = RACINE / "data"
DOSSIER_RESULTATS = RACINE / "resultats"
DORSALS = ("cpu", "gpu", "nuage")


@dataclass(frozen=True)
class Config:
    dorsal: str = "cpu"
    modele_llm: str = "qwen3-vl:2b-instruct"
    modele_stt: str = "small"
    voix_fr: str = "fr_FR-siwis-medium"
    dossier_modeles: Path = RACINE / "modeles"
    encodeur_visuel: str = "dinov2_small"  # ou siglip2_base
    corpus: str | None = None  # pages.jsonl des manuels (scripts/construire_corpus.py) ; None = pas de recherche
    collecte: str | None = None  # dossier où ranger les photos et voix collectées (pages /capture, /enregistrer)
    journal: str | None = None  # chemin SQLite du journal de session (texte seulement) ; None = en mémoire

    @classmethod
    def depuis_environnement(cls, env: dict[str, str] | None = None) -> Config:
        env = dict(os.environ if env is None else env)
        dorsal = env.get("PLASTRON_DORSAL", "cpu")
        if dorsal not in DORSALS:
            raise ValueError(f"dorsal inconnu : {dorsal!r} (attendu : {', '.join(DORSALS)})")
        if dorsal == "nuage" and env.get("PLASTRON_NUAGE_ACCEPTE") != "1":
            raise PermissionError("dorsal « nuage » refusé : définir PLASTRON_NUAGE_ACCEPTE=1 en connaissance de cause")
        return cls(
            dorsal=dorsal,
            modele_llm=env.get("PLASTRON_MODELE_LLM", cls.modele_llm),
            modele_stt=env.get("PLASTRON_MODELE_STT", cls.modele_stt),
            voix_fr=env.get("PLASTRON_VOIX_FR", cls.voix_fr),
            dossier_modeles=Path(env.get("PLASTRON_MODELES", str(cls.dossier_modeles))),
            encodeur_visuel=env.get("PLASTRON_ENCODEUR", cls.encodeur_visuel),
            corpus=env.get("PLASTRON_CORPUS"),
            journal=env.get("PLASTRON_JOURNAL"),
            collecte=env.get("PLASTRON_COLLECTE"),
        )
