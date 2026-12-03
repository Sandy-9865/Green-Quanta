/* Optional ESP32 payload sender example.
 * Configure Wi-Fi and a reachable GreenQuanta host before use.
 * This sketch does not imply that hardware is connected to the demo.
 */
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* API_URL = "http://192.168.1.10:8000/api/v1/sensors/traffic";
const char* SENSOR_ID = "ESP32_NODE_01";
const char* ROAD_ID = "R01";

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) { delay(400); Serial.print("."); }
  Serial.println("\nWi-Fi connected; sample sensor sender ready.");
}

void loop() {
  if (WiFi.status() == WL_CONNECTED) {
    // Replace this deterministic placeholder with a calibrated sensor reading.
    const int vehicleCount = 18;
    const float density = 0.42;
    HTTPClient http;
    http.begin(API_URL);
    http.addHeader("Content-Type", "application/json");
    String timestamp = "2026-12-03T10:30:00Z"; // Replace with a synchronized ISO-8601 UTC clock.
    String payload = "{\"sensor_id\":\"" + String(SENSOR_ID) +
      "\",\"road_id\":\"" + String(ROAD_ID) +
      "\",\"vehicle_count\":" + String(vehicleCount) +
      ",\"density\":" + String(density, 2) +
      ",\"timestamp\":\"" + timestamp + "\"}";
    int response = http.POST(payload);
    Serial.printf("API response: %d\n", response);
    http.end();
  }
  delay(15000);
}
