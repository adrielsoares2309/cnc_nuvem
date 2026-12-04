#include <Arduino.h>
#include <ArduinoJson.h>
#include <MFRC522.h>
#include <PubSubClient.h>
#include <SPI.h>
#include <WiFi.h>
#include <cstring>
#include <ctime>
#include <esp_system.h>
#include <esp_task_wdt.h>

#include "config.h"
#include "motor_controller.h"
#include "secrets.h"

#ifndef MQTT_USER
#define MQTT_USER ""
#endif

#ifndef MQTT_PASSWORD
#define MQTT_PASSWORD ""
#endif

namespace {

struct RfidEventItem {
  char messageId[37];
  uint32_t sequenceNumber;
  char uidHex[RFID_UID_MAX_LEN];
};

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);
MFRC522 rfid(SS_PIN, RST_PIN);
MotorController motorController;

bool wifiEstavaConectado = false;
bool mqttEstavaConectado = false;
bool ntpConfigurado = false;

unsigned long ultimaTentativaWiFiMs = 0;
unsigned long ultimaTentativaMqttMs = 0;
unsigned long ultimoHeartbeatMs = 0;
unsigned long ultimaLeituraRfidMs = 0;
unsigned long ultimaPresencaCartaoMs = 0;

char bootId[17] = "";
uint32_t sequenciaEventos = 0;

char ultimoUidPresente[RFID_UID_MAX_LEN] = "";
RfidEventItem filaRfid[RFID_QUEUE_CAPACITY] = {};
size_t filaRfidInicio = 0;
size_t filaRfidFim = 0;
size_t filaRfidQuantidade = 0;

bool campoVazioOuExemplo(const char* valor, const char* exemplo) {
  return (valor == nullptr) || (std::strlen(valor) == 0) ||
         (exemplo != nullptr && std::strcmp(valor, exemplo) == 0);
}

bool credenciaisWiFiPendentes() {
  return campoVazioOuExemplo(WIFI_SSID, "SEU_SSID_HOTSPOT") ||
         campoVazioOuExemplo(WIFI_PASSWORD, "SUA_SENHA_HOTSPOT");
}

bool usarAutenticacaoMQTT() {
  return !campoVazioOuExemplo(MQTT_USER, "SEU_USUARIO_MQTT");
}

void gerarBootId() {
  const uint32_t r1 = esp_random();
  const uint32_t r2 = esp_random();
  snprintf(bootId, sizeof(bootId), "%08lX%08lX",
           static_cast<unsigned long>(r1),
           static_cast<unsigned long>(r2));
}

void gerarUuidV4(char* destino, size_t tamanho) {
  const uint32_t a = esp_random();
  const uint32_t b = esp_random();
  const uint32_t c = esp_random();
  const uint32_t d = esp_random();

  snprintf(
      destino,
      tamanho,
      "%08lx-%04lx-4%03lx-%04lx-%04lx%08lx",
      static_cast<unsigned long>(a),
      static_cast<unsigned long>((b >> 16) & 0xFFFFUL),
      static_cast<unsigned long>(b & 0x0FFFUL),
      static_cast<unsigned long>(((c >> 16) & 0x3FFFUL) | 0x8000UL),
      static_cast<unsigned long>(c & 0xFFFFUL),
      static_cast<unsigned long>(d));
}

bool obterTimestampUtcIso(char* destino, size_t tamanho) {
  time_t now = 0;
  time(&now);
  if (now < 1700000000) {
    return false;
  }
  struct tm utcTm{};
  gmtime_r(&now, &utcTm);
  return strftime(destino, tamanho, "%Y-%m-%dT%H:%M:%SZ", &utcTm) > 0;
}

const char* descreverEstadoMQTT(int state) {
  switch (state) {
    case MQTT_CONNECTION_TIMEOUT:
      return "Timeout de conexao (MQTT_CONNECTION_TIMEOUT)";
    case MQTT_CONNECTION_LOST:
      return "Conexao perdida com o broker (MQTT_CONNECTION_LOST)";
    case MQTT_CONNECT_FAILED:
      return "Falha de rede/socket ao alcancar o broker (MQTT_CONNECT_FAILED)";
    case MQTT_DISCONNECTED:
      return "Cliente desconectado (MQTT_DISCONNECTED)";
    case MQTT_CONNECTED:
      return "Conectado (MQTT_CONNECTED)";
    case MQTT_CONNECT_BAD_PROTOCOL:
      return "Versao de protocolo rejeitada (MQTT_CONNECT_BAD_PROTOCOL)";
    case MQTT_CONNECT_BAD_CLIENT_ID:
      return "Client ID rejeitado (MQTT_CONNECT_BAD_CLIENT_ID)";
    case MQTT_CONNECT_UNAVAILABLE:
      return "Broker indisponivel no momento (MQTT_CONNECT_UNAVAILABLE)";
    case MQTT_CONNECT_BAD_CREDENTIALS:
      return "Usuario ou senha MQTT invalidos (MQTT_CONNECT_BAD_CREDENTIALS)";
    case MQTT_CONNECT_UNAUTHORIZED:
      return "Cliente nao autorizado pelo broker (MQTT_CONNECT_UNAUTHORIZED)";
    default:
      return "Estado desconhecido";
  }
}

void publicarAckMotor(const char* ackTopic, const char* deviceId, const MotorAckResult& ack) {
  if (!mqttClient.connected() || !ack.validRequest) {
    return;
  }

  JsonDocument doc;
  doc["schema_version"] = 1;
  doc["command_id"] = ack.commandId;
  doc["device_id"] = deviceId;
  doc["config_version"] = ack.configVersion;
  doc["status"] = ack.status;
  doc["duplicate"] = ack.duplicate;
  doc["physical_actuation_enabled"] = motorController.isPhysicalEnabled();
  doc["message"] = ack.message;

  char isoTime[32];
  if (obterTimestampUtcIso(isoTime, sizeof(isoTime))) {
    doc["acked_at"] = isoTime;
  }

  char buffer[512];
  const size_t len = serializeJson(doc, buffer, sizeof(buffer));
  if (len == 0 || len >= sizeof(buffer)) {
    Serial.println("[MOTOR] Erro ao serializar ACK JSON.");
    return;
  }

  const bool enviado = mqttClient.publish(ackTopic, buffer, false);
  Serial.print(enviado ? "[MOTOR] ACK publicado em " : "[MOTOR] Falha ao publicar ACK em ");
  Serial.print(ackTopic);
  Serial.print(": ");
  Serial.println(buffer);
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  if (topic == nullptr || payload == nullptr || length == 0) {
    return;
  }

  Serial.print("[MQTT] Mensagem recebida em ");
  Serial.print(topic);
  Serial.print(" (");
  Serial.print(length);
  Serial.println(" bytes)");

  JsonDocument doc;
  const DeserializationError err = deserializeJson(doc, payload, length);
  if (err) {
    Serial.print("[MQTT] JSON invalido ignorado: ");
    Serial.println(err.c_str());
    return;
  }

  if (std::strcmp(topic, MQTT_TOPIC_EVENTS_ACK) == 0) {
    const char* msgId = doc["message_id"] | "";
    const char* st = doc["status"] | "";
    const char* res = doc["resultado"] | "";
    Serial.print("[RFID] ACK do backend recebido: message_id=");
    Serial.print(msgId);
    Serial.print(" status=");
    Serial.print(st);
    Serial.print(" resultado=");
    Serial.println(res);
    return;
  }

  if (std::strcmp(topic, MQTT_TOPIC_CONFIG_SET) == 0) {
    const MotorAckResult ack = motorController.applyConfigJson(doc, DEVICE_ID);
    publicarAckMotor(MQTT_TOPIC_CONFIG_ACK, DEVICE_ID, ack);
    return;
  }

#if ENABLE_HYBRID_MOTOR_SUBSCRIPTION
  if (std::strcmp(topic, MQTT_TOPIC_MOTOR_CONFIG_SET) == 0) {
    const MotorAckResult ack = motorController.applyConfigJson(doc, MOTOR_LOGICAL_DEVICE_ID);
    publicarAckMotor(MQTT_TOPIC_MOTOR_CONFIG_ACK, MOTOR_LOGICAL_DEVICE_ID, ack);
    return;
  }
#endif

  if (std::strcmp(topic, MQTT_TOPIC_COMMANDS) == 0
#if ENABLE_HYBRID_MOTOR_SUBSCRIPTION
      || std::strcmp(topic, MQTT_TOPIC_MOTOR_COMMANDS) == 0
#endif
  ) {
    const char* cmdId = doc["command_id"] | "";
    const char* targetDev = doc["device_id"] | DEVICE_ID;
    const char* ackTopic =
        (std::strcmp(targetDev, MOTOR_LOGICAL_DEVICE_ID) == 0)
            ? MQTT_TOPIC_MOTOR_CONFIG_ACK
            : MQTT_TOPIC_CONFIG_ACK;

    MotorAckResult ack{};
    ack.validRequest = std::strlen(cmdId) > 0;
    ack.applied = false;
    ack.duplicate = false;
    ack.configVersion = motorController.currentConfig().configVersion;
    std::strncpy(ack.commandId, cmdId, sizeof(ack.commandId) - 1U);
    std::strncpy(ack.status, "rejected", sizeof(ack.status) - 1U);
    std::strncpy(
        ack.message,
        "Comando de movimento fisico rejeitado: acionamento desabilitado ate validacao em bancada.",
        sizeof(ack.message) - 1U);
    publicarAckMotor(ackTopic, targetDev, ack);
  }
}

void iniciarWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  ultimaTentativaWiFiMs = millis();

  Serial.print("[WIFI] Conectando ao hotspot \"");
  Serial.print(WIFI_SSID);
  Serial.println("\"...");
}

bool gerenciarWiFi() {
  const bool conectado = (WiFi.status() == WL_CONNECTED);

  if (conectado) {
    if (!wifiEstavaConectado) {
      wifiEstavaConectado = true;
      Serial.println("[WIFI] Conectado!");
      Serial.print("[WIFI] Endereco IP: ");
      Serial.println(WiFi.localIP());
      Serial.print("[WIFI] RSSI: ");
      Serial.print(WiFi.RSSI());
      Serial.println(" dBm");

      if (!ntpConfigurado) {
        configTime(0, 0, "pool.ntp.org", "time.nist.gov");
        ntpConfigurado = true;
      }
    }
    return true;
  }

  if (wifiEstavaConectado) {
    wifiEstavaConectado = false;
    mqttEstavaConectado = false;
    motorController.onCommunicationLost();
    Serial.println("[WIFI] Conexao perdida com o hotspot. Tentando recuperar...");
  }

  const unsigned long agora = millis();
  if (agora - ultimaTentativaWiFiMs >= WIFI_RETRY_INTERVAL_MS) {
    ultimaTentativaWiFiMs = agora;
    Serial.println("[WIFI] Ainda sem conexao. Reiniciando tentativa no hotspot...");
    WiFi.disconnect(false, false);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }

  return false;
}

void configurarMQTT() {
  mqttClient.setServer(MQTT_BROKER_IP, MQTT_BROKER_PORT);
  mqttClient.setKeepAlive(MQTT_KEEPALIVE_SEC);
  mqttClient.setSocketTimeout(MQTT_SOCKET_TIMEOUT_SEC);
  mqttClient.setBufferSize(MQTT_BUFFER_SIZE);
  mqttClient.setCallback(onMqttMessage);
}

void publicarHeartbeat() {
  if (!mqttClient.connected()) {
    return;
  }

  JsonDocument doc;
  doc["schema_version"] = 1;
  doc["device_id"] = DEVICE_ID;
  doc["boot_id"] = bootId;
  doc["sequence_number"] = sequenciaEventos;
  doc["status"] = "online";
  doc["uptime_ms"] = millis();
  doc["rssi"] = WiFi.RSSI();
  doc["ip"] = WiFi.localIP().toString();
  doc["queue_pending"] = filaRfidQuantidade;
  doc["motor_physical_enabled"] = motorController.isPhysicalEnabled();
  doc["motor_config_version"] = motorController.currentConfig().configVersion;

  JsonArray caps = doc["capabilities"].to<JsonArray>();
  caps.add("rfid");
#if ENABLE_HYBRID_MOTOR_SUBSCRIPTION
  caps.add("motor");
#endif

  char payload[512];
  const size_t len = serializeJson(doc, payload, sizeof(payload));
  if (len == 0 || len >= sizeof(payload)) {
    return;
  }

  mqttClient.publish(MQTT_TOPIC_STATUS, payload, false);
}

void tentarConectarMQTT() {
  const bool comAutenticacao = usarAutenticacaoMQTT();

  Serial.print("[MQTT] Conectando ao broker ");
  Serial.print(MQTT_BROKER_IP);
  Serial.print(":");
  Serial.print(MQTT_BROKER_PORT);
  Serial.print(" como ");
  Serial.print(MQTT_CLIENT_ID);
  Serial.println(comAutenticacao ? " (com autenticacao)..." : " (sem autenticacao)...");

  bool conectado = false;
  if (comAutenticacao) {
    const char* senhaMqtt =
        campoVazioOuExemplo(MQTT_PASSWORD, "SUA_SENHA_MQTT") ? nullptr : MQTT_PASSWORD;
    conectado = mqttClient.connect(
        MQTT_CLIENT_ID,
        MQTT_USER,
        senhaMqtt,
        MQTT_TOPIC_AVAILABILITY,
        1,
        true,
        "offline");
  } else {
    conectado = mqttClient.connect(
        MQTT_CLIENT_ID,
        nullptr,
        nullptr,
        MQTT_TOPIC_AVAILABILITY,
        1,
        true,
        "offline");
  }

  if (conectado) {
    mqttEstavaConectado = true;
    Serial.println("[MQTT] Conexao estabelecida!");

    mqttClient.publish(MQTT_TOPIC_AVAILABILITY, "online", true);
    mqttClient.subscribe(MQTT_TOPIC_EVENTS_ACK, 1);
    mqttClient.subscribe(MQTT_TOPIC_CONFIG_SET, 1);
    mqttClient.subscribe(MQTT_TOPIC_COMMANDS, 1);

#if ENABLE_HYBRID_MOTOR_SUBSCRIPTION
    mqttClient.subscribe(MQTT_TOPIC_MOTOR_CONFIG_SET, 1);
    mqttClient.subscribe(MQTT_TOPIC_MOTOR_COMMANDS, 1);
    Serial.print("[MQTT] Modo hibrido ativo: escutando tambem ");
    Serial.println(MQTT_TOPIC_MOTOR_CONFIG_SET);
#endif

    ultimoHeartbeatMs = millis();
    publicarHeartbeat();
  } else {
    mqttEstavaConectado = false;
    const int estado = mqttClient.state();
    Serial.print("[MQTT] Falha na conexao. Codigo ");
    Serial.print(estado);
    Serial.print(" - ");
    Serial.println(descreverEstadoMQTT(estado));
  }
}

bool gerenciarMQTT() {
  if (mqttClient.connected()) {
    mqttClient.loop();
    return true;
  }

  if (mqttEstavaConectado) {
    mqttEstavaConectado = false;
    motorController.onCommunicationLost();
    Serial.print("[MQTT] Conexao perdida com o broker. Codigo ");
    Serial.print(mqttClient.state());
    Serial.print(" - ");
    Serial.println(descreverEstadoMQTT(mqttClient.state()));
  }

  const unsigned long agora = millis();
  if (agora - ultimaTentativaMqttMs >= MQTT_RETRY_INTERVAL_MS) {
    ultimaTentativaMqttMs = agora;
    tentarConectarMQTT();
  }

  return mqttClient.connected();
}

void gerenciarHeartbeat() {
  const unsigned long agora = millis();
  if (agora - ultimoHeartbeatMs >= MQTT_HEARTBEAT_INTERVAL_MS) {
    ultimoHeartbeatMs = agora;
    publicarHeartbeat();
  }
}

void inicializarRFID() {
  pinMode(SS_PIN, OUTPUT);
  digitalWrite(SS_PIN, HIGH);
  pinMode(RST_PIN, OUTPUT);
  digitalWrite(RST_PIN, LOW);
  delay(20);
  digitalWrite(RST_PIN, HIGH);
  delay(50);

  SPI.begin(SCK_PIN, MISO_PIN, MOSI_PIN, SS_PIN);

  rfid.PCD_Init();
  delay(50);

  pinMode(RST_PIN, OUTPUT);
  digitalWrite(RST_PIN, HIGH);

  rfid.PCD_SetAntennaGain(rfid.RxGain_max);
  Serial.println("[RFID] Leitor RFID MFRC522 inicializado.");
}

bool detectarTag() {
  byte bufferATQA[2];
  byte bufferSize = sizeof(bufferATQA);

  rfid.PCD_WriteRegister(MFRC522::TxModeReg, 0x00);
  rfid.PCD_WriteRegister(MFRC522::RxModeReg, 0x00);
  rfid.PCD_WriteRegister(MFRC522::ModWidthReg, 0x26);

  MFRC522::StatusCode status = rfid.PICC_WakeupA(bufferATQA, &bufferSize);
  return (status == MFRC522::STATUS_OK || status == MFRC522::STATUS_COLLISION);
}

/**
 * Converte bytes do UID para string hexadecimal maiuscula normalizada SEM espacos,
 * preservando zeros a esquerda (docs_firmware_esp32.pdf secao 5.6).
 */
bool obterUIDHexNormalizado(char* destino, size_t tamanhoDestino) {
  if (destino == nullptr || tamanhoDestino == 0 || rfid.uid.size == 0) {
    return false;
  }

  size_t offset = 0;
  destino[0] = '\0';

  for (byte i = 0; i < rfid.uid.size; i++) {
    const int escrito = snprintf(
        destino + offset,
        tamanhoDestino - offset,
        "%02X",
        rfid.uid.uidByte[i]);

    if (escrito <= 0 || static_cast<size_t>(escrito) >= (tamanhoDestino - offset)) {
      destino[0] = '\0';
      return false;
    }
    offset += static_cast<size_t>(escrito);
  }

  return true;
}

void enfileirarEventoRFID(const RfidEventItem& item) {
  if (filaRfidQuantidade >= RFID_QUEUE_CAPACITY) {
    Serial.println("[RFID] Fila offline cheia; descartando evento mais antigo.");
    filaRfidInicio = (filaRfidInicio + 1U) % RFID_QUEUE_CAPACITY;
    filaRfidQuantidade--;
  }

  filaRfid[filaRfidFim] = item;
  filaRfidFim = (filaRfidFim + 1U) % RFID_QUEUE_CAPACITY;
  filaRfidQuantidade++;

  Serial.print("[RFID] Evento enfileirado (pendentes: ");
  Serial.print(filaRfidQuantidade);
  Serial.print(") UID=");
  Serial.println(item.uidHex);
}

bool publicarEventoRFID(const RfidEventItem& item) {
  if (!mqttClient.connected() || item.uidHex[0] == '\0') {
    return false;
  }

  JsonDocument doc;
  doc["schema_version"] = 1;
  doc["message_id"] = item.messageId;
  doc["device_id"] = DEVICE_ID;
  doc["boot_id"] = bootId;
  doc["sequence_number"] = item.sequenceNumber;
  doc["event_type"] = "rfid.read";

  char isoTime[32];
  if (obterTimestampUtcIso(isoTime, sizeof(isoTime))) {
    doc["occurred_at"] = isoTime;
  } else {
    doc["occurred_at"] = nullptr;
  }

  JsonObject payloadObj = doc["payload"].to<JsonObject>();
  payloadObj["uid_hex"] = item.uidHex;

  char buffer[512];
  const size_t len = serializeJson(doc, buffer, sizeof(buffer));
  if (len == 0 || len >= sizeof(buffer)) {
    Serial.println("[RFID] Erro ao serializar envelope JSON RFID.");
    return false;
  }

  const bool enviado = mqttClient.publish(MQTT_TOPIC_EVENTS, buffer, false);
  if (enviado) {
    Serial.print("[RFID] Envelope publicado em ");
    Serial.print(MQTT_TOPIC_EVENTS);
    Serial.print(": ");
    Serial.println(buffer);
  } else {
    Serial.print("[RFID] Falha ao publicar evento. Estado MQTT: ");
    Serial.println(descreverEstadoMQTT(mqttClient.state()));
  }
  return enviado;
}

void processarFilaRFID() {
  if (filaRfidQuantidade == 0 || !mqttClient.connected()) {
    return;
  }

  if (publicarEventoRFID(filaRfid[filaRfidInicio])) {
    filaRfidInicio = (filaRfidInicio + 1U) % RFID_QUEUE_CAPACITY;
    filaRfidQuantidade--;
  }
}

void gerenciarRFID(bool mqttConectado) {
  const unsigned long agora = millis();

  if (ultimoUidPresente[0] != '\0' &&
      (agora - ultimaPresencaCartaoMs >= RFID_CARD_ABSENCE_MS)) {
    ultimoUidPresente[0] = '\0';
  }

  if (agora - ultimaLeituraRfidMs < RFID_POLL_INTERVAL_MS) {
    return;
  }
  ultimaLeituraRfidMs = agora;

  if (!detectarTag()) {
    return;
  }

  if (!rfid.PICC_ReadCardSerial()) {
    return;
  }

  char uidHex[RFID_UID_MAX_LEN];
  const bool uidValido = obterUIDHexNormalizado(uidHex, sizeof(uidHex));

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  if (!uidValido) {
    Serial.println("[RFID] Erro ao normalizar UID hexadecimal.");
    return;
  }

  ultimaPresencaCartaoMs = agora;

  // Evita leituras duplicadas continuas enquanto o cartao permanece no campo
  if (std::strcmp(uidHex, ultimoUidPresente) == 0) {
    return;
  }

  std::strncpy(ultimoUidPresente, uidHex, RFID_UID_MAX_LEN - 1U);
  ultimoUidPresente[RFID_UID_MAX_LEN - 1U] = '\0';

  RfidEventItem item{};
  gerarUuidV4(item.messageId, sizeof(item.messageId));
  item.sequenceNumber = ++sequenciaEventos;
  std::strncpy(item.uidHex, uidHex, sizeof(item.uidHex) - 1U);
  item.uidHex[sizeof(item.uidHex) - 1U] = '\0';

  Serial.print("[RFID] Tag detectada! UID=");
  Serial.print(item.uidHex);
  Serial.print(" seq=");
  Serial.print(item.sequenceNumber);
  Serial.print(" msg_id=");
  Serial.println(item.messageId);

  if (mqttConectado && filaRfidQuantidade == 0) {
    if (!publicarEventoRFID(item)) {
      enfileirarEventoRFID(item);
    }
  } else {
    enfileirarEventoRFID(item);
  }
}

} // namespace

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  delay(400);

  gerarBootId();

  // Watchdog local do ESP32 (docs_backend.pdf secao 7.1)
  esp_task_wdt_init(WATCHDOG_TIMEOUT_SEC, true);
  esp_task_wdt_add(nullptr);

  Serial.println();
  Serial.println("====================================================");
  Serial.println("      ESP32 - SISTEMA CNC EM NUVEM (RFID + MQTT)    ");
  Serial.println("====================================================");
  Serial.print("[CFG] Broker alvo: ");
  Serial.print(MQTT_BROKER_IP);
  Serial.print(":");
  Serial.println(MQTT_BROKER_PORT);
  Serial.print("[CFG] Device ID: ");
  Serial.print(DEVICE_ID);
  Serial.print(" | Boot ID: ");
  Serial.println(bootId);
  Serial.print("[CFG] Topico eventos RFID: ");
  Serial.println(MQTT_TOPIC_EVENTS);
  Serial.print("[CFG] Topico status/LWT: ");
  Serial.print(MQTT_TOPIC_STATUS);
  Serial.print(" | ");
  Serial.println(MQTT_TOPIC_AVAILABILITY);

  if (credenciaisWiFiPendentes()) {
    Serial.println("[AVISO] Preencha WIFI_SSID e WIFI_PASSWORD em firmware/secrets.h.");
  }

  inicializarRFID();
  motorController.begin();
  configurarMQTT();
  iniciarWiFi();

  ultimaTentativaMqttMs = millis() - MQTT_RETRY_INTERVAL_MS;
}

void loop() {
  esp_task_wdt_reset();

  const bool wifiConectado = gerenciarWiFi();
  const bool mqttConectado = wifiConectado ? gerenciarMQTT() : false;

  gerenciarRFID(mqttConectado);
  motorController.loop();

  if (mqttConectado) {
    processarFilaRFID();
    gerenciarHeartbeat();
  }
}
