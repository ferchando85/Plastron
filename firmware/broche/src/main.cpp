// Broche Plastron (phase 1) : toucher maintenu = parler ; photo JPEG au début et à la fin ; micro PCM 16 kHz ;
// double toucher = bascule du guidage continu (1 image/s). Le son de retour passe par le téléphone (auriculaires
// Bluetooth) : l'ESP32-S3 n'a pas de Bluetooth classique. Même protocole que le téléphone (docs/protocole.md).
#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <driver/i2s.h>
#include <esp_camera.h>

#include "broche.h"
#if __has_include("plastron_config.h")
#include "plastron_config.h"
#else
#include "plastron_config.exemple.h"
#endif

static WebSocketsClient ws;
static bool connecte = false, enParole = false, continu = false;
static uint32_t dernierToucher = 0, derniereImage = 0, derniereBatterie = 0;
static uint16_t seuilToucher = 0;
static uint8_t tampon[1 + ECHANTILLONS_TRAME * 2];

static void del(bool allumee) { digitalWrite(DEL_UTILISATEUR, allumee ? LOW : HIGH); }

static bool initCamera() {
  camera_config_t c = {};
  c.pin_pwdn = CAM_PWDN; c.pin_reset = CAM_RESET; c.pin_xclk = CAM_XCLK;
  c.pin_sccb_sda = CAM_SIOD; c.pin_sccb_scl = CAM_SIOC;
  c.pin_d7 = CAM_Y9; c.pin_d6 = CAM_Y8; c.pin_d5 = CAM_Y7; c.pin_d4 = CAM_Y6;
  c.pin_d3 = CAM_Y5; c.pin_d2 = CAM_Y4; c.pin_d1 = CAM_Y3; c.pin_d0 = CAM_Y2;
  c.pin_vsync = CAM_VSYNC; c.pin_href = CAM_HREF; c.pin_pclk = CAM_PCLK;
  c.xclk_freq_hz = 20000000; c.ledc_timer = LEDC_TIMER_0; c.ledc_channel = LEDC_CHANNEL_0;
  c.pixel_format = PIXFORMAT_JPEG; c.frame_size = FRAMESIZE_VGA;  // 640 × 480 au plus (protocole)
  c.jpeg_quality = 14; c.fb_count = 2; c.fb_location = CAMERA_FB_IN_PSRAM; c.grab_mode = CAMERA_GRAB_LATEST;
  return esp_camera_init(&c) == ESP_OK;
}

static bool initMicro() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX | I2S_MODE_PDM);
  cfg.sample_rate = TAUX_MICRO; cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT; cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.dma_buf_count = 8; cfg.dma_buf_len = ECHANTILLONS_TRAME;
  i2s_pin_config_t pins = {};
  pins.mck_io_num = I2S_PIN_NO_CHANGE; pins.bck_io_num = I2S_PIN_NO_CHANGE;
  pins.ws_io_num = MIC_CLK; pins.data_out_num = I2S_PIN_NO_CHANGE; pins.data_in_num = MIC_DATA;
  return i2s_driver_install(I2S_NUM_0, &cfg, 0, nullptr) == ESP_OK && i2s_set_pin(I2S_NUM_0, &pins) == ESP_OK;
}

static void evenement(const char* nom, const char* extra = "") {
  char json[160];
  snprintf(json, sizeof json, "{\"type\":\"evenement\",\"nom\":\"%s\"%s}", nom, extra);
  ws.sendTXT(json);
}

static void envoyerPhoto() {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return;
  uint8_t* t = (uint8_t*)ps_malloc(fb->len + 1);
  if (t) {
    t[0] = TRAME_IMAGE; memcpy(t + 1, fb->buf, fb->len);
    ws.sendBIN(t, fb->len + 1);
    free(t);
  }
  esp_camera_fb_return(fb);
}

static void envoyerAudio() {
  size_t lus = 0;
  tampon[0] = TRAME_AUDIO;
  if (i2s_read(I2S_NUM_0, tampon + 1, ECHANTILLONS_TRAME * 2, &lus, pdMS_TO_TICKS(30)) == ESP_OK && lus > 0)
    ws.sendBIN(tampon, lus + 1);
}

static uint32_t batterieMv() { return analogReadMilliVolts(BATTERIE_ADC) * 2; }

static void surMessage(WStype_t type, uint8_t* charge, size_t n) {
  switch (type) {
    case WStype_CONNECTED: connecte = true; evenement("bonjour"); del(false); break;
    case WStype_DISCONNECTED: connecte = false; break;
    case WStype_TEXT:  // les « cmd » du serveur (DEL, caméra, mode) : la DEL clignote une fois
      if (n && strstr((const char*)charge, "\"cmd\"")) { del(true); delay(30); del(false); }
      break;
    default: break;  // AUDIO_OUT : le son est rendu par le téléphone
  }
}

void setup() {
  pinMode(DEL_UTILISATEUR, OUTPUT); del(true);
  Serial.begin(115200);
  if (!initCamera()) Serial.println("caméra : échec d'initialisation");
  if (!initMicro()) Serial.println("micro : échec d'initialisation");
  seuilToucher = touchRead(TOUCHE_PIN) * 1.3;  // étalonnage à vide au démarrage
  WiFi.mode(WIFI_STA); WiFi.setSleep(true); WiFi.begin(WIFI_SSID, WIFI_MDP);
  ws.beginSSL(SERVEUR_HOTE, SERVEUR_PORT, "/ws");
  ws.onEvent(surMessage);
  ws.setReconnectInterval(2000);
}

void loop() {
  ws.loop();
  if (!connecte) { del((millis() / 250) % 2); return; }  // clignote tant que le serveur n'est pas joint
  bool touche = touchRead(TOUCHE_PIN) > seuilToucher;
  uint32_t t = millis();
  if (touche && !enParole) {
    if (t - dernierToucher < 400) {  // double toucher : bascule du guidage continu
      continu = !continu;
      evenement("mode", continu ? ",\"valeur\":\"continu\"" : ",\"valeur\":\"demande\"");
      evenement("double_toucher");
    } else {
      enParole = true; del(true); evenement("debut_parole"); envoyerPhoto();
    }
    dernierToucher = t;
  } else if (!touche && enParole) {
    enParole = false; envoyerPhoto(); evenement("fin_parole"); del(false);
  }
  if (enParole) envoyerAudio();
  if (continu && !enParole && t - derniereImage >= PERIODE_CONTINU_MS) { derniereImage = t; envoyerPhoto(); }
  if (t - derniereBatterie > 60000) {
    derniereBatterie = t;
    char extra[40];
    snprintf(extra, sizeof extra, ",\"mv\":%lu", (unsigned long)batterieMv());
    evenement("batterie", extra);
  }
}
