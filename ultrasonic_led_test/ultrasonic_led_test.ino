// Standalone left/right wiring test for the classic ESP32 DevKit.
// Keep each HC-SR04 ECHO connected through its own voltage divider.
constexpr int TRIG_PINS[] = {25, 26};  // Left, right
constexpr int ECHO_PINS[] = {34, 35};  // Left, right
constexpr int LED_PINS[] = {18, 19};   // Left, right (active HIGH)
constexpr float LIMIT_CM = 30.0f;
constexpr unsigned long PING_MS = 65;

float distances[] = {-1.0f, -1.0f};
bool detected[] = {false, false};
int nextSensor = 0;
unsigned long lastPing = 0;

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

void setup() {
  Serial.begin(115200);
  for (int sensor = 0; sensor < 2; ++sensor) {
    pinMode(TRIG_PINS[sensor], OUTPUT);
    pinMode(ECHO_PINS[sensor], INPUT);
    pinMode(LED_PINS[sensor], OUTPUT);
    digitalWrite(TRIG_PINS[sensor], LOW);
    digitalWrite(LED_PINS[sensor], LOW);
  }
  Serial.println("Ultrasonic LED test | Left LED GPIO18 | Right LED GPIO19 | -1.0 cm = no echo");
}

void loop() {
  const unsigned long now = millis();
  if (now - lastPing < PING_MS) {
    return;
  }
  lastPing = now;

  // Ping one sensor at a time to reduce crosstalk.
  const int sensor = nextSensor;
  distances[sensor] = measure(sensor);
  detected[sensor] = distances[sensor] >= 2.0f && distances[sensor] <= LIMIT_CM;
  digitalWrite(LED_PINS[sensor], detected[sensor] ? HIGH : LOW);
  nextSensor = 1 - sensor;

  if (nextSensor == 0) {
    Serial.printf("LEFT %.1f cm LED=%s | RIGHT %.1f cm LED=%s\n",
                  distances[0], detected[0] ? "ON" : "OFF",
                  distances[1], detected[1] ? "ON" : "OFF");
  }
}
