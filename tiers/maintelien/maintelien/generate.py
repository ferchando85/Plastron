"""Génération avec un LLM local : langue imposée et vérifiée, citations validées, abstention.

Le LLM ne voit que les passages récupérés. Le prompt lui impose :
- de répondre uniquement à partir de ces passages ;
- de répondre dans la langue de la question ;
- de citer chaque affirmation au format exact « [TM 9-6115-645-10, p. 2-9] » ;
- de répondre par une phrase d'abstention fixe si l'information n'y est pas.

À la sortie, on vérifie la langue (une seule régénération, puis la réponse est
marquée) et on confronte chaque citation aux passages récupérés.

Le client est injectable : tout objet qui a une méthode completer(prompt) -> str.
ClientOllama parle à Ollama en local ; ClientChatCompatible parle à tout
serveur qui expose /v1/chat/completions (Ollama, llama.cpp, vLLM…).
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from maintelien.chunking import Fragment
from maintelien.ingest import Page
from maintelien.langue import detecter_langue

MODELE_DEFAUT = os.environ.get("MAINTELIEN_MODELE", "qwen2.5:7b")
URL_OLLAMA_DEFAUT = "http://localhost:11434"

ABSTENTIONS = {
    "fr": "Je ne trouve pas cette information dans les manuels.",
    "es": "No encuentro esta información en los manuales.",
    "en": "I cannot find this information in the manuals.",
}
NOMS_LANGUES = {
    "fr": {"fr": "français", "es": "espagnol", "en": "anglais"},
    "es": {"fr": "francés", "es": "español", "en": "inglés"},
    "en": {"fr": "French", "es": "Spanish", "en": "English"},
}

# Une citation : « [TM 9-6115-645-10, p. 2-9] ». Plusieurs peuvent partager un crochet, séparées par « ; ».
_CROCHET = re.compile(r"\[([^\[\]]+)\]")
_CITATION = re.compile(r"^\s*(?P<doc>[^,\[\]]+?)\s*,\s*p(?:p|ág|age|\.)?\.?\s*(?P<page>[^\s,;\]]+)\s*$", re.I)
_TIRETS = re.compile("[\u2010-\u2015\u2212]")
_REFLEXION = re.compile(r"<think>.*?</think>", re.S | re.I)


# --------------------------------------------------------------------------- passages


@dataclass(frozen=True)
class Passage:
    """Un extrait récupéré, avec ce qu'il faut pour le citer.

    document : libellé cité (numéro de TM, p. ex. « TM 9-6115-645-10 », ou doc_id ViDoRe).
    pages : numéros imprimés couverts (Page.etiquette), le premier sert à la citation.
    corpus_ids : identifiants ViDoRe des pages, pour l'évaluation.
    """

    document: str
    pages: tuple[str, ...]
    texte: str
    corpus_ids: tuple[int, ...] = ()

    def __post_init__(self):
        if not self.pages:
            raise ValueError("un passage doit couvrir au moins une page")

    @property
    def citation(self) -> str:
        return format_citation(self.document, self.pages[0])

    @classmethod
    def depuis_page(cls, page: Page, document: str | None = None) -> Passage:
        return cls(document=document or page.doc_id, pages=(page.etiquette,), texte=page.texte,
                   corpus_ids=() if page.corpus_id is None else (page.corpus_id,))

    @classmethod
    def depuis_fragment(cls, fragment: Fragment, etiquettes: dict[int, str] | None = None,
                        document: str | None = None) -> Passage:
        """etiquettes : numéro physique -> numéro imprimé, pour les pages du document du fragment."""
        etiquettes = etiquettes or {}
        pages = fragment.pages or tuple(range(fragment.page_debut, fragment.page_fin + 1))
        return cls(document=document or fragment.doc_id, pages=tuple(etiquettes.get(p) or str(p) for p in pages),
                   texte=fragment.texte, corpus_ids=fragment.corpus_ids)


def format_citation(document: str, page: str) -> str:
    return f"[{document}, p. {page}]"


def _norme(texte: str) -> str:
    texte = _TIRETS.sub("-", unicodedata.normalize("NFKC", texte))
    return re.sub(r"\s+", " ", texte).strip().casefold()


def extraire_citations(texte: str) -> list[tuple[str, str]]:
    """Renvoie les (document, page) cités, dans l'ordre, sans doublon."""
    vues: dict[tuple[str, str], None] = {}
    for crochet in _CROCHET.findall(texte):
        for morceau in crochet.split(";"):
            m = _CITATION.match(morceau)
            if m:
                vues.setdefault((m["doc"].strip(), m["page"].strip().rstrip(".")))
    return list(vues)


def valider_citations(citations: Sequence[tuple[str, str]], passages: Sequence[Passage]
                      ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Sépare les citations valides (document et page parmi les passages récupérés) des invalides."""
    permises = {(_norme(p.document), _norme(page)) for p in passages for page in p.pages}
    valides, invalides = [], []
    for doc, page in citations:
        (valides if (_norme(doc), _norme(page)) in permises else invalides).append((doc, page))
    return valides, invalides


def corpus_ids_cites(citations: Sequence[tuple[str, str]], passages: Sequence[Passage]) -> list[int]:
    """Pages ViDoRe (corpus_id) correspondant aux citations valides."""
    index = {}
    for p in passages:
        for page, cid in zip(p.pages, p.corpus_ids):
            index[(_norme(p.document), _norme(page))] = cid
    return list(dict.fromkeys(index[c] for d, pg in citations if (c := (_norme(d), _norme(pg))) in index))


def est_abstention(texte: str) -> bool:
    """Vrai si la réponse contient l'une des trois phrases d'abstention fixes."""
    t = _norme(texte).replace("’", "'")
    return any(_norme(phrase).rstrip(".") in t for phrase in ABSTENTIONS.values())


def langue_de_reponse(texte: str, defaut: str = "fr") -> str:
    """Langue d'une réponse ; une phrase d'abstention seule donne directement sa langue."""
    t = _norme(texte)
    for code, phrase in ABSTENTIONS.items():
        if t.rstrip(".") == _norme(phrase).rstrip("."):
            return code
    return detecter_langue(texte, defaut=defaut)


# --------------------------------------------------------------------------- prompt

_CONSIGNES = {
    "fr": (
        "Tu es l'assistant de maintenance MainteLien. Réponds à la question du technicien "
        "UNIQUEMENT à partir des passages de manuels ci-dessous.\n"
        "Règles :\n"
        "1. Réponds en {langue}, même si les passages sont dans une autre langue.\n"
        "2. Après chaque affirmation, cite sa source au format exact {exemple}, avec le document "
        "et la page indiqués en tête du passage. Ne cite aucune autre page.\n"
        "3. N'invente rien et n'ajoute aucune connaissance extérieure aux passages.\n"
        "4. Si la réponse n'est pas dans les passages, réponds seulement : « {abstention} »\n"
        "5. Réponse courte et concrète (étapes numérotées si c'est une procédure).\n"
    ),
    "es": (
        "Eres el asistente de mantenimiento MainteLien. Responde a la pregunta del técnico "
        "ÚNICAMENTE a partir de los pasajes de manuales de abajo.\n"
        "Reglas:\n"
        "1. Responde en {langue}, aunque los pasajes estén en otro idioma.\n"
        "2. Después de cada afirmación, cita su fuente con el formato exacto {exemple}, con el documento "
        "y la página indicados al inicio del pasaje. No cites ninguna otra página.\n"
        "3. No inventes nada ni añadas conocimiento externo a los pasajes.\n"
        "4. Si la respuesta no está en los pasajes, responde solamente: «{abstention}»\n"
        "5. Respuesta breve y concreta (pasos numerados si es un procedimiento).\n"
    ),
    "en": (
        "You are the MainteLien maintenance assistant. Answer the technician's question "
        "ONLY from the manual passages below.\n"
        "Rules:\n"
        "1. Answer in {langue}, even if the passages are in another language.\n"
        "2. After each statement, cite its source in the exact format {exemple}, using the document "
        "and page shown at the top of the passage. Do not cite any other page.\n"
        "3. Do not invent anything or add knowledge from outside the passages.\n"
        "4. If the answer is not in the passages, reply only: \"{abstention}\"\n"
        "5. Short, concrete answer (numbered steps if it is a procedure).\n"
    ),
}
_ETIQUETTES = {
    "fr": ("Passages", "Passage", "Question", "Réponse (en {langue})"),
    "es": ("Pasajes", "Pasaje", "Pregunta", "Respuesta (en {langue})"),
    "en": ("Passages", "Passage", "Question", "Answer (in {langue})"),
}
_RAPPELS = {
    "fr": "RAPPEL : ta réponse précédente n'était pas en français. Réponds uniquement en français.\n",
    "es": "RECORDATORIO: tu respuesta anterior no estaba en español. Responde únicamente en español.\n",
    "en": "REMINDER: your previous answer was not in English. Answer only in English.\n",
}


def construire_prompt(question: str, langue: str, passages: Sequence[Passage], rappel: bool = False) -> str:
    """Prompt complet, rédigé dans la langue de la question (cela aide le modèle à s'y tenir)."""
    if langue not in _CONSIGNES:
        raise ValueError(f"langue non prise en charge : {langue}")
    nom = NOMS_LANGUES[langue][langue]
    exemple = passages[0].citation if passages else format_citation("TM 9-6115-645-10", "2-9")
    titre, etiquette, q, r = _ETIQUETTES[langue]
    morceaux = [_CONSIGNES[langue].format(langue=nom, exemple=exemple, abstention=ABSTENTIONS[langue])]
    if rappel:
        morceaux.append(_RAPPELS[langue])
    morceaux.append(f"\n### {titre}\n")
    for i, p in enumerate(passages, 1):
        pages = ", ".join(p.pages)
        morceaux.append(f"\n--- {etiquette} {i} | {p.citation} | p. {pages} ---\n{p.texte.strip()}\n")
    morceaux.append(f"\n### {q}\n{question.strip()}\n\n### {r.format(langue=nom)}\n")
    return "".join(morceaux)


# --------------------------------------------------------------------------- clients


class ClientLLM(Protocol):
    def completer(self, prompt: str) -> str: ...


def _sans_reflexion(texte: str) -> str:
    """Retire un éventuel bloc <think>…</think> (modèles à raisonnement)."""
    return _REFLEXION.sub("", texte).strip()


@dataclass
class ClientOllama:
    """Client de l'API HTTP d'Ollama (/api/generate), sans diffusion en continu."""

    modele: str = MODELE_DEFAUT
    url: str = field(default_factory=lambda: os.environ.get("OLLAMA_HOST", URL_OLLAMA_DEFAUT))
    temperature: float = 0.0
    contexte: int = 8192  # num_ctx : 5 passages + consignes
    max_jetons: int = 512
    delai: float = 300.0
    reflexion: bool | None = None  # « think » d'Ollama ; None = ne pas l'envoyer

    def completer(self, prompt: str) -> str:
        import requests

        url = self.url if self.url.startswith("http") else f"http://{self.url}"
        corps = {
            "model": self.modele, "prompt": prompt, "stream": False,
            "options": {"temperature": self.temperature, "num_ctx": self.contexte, "num_predict": self.max_jetons,
                        "seed": 0},
        }
        if self.reflexion is not None:
            corps["think"] = self.reflexion
        r = requests.post(f"{url.rstrip('/')}/api/generate", json=corps, timeout=self.delai)
        r.raise_for_status()
        return _sans_reflexion(r.json().get("response", ""))


@dataclass
class ClientChatCompatible:
    """Client de tout serveur local compatible /v1/chat/completions (llama.cpp, vLLM, Ollama…)."""

    modele: str = MODELE_DEFAUT
    url: str = "http://localhost:11434/v1"
    temperature: float = 0.0
    max_jetons: int = 512
    delai: float = 300.0
    cle: str = field(default_factory=lambda: os.environ.get("MAINTELIEN_CLE_API", "local"))

    def completer(self, prompt: str) -> str:
        import requests

        r = requests.post(
            f"{self.url.rstrip('/')}/chat/completions",
            json={"model": self.modele, "messages": [{"role": "user", "content": prompt}],
                  "temperature": self.temperature, "max_tokens": self.max_jetons, "seed": 0},
            headers={"Authorization": f"Bearer {self.cle}"}, timeout=self.delai,
        )
        r.raise_for_status()
        return _sans_reflexion(r.json()["choices"][0]["message"]["content"] or "")


# --------------------------------------------------------------------------- génération


@dataclass
class ReponseGeneree:
    texte: str
    langue_demandee: str
    langue_detectee: str
    citations: list[tuple[str, str]]
    citations_invalides: list[tuple[str, str]]
    regeneree: bool = False
    marquee: bool = False  # langue toujours fausse après la régénération
    abstention: bool = False

    @property
    def citations_valides(self) -> list[tuple[str, str]]:
        return [c for c in self.citations if c not in self.citations_invalides]


def generer(question: str, passages: Sequence[Passage], client: ClientLLM, langue: str | None = None
            ) -> ReponseGeneree:
    """Génère une réponse citée dans la langue de la question.

    Sans passage, on s'abstient sans appeler le modèle. Si la langue de la réponse
    diffère de celle demandée, on régénère une fois avec un rappel ; si elle diffère
    encore, la réponse est marquée.
    """
    demandee = langue or detecter_langue(question)
    if not passages:
        texte = ABSTENTIONS[demandee]
        return ReponseGeneree(texte, demandee, demandee, [], [], abstention=True)

    texte = client.completer(construire_prompt(question, demandee, passages)).strip()
    detectee = langue_de_reponse(texte, defaut=demandee)
    regeneree = marquee = False
    if detectee != demandee:
        regeneree = True
        texte = client.completer(construire_prompt(question, demandee, passages, rappel=True)).strip()
        detectee = langue_de_reponse(texte, defaut=demandee)
        marquee = detectee != demandee

    citations = extraire_citations(texte)
    _, invalides = valider_citations(citations, passages)
    return ReponseGeneree(
        texte=texte, langue_demandee=demandee, langue_detectee=detectee, citations=citations,
        citations_invalides=invalides, regeneree=regeneree, marquee=marquee, abstention=est_abstention(texte),
    )
