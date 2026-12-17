// Classic ESP32 DevKit with two HC-SR04 sensors and USB serial.
constexpr int TRIG_PINS[] = {25, 26};  // Left, right
constexpr int ECHO_PINS[] = {34, 35};  // Left, right through separate voltage dividers
constexpr int LED_PINS[] = {18, 19};   // Left, right, active HIGH
constexpr unsigned long LED_OFF_DELAY_MS = 500;  // Time to hold a confirmed LED after detection is lost.
constexpr unsigned long LED_FADE_MS = 500;  // Fade to off after the hold. Set to 0 to skip fading.
constexpr int LED_FULL_BRIGHTNESS = 255;
constexpr float LIMIT_CM = 30.0f;
constexpr unsigned long PING_MS = 65;
constexpr unsigned long REQUEST_MS = 400;
constexpr unsigned long TIMEOUT_MS = 2500;
constexpr unsigned long FIRST_INFERENCE_TIMEOUT_MS = 8000;

// Both active buzzers share this MOSFET driver input.
constexpr int BUZZER_PIN = 23;
constexpr int BUZZER_ACTIVE_LEVEL = HIGH;
constexpr int BUZZER_IDLE_LEVEL = BUZZER_ACTIVE_LEVEL == HIGH ? LOW : HIGH;
constexpr bool BUZZER_ENABLED_AT_STARTUP = true;
constexpr unsigned long BUZZER_BEEP_MS = 90;
constexpr unsigned long BUZZER_GAP_MS = 110;
constexpr unsigned long BUZZER_PAUSE_MS = 710;
static_assert(BUZZER_BEEP_MS > 0, "Buzzer pulses need a positive duration.");

// Temporary PIR motion reporting. Set to false to disable and re-upload.
constexpr bool ENABLE_PIR_MOTION = true;
constexpr int PIR_PINS[] = {32, 33};  // Left, right
constexpr unsigned long PIR_WARMUP_MS = 60000;

float distances[] = {-1.0f, -1.0f};
bool obstacleInRange[] = {false, false};
bool requestStillValid[] = {false, false};
int nextSensor = 0;
unsigned long lastPing = 0;
unsigned long lastRequest = 0;
unsigned long sequence = 0;
unsigned long responseTimeout = FIRST_INFERENCE_TIMEOUT_MS;
bool hostReady = false;
bool pending = false;
bool pirReady = false;
bool pirWasHigh[] = {false, false};
unsigned long pirStartedAt = 0;

struct PersonLed {
  int brightness;
  bool offPending;
  unsigned long offStartedAt;
};
PersonLed personLeds[2]{};
bool buzzerEnabled = BUZZER_ENABLED_AT_STARTUP;
bool buzzerPatternRunning = false;
bool buzzerSounding = false;
unsigned long buzzerCycleStartedAt = 0;

char line[96];
size_t used = 0;
bool overflow = false;

float measure(int sensor) {
  const int trigger = TRIG_PINS[sensor];
  digitalWrite(trigger, LOW);
  delayMicroseconds(2);
  digitalWrite(trigger, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigger, LOW);

  const unsigned long echoUs = pulseIn(ECHO_PINS[sensor], HIGH, 25000);
  return echoUs ? echoUs * 0.0343f / 2.0f : -1.0f;
}

void reportPirMotion(unsigned long now) {
  if (!pirReady && now - pirStartedAt < PIR_WARMUP_MS) {
    return;
  }

  for (int side = 0; side < 2; ++side) {
    const bool high = digitalRead(PIR_PINS[side]) == HIGH;
    // Take the first settled reading as a baseline, then report rising edges.
    if (pirReady && high && !pirWasHigh[side]) {
      Serial.println(side == 0 ? "MOTION,LEFT" : "MOTION,RIGHT");
    }
    pirWasHigh[side] = high;
  }
  pirReady = true;
}

bool isClassification(const char* state) {
  return strcmp(state, "PERSON") == 0 || strcmp(state, "NO_PERSON") == 0 ||
         strcmp(state, "NOT_CHECKED") == 0 || strcmp(state, "UNKNOWN") == 0;
}

void setPersonLedBrightness(int side, int brightness) {
  PersonLed& led = personLeds[side];
  if (led.brightness != brightness) {
    analogWrite(LED_PINS[side], brightness);
    led.brightness = brightness;
  }
}

void turnOffPersonLed(int side) {
  personLeds[side].offPending = false;
  setPersonLedBrightness(side, 0);
}

void clearPersonLeds() {
  for (int side = 0; side < 2; ++side) {
    turnOffPersonLed(side);
  }
}

void updatePersonLed(int side, bool person, unsigned long now) {
  PersonLed& led = personLeds[side];
  if (person) {
    led.offPending = false;
    setPersonLedBrightness(side, LED_FULL_BRIGHTNESS);
  } else if (led.brightness > 0 && !led.offPending) {
    // Repeated misses must leave the original countdown running.
    led.offPending = true;
    led.offStartedAt = now;
  }
}

void updatePersonLedFades(unsigned long now, unsigned long fadeDuration) {
  for (int side = 0; side < 2; ++side) {
    const PersonLed& led = personLeds[side];
    if (!led.offPending) {
      continue;
    }
    const unsigned long elapsed = now - led.offStartedAt;
    if (elapsed < LED_OFF_DELAY_MS) {
      continue;
    }

    const unsigned long fadeElapsed = elapsed - LED_OFF_DELAY_MS;
    if (fadeElapsed >= fadeDuration) {
      turnOffPersonLed(side);
    } else {
      const unsigned long remaining = fadeDuration - fadeElapsed;
      // Round up so the duty reaches zero only when the fade ends.
      const auto scaled = static_cast<unsigned long long>(remaining) * LED_FULL_BRIGHTNESS;
      const int brightness = static_cast<int>((scaled + fadeDuration - 1) / fadeDuration);
      setPersonLedBrightness(side, brightness);
    }
  }
}

void updateBuzzer(unsigned long now) {
  bool shouldAlert = false;
  if (buzzerEnabled) {
    for (const PersonLed& led : personLeds) {
      // Share the person confirmation and hold. The LED fade is visual only.
      if (led.brightness > 0 && (!led.offPending || now - led.offStartedAt < LED_OFF_DELAY_MS)) {
        shouldAlert = true;
        break;
      }
    }
  }

  bool sound = false;
  if (shouldAlert) {
    if (!buzzerPatternRunning) {
      buzzerCycleStartedAt = now;
    }
    constexpr unsigned long secondBeepStart = BUZZER_BEEP_MS + BUZZER_GAP_MS;
    constexpr unsigned long secondBeepEnd = secondBeepStart + BUZZER_BEEP_MS;
    constexpr unsigned long cycleDuration = secondBeepEnd + BUZZER_PAUSE_MS;
    const unsigned long phase = (now - buzzerCycleStartedAt) % cycleDuration;
    buzzerCycleStartedAt = now - phase;
    sound = phase < BUZZER_BEEP_MS ||
            (phase >= secondBeepStart && phase < secondBeepEnd);
  }
  buzzerPatternRunning = shouldAlert;
  if (sound != buzzerSounding) {
    digitalWrite(BUZZER_PIN, sound ? BUZZER_ACTIVE_LEVEL : BUZZER_IDLE_LEVEL);
    buzzerSounding = sound;
  }
}

void processLine() {
  if (strcmp(line, "READY") == 0) {
    hostReady = true;
    pending = false;
    responseTimeout = FIRST_INFERENCE_TIMEOUT_MS;
    clearPersonLeds();
    Serial.println("ACK");
    return;
  }
  if (strcmp(line, "BUZZER,TOGGLE") == 0) {
    buzzerEnabled = !buzzerEnabled;
    Serial.println(buzzerEnabled ? "STATUS,BUZZER,ENABLED" : "STATUS,BUZZER,MUTED");
    return;
  }

  unsigned long id;
  char left[20];
  char right[20];
  char extra;
  if (pending &&
      sscanf(line, "RESULT,%lu,%19[^,],%19[^,]%c", &id, left, right, &extra) == 3 &&
      id == sequence && isClassification(left) && isClassification(right)) {
    pending = false;
    const char* states[] = {left, right};
    const unsigned long now = millis();
    for (int sensor = 0; sensor < 2; ++sensor) {
      const bool person = strcmp(states[sensor], "PERSON") == 0;
      if (person || strcmp(states[sensor], "NO_PERSON") == 0) {
        // The first successful inference initializes the detector.
        responseTimeout = TIMEOUT_MS;
      }
      if (requestStillValid[sensor]) {
        updatePersonLed(sensor, person, now);
      } else {
        states[sensor] = "NOT_CHECKED";
      }
    }
    Serial.printf("STATUS,%lu,LEFT=%s,RIGHT=%s\n", id, states[0], states[1]);
  }
}

void readSerial() {
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\n') {
      if (!overflow) {
        line[used] = '\0';
        processLine();
      }
      used = 0;
      overflow = false;
    } else if (c != '\r' && !overflow) {
      if (used < sizeof(line) - 1) {
        line[used++] = c;
      } else {
        overflow = true;
      }
    }
  }
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, BUZZER_IDLE_LEVEL);
  Serial.begin(115200);
  for (int sensor = 0; sensor < 2; ++sensor) {
    pinMode(TRIG_PINS[sensor], OUTPUT);
    pinMode(ECHO_PINS[sensor], INPUT);
    pinMode(LED_PINS[sensor], OUTPUT);
    analogWrite(LED_PINS[sensor], 0);
    digitalWrite(TRIG_PINS[sensor], LOW);
  }
  clearPersonLeds();
  if (ENABLE_PIR_MOTION) {
    for (int pin : PIR_PINS) {
      pinMode(pin, INPUT_PULLDOWN);
    }
    pirStartedAt = millis();
  }
  Serial.println("STATUS,BOOT,WAITING");
}

void loop() {
  unsigned long now = millis();
  if (ENABLE_PIR_MOTION) {
    reportPirMotion(now);
  }

  // Alternate the sensors to reduce crosstalk, even while a result is pending.
  if (now - lastPing >= PING_MS) {
    lastPing = now;
    const int sensor = nextSensor;
    const float distance = measure(sensor);
    distances[sensor] = distance;
    obstacleInRange[sensor] = distance >= 2.0f && distance <= LIMIT_CM;
    if (!obstacleInRange[sensor]) {
      // A delayed reply belongs to the earlier encounter, even if another object enters.
      requestStillValid[sensor] = false;
      updatePersonLed(sensor, false, millis());
    }
    nextSensor = 1 - sensor;
  }

  now = millis();
  if (pending && now - lastRequest >= responseTimeout) {
    pending = false;
    clearPersonLeds();
    Serial.println("STATUS,TIMEOUT,UNKNOWN");
  }
  readSerial();
  now = millis();
  updatePersonLedFades(now, LED_FADE_MS);
  updateBuzzer(now);

  if (!hostReady || pending || nextSensor != 0 || now - lastRequest < REQUEST_MS) {
    return;
  }

  const bool left = obstacleInRange[0];
  const bool right = obstacleInRange[1];
  if (left || right) {
    requestStillValid[0] = left;
    requestStillValid[1] = right;
    pending = true;
    lastRequest = now;
    Serial.printf("CHECK,%lu,%d,%d,%.1f,%.1f\n", ++sequence, left, right,
                  distances[0], distances[1]);
  }
}
