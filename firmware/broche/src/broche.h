// Brochage de la XIAO ESP32-S3 Sense (documentation Seeed) et réglages du protocole Plastron, version 1.
#pragma once
#include <stdint.h>

// Caméra OV3660 / OV5640 de la carte d'extension Sense
#define CAM_PWDN  -1
#define CAM_RESET -1
#define CAM_XCLK  10
#define CAM_SIOD  40
#define CAM_SIOC  39
#define CAM_Y9    48
#define CAM_Y8    11
#define CAM_Y7    12
#define CAM_Y6    14
#define CAM_Y5    16
#define CAM_Y4    18
#define CAM_Y3    17
#define CAM_Y2    15
#define CAM_VSYNC 38
#define CAM_HREF  47
#define CAM_PCLK  13

// Micro numérique PDM de la carte Sense
#define MIC_CLK  42
#define MIC_DATA 41

#define DEL_UTILISATEUR 21   // active à l'état bas
#define TOUCHE_PIN      1    // D0 = GPIO1, entrée tactile T1 (pas de bouton à acheter)
#define BATTERIE_ADC    2    // D1 = GPIO2, pont diviseur 2 × 100 kΩ (la carte n'a pas de broche dédiée)

// Protocole (docs/protocole.md)
constexpr uint8_t TRAME_AUDIO = 0x01;
constexpr uint8_t TRAME_IMAGE = 0x02;
constexpr uint8_t TRAME_AUDIO_OUT = 0x11;
constexpr int TAUX_MICRO = 16000;
constexpr int ECHANTILLONS_TRAME = 320;  // 20 ms
constexpr uint32_t PERIODE_CONTINU_MS = 1000;  // 1 image/s en guidage continu
