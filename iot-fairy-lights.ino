#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <ESP8266httpUpdate.h>
#include <LittleFS.h>

#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <NeoPixelBus.h>  // Replacing FastLED with NeoPixelBus

#define MAX_WIFI_WAIT  20
#define DEBUG          0
#define MAX_SUB_TOPICS 20
#define STATUS_TIME    30
#define UPGRADE_ENABLE 1
#define MAX_PATTERNS   20
#define LED_PIN        2
#define MAX_LEDS       300

#define FIRMWARE_VERSION "iot-fairy-lights-1.2.3"
#define CONFIG_FILE      "/config.json"

// WiFi + hub settings are read from /config.json on LittleFS, which is written
// by the iot-base bootstrap's setup portal:
//   { "wifi_ssid": "...", "wifi_password": "...", "api_server": "...", "api_port": 80 }
// Must be built with the same flash layout as iot-base (eesz=1M64, see Makefile).
//
// Optional fallback for devices that were never set up via iot-base: copy
// secrets.h.example to secrets.h (git-ignored). If /config.json is missing,
// those values are used and written to /config.json.
#if __has_include("secrets.h")
#include "secrets.h"
#endif

String wifiSsid     = "";
String wifiPassword = "";
String apiServer    = "";
int    apiPort      = 80;

// these are populated from the config being pulled down from API server
char* mqttBrokerIp;
char* mqttBrokerPort;
char* mqttClientName;
char* mqttBrokerUsername;
char* mqttBrokerPassword;
char* mqttTopicPrefix;

// runtime variables
bool gotMqttDetails = false;
bool mqttLoginNeeded = false;
int mqttSubCount = 0;
char* mqttTopics[MAX_SUB_TOPICS];

// global client defs
WiFiClient wifiClient;
HTTPClient http;
PubSubClient mqttClient(wifiClient);

// NeoPixelBus setup - Using UART1 method on GPIO2 for WS2811/WS2812
// This method uses hardware UART so WiFi interrupts don't cause glitching
// WS2811 uses RGB color order (not GRB like WS2812B)
NeoPixelBus<NeoRgbFeature, NeoEsp8266Uart1Ws2811Method> strip(MAX_LEDS);

// Simple RGB color structure for compatibility
struct CRGB {
  uint8_t r, g, b;

  CRGB() : r(0), g(0), b(0) {}
  CRGB(uint8_t red, uint8_t green, uint8_t blue) : r(red), g(green), b(blue) {}

  // Scale brightness
  void nscale8(uint8_t scale) {
    r = (r * scale) >> 8;
    g = (g * scale) >> 8;
    b = (b * scale) >> 8;
  }
};

// Predefined color constants
const CRGB CRGB_Blue(0, 0, 255);
const CRGB CRGB_Black(0, 0, 0);

// Pattern structure - keeping CRGB for color storage
struct Pattern {
  char* id;           // Pattern identifier
  char* type;         // "static", "fade", "chase", "twinkle", "sparkle", "rainbow", "alternate"
  CRGB* colors;       // Array of colors
  int colorCount;     // Number of colors
  int speed;          // Animation speed (delay in ms)
  int brightness;     // 0-255
  int direction;      // 1 or -1 for reversible animations
  int width;          // For chase effects
  int density;        // For twinkle/sparkle effects (percentage)
  char* mode;         // For alternate pattern: "all" or "segments"
  int segmentSize;    // For alternate pattern segments mode (LEDs per segment)
};

// Pattern storage
Pattern patterns[MAX_PATTERNS];
int patternCount = 0;
int currentPatternIndex = -1;
bool powerState = true;
int globalBrightness = 200;
int activeLedCount = 100;  // default, will be updated from API config

// Animation state variables
unsigned long lastLedUpdate = 0;
unsigned long lastMqttCheck = 0;
unsigned long lastStatusUpdate = 0;
int animationStep = 0;

// Helper function to convert CRGB to RgbColor with brightness scaling
RgbColor toRgbColor(const CRGB& color, uint8_t brightness = 255) {
  if(brightness == 255) {
    return RgbColor(color.r, color.g, color.b);
  } else {
    return RgbColor(
      (color.r * brightness) / 255,
      (color.g * brightness) / 255,
      (color.b * brightness) / 255
    );
  }
}

// Helper function: blend two CRGB colors
CRGB blend(const CRGB& color1, const CRGB& color2, uint8_t amount) {
  uint8_t invAmount = 255 - amount;
  return CRGB(
    ((color1.r * invAmount) + (color2.r * amount)) / 255,
    ((color1.g * invAmount) + (color2.g * amount)) / 255,
    ((color1.b * invAmount) + (color2.b * amount)) / 255
  );
}

// Helper function: HSV to RGB conversion for rainbow
CRGB hsvToRgb(uint8_t h, uint8_t s, uint8_t v) {
  uint8_t region, remainder, p, q, t;

  if (s == 0) {
    return CRGB(v, v, v);
  }

  region = h / 43;
  remainder = (h - (region * 43)) * 6;

  p = (v * (255 - s)) >> 8;
  q = (v * (255 - ((s * remainder) >> 8))) >> 8;
  t = (v * (255 - ((s * (255 - remainder)) >> 8))) >> 8;

  switch (region) {
    case 0: return CRGB(v, t, p);
    case 1: return CRGB(q, v, p);
    case 2: return CRGB(p, v, t);
    case 3: return CRGB(p, q, v);
    case 4: return CRGB(t, p, v);
    default: return CRGB(v, p, q);
  }
}

// these functions write status info to the serial port
// Using const char* instead of String to avoid heap fragmentation from String object creation
void writeDebug(const char* module, const char* message) {
  Serial.print("$DEBUG,");
  Serial.print(module);
  Serial.print(",");
  Serial.println(message);
}

void writeStatus(const char* module, const char* message) {
  Serial.print("$INFO,");
  Serial.print(module);
  Serial.print(",");
  Serial.println(message);
}

void writeError(const char* module, const char* message) {
  Serial.print("$ERROR,");
  Serial.print(module);
  Serial.print(",");
  Serial.println(message);
}

// helper to copy strings
void copyString(char **dest, const char **src) {
  *dest = (char*) malloc((strlen(*src)+1) * sizeof(char));
  strcpy(*dest, *src);
}

// helper to compare string suffix
bool cmpSuffix(char *str, const char *suffix) {
  if (!str || !suffix)
    return false;

  size_t lenstr = strlen(str);
  size_t lensuffix = strlen(suffix);

  if(lensuffix > lenstr)
    return false;

  return strncmp(str + lenstr - lensuffix, suffix, lensuffix) == 0;
}

// helper to parse hex color string to CRGB
CRGB parseColor(const char* hexColor) {
  // expects format "#RRGGBB" or "RRGGBB"
  const char* hex = hexColor;
  if (hex[0] == '#') hex++;

  long number = strtol(hex, NULL, 16);
  uint8_t r = (number >> 16) & 0xFF;
  uint8_t g = (number >> 8) & 0xFF;
  uint8_t b = number & 0xFF;

  return CRGB(r, g, b);
}

// clear all patterns and free memory
void clearPatterns() {
  for(int i = 0; i < patternCount; i++) {
    if(patterns[i].id) free(patterns[i].id);
    if(patterns[i].type) free(patterns[i].type);
    if(patterns[i].colors) free(patterns[i].colors);
    if(patterns[i].mode) free(patterns[i].mode);
  }
  patternCount = 0;
  currentPatternIndex = -1;
}

// find pattern index by ID
int findPatternByID(const char* id) {
  for(int i = 0; i < patternCount; i++) {
    if(strcmp(patterns[i].id, id) == 0) {
      return i;
    }
  }
  return -1;
}

// handle messages from broker
void pubSubCallback(char* topic, byte* payload, unsigned int length) {
  // Static buffer instead of malloc - prevents heap fragmentation from repeated malloc/free cycles
  static char message[512];

  // Bounds check to prevent buffer overflow
  if(length >= sizeof(message)) {
    writeError("mqtt", "message too large");
    return;
  }

  memcpy(message, payload, length);
  message[length] = '\0';  // null terminate the string

  if(DEBUG) {
    writeDebug("topic-in", topic);
    writeDebug("message-in", message);
  }

  // check if it is the pattern/set topic
  if(cmpSuffix(topic, "pattern/set")) {
    writeStatus("pattern", "switching pattern");
    int idx = findPatternByID(message);
    if(idx >= 0) {
      currentPatternIndex = idx;
      animationStep = 0; // reset animation

      // apply per-pattern brightness
      globalBrightness = patterns[idx].brightness;

      if(DEBUG) {
        char msg[100];
        sprintf(msg, "restored: pattern=%s, brightness=%d", message, globalBrightness);
        writeDebug("state", msg);
      }

      writeStatus("pattern", message);

      // publish current pattern (retained for state persistence)
      char pubTopic[100];
      sprintf(pubTopic, "%s/pattern", mqttTopicPrefix);
      publishMessage(pubTopic, message, true);

      // publish brightness change
      sprintf(pubTopic, "%s/brightness", mqttTopicPrefix);
      char brightnessStr[10];
      sprintf(brightnessStr, "%d", globalBrightness);
      publishMessage(pubTopic, brightnessStr, true);
    } else {
      writeError("pattern", "pattern not found");
    }
  }

  // check if it is the brightness/set topic
  if(cmpSuffix(topic, "brightness/set")) {
    int brightness = atoi(message);
    if(brightness >= 0 && brightness <= 255) {
      globalBrightness = brightness;

      if(DEBUG) {
        char msg[50];
        sprintf(msg, "restored: brightness=%d", brightness);
        writeDebug("state", msg);
      }

      writeStatus("brightness", message);

      // publish current brightness (retained for state persistence)
      char pubTopic[100];
      sprintf(pubTopic, "%s/brightness", mqttTopicPrefix);
      publishMessage(pubTopic, message, true);
    } else {
      writeError("brightness", "invalid value");
    }
  }

  // check if it is the power/set topic
  if(cmpSuffix(topic, "power/set")) {
    if(strcmp(message, "on") == 0) {
      powerState = true;
      if(DEBUG) {
        writeDebug("state", "restored: power=on");
      }
      writeStatus("power", "on");
    } else if(strcmp(message, "off") == 0) {
      powerState = false;
      // Clear all LEDs
      for(int i = 0; i < activeLedCount; i++) {
        strip.SetPixelColor(i, RgbColor(0, 0, 0));
      }
      strip.Show();
      if(DEBUG) {
        writeDebug("state", "restored: power=off");
      }
      writeStatus("power", "off");
    }

    // publish current power state (retained for state persistence)
    char pubTopic[100];
    sprintf(pubTopic, "%s/power", mqttTopicPrefix);
    publishMessage(pubTopic, message, true);
  }

  // check if it is the reset topic
  if(cmpSuffix(topic, "reset")) {
    writeStatus("reset", "got a reset request, restarting...");
    ESP.restart();
  }

  // No need to free message - using static buffer now
}

// subscribes to an MQTT topic
bool subscribeToTopic(char* topic) {
  if(!mqttClient.connected()) {
    writeError("mqtt", "can't subscribe if not connected");
    return false;
  }
  if(mqttSubCount == MAX_SUB_TOPICS) {
    writeError("mqtt", "no spare subscriptions");
    return false;
  }

  // Check if already subscribed to this topic (prevent duplicate subscriptions)
  for(int i = 0; i < mqttSubCount; i++) {
    if(mqttTopics[i] != NULL && strcmp(mqttTopics[i], topic) == 0) {
      if(DEBUG) {
        writeDebug("mqtt", "already subscribed to topic");
      }
      return true;  // Already subscribed, no need to add again
    }
  }

  if(_subscribeToTopic(topic)) {
    // save topic in list of topics
    const char* cTopic = (const char*)topic;
    copyString(&mqttTopics[mqttSubCount], &cTopic);
    mqttSubCount++;
    return true;
  }

  // if we got here then we failed
  return false;
}

bool _subscribeToTopic(char* topic) {
  if(mqttClient.subscribe(topic)) {
    char message[100];
    sprintf(message, "subscribed to %s", topic);
    writeStatus("mqtt", message);
    return true;
  } else {
    char message[100];
    sprintf(message, "failed to subscribe to %s", topic);
    writeError("mqtt", message);
    return false;
  }
}

// publish messages to an MQTT topic
bool publishMessage(char* topic, char* message, bool retained) {
  if(WiFi.status() == WL_CONNECTED && mqttClient.connected()) {
    mqttClient.publish(topic, message, retained);
  }
  return false;
}

// init MQTT client
void initMQTTClient() {
  // Connecting to MQTT server
  mqttClient.setServer(mqttBrokerIp, atoi(mqttBrokerPort));
  // default 256-byte packet limit is too small for the status message (publish fails silently)
  mqttClient.setBufferSize(512);
  if(DEBUG) {
    writeDebug("mqtt", mqttBrokerIp);
    writeDebug("mqtt", mqttBrokerPort);
  }
  mqttClient.setCallback(pubSubCallback);
  if(mqttLoginNeeded) {
    writeStatus("mqtt", "attempting to connect with credentials");
    if(mqttClient.connect(mqttClientName, mqttBrokerUsername, mqttBrokerPassword)) {
      writeStatus("mqtt", "connected");
    } else {
      writeError("mqtt", "failed to connect");
    }
  } else {
    writeStatus("mqtt", "attempting to connect without credentials");
    if(mqttClient.connect(mqttClientName)) {
      writeStatus("mqtt", "connected");
    } else {
      writeError("mqtt", "failed to connect");
    }
  }
  // if we get here are are connected then we can subscribe to our list of topics, this is useful for reconnect scenarios
  if(mqttClient.connected()) {
    writeStatus("mqtt", "subscribing to any saved topics...");
    for(int i = 0; i < mqttSubCount; i++) {
      // need to call raw subscription method as we don't want to save this again
      _subscribeToTopic(mqttTopics[i]);
    }
  }
}

// Read WiFi + hub settings from /config.json (see top of file)
bool loadDeviceConfig() {
  if(!LittleFS.begin()) {
    writeError("fs", "failed to mount LittleFS");
    return false;
  }

  File file = LittleFS.open(CONFIG_FILE, "r");
  if(file) {
    JsonDocument doc;
    DeserializationError error = deserializeJson(doc, file);
    file.close();
    if(error) {
      writeError("devcfg", "failed to parse " CONFIG_FILE);
    } else {
      wifiSsid     = doc["wifi_ssid"] | "";
      wifiPassword = doc["wifi_password"] | "";
      apiServer    = doc["api_server"] | "";
      apiPort      = doc["api_port"] | 80;
      if(wifiSsid.length() > 0 && apiServer.length() > 0) {
        writeStatus("devcfg", "loaded " CONFIG_FILE);
        return true;
      }
      writeError("devcfg", CONFIG_FILE " is missing wifi_ssid or api_server");
    }
  } else {
    writeStatus("devcfg", "no " CONFIG_FILE " found");
  }

#if defined(DEFAULT_WIFI_SSID) && defined(DEFAULT_API_SERVER)
  writeStatus("devcfg", "using defaults from secrets.h and saving them");
  wifiSsid     = DEFAULT_WIFI_SSID;
  wifiPassword = DEFAULT_WIFI_PASSWORD;
  apiServer    = DEFAULT_API_SERVER;
  apiPort      = DEFAULT_API_PORT;

  JsonDocument out;
  out["wifi_ssid"]     = wifiSsid;
  out["wifi_password"] = wifiPassword;
  out["api_server"]    = apiServer;
  out["api_port"]      = apiPort;
  File wf = LittleFS.open(CONFIG_FILE, "w");
  if(!wf || serializeJson(out, wf) == 0) {
    writeError("devcfg", "failed to save " CONFIG_FILE);
  }
  if(wf) wf.close();
  return true;
#else
  return false;
#endif
}

bool initWifiStation() {
  int loopCount = 0;
  // STA only: AP_STA would also broadcast the SDK's default soft AP
  WiFi.mode(WIFI_STA);
  // STA mode defaults to modem sleep; its radio wake-ups disturb the LED data
  // stream (flicker, whole-strip glitches). AP_STA never slept, so neither do we.
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  WiFi.begin(wifiSsid, wifiPassword);
  writeStatus("wifi", "connecting");
  while (WiFi.status() != WL_CONNECTED && loopCount < MAX_WIFI_WAIT) {
     delay(1000);
     writeStatus("wifi", "still connecting");
     loopCount++;
  }
  if(WiFi.status() == WL_CONNECTED) {
    writeStatus("wifi", "connected");
    return true;
  } else {
    writeError("wifi", "connection timed out");
    return false;
  }
}

bool getConfig() {
  // get my mac address and convert to C-string with hyphens
  String macStr = WiFi.macAddress();
  char mac[18];  // MAC address format: XX-XX-XX-XX-XX-XX + null terminator
  macStr.toCharArray(mac, sizeof(mac));
  // Replace colons with hyphens
  for(int i = 0; i < 17; i++) {
    if(mac[i] == ':') mac[i] = '-';
  }

  // request config from API
  String url = "http://" + apiServer + ":" + String(apiPort) + "/";
  http.useHTTP10(true);
  http.begin(wifiClient, url);
  http.addHeader("x-client-mac", mac);
  http.GET();

  StaticJsonDocument<4096> doc;
  DeserializationError error = deserializeJson(doc, http.getStream());
  http.end();  // Clean up HTTP connection

  if (error) {
    writeError("config", error.c_str());
    return false;
  }

  writeStatus("config", "got response from API");
  const char* apiError = doc["error"] | "unknown";
  if(apiError != "unknown") {
    writeError("config", apiError);
    return false;
  }

  writeStatus("config", "no error in response");

  // attempt to get MQTT broker details
  const char* mqttHost = doc["broker"]["host"];
  if (mqttHost) {
    gotMqttDetails = true;
    copyString(&mqttBrokerIp, &mqttHost);

    // get the rest of the details, port and client name
    const char* mqttPort = doc["broker"]["port"];
    copyString(&mqttBrokerPort, &mqttPort);

    // client name
    const char* mqttClient = doc["broker"]["clientname"];
    copyString(&mqttClientName, &mqttClient);

    // check if username/password is specified
    const char* username = doc["broker"]["username"];
    if (username) {
      mqttLoginNeeded = true;
      copyString(&mqttBrokerUsername, &username);

      // password
      const char* password = doc["broker"]["password"];
      copyString(&mqttBrokerPassword, &password);
    }

    // get topic prefix
    const char* topicPrefix = doc["topicprefix"];
    copyString(&mqttTopicPrefix, &topicPrefix);
  }

  // parse LED configuration
  if(doc.containsKey("led")) {
    JsonObject ledConfig = doc["led"];
    if(ledConfig.containsKey("brightness")) {
      globalBrightness = ledConfig["brightness"];
      // Note: NeoPixelBus doesn't have global brightness - applied per pixel
    }
    if(ledConfig.containsKey("count")) {
      int count = ledConfig["count"];
      if(DEBUG) {
        char msg[50];
        sprintf(msg, "LED count from API: %d", count);
        writeDebug("config", msg);
      }
      if(count > 0 && count <= MAX_LEDS) {
        activeLedCount = count;
        char msg[50];
        sprintf(msg, "set LED count to %d", activeLedCount);
        writeStatus("config", msg);
      } else {
        writeError("config", "LED count out of range");
      }
    }
  }

  // parse patterns
  if(doc.containsKey("patterns")) {
    clearPatterns(); // clear existing patterns first

    JsonArray patternsArray = doc["patterns"].as<JsonArray>();
    if(DEBUG) {
      char msg[50];
      sprintf(msg, "parsing %d patterns from config", patternsArray.size());
      writeDebug("config", msg);
    }

    for(JsonObject patternObj : patternsArray) {
      if(patternCount >= MAX_PATTERNS) break;

      Pattern* p = &patterns[patternCount];

      // parse pattern ID
      const char* patternId = patternObj["id"];
      if(patternId) {
        copyString(&p->id, &patternId);
      } else {
        continue; // skip if no ID
      }

      // parse pattern type
      const char* patternType = patternObj["type"] | "static";
      copyString(&p->type, &patternType);

      // parse colors array
      if(patternObj.containsKey("colors")) {
        JsonArray colorsArray = patternObj["colors"].as<JsonArray>();
        p->colorCount = colorsArray.size();
        p->colors = (CRGB*) malloc(p->colorCount * sizeof(CRGB));

        int colorIdx = 0;
        for(JsonVariant colorVar : colorsArray) {
          const char* colorHex = colorVar.as<const char*>();
          p->colors[colorIdx] = parseColor(colorHex);
          colorIdx++;
        }
      } else {
        p->colorCount = 0;
        p->colors = NULL;
      }

      // parse optional parameters with defaults
      p->speed = patternObj["speed"] | 50;
      p->brightness = patternObj["brightness"] | globalBrightness;
      p->direction = patternObj["direction"] | 1;
      p->width = patternObj["width"] | 10;
      p->density = patternObj["density"] | 30;

      // parse alternate pattern specific parameters
      const char* modeStr = patternObj["mode"] | "all";
      copyString(&p->mode, &modeStr);
      p->segmentSize = patternObj["segment_size"] | 1;

      if(DEBUG) {
        char msg[50];
        sprintf(msg, "loaded pattern: %s", p->id);
        writeDebug("config", msg);
      }

      patternCount++;
    }

    char msg[50];
    sprintf(msg, "parsed %d patterns", patternCount);
    writeStatus("config", msg);
  }

  // set default pattern
  if(doc.containsKey("defaultPattern")) {
    const char* defaultPatternId = doc["defaultPattern"];
    int idx = findPatternByID(defaultPatternId);
    if(idx >= 0) {
      currentPatternIndex = idx;

      // apply per-pattern brightness
      globalBrightness = patterns[idx].brightness;

      writeStatus("config", "set default pattern");
    }
  }

  // set power state
  if(doc.containsKey("powerState")) {
    const char* power = doc["powerState"];
    powerState = (strcmp(power, "on") == 0);
  }

  return true;
}

void checkForUpdates() {
  String url = "http://" + apiServer + ":" + String(apiPort) + "/update";

  // FIRMWARE_VERSION is sent to the hub as the x-ESP8266-version header
  t_httpUpdate_return ret = ESPhttpUpdate.update(wifiClient, url, FIRMWARE_VERSION);
  switch(ret) {
    case HTTP_UPDATE_FAILED: {
      String msg = "Update failed (" + String(ESPhttpUpdate.getLastError()) + "): " +
                   ESPhttpUpdate.getLastErrorString();
      writeError("update", msg.c_str());
      break;
    }
    case HTTP_UPDATE_NO_UPDATES:
      writeStatus("update", "No update available");
      break;
    case HTTP_UPDATE_OK:
      writeStatus("update", "Update okay.");
      break;
  }
}

bool bringBoardOnline() {
  // attempt to connect to the network
  if(initWifiStation()) {
    // we are connected
    char ipAddr[16];  // IP address format: XXX.XXX.XXX.XXX + null terminator
    IPAddress ip = WiFi.localIP();
    snprintf(ipAddr, sizeof(ipAddr), "%d.%d.%d.%d", ip[0], ip[1], ip[2], ip[3]);
    writeStatus("ip", ipAddr);

    // print MAC address for API configuration
    char macAddr[18];  // MAC address format: XX:XX:XX:XX:XX:XX + null terminator
    {
      String macStr = WiFi.macAddress();
      macStr.toCharArray(macAddr, sizeof(macAddr));
    } // String destroyed here, minimizing heap usage
    writeStatus("mac", macAddr);

    // check if updates are available
    if(UPGRADE_ENABLE == 1) {
      checkForUpdates();
    }

    // get config
    getConfig();

    // if we got MQTT broker details we need to connect
    if(gotMqttDetails) {
      initMQTTClient();

      // if we are connected, we need to subscribe to the reset topic
      char topic[100];
      sprintf(topic, "%s/reset", mqttTopicPrefix);
      subscribeToTopic(topic);
    }

  }

  return true;
}

// Status LED functions

void setStatusLed(const CRGB& color) {
  // Set the first LED as a status indicator
  strip.SetPixelColor(0, toRgbColor(color, globalBrightness));
  strip.Show();
}

void updateStatusLed() {
  // Update status LED based on connection state
  static unsigned long lastPulse = 0;
  static bool pulseState = false;
  unsigned long now = millis();

  // WiFi not connected - solid blue
  if(WiFi.status() != WL_CONNECTED) {
    setStatusLed(CRGB_Blue);
    return;
  }

  // WiFi connected but MQTT not connected - pulsing blue
  if(!mqttClient.connected()) {
    if(now - lastPulse >= 500) {
      pulseState = !pulseState;
      setStatusLed(pulseState ? CRGB_Blue : CRGB_Black);
      lastPulse = now;
    }
    return;
  }

  // All connected - LED is part of pattern (handled by updateLedAnimation)
}

// Pattern rendering functions - all refactored for NeoPixelBus

void renderStaticPattern(Pattern* p) {
  // Simple static pattern - repeat colors across strip
  if(p->colorCount == 0) return;

  for(int i = 0; i < activeLedCount; i++) {
    CRGB color = p->colors[i % p->colorCount];
    strip.SetPixelColor(i, toRgbColor(color, globalBrightness));
  }
}

void renderFadePattern(Pattern* p) {
  // Smooth fade between colors
  if(p->colorCount < 2) {
    renderStaticPattern(p);
    return;
  }

  // Calculate which color transition we're in
  int totalSteps = p->colorCount * 100;
  int currentStep = animationStep % totalSteps;
  int colorIndex = currentStep / 100;
  int fadeAmount = currentStep % 100;

  CRGB color1 = p->colors[colorIndex];
  CRGB color2 = p->colors[(colorIndex + 1) % p->colorCount];

  // Blend between the two colors
  uint8_t blendValue = map(fadeAmount, 0, 99, 0, 255);
  CRGB blendedColor = blend(color1, color2, blendValue);

  // Set all LEDs to the blended color
  RgbColor rgbColor = toRgbColor(blendedColor, globalBrightness);
  for(int i = 0; i < activeLedCount; i++) {
    strip.SetPixelColor(i, rgbColor);
  }

  animationStep++;
  if(animationStep >= totalSteps) animationStep = 0;
}

void renderChasePattern(Pattern* p) {
  // Moving pattern along the strip
  if(p->colorCount == 0) return;

  // Clear all LEDs first
  for(int i = 0; i < activeLedCount; i++) {
    strip.SetPixelColor(i, RgbColor(0, 0, 0));
  }

  // Calculate position
  int position = (animationStep * p->direction) % activeLedCount;
  if(position < 0) position += activeLedCount;

  // Draw the chase pattern
  for(int i = 0; i < p->width && i < activeLedCount; i++) {
    int ledIndex = (position + i) % activeLedCount;
    CRGB color = p->colors[(i / (p->width / max(1, p->colorCount))) % p->colorCount];
    strip.SetPixelColor(ledIndex, toRgbColor(color, globalBrightness));
  }

  animationStep++;
  if(animationStep >= activeLedCount) animationStep = 0;
}

void renderTwinklePattern(Pattern* p) {
  // Random sparkles with base color
  if(p->colorCount == 0) return;

  // Base color (first color in array)
  CRGB baseColor = p->colors[0];

  // Fade all LEDs slightly (manual fadeToBlackBy implementation)
  for(int i = 0; i < activeLedCount; i++) {
    RgbColor current = strip.GetPixelColor(i);
    uint8_t fadeAmount = 20;
    strip.SetPixelColor(i, RgbColor(
      (current.R * (255 - fadeAmount)) / 255,
      (current.G * (255 - fadeAmount)) / 255,
      (current.B * (255 - fadeAmount)) / 255
    ));
  }

  // Add new sparkles based on density
  int numSparkles = (activeLedCount * p->density) / 100;
  for(int i = 0; i < numSparkles; i++) {
    int pos = random(activeLedCount);
    CRGB sparkleColor = p->colorCount > 1 ? p->colors[random(p->colorCount)] : baseColor;
    strip.SetPixelColor(pos, toRgbColor(sparkleColor, globalBrightness));
  }
}

void renderSparklePattern(Pattern* p) {
  // All LEDs dim base color with random bright sparkles
  if(p->colorCount == 0) return;

  // Set all LEDs to dim base color (first color in array)
  CRGB baseColor = p->colors[0];
  // Dim the base color to 30% brightness for the background
  CRGB dimBase = baseColor;
  dimBase.nscale8(77);  // 77/255 ≈ 30%

  for(int i = 0; i < activeLedCount; i++) {
    strip.SetPixelColor(i, toRgbColor(dimBase, globalBrightness));
  }

  // Add bright sparkles based on density
  int numSparkles = (activeLedCount * p->density) / 100;
  for(int i = 0; i < numSparkles; i++) {
    int pos = random(activeLedCount);
    // Use sparkle colors from array (starting at index 1 if available, otherwise use base color bright)
    CRGB sparkleColor;
    if(p->colorCount > 1) {
      // Use colors from index 1 onward as sparkle colors
      sparkleColor = p->colors[random(1, p->colorCount)];
    } else {
      // Only one color - use it at full brightness for sparkles
      sparkleColor = baseColor;
    }
    strip.SetPixelColor(pos, toRgbColor(sparkleColor, globalBrightness));
  }
}

void renderRainbowPattern(Pattern* p) {
  // Classic rainbow effect (manual fill_rainbow implementation)
  for(int i = 0; i < activeLedCount; i++) {
    uint8_t hue = animationStep + (i * 7);
    CRGB color = hsvToRgb(hue, 255, 255);
    strip.SetPixelColor(i, toRgbColor(color, globalBrightness));
  }
  animationStep++;
  if(animationStep >= 255) animationStep = 0;
}

void renderAlternatePattern(Pattern* p) {
  // Alternate pattern - sharp color changes with two modes
  if(p->colorCount == 0) return;

  // Calculate which color we're displaying
  int currentColorIndex = animationStep % p->colorCount;
  CRGB currentColor = p->colors[currentColorIndex];

  // Check mode: "all" or "segments" (with NULL safety check)
  if(p->mode != NULL && strcmp(p->mode, "segments") == 0 && p->segmentSize > 0) {
    // Segments mode: divide LEDs into alternating segments that swap colors
    // Each segment is segmentSize LEDs

    int totalSegments = (activeLedCount + p->segmentSize - 1) / p->segmentSize;

    for(int i = 0; i < activeLedCount; i++) {
      int segmentIndex = i / p->segmentSize;
      // Determine which color this segment should show based on animation step
      // Even segments show current color, odd segments show next color (and they swap each step)
      // Use abs() and proper modulo to handle potential negative values
      int colorOffset = abs((segmentIndex + animationStep)) % p->colorCount;
      CRGB color = p->colors[colorOffset];
      strip.SetPixelColor(i, toRgbColor(color, globalBrightness));
    }
  } else {
    // "all" mode (default): all LEDs change to same color simultaneously
    RgbColor rgbColor = toRgbColor(currentColor, globalBrightness);
    for(int i = 0; i < activeLedCount; i++) {
      strip.SetPixelColor(i, rgbColor);
    }
  }

  animationStep++;
  if(animationStep >= p->colorCount) animationStep = 0;
}

void updateLedAnimation() {
  // Check WiFi connection - if not connected, show status LED only
  if(WiFi.status() != WL_CONNECTED) {
    updateStatusLed();
    return;
  }

  // Note: MQTT disconnection no longer stops patterns - patterns continue to run
  // This allows the lights to function even when the MQTT broker is unavailable

  // Check if power is on and we have a valid pattern
  if(!powerState || currentPatternIndex < 0 || currentPatternIndex >= patternCount) {
    // Clear all LEDs
    for(int i = 0; i < activeLedCount; i++) {
      strip.SetPixelColor(i, RgbColor(0, 0, 0));
    }
    strip.Show();
    return;
  }

  Pattern* currentPattern = &patterns[currentPatternIndex];

  // Dispatch to appropriate rendering function based on type
  if(strcmp(currentPattern->type, "static") == 0) {
    renderStaticPattern(currentPattern);
  } else if(strcmp(currentPattern->type, "fade") == 0) {
    renderFadePattern(currentPattern);
  } else if(strcmp(currentPattern->type, "chase") == 0) {
    renderChasePattern(currentPattern);
  } else if(strcmp(currentPattern->type, "twinkle") == 0) {
    renderTwinklePattern(currentPattern);
  } else if(strcmp(currentPattern->type, "sparkle") == 0) {
    renderSparklePattern(currentPattern);
  } else if(strcmp(currentPattern->type, "rainbow") == 0) {
    renderRainbowPattern(currentPattern);
  } else if(strcmp(currentPattern->type, "alternate") == 0) {
    renderAlternatePattern(currentPattern);
  } else {
    // Default to static if type is unknown
    renderStaticPattern(currentPattern);
  }

  // NeoPixelBus Show() - no interrupt handling needed!
  // Hardware UART handles timing, WiFi doesn't interfere
  strip.Show();
}

// subscribe to the topics we need for our implementation
void subscribe() {
  char topic[100];

  // Subscribe to pattern control
  sprintf(topic, "%s/pattern/set", mqttTopicPrefix);
  subscribeToTopic(topic);

  // Subscribe to brightness control
  sprintf(topic, "%s/brightness/set", mqttTopicPrefix);
  subscribeToTopic(topic);

  // Subscribe to power control
  sprintf(topic, "%s/power/set", mqttTopicPrefix);
  subscribeToTopic(topic);
}

void setup() {
  // setup serial
  Serial.begin(115200);
  Serial.println();

  // write hello
  writeStatus("hello", FIRMWARE_VERSION);

  // our config lives in LittleFS; don't also write WiFi credentials to the SDK's flash area
  WiFi.persistent(false);

  // Initialize NeoPixelBus
  strip.Begin();
  // Clear all LEDs
  for(int i = 0; i < MAX_LEDS; i++) {
    strip.SetPixelColor(i, RgbColor(0, 0, 0));
  }
  strip.Show();

  // WiFi + hub settings from /config.json; without them there's nothing we can do
  if(!loadDeviceConfig()) {
    setStatusLed(CRGB(255, 0, 0));
    while(true) {
      writeError("devcfg", "no device config - reflash iot-base to set up this device");
      delay(30000);
    }
  }

  // init the board
  bringBoardOnline();

  // implementation specific subscriptions
  subscribe();

  // wait for any retained messages from broker to restore previous state
  writeStatus("mqtt", "waiting for retained messages");
  delay(1000);
  writeStatus("mqtt", "ready");
}

void sendStatusUpdate() {
  StaticJsonDocument<512> doc;
  doc["code"] = ESP.getSketchMD5();
  doc["version"] = FIRMWARE_VERSION;
  doc["mac"] = WiFi.macAddress();   // lets the webapp discover this device and fetch its patterns
  doc["fh"] = ESP.getFreeHeap();
  doc["uptime"] = millis();
  doc["brightness"] = globalBrightness;
  doc["power"] = powerState ? "on" : "off";

  if(currentPatternIndex >= 0 && currentPatternIndex < patternCount) {
    doc["pattern"] = patterns[currentPatternIndex].id;
  } else {
    doc["pattern"] = "none";
  }

  doc["patternCount"] = patternCount;
  doc["ledCount"] = activeLedCount;

  char output[384];
  serializeJson(doc, output, sizeof(output));

  char topic[100];
  sprintf(topic, "%s/status", mqttTopicPrefix);
  publishMessage(topic, output, true);
}

void loop() {
  unsigned long now = millis();

  // LED animation updates (fast - based on current pattern speed)
  int updateInterval = 50; // default
  if(currentPatternIndex >= 0 && currentPatternIndex < patternCount) {
    updateInterval = patterns[currentPatternIndex].speed;
  }

  if(now - lastLedUpdate >= updateInterval) {
    updateLedAnimation();
    lastLedUpdate = now;
  }

  // MQTT processing (always run to keep connection alive)
  if(mqttClient.connected()) {
    mqttClient.loop();
  }

  // Connection checks and status updates (slower - every 5 seconds)
  if(now - lastMqttCheck >= 5000) {
    // check if Wifi disconnected, and attempt to connect if it has
    if(WiFi.status() != WL_CONNECTED) {
      // we are not connected to WiFi
      writeStatus("wifi", "disconnected");
      if(initWifiStation()) {
        // we have reconnected
        char ipAddr[16];  // IP address format: XXX.XXX.XXX.XXX + null terminator
        IPAddress ip = WiFi.localIP();
        snprintf(ipAddr, sizeof(ipAddr), "%d.%d.%d.%d", ip[0], ip[1], ip[2], ip[3]);
        writeStatus("ip", ipAddr);
      } else {
        // we failed to reconnect
        // next time the loop runs we'll try again
        writeError("wifi", "did not connect");
      }
    } else {
      // we were already connected
      // check MQTT broker is connected
      if(!mqttClient.connected()) {
        // we are not connected, so try again
        writeStatus("mqtt", "disconnected");
        initMQTTClient();

        // try to subscribe if nothing is subscribed (we expect 4: pattern, brightness, power, reset)
        if(mqttSubCount < 4) {
          writeStatus("mqtt", "re-attempting subscriptions");
          subscribe();
        }
      }
    }

    lastMqttCheck = now;
  }

  // Status updates (every 30 seconds as defined by STATUS_TIME)
  if(now - lastStatusUpdate >= (STATUS_TIME * 1000)) {
    writeStatus("main", "in main loop");
    sendStatusUpdate();
    lastStatusUpdate = now;
  }
}
