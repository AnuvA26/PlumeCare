#pragma once
// Copy this template to config.h and enter your own values.
// Never share config.h or publish your Wi-Fi password/device key.

static const char WIFI_SSID[] = "UAP";
static const char WIFI_PASSWORD[] = "abcelp@uap";

// Your Django computer's current LAN address:
#define SERVER_HOST "192.168.68.165"
#define SERVER_PORT 8000
static const char SERVER_URL[] = "http://192.168.68.165:8000"; 
static const char DEVICE_KEY[] = "B6TTkalRASnWca32KfaiYeF02n8keKzLw-PVWWO20Og";
static const char PHONE_NUMBER[] = "+8801717441551";

// Sensor GPIOs retained from your uploaded ESP32-S3-CAM firmware.
constexpr int DHT1_PIN = 4;
constexpr int DHT2_PIN = 5;
constexpr int MQ1_PIN = 1;
constexpr int MQ2_PIN = 2;
constexpr int LDR1_PIN = 6;
constexpr int LDR2_PIN = 7;

// Provisional hardware pins. Verify your exact ESP32-S3-CAM board schematic.
constexpr int RELAY1_PIN = 8;
constexpr int RELAY2_PIN = 9;
constexpr int GSM_RX_PIN = 17; // ESP32 RX <- SIM900 TX
constexpr int GSM_TX_PIN = 18; // ESP32 TX -> SIM900 RX

// Keep disabled until wiring, power and safe states are verified.
constexpr bool RELAYS_ENABLED = true;
constexpr bool RELAY_ACTIVE_LOW = true;
constexpr bool GSM_ENABLED = true;
constexpr bool ALERTS_ENABLED = true;

// Example bench-test values only; NOT validated poultry safety limits.
constexpr float TEMP_MIN = 20.0f;
constexpr float TEMP_MAX = 32.0f;
constexpr float HUM_MIN = 35.0f;
constexpr float HUM_MAX = 80.0f;
constexpr bool MQ_ALERT_ENABLED = false;
constexpr bool LDR_ALERT_ENABLED = false;
constexpr int MQ_RAW_MAX = 2000;
constexpr int LDR_RAW_MIN = 200;
constexpr int LDR_RAW_MAX = 3900;

constexpr unsigned long ALERT_COOLDOWN_MS = 300000UL;
constexpr unsigned long RELAY_TIMEOUT_MS = 30000UL;
