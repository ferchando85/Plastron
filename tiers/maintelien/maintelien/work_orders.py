"""Module D : ordres de travail (OT) et leurs liens vers la machine, les pages du TM, la fiche
de cadenassage et les OT passés semblables.

Tout est fait par règles et BM25, sans LLM :
- OT → machine : maintelien.machines.identifier, puis vocabulaire propre au modèle quand
  l'OT ne nomme pas la machine (une seule machine du modèle → identifiée, sinon abstention) ;
- OT → pages : BM25 sur les pages des TM du modèle de la machine. Les TM sont en anglais et les OT
  en FR/ES/EN : le texte de l'OT est étendu par un petit glossaire de plancher FR/ES → EN ;
- OT → fiche : la fiche de la machine identifiée (aucune si la machine est incertaine) ;
- cadenassage requis : verbes d'intervention (remplacer, nettoyer, purger…) en FR, ES et EN ;
  variante hybride : règle OU vote majoritaire des 3 OT de construction les plus semblables ;
- OT semblables : BM25 sur les textes étendus des OT de construction.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from maintelien.chunking import Fragment
from maintelien.diagnostics import Entree
from maintelien.index_bm25 import IndexBM25
from maintelien.machines import Registre, identifier
from maintelien.sources import normaliser

# Glossaire de plancher FR/ES → EN (clés normalisées : minuscules, sans accents).
GLOSSAIRE: dict[str, str] = {
    # français
    "demarre": "start", "demarrer": "start", "demarrage": "starting", "demarreur": "starter crank",
    "lance": "crank", "lancement": "crank", "part": "start", "cale": "stalls", "etouffe": "stalls",
    "arret": "stops", "arrete": "stops", "coupe": "stops", "eteint": "stops off", "soudain": "suddenly",
    "subit": "suddenly", "rond": "erratically", "irregulier": "irregular erratically", "rates": "misfire",
    "toussote": "misfire", "puissance": "power", "force": "power", "jus": "power", "faible": "low weak",
    "cogne": "knock", "cognement": "knock", "claque": "knock", "fumee": "smoke", "boucane": "smoke",
    "fume": "smoke", "blanche": "white", "blanc": "white", "noire": "black", "noir": "black", "bleue": "blue",
    "huile": "oil", "hle": "oil", "pression": "pressure", "press": "pressure", "basse": "low", "bas": "low",
    "surchauffe": "overheating", "chauffe": "overheating hot", "chaude": "hot", "chaud": "hot",
    "temp": "temperature", "temperature": "temperature", "refroidissement": "coolant", "antigel": "coolant",
    "batterie": "battery", "batteries": "batteries", "batt": "battery", "batts": "batteries",
    "charge": "charge charging load", "amperemetre": "ammeter", "fusible": "fuse", "alternateur": "alternator",
    "courroie": "belt", "ventilateur": "fan", "tension": "voltage", "voltmetre": "voltmeter voltage",
    "frequence": "frequency", "frequencemetre": "frequency meter hertz", "prise": "receptacle outlet",
    "ddft": "ground fault circuit interrupter gfci", "disjoncteur": "circuit breaker interrupter",
    "voyant": "light indicator", "lumiere": "light", "lumieres": "lights", "temoin": "indicator light",
    "panneau": "panel", "filtre": "filter", "carburant": "fuel", "carb": "fuel", "diesel": "fuel",
    "separateur": "separator", "eau": "water", "reservoir": "tank reservoir", "conduite": "line",
    "ligne": "line", "boyau": "hose", "bouche": "clogged blocked", "bouchee": "clogged blocked",
    "colmate": "clogged restricted", "encrasse": "dirty clogged", "obstrue": "obstructed blocked",
    "obstruee": "obstructed blocked", "sale": "dirty", "sales": "dirty", "pompe": "pump", "relais": "relay",
    "radiateur": "radiator", "rad": "radiator", "grille": "screen", "crepine": "suction screen strainer",
    "hydraulique": "hydraulic", "hydro": "hydraulic", "verin": "cylinder", "verins": "cylinders",
    "fleche": "boom", "bras": "arm", "godet": "bucket", "levier": "lever", "translation": "propel",
    "mousse": "foam", "essuie": "wiper windshield", "jauge": "gauge", "ampoule": "bulb",
    "synchro": "synchronizing", "parallele": "parallel", "purger": "bleed", "vidanger": "drain",
    "vidange": "drain", "remplacer": "replace", "changer": "replace change", "nettoyer": "clean",
    "resserrer": "tighten", "regler": "adjust", "ajuster": "adjust", "faisceau": "wiring harness",
    "bornes": "terminals posts", "cosses": "terminals", "corrodees": "corroded", "lousse": "loose",
    "lache": "loose", "soupapes": "valve clearance", "roulement": "bearing",
    "bruyante": "noisy", "bruit": "noise", "gouverneur": "governor", "regulateur": "governor",
    "calage": "timing", "mauvais": "wrong", "contamine": "contaminated", "surcharge": "overload overcharging",
    "froid": "cold", "consommation": "consumption", "mange": "consumption", "evente": "vent", "event": "vent",
    "bouchon": "cap", "fuite": "leak leaks", "raccord": "fitting", "joint": "o-ring", "neuf": "new",
    "lent": "slow", "lentement": "slowly", "molle": "slow", "rien": "nothing", "morte": "dead", "mort": "dead",
    "brule": "blown burned", "brulee": "blown burned", "cassee": "broken", "casse": "broken",
    "brise": "broken", "defectueux": "defective", "defectueuse": "defective", "ether": "ether",
    "plein": "fuel full", "niveau": "level", "admission": "intake", "echappement": "exhaust",
    "deregle": "adjust", "declenche": "tripped",
    # espagnol
    "arranca": "start", "arranque": "starter crank start", "arrancar": "start", "prende": "start",
    "enciende": "start", "marcha": "crank", "apaga": "stops", "para": "stops", "ahoga": "stalls",
    "falla": "misfire", "potencia": "power", "fuerza": "power", "golpetea": "knock", "golpe": "knock",
    "humo": "smoke", "blanco": "white", "negro": "black", "azul": "blue", "aceite": "oil",
    "presion": "pressure", "pres": "pressure", "baja": "low", "bajo": "low", "bajas": "low",
    "calienta": "overheating hot", "recalentado": "overheating", "caliente": "hot",
    "sobrecalentamiento": "overheating", "refrigerante": "coolant", "anticongelante": "coolant",
    "bateria": "battery", "baterias": "batteries", "bat": "battery", "carga": "charge load",
    "amperimetro": "ammeter", "alternador": "alternator", "banda": "belt", "ventilador": "fan",
    "voltaje": "voltage", "voltimetro": "voltmeter voltage", "frecuencia": "frequency",
    "frecuencimetro": "frequency meter", "tomacorriente": "receptacle", "enchufe": "receptacle outlet",
    "interruptor": "circuit interrupter breaker", "luz": "light", "luces": "lights", "testigo": "indicator light",
    "foco": "bulb", "indicador": "indicator", "tablero": "panel gauge", "filtro": "filter", "aire": "air",
    "combustible": "fuel", "comb": "fuel", "separador": "separator", "agua": "water", "tanque": "tank",
    "linea": "line", "manguera": "hose", "tapado": "clogged", "tapada": "clogged", "obstruido": "obstructed",
    "obstruida": "obstructed", "sucio": "dirty", "sucia": "dirty", "lleno": "full clogged", "bomba": "pump",
    "rele": "relay", "diodo": "diode", "termostato": "thermostat", "radiador": "radiator", "malla": "screen",
    "colador": "strainer screen", "succion": "suction", "hidraulico": "hydraulic", "hidraulica": "hydraulic",
    "hidr": "hydraulic", "cilindros": "cylinders", "pluma": "boom", "brazo": "arm", "cucharon": "bucket",
    "palanca": "lever", "trasladar": "propel", "espuma": "foam", "limpiaparabrisas": "windshield wiper",
    "limpiador": "wiper", "medidor": "gauge", "sincronizacion": "synchronizing", "paralelo": "parallel",
    "purgar": "bleed", "drenar": "drain", "cambiar": "replace change", "reemplazar": "replace",
    "limpiar": "clean", "apretar": "tighten", "ajustar": "adjust", "calibrar": "adjust", "arnes": "wiring harness",
    "sulfatados": "corroded", "terminales": "terminals", "suelto": "loose", "floja": "loose", "flojo": "loose",
    "valvulas": "valve", "rodamiento": "bearing", "ruido": "noise", "ruidoso": "noisy", "gobernador": "governor",
    "equivocado": "wrong", "contaminado": "contaminated", "sobrecargado": "overload", "sobrecarga": "overcharging",
    "frio": "cold", "eter": "ether", "consume": "consumption", "gasta": "consumption", "fuga": "leak",
    "respiradero": "vent", "tapa": "cap", "levantar": "lift", "lento": "slow", "lenta": "slow", "cero": "zero no",
    "nada": "nothing", "danado": "defective damaged", "malo": "defective", "mala": "defective",
    "quemado": "blown burned", "roto": "broken", "rota": "broken", "disparado": "tripped", "botado": "tripped",
    "escape": "exhaust", "admision": "intake", "nivel": "level", "desajustado": "adjust",
}
_CLES_GLOSSAIRE = sorted(GLOSSAIRE, key=len, reverse=True)

# Verbes d'intervention (texte normalisé). « reset », « check », « vérifier » n'en sont pas.
_INTERVENTION = re.compile(
    r"\b(?:remplac\w*|chang\w*|nettoy\w*|resserr\w*|purg\w*|vidang\w*|regl\w*|ajust\w*|repar\w*|demont\w*|"
    r"poser|pose|reinstall\w*|rebranch\w*|debouch\w*|degag\w*|enlev\w*|entretien|ouvrir le panneau|"
    r"cambi\w*|reemplaz\w*|limpi\w*|apret\w*|reapret\w*|dren\w*|vaci\w*|calibr\w*|desmont\w*|destap\w*|"
    r"quitar|reconect\w*|reinstal\w*|poner nuevo|dar servicio|abrir panel|"
    r"replac\w*|repl|clean\w*|tighten\w*|bleed|drain\w*|adjust\w*|repair\w*|fix|remov\w*|install\w*|swap|"
    r"reconnect\w*|unblock\w*|clear|retime|service)\b"
)

# Vocabulaire propre à un modèle, pour les OT qui ne nomment pas la machine.
VOCABULAIRE_MODELE: dict[str, tuple[str, ...]] = {
    "230LCR": ("pelle", "excavat", "excavadora", "hydraul", "hidraul", "hydro", "verin", "fleche", "godet",
               "cucharon", "pluma", "brazo", "bras", "translation", "trasladar", "propel", "swing", "boom",
               "bucket", "cylinder", "cilindro", "essuie", "wiper", "limpia", "cabine", "cabina", "cab"),
    "MEP-806A": ("kw", "hertz", "frequen", "frecuen", "voltmet", "voltim", "dead crank", "gfci", "ddft",
                 "synchro", "sincron", "parallel", "paralel", "generat", "generad", "genset", "groupe",
                 "convenience", "am vm", "master switch"),
}


def etendre(texte: str) -> str:
    """Texte normalisé suivi des équivalents anglais des termes du glossaire."""
    t = normaliser(texte)
    ajouts = [GLOSSAIRE[c] for c in _CLES_GLOSSAIRE if re.search(rf"(?<![a-z0-9]){re.escape(c)}(?![a-z0-9])", t)]
    return " ".join([t, *ajouts])


def requiert_cadenassage(texte: str) -> bool:
    return _INTERVENTION.search(normaliser(texte)) is not None


def charger_ots(chemin: Path) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


@dataclass
class Machine:
    machine_id: str | None
    statut: str
    regle: str
    candidates: list[str] = field(default_factory=list)


def identifier_machine(texte: str, registre: Registre) -> Machine:
    ident = identifier(texte, registre)
    if ident.statut == "identifiee":
        return Machine(ident.machine_id, "identifiee", ident.regle, ident.candidates)
    candidates = ident.candidates or [m.id for m in registre.machines]
    t = normaliser(texte)
    modeles = {m for m, mots in VOCABULAIRE_MODELE.items() if any(mot in t for mot in mots)}
    restreint = False
    if len(modeles) == 1:
        modele = modeles.pop()
        restantes = [c for c in candidates if registre.machine(c).modele == modele]
        if len(restantes) == 1:
            return Machine(restantes[0], "identifiee", "vocabulaire_modele", restantes)
        if restantes:
            candidates, restreint = restantes, True
    statut = "ambigue" if ident.statut == "ambigue" or restreint else "inconnue"
    return Machine(None, statut, ident.regle or "aucune", candidates)


@dataclass(frozen=True)
class PageTM:
    doc_id: str
    etiquette: str  # numéro imprimé (« 3-4 ») ou, à défaut, numéro physique
    texte: str

    @property
    def reference(self) -> str:
        return f"{self.doc_id}:{self.etiquette}"


def pages_depuis_base(chemin: Path) -> list[PageTM]:
    """Pages des TM ingérées par scripts/build_indexes.py (data/raw/maintelien.sqlite)."""
    con = sqlite3.connect(chemin)
    try:
        lignes = con.execute("SELECT doc_id, page, page_tm, texte FROM pages ORDER BY doc_id, page").fetchall()
    finally:
        con.close()
    return [PageTM(d, tm or str(p), t or "") for d, p, tm, t in lignes if (t or "").strip()]


def pages_depuis_diagnostics(entrees: list[Entree]) -> list[PageTM]:
    """Index de repli (tests) : une pseudo-page par page imprimée confirmée des tableaux de dépannage."""
    textes: dict[tuple[str, str], list[str]] = {}
    for e in entrees:
        if e.page_statut != "confirmee":
            continue
        for p in e.pages:
            textes.setdefault((e.document, p), []).extend([e.titre_tm, *e.symptome.en, e.constat.en])
    return [PageTM(d, p, " ".join(t)) for (d, p), t in sorted(textes.items())]


class IndexPages:
    def __init__(self, pages: list[PageTM]):
        self.pages = pages
        self._index = IndexBM25([Fragment(id=str(i), doc_id=p.doc_id, page_debut=i, page_fin=i, texte=p.texte)
                                 for i, p in enumerate(pages)])

    def rechercher(self, texte_ot: str, documents: list[str] | None = None, k: int = 5) -> list[tuple[str, float]]:
        resultats = self._index.rechercher(etendre(texte_ot), k=len(self.pages))
        vus: dict[str, float] = {}
        for frag, score in resultats:
            page = self.pages[frag.page_debut]
            if documents and page.doc_id not in documents:
                continue
            vus.setdefault(page.reference, score)
            if len(vus) == k:
                break
        return list(vus.items())


class IndexOT:
    """OT passés (jeu de construction) indexés pour retrouver les OT semblables."""

    def __init__(self, ots: list[dict], registre: Registre):
        self.ots = ots
        self._modele = {o["ot_id"]: registre.machine(o["machine_id"]).modele for o in ots}
        self._index = IndexBM25([Fragment(id=o["ot_id"], doc_id="ot", page_debut=i, page_fin=i,
                                          texte=etendre(o["texto"])) for i, o in enumerate(ots)])

    def semblables(self, texte: str, modele: str | None = None, exclure: str | None = None,
                   k: int = 3) -> list[tuple[dict, float]]:
        sortie = []
        for frag, score in self._index.rechercher(etendre(texte), k=len(self.ots)):
            ot = self.ots[frag.page_debut]
            if ot["ot_id"] == exclure or (modele and self._modele[ot["ot_id"]] != modele):
                continue
            sortie.append((ot, score))
            if len(sortie) == k:
                break
        return sortie


@dataclass
class Liaison:
    machine: Machine
    pages: list[tuple[str, float]]
    fiche: str | None
    cadenassage_regles: bool
    cadenassage: bool  # hybride : règles OU vote des OT semblables
    semblables: list[tuple[dict, float]]


def lier(ot: dict, registre: Registre, index_pages: IndexPages | None, index_ot: IndexOT | None,
         k_pages: int = 5, k_semblables: int = 3) -> Liaison:
    texte = ot["texto"]
    machine = identifier_machine(texte, registre)
    modele = registre.machine(machine.machine_id).modele if machine.machine_id else None
    documents = registre.modeles[modele].documents if modele else None
    pages = index_pages.rechercher(texte, documents, k_pages) if index_pages else []
    semblables = index_ot.semblables(texte, modele, ot.get("ot_id"), k_semblables) if index_ot else []
    regles = requiert_cadenassage(texte)
    votes = [o["requiere_cadenassage"] for o, _ in semblables]
    hybride = regles or (bool(votes) and 2 * sum(votes) > len(votes))
    return Liaison(machine, pages, machine.machine_id, regles, hybride, semblables)


def liens_modele(ot_id: str, l: Liaison) -> list[dict]:
    liens = []
    if l.machine.machine_id:
        liens.append({"type": "machine", "cible": l.machine.machine_id, "score": 1.0})
    liens += [{"type": "page", "cible": ref, "score": s} for ref, s in l.pages]
    if l.fiche:
        liens.append({"type": "fiche", "cible": l.fiche, "score": 1.0})
    liens.append({"type": "cadenassage", "cible": "oui" if l.cadenassage else "non", "score": 1.0})
    liens += [{"type": "ot_semblable", "cible": o["ot_id"], "score": s} for o, s in l.semblables]
    return [{"ot_id": ot_id, "origine": "modele", **x} for x in liens]


def liens_gold(ot: dict) -> list[dict]:
    liens = [{"type": "machine", "cible": ot["machine_id"], "score": 1.0}]
    liens += [{"type": "page", "cible": p, "score": 1.0} for p in ot["paginas_gold"]]
    liens.append({"type": "fiche", "cible": ot["ficha_gold"], "score": 1.0})
    liens.append({"type": "cadenassage", "cible": "oui" if ot["requiere_cadenassage"] else "non", "score": 1.0})
    return [{"ot_id": ot["ot_id"], "origine": "gold", **x} for x in liens]
