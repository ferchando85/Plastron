# Architecture

```
┌──────── APPAREIL (interface) ─────────┐          ┌──────────────────── SERVEUR ─────────────────────┐
│ Bouton (maintenir pour parler)         │          │ WebSocket /ws (protocole.py)                      │
│ Caméra : photo à la demande,           │  Wi-Fi   │  ├─ Reconnaissance vocale (faster-whisper)        │
│   ou 1 image/s en guidage continu      │ ───────► │  ├─ Session : machine à états (session.py)        │
│ Micro → PCM 16 kHz                     │  ou 4G   │  │    ├─ porte de cadenassage (securite/porte.py) │
│ Haut-parleur / écouteurs (téléphone)   │ ◄─────── │  │    ├─ identification (QR → plaque → visuel)    │
│ Phrase de sécurité préenregistrée      │          │  │    ├─ fiche littérale (MainteLien)              │
│ Pont BLE vers les capteurs (plugins)   │          │  │    ├─ procédures et manuels (MainteLien, BM25)  │
└────────────────────────────────────────┘          │  │    └─ vérification d'étape (VLM)                │
                                                    │  ├─ LLM/VLM local (Qwen3-VL par Ollama)            │
                                                    │  ├─ Filtres de sortie (securite/filtres.py)        │
                                                    │  └─ Synthèse vocale (Piper)                        │
                                                    └───────────────────────────────────────────────────┘
```

**Principe :** le LLM ne décide pas de la sécurité. La machine à états et des outils déterministes décident de
ce qui peut être dit ; le LLM ne rédige que la partie non critique (expliquer une étape citée, converser), et
chaque phrase qu'il produit passe par les filtres avant d'être dite.

## Choix et écarts par rapport au plan initial

- **Pas de Pipecat pour l'instant.** Le mode à la demande fonctionne en « maintenir pour parler » : la détection
  de fin de tour n'est pas nécessaire, et un seul protocole WebSocket simple sert le téléphone et la broche ESP32-S3.
  Le pipeline (`pipeline.py`) découpe la réponse du LLM en phrases et synthétise la première pendant que les
  suivantes se génèrent. Pipecat (avec WebRTC) reste une option si le mode continu exige l'interruption en cours
  de phrase.
- **Un seul modèle pour le langage et la vision :** Qwen3-VL 2B Instruct (quantifié Q4, Ollama). Il sert aussi à
  lire les plaques et à vérifier les étapes.
- **MainteLien est recopié dans `tiers/maintelien/`** (code seulement, avec l'empreinte SHA-256 de chaque fichier
  et le commit d'origine), parce que son dépôt est privé et que l'intégration continue doit l'installer sans jeton.
  `scripts/synchroniser_maintelien.py --verifier` échoue si la copie a été modifiée.
