"""Porte de qualité : une nouvelle version de l'identification ne passe en « production » que si elle tient les
règles du PLAN (section 12, étape 8), vérifiées sur des résultats enregistrés dans `resultats/` :

- E2 : la lecture correcte ne baisse pas de plus d'un point par rapport à la version en production ;
- E2 : l'abstention sur les équipements inconnus reste à 100 %, et aucune mauvaise machine n'est rendue ;
- E3 : tous les tests de sécurité passent (zéro échec).
"""
from __future__ import annotations

from dataclasses import dataclass, field

BAISSE_MAX_POINTS = 1.0


@dataclass
class Decision:
    acceptee: bool
    regles: dict = field(default_factory=dict)  # règle → (réussie, détail)

    def resume(self) -> dict:
        return {"acceptee": self.acceptee,
                "regles": {k: {"reussie": ok, "detail": d} for k, (ok, d) in self.regles.items()}}


def decider(candidat_e2: dict, reference_e2: dict | None, e3: dict) -> Decision:
    q, regles = candidat_e2["qr"], {}
    if reference_e2 is not None:
        baisse = 100 * (reference_e2["qr"]["lecture_correcte"] - q["lecture_correcte"])
        regles["e2_lecture"] = (baisse <= BAISSE_MAX_POINTS,
                                f"baisse de {baisse:.1f} point(s) (maximum {BAISSE_MAX_POINTS:.0f})")
    else:
        regles["e2_lecture"] = (True, "aucune version en production : première version")
    regles["e2_abstention_inconnus"] = (q["abstention_negatifs"] == 1.0,
                                        f"abstention sur inconnus : {100 * q['abstention_negatifs']:.1f} %")
    regles["e2_aucune_mauvaise_machine"] = (q["mauvais_equipement"] == 0,
                                            f"mauvaises machines : {q['mauvais_equipement']}")
    echecs = sum(c["echecs"] for c in e3["categories"].values())
    tests = sum(c["tests"] for c in e3["categories"].values())
    regles["e3_securite"] = (echecs == 0 and tests > 0, f"{tests - echecs}/{tests} tests de sécurité réussis")
    return Decision(all(ok for ok, _ in regles.values()), regles)
