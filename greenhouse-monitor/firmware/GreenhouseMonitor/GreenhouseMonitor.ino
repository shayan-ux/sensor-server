#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include <initializer_list>
#include <time.h>

#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif

constexpr int SoilPin = 34, PumpPin = 26, FanPin = 27, AlarmPin = 25;
constexpr int DryRaw = 3000, WetRaw = 1400;
constexpr bool EnableActuators = false;
constexpr uint32_t SampleMs = 5000, PumpPulseMs = 4000, PumpCooldownMs = 60000;
constexpr uint8_t ShtAddress = 0x40;
static_assert(DryRaw != WetRaw, "Soil calibration endpoints must differ");

bool pump = false, fan = false, dry = false, hot = false, pumpRan = false;
uint32_t pumpChangedAt = 0, lastSample = 0;
struct Reading {
  float temperature, humidity, soil;
  bool pump, fan;
};
void sendReading(const Reading &reading);
Reading latest{};
QueueHandle_t telemetryQueue = nullptr;

void queueReading() {
  if (telemetryQueue) xQueueOverwrite(telemetryQueue, &latest);
}

uint8_t checksum(uint8_t msb, uint8_t lsb) {
  uint8_t crc = 0;
  for (uint8_t value : {msb, lsb}) {
    crc ^= value;
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc & 0x80) ? (crc << 1) ^ 0x31 : crc << 1;
    }
  }
  return crc;
}

bool readSht(uint8_t instruction, uint32_t conversionMs, uint16_t &raw) {
  Wire.beginTransmission(ShtAddress);
  Wire.write(instruction);
  if (Wire.endTransmission() != 0) return false;
  delay(conversionMs);
  if (Wire.requestFrom(ShtAddress, static_cast<uint8_t>(3)) != 3) return false;
  uint8_t msb = Wire.read(), lsb = Wire.read(), crc = Wire.read();
  if (checksum(msb, lsb) != crc) return false;
  raw = ((static_cast<uint16_t>(msb) << 8) | lsb) & 0xFFFC;
  return true;
}

void setPump(bool on, uint32_t now) {
  if (pump == on) return;
  pump = on;
  pumpChangedAt = now;
  if (on) pumpRan = true;
  digitalWrite(PumpPin, on ? HIGH : LOW);
}

void expirePump(uint32_t now) {
  if (pump && now - pumpChangedAt >= PumpPulseMs) {
    setPump(false, now);
    latest.pump = false;
    queueReading();
  }
}

void sendReading(const Reading &reading) {
  if (WiFi.status() != WL_CONNECTED || API_KEY[0] == '\0') return;
  char payload[128];
  snprintf(payload, sizeof(payload),
           "{\"temp\":%.1f,\"hum\":%.1f,\"soil\":%.1f,\"pump\":%d,\"fan\":%d}",
           reading.temperature, reading.humidity, reading.soil, reading.pump, reading.fan);
  WiFiClient lan;
  WiFiClientSecure tls;
  HTTPClient request;
  request.setConnectTimeout(1200);
  request.setTimeout(1200);
  const String url(SERVER_URL);
  bool opened = false;
  if (url.startsWith("https://") && TLS_ROOT_CA[0] != '\0') {
    static bool clockStarted = false;
    if (!clockStarted) {
      configTime(0, 0, "pool.ntp.org", "time.nist.gov");
      clockStarted = true;
    }
    if (time(nullptr) < 1700000000) return;
    tls.setCACert(TLS_ROOT_CA);
    tls.setHandshakeTimeout(2);
    opened = request.begin(tls, url);
  } else if (url.startsWith("http://")) {
    opened = request.begin(lan, url);
  }
  if (!opened) return;
  request.addHeader("Content-Type", "application/json");
  request.addHeader("X-API-Key", API_KEY);
  Serial.printf("Telemetry HTTP %d\n", request.POST(String(payload)));
  request.end();
}

void telemetryLoop(void *) {
  Reading reading;
  while (true) {
    if (xQueueReceive(telemetryQueue, &reading, portMAX_DELAY) == pdTRUE) sendReading(reading);
  }
}

void setup() {
  Serial.begin(115200);
  for (int pin : {PumpPin, FanPin, AlarmPin}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  Wire.begin(21, 22);
  Wire.setTimeOut(25);
  analogReadResolution(12);
  analogSetPinAttenuation(SoilPin, ADC_11db);
  if (WIFI_SSID[0] != '\0') {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    telemetryQueue = xQueueCreate(1, sizeof(Reading));
    if (telemetryQueue && xTaskCreate(telemetryLoop, "telemetry", 8192, nullptr, 1, nullptr) != pdPASS) {
      vQueueDelete(telemetryQueue);
      telemetryQueue = nullptr;
    }
  }
  lastSample = millis() - SampleMs;
}

void loop() {
  uint32_t now = millis();
  expirePump(now);
  if (now - lastSample < SampleMs) {
    delay(5);
    return;
  }
  lastSample = now;
  uint16_t rawTemp, rawHumidity;
  uint32_t sum = 0;
  for (int i = 0; i < 8; ++i) sum += analogRead(SoilPin);
  const int rawSoil = sum / 8;
  const bool airOk = readSht(0xF3, 90, rawTemp) && readSht(0xF5, 35, rawHumidity);
  if (!airOk || rawSoil <= 10 || rawSoil >= 4085) {
    setPump(false, millis());
    fan = false;
    digitalWrite(FanPin, LOW);
    digitalWrite(AlarmPin, HIGH);
    Serial.println("Sensor fault: outputs disabled");
    return;
  }
  const float temperature = -46.85f + 175.72f * rawTemp / 65536.0f;
  const float humidity = constrain(-6.0f + 125.0f * rawHumidity / 65536.0f, 0.0f, 100.0f);
  const float soil = constrain(100.0f * (rawSoil - DryRaw) / (WetRaw - DryRaw), 0.0f, 100.0f);
  dry = dry ? soil < 40 : soil <= 30;
  hot = hot ? temperature > 30 : temperature >= 32;
  digitalWrite(AlarmPin, dry || hot ? HIGH : LOW);
  fan = EnableActuators && hot;
  digitalWrite(FanPin, fan ? HIGH : LOW);
  now = millis();
  if (!dry && pump) setPump(false, now);
  if (EnableActuators && dry && !pump && (!pumpRan || now - pumpChangedAt >= PumpCooldownMs)) {
    setPump(true, now);
  }
  Serial.printf("Air %.1f C, RH %.1f%%, soil %.1f%% (ADC %d), alarm %d\n",
                temperature, humidity, soil, rawSoil, dry || hot);
  latest = {temperature, humidity, soil, pump, fan};
  queueReading();
}
