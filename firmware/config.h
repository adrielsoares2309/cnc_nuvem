#ifndef CONFIG_H
#define CONFIG_H

#include <stdint.h>

// ============================================================================
// Configuracoes centralizadas de rede e MQTT (docs_backend.pdf secao 6.2)
// ============================================================================

static const char* const MQTT_BROKER_IP = "10.129.226.20";
static const uint16_t MQTT_BROKER_PORT = 1883;

// Identificacao do dispositivo principal
static const char* const DEVICE_ID = "rfid-01";
static const char* const MQTT_CLIENT_ID = "esp32-rfid-01";

// Topicos oficiais do dispositivo RFID / hibrido
static const char* const MQTT_TOPIC_EVENTS = "producao/dispositivos/rfid-01/eventos";
static const char* const MQTT_TOPIC_EVENTS_ACK = "producao/dispositivos/rfid-01/eventos/ack";
static const char* const MQTT_TOPIC_STATUS = "producao/dispositivos/rfid-01/status";
static const char* const MQTT_TOPIC_AVAILABILITY = "producao/dispositivos/rfid-01/availability";
static const char* const MQTT_TOPIC_CONFIG_SET = "producao/dispositivos/rfid-01/config/set";
static const char* const MQTT_TOPIC_CONFIG_ACK = "producao/dispositivos/rfid-01/config/ack";
static const char* const MQTT_TOPIC_COMMANDS = "producao/dispositivos/rfid-01/comandos";

// Modo hibrido opcional: permite que este ESP32 tambem responda a configuracoes
// enviadas ao dispositivo logico "motor-01" quando RFID e motor compartilham a placa.
// Defina como 0 se utilizar um segundo ESP32 dedicado exclusivamente ao motor.
#define ENABLE_HYBRID_MOTOR_SUBSCRIPTION 1
static const char* const MOTOR_LOGICAL_DEVICE_ID = "motor-01";
static const char* const MQTT_TOPIC_MOTOR_CONFIG_SET = "producao/dispositivos/motor-01/config/set";
static const char* const MQTT_TOPIC_MOTOR_CONFIG_ACK = "producao/dispositivos/motor-01/config/ack";
static const char* const MQTT_TOPIC_MOTOR_COMMANDS = "producao/dispositivos/motor-01/comandos";

// Monitor serial e buffer MQTT
static const unsigned long SERIAL_BAUD_RATE = 115200UL;
static const uint16_t MQTT_BUFFER_SIZE = 1024U;

// Intervalos nao bloqueantes controlados por millis()
static const unsigned long WIFI_RETRY_INTERVAL_MS = 10000UL;
static const unsigned long MQTT_RETRY_INTERVAL_MS = 5000UL;
static const unsigned long MQTT_HEARTBEAT_INTERVAL_MS = 10000UL;

// Timeouts de socket, keepalive MQTT e Watchdog (em segundos)
static const uint16_t MQTT_KEEPALIVE_SEC = 15U;
static const uint16_t MQTT_SOCKET_TIMEOUT_SEC = 5U;
static const uint32_t WATCHDOG_TIMEOUT_SEC = 30U;

// ============================================================================
// Configuracoes do leitor RFID RC522 (SPI) — docs_firmware_esp32.pdf Cap. 4
// ============================================================================
#define SCK_PIN 18
#define MISO_PIN 19
#define MOSI_PIN 23
#define SS_PIN 5
#define RST_PIN 22

// Controle nao bloqueante de leitura, ausencia do cartao e fila offline
static const unsigned long RFID_POLL_INTERVAL_MS = 50UL;
static const unsigned long RFID_CARD_ABSENCE_MS = 800UL;
static const unsigned int RFID_QUEUE_CAPACITY = 16U;
static const unsigned int RFID_UID_MAX_LEN = 33U;

// ============================================================================
// Configuracoes do motor de passo 28BYJ-48 + driver ULN2003
// docs_firmware_esp32.pdf Cap. 6 e 7
// ============================================================================
#define MOTOR_IN1_PIN 25
#define MOTOR_IN2_PIN 14
#define MOTOR_IN3_PIN 32
#define MOTOR_IN4_PIN 33

// Referencia inicial documentada (deve ser calibrada experimentalmente em bancada)
static const int32_t MOTOR_REFERENCE_STEPS_PER_REV = 2048;

// TRAVA DE SEGURANCA:
// 0 = Recebe, valida, persiste em memoria e confirma (ACK) configuracoes MQTT
//     SEM energizar as bobinas nem executar movimentos fisicos.
// 1 = Habilita acionamento fisico das bobinas ULN2003 (ativar SOMENTE apos validar
//     fonte externa 5V, GND comum, ordem de fases e limites mecanicos em bancada).
#define MOTOR_PHYSICAL_ENABLED 0

#endif // CONFIG_H
