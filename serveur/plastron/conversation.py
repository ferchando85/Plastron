"""Réponse libre du LLM (étape 1) : courte, dans la langue du technicien, filtrée phrase par phrase."""
from __future__ import annotations

from collections.abc import Iterator

from plastron.llm import decouper_phrases
from plastron.securite.filtres import filtrer_texte_genere
from plastron.sorties import Sortie

CONSIGNE = {
    "fr": ("Tu es Plastron, un assistant vocal pour technicien de maintenance. Réponds en français du Québec, "
           "en deux ou trois phrases courtes, sans liste ni mise en forme, car ta réponse sera lue à voix haute. "
           "Tu ne donnes jamais de consigne de cadenassage et tu n'affirmes jamais qu'une intervention est sans danger."),
    "es": ("Eres Plastron, un asistente de voz para técnicos de mantenimiento. Responde en español, en dos o tres "
           "frases cortas, sin listas ni formato, porque tu respuesta se leerá en voz alta. Nunca das instrucciones "
           "de bloqueo y nunca afirmas que una intervención es segura."),
    "en": ("You are Plastron, a voice assistant for maintenance technicians. Answer in English, in two or three "
           "short sentences, with no lists or formatting, because your answer will be read aloud. You never give "
           "lockout instructions and never state that any work is safe."),
}


def repondre_librement(llm, question: str, langue: str, historique: list[dict] | None = None,
                       contexte: str | None = None) -> Iterator[Sortie]:
    systeme = CONSIGNE.get(langue, CONSIGNE["fr"])
    if contexte:
        systeme += "\n\n" + contexte
    messages = [{"role": "system", "content": systeme}, *(historique or []), {"role": "user", "content": question}]
    for phrase in decouper_phrases(llm.flux(messages)):
        verdict = filtrer_texte_genere(phrase, langue)
        yield Sortie(verdict.texte, langue, "llm" if verdict.permis else "fixe",
                     meta={"filtre": verdict.motif} if not verdict.permis else {})
        if not verdict.permis:
            return  # après un renvoi de sécurité, on ne dit plus rien de généré dans ce tour
