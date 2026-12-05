#include <Servo.h>
#include "config.h"

struct DebouncedInput {
  uint8_t pin;
  bool activeLow;
  bool lastRaw;
  bool stable;
  unsigned long changedAt;

  void begin(uint8_t inputPin, bool lowActive) {
    pin = inputPin;
    activeLow = lowActive;
    pinMode(pin, INPUT_PULLUP);
    lastRaw = readRaw();
    stable = lastRaw;
    changedAt = millis();
  }

  bool readRaw() {
    int value = digitalRead(pin);
    return activeLow ? value == LOW : value == HIGH;
  }

  bool update(unsigned long now) {
    bool raw = readRaw();
    if (raw != lastRaw) {
      lastRaw = raw;
      changedAt = now;
    }
    if ((now - changedAt) >= INPUT_DEBOUNCE_MS && stable != raw) {
      stable = raw;
      return true;
    }
    return false;
  }

  bool active() const {
    return stable;
  }
};

Servo rejectServo;
DebouncedInput entrySensor;
DebouncedInput rejectSensor;
DebouncedInput estopInput;

int conveyorSpeed = 0;
int servoAngle = SERVO_NEUTRAL_ANGLE;
bool estopActive = false;
unsigned long lastStatusAt = 0;

enum RejectState { REJECT_IDLE, REJECT_EXTEND, REJECT_HOLD, REJECT_RETRACT };
RejectState rejectState = REJECT_IDLE;
unsigned long rejectStateSince = 0;

char commandBuffer[80];
uint8_t commandIndex = 0;

void sendEvent(const char *name, bool active) {
  Serial.print("EVT ");
  Serial.print(name);
  Serial.print(" ");
  Serial.println(active ? 1 : 0);
}

void replyOk(int sequence, const char *extra) {
  if (sequence <= 0) {
    Serial.print("OK");
    if (extra && extra[0]) {
      Serial.print(" ");
      Serial.print(extra);
    }
    Serial.println();
    return;
  }
  Serial.print("OK ");
  Serial.print(sequence);
  if (extra && extra[0]) {
    Serial.print(" ");
    Serial.print(extra);
  }
  Serial.println();
}

void replyError(int sequence, const char *code) {
  if (sequence <= 0) {
    Serial.print("ERR ");
    Serial.println(code);
    return;
  }
  Serial.print("ERR ");
  Serial.print(sequence);
  Serial.print(" ");
  Serial.println(code);
}

void applyMotor(int speed) {
  if (estopActive) {
    speed = 0;
  }
  speed = constrain(speed, -255, 255);
  if (speed == 0) {
    analogWrite(PIN_MOTOR_PWM, 0);
#if MOTOR_BRAKE_ON_STOP
    digitalWrite(PIN_MOTOR_IN1, HIGH);
    digitalWrite(PIN_MOTOR_IN2, HIGH);
#else
    digitalWrite(PIN_MOTOR_IN1, LOW);
    digitalWrite(PIN_MOTOR_IN2, LOW);
#endif
  } else {
    digitalWrite(PIN_MOTOR_IN1, speed > 0 ? HIGH : LOW);
    digitalWrite(PIN_MOTOR_IN2, speed < 0 ? HIGH : LOW);
    analogWrite(PIN_MOTOR_PWM, abs(speed));
  }
  conveyorSpeed = speed;
}

void setServoNeutral() {
  servoAngle = SERVO_NEUTRAL_ANGLE;
  rejectServo.write(servoAngle);
}

void forceServoNeutral() {
  if (rejectState != REJECT_IDLE) {
    rejectState = REJECT_IDLE;
    sendEvent("SERVO", false);
  }
  setServoNeutral();
}

bool startReject() {
  if (estopActive || rejectState != REJECT_IDLE) {
    return false;
  }
  rejectState = REJECT_EXTEND;
  rejectStateSince = millis();
  servoAngle = SERVO_REJECT_ANGLE;
  rejectServo.write(servoAngle);
  sendEvent("SERVO", true);
  return true;
}

void updateReject(unsigned long now) {
  if (estopActive) {
    forceServoNeutral();
    return;
  }
  unsigned long elapsed = now - rejectStateSince;
  if (rejectState == REJECT_EXTEND && elapsed >= SERVO_MOVE_MS) {
    rejectState = REJECT_HOLD;
    rejectStateSince = now;
  } else if (rejectState == REJECT_HOLD && elapsed >= SERVO_HOLD_MS) {
    setServoNeutral();
    rejectState = REJECT_RETRACT;
    rejectStateSince = now;
  } else if (rejectState == REJECT_RETRACT && elapsed >= SERVO_MOVE_MS) {
    rejectState = REJECT_IDLE;
    sendEvent("SERVO", false);
  }
}

void updateInputs(unsigned long now) {
  if (entrySensor.update(now)) {
    sendEvent("SENSOR ENTRY", entrySensor.active());
  }
  if (rejectSensor.update(now)) {
    sendEvent("SENSOR REJECT", rejectSensor.active());
  }
  if (estopInput.update(now)) {
    estopActive = estopInput.active();
    sendEvent("ESTOP", estopActive);
    if (estopActive) {
      applyMotor(0);
      forceServoNeutral();
    }
  }
}

void sendStatus() {
  char buffer[128];
  snprintf(buffer, sizeof(buffer),
           "STATUS ESTOP:%d ENTRY:%d REJECT:%d MOTOR:%d SERVO:%d BUSY:%d UPTIME:%lu FW:%s",
           estopActive ? 1 : 0,
           entrySensor.active() ? 1 : 0,
           rejectSensor.active() ? 1 : 0,
           conveyorSpeed,
           servoAngle,
           rejectState == REJECT_IDLE ? 0 : 1,
           millis(),
           FIRMWARE_VERSION);
  Serial.print("STATE ");
  Serial.println(buffer);
}

void parseCommand(char *line) {
  char *command = strtok(line, " ");
  char *sequenceToken = strtok(NULL, " ");
  int sequence = sequenceToken ? atoi(sequenceToken) : 0;
  char buffer[64];

  if (command == NULL) {
    return;
  }
  if (strcmp(command, "PING") == 0) {
    replyOk(sequence, "PONG");
    return;
  }
  if (strcmp(command, "STATUS") == 0) {
    char status[128];
    snprintf(status, sizeof(status),
             "STATUS ESTOP:%d ENTRY:%d REJECT:%d MOTOR:%d SERVO:%d BUSY:%d UPTIME:%lu FW:%s",
             estopActive ? 1 : 0,
             entrySensor.active() ? 1 : 0,
             rejectSensor.active() ? 1 : 0,
             conveyorSpeed,
             servoAngle,
             rejectState == REJECT_IDLE ? 0 : 1,
             millis(),
             FIRMWARE_VERSION);
    replyOk(sequence, status);
    return;
  }
  if (estopActive && strcmp(command, "CLEAR_ESTOP") != 0) {
    replyError(sequence, "ESTOP_ACTIVE");
    return;
  }
  if (strcmp(command, "SET_CONVEYOR") == 0) {
    char *speedToken = strtok(NULL, " ");
    if (speedToken == NULL) {
      replyError(sequence, "MISSING_SPEED");
      return;
    }
    int speed = constrain(atoi(speedToken), -255, 255);
    applyMotor(speed);
    snprintf(buffer, sizeof(buffer), "CONVEYOR:%d", conveyorSpeed);
    replyOk(sequence, buffer);
    return;
  }
  if (strcmp(command, "STOP") == 0) {
    applyMotor(0);
    replyOk(sequence, "STOPPED");
    return;
  }
  if (strcmp(command, "REJECT") == 0) {
    if (rejectState != REJECT_IDLE) {
      replyError(sequence, "REJECT_BUSY");
      return;
    }
    if (!startReject()) {
      replyError(sequence, "REJECT_UNAVAILABLE");
      return;
    }
    replyOk(sequence, "REJECT_ACCEPTED");
    return;
  }
  if (strcmp(command, "SERVO") == 0) {
    char *angleToken = strtok(NULL, " ");
    if (angleToken == NULL) {
      replyError(sequence, "MISSING_ANGLE");
      return;
    }
    if (rejectState != REJECT_IDLE) {
      replyError(sequence, "REJECT_BUSY");
      return;
    }
    int angle = constrain(atoi(angleToken), 0, 180);
    servoAngle = angle;
    rejectServo.write(servoAngle);
    snprintf(buffer, sizeof(buffer), "SERVO:%d", servoAngle);
    replyOk(sequence, buffer);
    return;
  }
  if (strcmp(command, "CLEAR_ESTOP") == 0) {
    if (estopActive) {
      replyError(sequence, "ESTOP_STILL_ACTIVE");
      return;
    }
    replyOk(sequence, "ESTOP_CLEARED");
    return;
  }
  replyError(sequence, "UNKNOWN_COMMAND");
}

void handleSerial() {
  while (Serial.available()) {
    char character = (char)Serial.read();
    if (character == '\n') {
      commandBuffer[commandIndex] = '\0';
      parseCommand(commandBuffer);
      commandIndex = 0;
    } else if (character != '\r' && commandIndex < sizeof(commandBuffer) - 1) {
      commandBuffer[commandIndex++] = character;
    }
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  pinMode(PIN_MOTOR_PWM, OUTPUT);
  pinMode(PIN_MOTOR_IN1, OUTPUT);
  pinMode(PIN_MOTOR_IN2, OUTPUT);
  entrySensor.begin(PIN_ENTRY_SENSOR, SENSOR_ACTIVE_LOW == 1);
  rejectSensor.begin(PIN_REJECT_SENSOR, SENSOR_ACTIVE_LOW == 1);
  estopInput.begin(PIN_ESTOP_SENSOR, ESTOP_ACTIVE_LOW == 1);
  rejectServo.attach(PIN_SERVO);
  setServoNeutral();
  applyMotor(0);
  sendEvent("READY", true);
}

void loop() {
  unsigned long now = millis();
  handleSerial();
  updateInputs(now);
  updateReject(now);
  if (now - lastStatusAt >= STATUS_INTERVAL_MS) {
    sendStatus();
    lastStatusAt = now;
  }
}
