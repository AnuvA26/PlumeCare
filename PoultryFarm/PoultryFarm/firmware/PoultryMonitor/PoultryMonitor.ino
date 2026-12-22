#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <time.h>
#include <esp_system.h>
#include "config.h"

// Backward-compatible defaults for config.h files created before the TCP probe
// was added. Keep SERVER_HOST in sync with SERVER_URL if your PC IP changes.
#ifndef SERVER_HOST
#define SERVER_HOST "192.168.0.243"
#endif
#ifndef SERVER_PORT
#define SERVER_PORT 8000
#endif

// Poultry Farm Monitor — ESP32-S3-CAM
// SD card support intentionally removed. Data is sent directly to Django over Wi-Fi.

DHT dht1(DHT1_PIN, DHT22);
DHT dht2(DHT2_PIN, DHT22);
HardwareSerial gsm(1);

float t1 = NAN, h1 = NAN, t2 = NAN, h2 = NAN;
int mq1 = 0, mq2 = 0, ldr1 = 0, ldr2 = 0;
bool valid1 = false, valid2 = false, sampled = false;
bool relayState[2] = {false, false};
bool wifiStarted = false, announcedConnected = false, ntpStarted = false;
bool serverHealthKnown = false;

unsigned long lastWifiAttempt = 0;
unsigned long lastSensorRead = 0;
unsigned long lastTelemetry = 0;
unsigned long lastCommandPollAttempt = 0;
unsigned long lastCommandPollSuccess = 0;
unsigned long lastHealthCheck = 0;
unsigned long lastSMSUpload = 0;
unsigned long lastAlert = 0;
bool alertSentBefore = false;

const unsigned long SENSOR_READ_INTERVAL_MS = 2000;
const unsigned long TELEMETRY_INTERVAL_MS = 3000;
const unsigned long COMMAND_POLL_INTERVAL_MS = 2000;
const unsigned long HEALTH_CHECK_INTERVAL_MS = 15000;
const unsigned long WIFI_RETRY_INTERVAL_MS = 15000;
const unsigned long SMS_UPLOAD_INTERVAL_MS = 3000;

uint32_t bootId = 0;
uint32_t eventCount = 0;

struct SmsEvent {
  String id;
  String message;
  String status;
  String stamp;
};

SmsEvent smsQueue[12];
unsigned int smsHead = 0;
unsigned int smsCount = 0;

String gsmBuffer;
String activeMessage, activeStamp, activeId;

enum GsmState { GSM_IDLE, GSM_AT, GSM_TEXT, GSM_PROMPT, GSM_RESULT };
GsmState gsmState = GSM_IDLE;
unsigned long gsmStart = 0;

String timestampNow() {
  time_t now = time(nullptr);
  if (now < 1700000000) return "";
  struct tm tmInfo;
  localtime_r(&now, &tmInfo);
  char buffer[26];
  strftime(buffer, sizeof(buffer), "%Y-%m-%dT%H:%M:%S", &tmInfo);
  return String(buffer) + "+06:00";
}

void putTimestamp(JsonDocument &doc, const String &stamp) {
  if (stamp.length()) doc["timestamp"] = stamp;
  else doc["timestamp"] = nullptr;
}

void setRelay(int channel, bool on) {
  if (!RELAYS_ENABLED || channel < 1 || channel > 2) return;
  const int pin = channel == 1 ? RELAY1_PIN : RELAY2_PIN;
  const uint8_t level = (on == RELAY_ACTIVE_LOW) ? LOW : HIGH;
  digitalWrite(pin, level);
  relayState[channel - 1] = on;
}

void initializeRelays() {
  if (!RELAYS_ENABLED) {
    Serial.println("Relay control disabled in config.h");
    return;
  }
  // Set the inactive level before enabling the output to reduce startup glitches.
  digitalWrite(RELAY1_PIN, RELAY_ACTIVE_LOW ? HIGH : LOW);
  digitalWrite(RELAY2_PIN, RELAY_ACTIVE_LOW ? HIGH : LOW);
  pinMode(RELAY1_PIN, OUTPUT);
  pinMode(RELAY2_PIN, OUTPUT);
  setRelay(1, false);
  setRelay(2, false);
}

void readSensors() {
  // Always replace readings; never reuse a previous valid DHT value after a failed read.
  const float newT1 = dht1.readTemperature();
  const float newH1 = dht1.readHumidity();
  const float newT2 = dht2.readTemperature();
  const float newH2 = dht2.readHumidity();

  valid1 = isfinite(newT1) && isfinite(newH1) &&
           newT1 >= -40.0f && newT1 <= 80.0f &&
           newH1 >= 0.0f && newH1 <= 100.0f;
  valid2 = isfinite(newT2) && isfinite(newH2) &&
           newT2 >= -40.0f && newT2 <= 80.0f &&
           newH2 >= 0.0f && newH2 <= 100.0f;

  t1 = valid1 ? newT1 : NAN;
  h1 = valid1 ? newH1 : NAN;
  t2 = valid2 ? newT2 : NAN;
  h2 = valid2 ? newH2 : NAN;

  mq1 = analogRead(MQ1_PIN);
  mq2 = analogRead(MQ2_PIN);
  ldr1 = analogRead(LDR1_PIN);
  ldr2 = analogRead(LDR2_PIN);
  sampled = true;
}

void startWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  wifiStarted = true;
  lastWifiAttempt = millis();
  Serial.printf("Connecting to Wi-Fi SSID: %s\n", WIFI_SSID);
}

void maintainWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!announcedConnected) {
      announcedConnected = true;
      Serial.println("\nWi-Fi connected.");
      Serial.print("ESP IP: "); Serial.println(WiFi.localIP());
      Serial.print("Gateway: "); Serial.println(WiFi.gatewayIP());
      Serial.print("Subnet: "); Serial.println(WiFi.subnetMask());
      Serial.print("RSSI: "); Serial.print(WiFi.RSSI()); Serial.println(" dBm");
      Serial.print("Django URL: "); Serial.println(SERVER_URL);
      Serial.printf("Django TCP target: %s:%d\n", SERVER_HOST, (int)SERVER_PORT);
      if (!ntpStarted) {
        configTime(6 * 3600, 0, "pool.ntp.org", "time.google.com", "time.nist.gov");
        ntpStarted = true;
      }
      // Run the first TCP/HTTP health probe immediately after Wi-Fi connects.
      lastHealthCheck = millis() - HEALTH_CHECK_INTERVAL_MS;
    }
    return;
  }

  if (announcedConnected) {
    announcedConnected = false;
    serverHealthKnown = false;
    Serial.printf("Wi-Fi disconnected (status=%d)\n", (int)WiFi.status());
  }

  if (!wifiStarted) {
    startWiFi();
  } else if (millis() - lastWifiAttempt >= WIFI_RETRY_INTERVAL_MS) {
    lastWifiAttempt = millis();
    Serial.println("Retrying Wi-Fi connection...");
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
}

bool tcpProbeServer() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("TCP probe skipped: ESP32 is not connected to Wi-Fi.");
    return false;
  }

  IPAddress serverIp;
  if (!serverIp.fromString(SERVER_HOST)) {
    Serial.printf("Invalid SERVER_HOST in config.h: %s\n", SERVER_HOST);
    return false;
  }

  WiFiClient probe;
  Serial.printf("Testing TCP connection to %s:%u ...\n", SERVER_HOST, SERVER_PORT);
  const bool connected = probe.connect(serverIp, SERVER_PORT, 3000);
  if (connected) {
    Serial.println("TCP connection successful. Django port is reachable.");
    probe.stop();
    return true;
  }

  Serial.printf(
    "TCP CONNECTION FAILED to %s:%d. Check Django bind address, Windows Firewall, "
    "PC IP address, and router/AP client isolation.\n",
    SERVER_HOST, (int)SERVER_PORT
  );
  probe.stop();
  return false;
}

int httpRequest(
  const char *method,
  const char *path,
  JsonDocument *body,
  String &response,
  bool useDeviceKey = true
) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.printf("HTTP skipped: Wi-Fi disconnected (status=%d)\n", (int)WiFi.status());
    return -1001;
  }

  if (useDeviceKey &&
      (strlen(DEVICE_KEY) < 20 || String(DEVICE_KEY) == "PASTE_DEVICE_KEY_HERE")) {
    Serial.println("HTTP skipped: DEVICE_KEY missing; register device in Django and paste its key.");
    return -1002;
  }

  WiFiClient client;
  HTTPClient http;
  const String url = String(SERVER_URL) + path;

  if (!http.begin(client, url)) {
    Serial.printf("HTTPClient could not initialize URL: %s\n", url.c_str());
    return -1003;
  }

  http.setConnectTimeout(4000);
  http.setTimeout(4000);
  http.setReuse(false);
  http.addHeader("Accept", "application/json");

  if (useDeviceKey) {
    http.addHeader("X-Device-Key", DEVICE_KEY);
  }

  int code = -1004;
  if (strcmp(method, "POST") == 0) {
    if (body == nullptr) {
      http.end();
      Serial.println("HTTP request configuration error: POST body is null.");
      return -1004;
    }
    String payload;
    serializeJson(*body, payload);
    http.addHeader("Content-Type", "application/json");
    code = http.POST(payload);
  } else {
    code = http.GET();
  }

  if (code >= 200 && code < 300) {
    response = http.getString();
    Serial.printf("%s %s -> HTTP %d\n", method, path, code);
  } else if (code < 0) {
    serverHealthKnown = false;
    const String description = http.errorToString(code);
    Serial.printf(
      "%s %s -> transport error %d (%s)\n",
      method, path, code, description.c_str()
    );
    if (code == HTTPC_ERROR_CONNECTION_REFUSED) {
      Serial.println(
        "Connection refused: verify Django is running on 0.0.0.0:8000 "
        "and Windows Firewall allows inbound TCP 8000."
      );
    }
  } else {
    response = http.getString();
    Serial.printf("%s %s -> HTTP %d; response: %s\n",
                  method, path, code, response.c_str());
    if (code == 401) Serial.println("Device key rejected. Regenerate/copy the key from your Django dashboard.");
    if (code == 404) Serial.println("Endpoint not found. Update Django project and firmware together.");
    if (code >= 500) Serial.println("Django server error. Inspect the server traceback.");
  }

  http.end();
  return code;
}

bool postJson(const char *path, JsonDocument &doc) {
  String response;
  const int code = httpRequest("POST", path, &doc, response, true);
  return code >= 200 && code < 300;
}

void checkServerHealth() {
  if (WiFi.status() != WL_CONNECTED) return;

  const bool tcpOk = tcpProbeServer();
  if (!tcpOk) {
    serverHealthKnown = false;
    return;
  }

  String response;
  const int code = httpRequest("GET", "/api/health/", nullptr, response, false);
  serverHealthKnown = (code == 200);
  if (serverHealthKnown) {
    Serial.println("Django health endpoint: OK");
  }
}

void sendTelemetry() {
  if (!sampled || WiFi.status() != WL_CONNECTED) return;

  JsonDocument doc;
  putTimestamp(doc, timestampNow());
  doc["uptime_ms"] = millis();

  if (valid1) {
    doc["temperature1_c"] = t1;
    doc["humidity1_percent"] = h1;
  } else {
    doc["temperature1_c"] = nullptr;
    doc["humidity1_percent"] = nullptr;
  }

  if (valid2) {
    doc["temperature2_c"] = t2;
    doc["humidity2_percent"] = h2;
  } else {
    doc["temperature2_c"] = nullptr;
    doc["humidity2_percent"] = nullptr;
  }

  doc["dht1_valid"] = valid1;
  doc["dht2_valid"] = valid2;
  doc["mq135_1_raw"] = mq1;
  doc["mq135_2_raw"] = mq2;
  doc["ldr1_raw"] = ldr1;
  doc["ldr2_raw"] = ldr2;
  doc["relay_enabled"] = RELAYS_ENABLED;
  doc["relay1"] = relayState[0];
  doc["relay2"] = relayState[1];

  postJson("/api/telemetry/", doc);
}

void pollRelayCommands() {
  if (!RELAYS_ENABLED || WiFi.status() != WL_CONNECTED) return;

  String response;
  const int code = httpRequest("GET", "/api/device/commands/", nullptr, response, true);
  if (code != 200) return;

  JsonDocument doc;
  const DeserializationError err = deserializeJson(doc, response);
  if (err || !doc["commands"].is<JsonArray>()) {
    Serial.println("Invalid relay-command response JSON.");
    return;
  }

  lastCommandPollSuccess = millis();
  for (JsonObject command : doc["commands"].as<JsonArray>()) {
    const int channel = command["channel"] | 0;
    const bool state = command["state"] | false;
    if (channel < 1 || channel > 2) continue;

    setRelay(channel, state);

    JsonDocument ack;
    ack["id"] = command["id"].as<uint32_t>();
    ack["applied"] = true;
    ack["state"] = relayState[channel - 1];
    postJson("/api/device/ack/", ack);
  }
}

void enqueueSMS(const String &status) {
  if (smsCount >= 12) {
    Serial.println("SMS status queue full; oldest status retained and new status dropped.");
    return;
  }
  const unsigned int index = (smsHead + smsCount) % 12;
  smsQueue[index] = {activeId, activeMessage, status, activeStamp};
  smsCount++;
}

void finishSMS(const char *status) {
  Serial.printf("SIM900 SMS result: %s\n", status);
  enqueueSMS(status);
  gsmState = GSM_IDLE;
  gsmBuffer = "";
}

void gsmCommand(const String &command, GsmState nextState) {
  gsmBuffer = "";
  gsm.println(command);
  gsmState = nextState;
  gsmStart = millis();
}

void startSMS(const String &message) {
  activeMessage = message;
  activeStamp = timestampNow();
  activeId = String(bootId, HEX) + "-" + String(++eventCount);

  if (!GSM_ENABLED || strlen(PHONE_NUMBER) < 7 ||
      String(PHONE_NUMBER) == "+8801XXXXXXXXX") {
    finishSMS("failed");
    Serial.println("SMS not sent: GSM disabled or PHONE_NUMBER not configured.");
    return;
  }

  while (gsm.available()) gsm.read();
  gsmCommand("AT", GSM_AT);
}

void gsmTick() {
  if (gsmState == GSM_IDLE) return;

  while (gsm.available()) {
    const char c = (char)gsm.read();
    gsmBuffer += c;
    if (gsmBuffer.length() > 700) gsmBuffer.remove(0, 350);
  }

  if (gsmBuffer.indexOf("ERROR") >= 0) {
    finishSMS("failed");
    return;
  }

  const bool ok = gsmBuffer.indexOf("\r\nOK\r\n") >= 0;

  switch (gsmState) {
    case GSM_AT:
      if (ok) gsmCommand("AT+CMGF=1", GSM_TEXT);
      break;

    case GSM_TEXT:
      if (ok) {
        const String command = String("AT+CMGS=\"") + PHONE_NUMBER + "\"";
        gsmCommand(command, GSM_PROMPT);
      }
      break;

    case GSM_PROMPT:
      if (gsmBuffer.indexOf('>') >= 0) {
        gsmBuffer = "";
        gsm.print(activeMessage);
        gsm.write((uint8_t)26);
        gsmState = GSM_RESULT;
        gsmStart = millis();
      }
      break;

    case GSM_RESULT:
      if (ok && gsmBuffer.indexOf("+CMGS:") >= 0) {
        finishSMS("submitted");
        return;
      }
      break;

    default:
      break;
  }

  const unsigned long timeout = (gsmState == GSM_RESULT) ? 60000UL : 7000UL;
  if (gsmState != GSM_IDLE && millis() - gsmStart > timeout) {
    if (gsmState == GSM_PROMPT) gsm.write((uint8_t)27);
    finishSMS(gsmState == GSM_RESULT ? "unknown" : "failed");
  }
}

void uploadSMSStatus() {
  if (smsCount == 0 || WiFi.status() != WL_CONNECTED) return;

  SmsEvent &event = smsQueue[smsHead];
  JsonDocument doc;
  doc["event_id"] = event.id;
  doc["message"] = event.message;
  doc["status"] = event.status;
  putTimestamp(doc, event.stamp);

  if (postJson("/api/sms-status/", doc)) {
    smsHead = (smsHead + 1) % 12;
    smsCount--;
  }
}

void checkEnvironmentalAlerts() {
  if (!ALERTS_ENABLED || !sampled) return;

  String reason;
  if (!valid1 || !valid2) reason += "DHT sensor invalid; ";
  if ((valid1 && (t1 < TEMP_MIN || t1 > TEMP_MAX)) ||
      (valid2 && (t2 < TEMP_MIN || t2 > TEMP_MAX))) reason += "Temperature; ";
  if ((valid1 && (h1 < HUM_MIN || h1 > HUM_MAX)) ||
      (valid2 && (h2 < HUM_MIN || h2 > HUM_MAX))) reason += "Humidity; ";
  if (MQ_ALERT_ENABLED && (mq1 > MQ_RAW_MAX || mq2 > MQ_RAW_MAX)) reason += "Gas ADC; ";
  if (LDR_ALERT_ENABLED &&
      (ldr1 < LDR_RAW_MIN || ldr1 > LDR_RAW_MAX ||
       ldr2 < LDR_RAW_MIN || ldr2 > LDR_RAW_MAX)) reason += "Light ADC; ";

  if (!reason.length()) return;
  if (gsmState != GSM_IDLE) return;
  if (alertSentBefore && millis() - lastAlert < ALERT_COOLDOWN_MS) return;

  String message = "Poultry alert: " + reason;
  if (valid1) message += "T1=" + String(t1, 1) + " H1=" + String(h1, 1) + "; ";
  if (valid2) message += "T2=" + String(t2, 1) + " H2=" + String(h2, 1);
  if (message.length() > 155) message = message.substring(0, 155);

  startSMS(message);
  lastAlert = millis();
  alertSentBefore = true;
}


// Detailed Wi-Fi event diagnostics.
void onWiFiEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
  switch (event) {
    case ARDUINO_EVENT_WIFI_STA_START:
      Serial.println("Wi-Fi station started.");
      break;

    case ARDUINO_EVENT_WIFI_STA_CONNECTED:
      Serial.println("Connected to Wi-Fi access point; waiting for DHCP IP...");
      break;

    case ARDUINO_EVENT_WIFI_STA_GOT_IP:
      Serial.println("WIFI CONNECTED SUCCESSFULLY!");
      Serial.print("ESP32 IP: ");
      Serial.println(WiFi.localIP());
      Serial.print("Gateway: ");
      Serial.println(WiFi.gatewayIP());
      Serial.print("Subnet: ");
      Serial.println(WiFi.subnetMask());
      break;

    case ARDUINO_EVENT_WIFI_STA_DISCONNECTED: {
      const uint8_t reason = info.wifi_sta_disconnected.reason;
      Serial.printf("WIFI DISCONNECTED! Reason code: %u\n", reason);

      switch (reason) {
        case 201:
          Serial.println("Reason 201: Access point not found. Check SSID and 2.4 GHz Wi-Fi.");
          break;
        case 202:
          Serial.println("Reason 202: Authentication failed. Recheck Wi-Fi password/security.");
          break;
        case 15:
          Serial.println("Reason 15: 4-way handshake timeout. Check password and WPA settings.");
          break;
        case 8:
          Serial.println("Reason 8: AP disconnected the station.");
          break;
        case 200:
          Serial.println("Reason 200: Beacon timeout. Check Wi-Fi signal/interference.");
          break;
        default:
          Serial.println("Check 2.4 GHz Wi-Fi, WPA2 settings, signal and MAC filtering.");
          break;
      }
      break;
    }

    default:
      break;
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);
  WiFi.onEvent(onWiFiEvent); // Register before WiFi.begin()
  bootId = esp_random();

  initializeRelays();

  if (GSM_ENABLED) {
    gsm.begin(9600, SERIAL_8N1, GSM_RX_PIN, GSM_TX_PIN);
    Serial.printf("SIM900 UART started: ESP RX=%d, ESP TX=%d\n", GSM_RX_PIN, GSM_TX_PIN);
  } else {
    Serial.println("SIM900 disabled in config.h");
  }

  dht1.begin();
  dht2.begin();
  analogReadResolution(12);
  pinMode(MQ1_PIN, INPUT);
  pinMode(MQ2_PIN, INPUT);
  pinMode(LDR1_PIN, INPUT);
  pinMode(LDR2_PIN, INPUT);

  Serial.println();
  Serial.println("======================================");
  Serial.println("POULTRY FARM MONITOR — NO SD CARD");
  Serial.println("======================================");
  Serial.printf("Django endpoint: %s\n", SERVER_URL);
  Serial.printf("Device key configured: %s\n",
                (strlen(DEVICE_KEY) >= 20 &&
                 String(DEVICE_KEY) != "PASTE_DEVICE_KEY_HERE") ? "YES" : "NO");
  Serial.println("Sensor read interval: 2000 ms");
  Serial.println("Telemetry interval: 3000 ms");
  startWiFi();
}

void loop() {
  const unsigned long now = millis();

  maintainWiFi();
  gsmTick();

  if (now - lastSensorRead >= SENSOR_READ_INTERVAL_MS) {
    lastSensorRead = now;
    readSensors();
    checkEnvironmentalAlerts();
  }

  if (WiFi.status() == WL_CONNECTED) {
    if (now - lastHealthCheck >= HEALTH_CHECK_INTERVAL_MS) {
      lastHealthCheck = now;
      checkServerHealth();
    }

    // Do not spam failed POST requests while the Django host is unreachable.
    // Telemetry/commands/SMS status resume after /api/health/ returns HTTP 200.
    if (serverHealthKnown) {
      if (now - lastTelemetry >= TELEMETRY_INTERVAL_MS) {
        lastTelemetry = now;
        sendTelemetry();
      }

      if (now - lastCommandPollAttempt >= COMMAND_POLL_INTERVAL_MS) {
        lastCommandPollAttempt = now;
        pollRelayCommands();
      }

      if (now - lastSMSUpload >= SMS_UPLOAD_INTERVAL_MS) {
        lastSMSUpload = now;
        uploadSMSStatus();
      }
    }
  }

  if (RELAYS_ENABLED && lastCommandPollSuccess > 0 &&
      now - lastCommandPollSuccess > RELAY_TIMEOUT_MS) {
    setRelay(1, false);
    setRelay(2, false);
  }

  gsmTick();
  delay(10);
}
