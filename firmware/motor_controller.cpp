#include "motor_controller.h"

#include <cstring>

#include "config.h"

namespace {

// Sequencia full-step de 4 fases para ULN2003 / 28BYJ-48 (ordem de fases a validar em bancada)
constexpr uint8_t STEP_SEQUENCE[4][4] = {
    {1, 1, 0, 0},
    {0, 1, 1, 0},
    {0, 0, 1, 1},
    {1, 0, 0, 1},
};

constexpr unsigned long MIN_STEP_INTERVAL_US = 2000UL;   // ~500 passos/s max seguro para 28BYJ-48
constexpr unsigned long MAX_STEP_INTERVAL_US = 1000000UL; // 1 passo/s min

void safeCopy(char* dst, size_t dstSize, const char* src) {
  if (dst == nullptr || dstSize == 0) {
    return;
  }
  if (src == nullptr) {
    dst[0] = '\0';
    return;
  }
  std::strncpy(dst, src, dstSize - 1U);
  dst[dstSize - 1U] = '\0';
}

unsigned long computeStepIntervalUs(float speed) {
  if (speed <= 0.0f) {
    return 0UL;
  }
  const float rawUs = 1000000.0f / speed;
  if (rawUs < static_cast<float>(MIN_STEP_INTERVAL_US)) {
    return MIN_STEP_INTERVAL_US;
  }
  if (rawUs > static_cast<float>(MAX_STEP_INTERVAL_US)) {
    return MAX_STEP_INTERVAL_US;
  }
  return static_cast<unsigned long>(rawUs);
}

} // namespace

MotorController::MotorController()
    : config_{},
      physicalEnabled_(MOTOR_PHYSICAL_ENABLED != 0),
      running_(false),
      continuousMode_(false),
      directionSign_(1),
      currentStepIndex_(0),
      remainingSteps_(0),
      lastStepMicros_(0),
      stepIntervalMicros_(4000UL),
      lastStopCommandId_{} {
  config_.configured = false;
  config_.opId = 0;
  config_.configVersion = 0;
  config_.stepsPerRevolution = MOTOR_REFERENCE_STEPS_PER_REV;
  config_.microsteps = 1;
  config_.speed = 0.0f;
  config_.acceleration = 0.0f;
  safeCopy(config_.direction, sizeof(config_.direction), "HORARIO");
  config_.lastCommandId[0] = '\0';
}

void MotorController::begin() {
  pinMode(MOTOR_IN1_PIN, OUTPUT);
  pinMode(MOTOR_IN2_PIN, OUTPUT);
  pinMode(MOTOR_IN3_PIN, OUTPUT);
  pinMode(MOTOR_IN4_PIN, OUTPUT);
  deenergizeCoils();

  Serial.print("[MOTOR] Driver ULN2003 inicializado nos GPIOs ");
  Serial.print(MOTOR_IN1_PIN);
  Serial.print(", ");
  Serial.print(MOTOR_IN2_PIN);
  Serial.print(", ");
  Serial.print(MOTOR_IN3_PIN);
  Serial.print(", ");
  Serial.print(MOTOR_IN4_PIN);
  Serial.println(physicalEnabled_
                     ? " (acionamento fisico HABILITADO)."
                     : " (MODO SEGURO: acionamento fisico DESABILITADO ate validacao em bancada).");
}

void MotorController::deenergizeCoils() {
  digitalWrite(MOTOR_IN1_PIN, LOW);
  digitalWrite(MOTOR_IN2_PIN, LOW);
  digitalWrite(MOTOR_IN3_PIN, LOW);
  digitalWrite(MOTOR_IN4_PIN, LOW);
}

void MotorController::stop(const char* reason) {
  running_ = false;
  continuousMode_ = false;
  remainingSteps_ = 0;
  deenergizeCoils();

  Serial.print("[MOTOR] Motor parado e bobinas desenergizadas");
  if (reason != nullptr && std::strlen(reason) > 0) {
    Serial.print(" (motivo: ");
    Serial.print(reason);
    Serial.print(")");
  }
  Serial.println(".");
}

void MotorController::onCommunicationLost() {
  stop("perda de comunicacao");
}

void MotorController::applyPhase(uint8_t stepIndex) {
  const uint8_t idx = stepIndex & 0x03U;
  digitalWrite(MOTOR_IN1_PIN, STEP_SEQUENCE[idx][0]);
  digitalWrite(MOTOR_IN2_PIN, STEP_SEQUENCE[idx][1]);
  digitalWrite(MOTOR_IN3_PIN, STEP_SEQUENCE[idx][2]);
  digitalWrite(MOTOR_IN4_PIN, STEP_SEQUENCE[idx][3]);
}

void MotorController::loop() {
  if (!physicalEnabled_ || !running_) {
    return;
  }
  if (!continuousMode_ && remainingSteps_ == 0) {
    running_ = false;
    deenergizeCoils();
    return;
  }

  const unsigned long nowUs = micros();
  if (nowUs - lastStepMicros_ < stepIntervalMicros_) {
    return;
  }
  lastStepMicros_ = nowUs;

  if (directionSign_ >= 0) {
    currentStepIndex_ = (currentStepIndex_ + 1U) & 0x03U;
  } else {
    currentStepIndex_ = (currentStepIndex_ + 3U) & 0x03U;
  }

  applyPhase(currentStepIndex_);

  if (!continuousMode_) {
    if (remainingSteps_ > 0) {
      remainingSteps_--;
    }
    if (remainingSteps_ == 0) {
      running_ = false;
      deenergizeCoils();
    }
  }
}

MotorAckResult MotorController::applyConfigJson(
    const JsonDocument& doc,
    const char* expectedDeviceId) {
  MotorAckResult result{};
  result.validRequest = false;
  result.applied = false;
  result.duplicate = false;
  result.configVersion = config_.configVersion;
  safeCopy(result.status, sizeof(result.status), "rejected");

  const char* commandId = doc["command_id"] | "";
  const char* targetDevice = doc["device_id"] | "";
  const int32_t cfgVersion = doc["config_version"] | 0;

  if (std::strlen(commandId) == 0) {
    safeCopy(result.message, sizeof(result.message), "command_id ausente no payload.");
    return result;
  }
  safeCopy(result.commandId, sizeof(result.commandId), commandId);
  result.validRequest = true;

  if (expectedDeviceId != nullptr && std::strlen(targetDevice) > 0 &&
      std::strcmp(targetDevice, expectedDeviceId) != 0) {
    safeCopy(result.message, sizeof(result.message), "Comando destinado a outro device_id.");
    return result;
  }

  // Idempotencia: mesmo command_id ja aplicado nao e reaplicado
  if (config_.configured && std::strcmp(config_.lastCommandId, commandId) == 0) {
    result.applied = true;
    result.duplicate = true;
    result.configVersion = config_.configVersion;
    safeCopy(result.status, sizeof(result.status), "applied");
    safeCopy(result.message, sizeof(result.message), "Comando duplicado ja aplicado anteriormente.");
    return result;
  }

  if (cfgVersion <= 0) {
    safeCopy(result.message, sizeof(result.message), "config_version deve ser inteiro positivo.");
    return result;
  }

  if (config_.configured && cfgVersion < config_.configVersion) {
    safeCopy(result.message, sizeof(result.message),
             "Versao de configuracao obsoleta rejeitada.");
    return result;
  }

  JsonObjectConst params = doc["parameters"].as<JsonObjectConst>();
  if (params.isNull()) {
    safeCopy(result.message, sizeof(result.message), "Objeto parameters ausente.");
    return result;
  }

  const int32_t stepsPerRev = params["steps_per_revolution"] | MOTOR_REFERENCE_STEPS_PER_REV;
  const int32_t microsteps = params["microsteps"] | 1;
  const float speed = params["speed"] | 0.0f;
  const float accel = params["acceleration"] | 0.0f;
  const char* direction = params["direction"] | "HORARIO";

  if (stepsPerRev <= 0 || stepsPerRev > 100000) {
    safeCopy(result.message, sizeof(result.message), "steps_per_revolution fora da faixa valida.");
    return result;
  }
  if (microsteps <= 0 || microsteps > 256) {
    safeCopy(result.message, sizeof(result.message), "microsteps fora da faixa valida.");
    return result;
  }
  if (speed < 0.0f || accel < 0.0f) {
    safeCopy(result.message, sizeof(result.message), "Velocidade ou aceleracao negativa rejeitada.");
    return result;
  }
  if (std::strcmp(direction, "HORARIO") != 0 && std::strcmp(direction, "ANTI_HORARIO") != 0) {
    safeCopy(result.message, sizeof(result.message), "Sentido invalido (use HORARIO ou ANTI_HORARIO).");
    return result;
  }

  // Persiste configuracao validada
  config_.configured = true;
  config_.opId = doc["op_id"] | 0;
  config_.configVersion = cfgVersion;
  config_.stepsPerRevolution = stepsPerRev;
  config_.microsteps = microsteps;
  config_.speed = speed;
  config_.acceleration = accel;
  safeCopy(config_.direction, sizeof(config_.direction), direction);
  safeCopy(config_.lastCommandId, sizeof(config_.lastCommandId), commandId);

  directionSign_ = (std::strcmp(direction, "ANTI_HORARIO") == 0) ? -1 : 1;

  if (physicalEnabled_) {
    if (speed <= 0.0f) {
      stop("velocidade zero na configuracao");
      safeCopy(result.message, sizeof(result.message),
               "Parametros aplicados: velocidade zero, motor parado.");
    } else {
      stepIntervalMicros_ = computeStepIntervalUs(speed);
      continuousMode_ = true;
      remainingSteps_ = 0;
      running_ = true;
      lastStepMicros_ = micros();
      safeCopy(result.message, sizeof(result.message),
               "Parametros aplicados: motor em giro continuo.");
    }
  } else {
    running_ = false;
    continuousMode_ = false;
    remainingSteps_ = 0;
    deenergizeCoils();
    safeCopy(result.message, sizeof(result.message),
             "Parametros validados e armazenados (sem movimento fisico: MOTOR_PHYSICAL_ENABLED=0).");
  }

  result.applied = true;
  result.configVersion = cfgVersion;
  safeCopy(result.status, sizeof(result.status), "applied");

  Serial.print("[MOTOR] Configuracao v");
  Serial.print(config_.configVersion);
  Serial.print(" aplicada (OP ");
  Serial.print(config_.opId);
  Serial.print(", passos/volta=");
  Serial.print(config_.stepsPerRevolution);
  Serial.print(", vel=");
  Serial.print(config_.speed);
  Serial.print(", sentido=");
  Serial.print(config_.direction);
  Serial.println(").");

  return result;
}

MotorAckResult MotorController::applyCommandJson(
    const JsonDocument& doc,
    const char* expectedDeviceId) {
  MotorAckResult result{};
  result.validRequest = false;
  result.applied = false;
  result.duplicate = false;
  result.configVersion = config_.configVersion;
  safeCopy(result.status, sizeof(result.status), "rejected");

  const char* commandId = doc["command_id"] | "";
  const char* targetDevice = doc["device_id"] | "";
  const char* action = doc["command"] | (doc["action"] | "");
  const char* reason = doc["reason"] | "comando remoto";

  if (std::strlen(commandId) == 0) {
    safeCopy(result.message, sizeof(result.message), "command_id ausente no comando.");
    return result;
  }
  safeCopy(result.commandId, sizeof(result.commandId), commandId);
  result.validRequest = true;

  if (expectedDeviceId != nullptr && std::strlen(targetDevice) > 0 &&
      std::strcmp(targetDevice, expectedDeviceId) != 0) {
    safeCopy(result.message, sizeof(result.message), "Comando destinado a outro device_id.");
    return result;
  }

  if (std::strlen(lastStopCommandId_) > 0 &&
      std::strcmp(lastStopCommandId_, commandId) == 0) {
    result.applied = true;
    result.duplicate = true;
    safeCopy(result.status, sizeof(result.status), "applied");
    safeCopy(result.message, sizeof(result.message), "Comando STOP duplicado ja aplicado.");
    return result;
  }

  if (std::strcmp(action, "STOP") == 0) {
    stop(reason);
    safeCopy(lastStopCommandId_, sizeof(lastStopCommandId_), commandId);
    result.applied = true;
    safeCopy(result.status, sizeof(result.status), "applied");
    safeCopy(result.message, sizeof(result.message), "Motor parado via comando STOP.");
    return result;
  }

  safeCopy(result.message, sizeof(result.message), "Acao de comando nao suportada.");
  return result;
}
