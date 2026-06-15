#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_MPU6050.h>
#include <TinyGPS++.h>
#include <Adafruit_Fingerprint.h>

// --- Configuration ---
const char* ssid = "Fawstech R&D";          // Your WiFi Name
const char* password = "R&D@Fawstech";  // Your WiFi Password
const char* serverIP = "172.20.11.150";      // CHANGE THIS to your Laptop's IP
const int udpPort = 5005;

const int buzzerPin = 13;
const int buttonPin = 4;

// --- Objects ---
Adafruit_SSD1306 display(128, 64, &Wire, -1);
Adafruit_MPU6050 mpu;
TinyGPSPlus gps;
WiFiUDP udp;

HardwareSerial fingerSerial(1);
Adafruit_Fingerprint finger = Adafruit_Fingerprint(&fingerSerial);
HardwareSerial gpsSerial(2);   

unsigned long lastDisplayTime = 0;
const unsigned long displayInterval = 500; 

// --- Function Prototypes ---
int getFingerprintID();
void connectToWiFi();

void setup() {
    Serial.begin(115200);
    
    pinMode(buttonPin, INPUT_PULLUP);
    pinMode(buzzerPin, OUTPUT);
    digitalWrite(buzzerPin, LOW);
    
    // 1. Initialize I2C
    Wire.begin(21, 22);
    if(!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
        Serial.println("OLED Failed");
    } else {
        display.clearDisplay();
        display.setTextColor(SSD1306_WHITE);
        display.setCursor(0,0);
        display.println("Initializing...");
        display.display();
    }

    if(!mpu.begin()) Serial.println("MPU6050 Failed");

    // 2. Initialize WiFi
    connectToWiFi();

    // 3. Initialize Sensors
    gpsSerial.begin(9600, SERIAL_8N1, 16, 17);
    fingerSerial.begin(57600, SERIAL_8N1, 27, 26);
    
    if (finger.verifyPassword()) {
        Serial.println("Fingerprint Sensor Found!");
    } else {
        Serial.println("Fingerprint Sensor Error");
    }

    udp.begin(udpPort);
}

void loop() {
    // Reconnect WiFi if lost
    if (WiFi.status() != WL_CONNECTED) {
        connectToWiFi();
    }

    // 1. Process GPS
    while (gpsSerial.available() > 0) {
        gps.encode(gpsSerial.read());
    }

    // 2. Read MPU6050
    sensors_event_t a, g, temp;
    mpu.getEvent(&a, &g, &temp);

    // 3. Check Fingerprint on Button Press
    int currentFID = -1;
    if (digitalRead(buttonPin) == LOW) {
        digitalWrite(buzzerPin, HIGH); 
        currentFID = getFingerprintID();
        delay(100);
        digitalWrite(buzzerPin, LOW);
    }

    // 4. Construct Data Packet
    String dataPacket = "LAT:" + String(gps.location.lat(), 6) + 
                        "|LNG:" + String(gps.location.lng(), 6) + 
                        "|ACC_X:" + String(a.acceleration.x, 2) +
                        "|TEMP:" + String(temp.temperature, 1);
    
    if (currentFID != -1) {
        dataPacket += "|FINGER_ID:" + String(currentFID);
    }

    // 5. Send Direct UDP Packet to Server Laptop
    udp.beginPacket(serverIP, udpPort);
    udp.print(dataPacket);
    udp.endPacket();

    // 6. Update OLED Display
    if (millis() - lastDisplayTime >= displayInterval) {
        lastDisplayTime = millis();
        
        display.clearDisplay();
        display.setCursor(0,0);
        display.setTextSize(1);
        display.print("SRV: "); display.println(serverIP);
        display.drawLine(0, 9, 128, 9, WHITE);
        
        display.setCursor(0, 12);
        if (gps.location.isValid()) {
            display.printf("Lat: %.4f\nLng: %.4f\n", gps.location.lat(), gps.location.lng());
        } else {
            display.println("GPS: Searching...");
        }
        
        display.printf("AccX: %.2f\nTemp: %.1f C", a.acceleration.x, temp.temperature);
        
        if (currentFID != -1) {
            display.setCursor(0, 55);
            display.printf("MATCH ID: %d", currentFID);
        } else if (digitalRead(buttonPin) == LOW) {
            display.setCursor(0, 55);
            display.print("SCANNING...");
        }
        
        display.display();
    }
}

void connectToWiFi() {
    WiFi.begin(ssid, password);
    Serial.print("Connecting to WiFi");
    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }
    Serial.println("\nConnected!");
}

int getFingerprintID() {
    uint8_t p = finger.getImage();
    if (p != FINGERPRINT_OK) return -1;
    p = finger.image2Tz();
    if (p != FINGERPRINT_OK) return -1;
    p = finger.fingerFastSearch();
    if (p != FINGERPRINT_OK) return -1;
    return finger.fingerID;
}