#ifndef MOTOR_CONTROLLER_H
#define MOTOR_CONTROLLER_H

#include <Arduino.h>
#include <ArduinoJson.h>
#include <stdint.h>

struct MotorConfig {
  bool configured;
  int32_t opId;
  int32_t configVersion;
  int32_t stepsPerRevolution;
  int32_t microsteps;
  float speed;
  float acceleration;
  char direction[16];
  char lastCommandId[64];
};

struct MotorAckResult {
  bool validRequest;
  bool applied;
  bool duplicate;
  int32_t configVersion;
  char commandId[64];
  char status[16];
  char message[160];
};

class MotorController {
 public:
  MotorController();

  void begin();
  void deenergizeCoils();
  void onCommunicationLost();
  void loop();

  MotorAckResult applyConfigJson(const JsonDocument& doc, const char* expectedDeviceId);
  const MotorConfig& currentConfig() const { return config_; }
  bool isPhysicalEnabled() const { return physicalEnabled_; }

 private:
  void applyPhase(uint8_t stepIndex);

  MotorConfig config_;
  bool physicalEnabled_;
  uint8_t currentStepIndex_;
  int32_t remainingSteps_;
  unsigned long lastStepMicros_;
  unsigned long stepIntervalMicros_;
};

#endif // MOTOR_CONTROLLER_H
