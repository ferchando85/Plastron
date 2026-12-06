"""Client du modèle de langue local (Ollama) en flux, et découpage du flux en phrases.

Le LLM ne décide jamais de la sécurité (PLAN, 6.1) : il ne rédige que la partie non critique
(expliquer une étape citée du manuel, converser). Chaque phrase qu'il produit passe par les
filtres de securite/ avant d'être dite.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

import httpx

URL_DEFAUT = "http://127.0.0.1:11436"
FIN_PHRASE = re.compile(r"(?<=[.!?…:;])\s+|\n+")
LONGUEUR_MIN = 12  # une « phrase » plus courte est collée à la suivante (évite « 1. » isolé)


def decouper_phrases(morceaux: Iterable[str]) -> Iterator[str]:
    """Regroupe un flux de jetons en phrases complètes, dès qu'elles sont terminées."""
    tampon = ""
    for m in morceaux:
        tampon += m
        while True:
            coupe = None
            for trouve in FIN_PHRASE.finditer(tampon):
                if len(tampon[: trouve.start()].strip()) >= LONGUEUR_MIN:
                    coupe = trouve
                    break
            if coupe is None:
                break
            phrase, tampon = tampon[: coupe.start()].strip(), tampon[coupe.end():]
            if phrase:
                yield phrase
    if tampon.strip():
        yield tampon.strip()


@dataclass
class ClientLLM:
    modele: str = "qwen3-vl:2b-instruct"
    url: str = URL_DEFAUT
    max_jetons: int = 160
    delai_s: float = 120.0

    def flux(self, messages: list[dict], images_b64: list[str] | None = None) -> Iterator[str]:
        if images_b64:
            messages = [*messages[:-1], {**messages[-1], "images": images_b64}]
        corps = {"model": self.modele, "messages": messages, "stream": True, "keep_alive": "30m",
                 "options": {"num_predict": self.max_jetons, "temperature": 0.2}}
        with httpx.stream("POST", f"{self.url}/api/chat", json=corps, timeout=self.delai_s) as r:
            r.raise_for_status()
            for ligne in r.iter_lines():
                if not ligne:
                    continue
                d = json.loads(ligne)
                morceau = d.get("message", {}).get("content", "")
                if morceau:
                    yield morceau
                if d.get("done"):
                    break

    def completer(self, messages: list[dict], images_b64: list[str] | None = None) -> tuple[str, float]:
        t0 = time.perf_counter()
        return "".join(self.flux(messages, images_b64)), time.perf_counter() - t0


class LLMFactice:
    """Remplaçant déterministe pour les tests : rend une réponse fixe, morceau par morceau."""

    def __init__(self, reponse: str = "Je regarde le manuel. Voici l'étape suivante."):
        self.reponse = reponse
        self.appels: list[list[dict]] = []

    def flux(self, messages: list[dict], images_b64: list[str] | None = None) -> Iterator[str]:
        self.appels.append(messages)
        yield from (mot + " " for mot in self.reponse.split(" "))

    def completer(self, messages: list[dict], images_b64: list[str] | None = None) -> tuple[str, float]:
        return "".join(self.flux(messages, images_b64)).strip(), 0.0
