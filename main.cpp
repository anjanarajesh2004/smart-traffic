#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

#define IR_SENSOR 34
const int laneA[] = {12, 13}; // Green, Red
const int laneB[] = {27, 14}; // Green, Red
const int laneC[] = {25, 26}; // Green, Red

LiquidCrystal_I2C lcd(0x27, 16, 2); 

int densityTimeB = 10; 
bool emergencyMode = false;
char currentActiveLane = ' ';

// Function Prototypes
void setLights(char activeLane);
void handleEmergencySequence();
void processSerial();
bool dynamicDelay(int seconds, char lane); 
void sendSyncStatus(char activeLane, int remainingTime);

void setup() {
  Serial.begin(115200);
  pinMode(IR_SENSOR, INPUT);
  int pins[] = {13, 12, 14, 27, 26, 25};
  for(int p : pins) pinMode(p, OUTPUT);

  Wire.begin(21, 22); 
  lcd.init();
  lcd.backlight();
  lcd.clear();
  
  Serial.println("--- SYSTEM INITIALIZED ---");
}

void loop() {
  if (!emergencyMode) {
    // LANE A: Fixed 15s [cite: 11]
    setLights('A');
    if (dynamicDelay(15, 'A')) return;

    // LANE B: Density-Based [cite: 3, 4]
    setLights('B');
    if (dynamicDelay(densityTimeB, 'B')) return;

    // LANE C: Fixed 15s [cite: 23]
    setLights('C');
    if (dynamicDelay(15, 'C')) return;
  }
}

// Updated to send Sync Status to Laptop
bool dynamicDelay(int seconds, char lane) {
  for (int i = seconds; i > 0; i--) {
    // Update LCD
    lcd.setCursor(0, 0);
    lcd.print("LANE "); lcd.print(lane); lcd.print(" GREEN  ");
    lcd.setCursor(0, 1);
    lcd.print("REMAINING: "); lcd.print(i); lcd.print("s  ");
    
    // Sync with Laptop Simulation
    sendSyncStatus(lane, i);

    for (int j = 0; j < 10; j++) {
      processSerial();
      if (emergencyMode) return true; 
      delay(100);
    }
  }
  return false;
}

void sendSyncStatus(char activeLane, int remainingTime) {
    String status = "SYNC|";
    status += (activeLane == 'A') ? "A:GREEN|" : "A:RED|";
    status += (activeLane == 'B') ? "B:GREEN|" : "B:RED|";
    status += (activeLane == 'C') ? "C:GREEN|" : "C:RED|";
    status += "TIME:" + String(remainingTime);
    Serial.println(status);
}

void processSerial() {
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();

    if (cmd == "EMB_B_ON") {
      emergencyMode = true;
      handleEmergencySequence();
    } 
    else if (cmd.startsWith("DENSITY:")) {
      int val = cmd.substring(8).toInt();
      densityTimeB = constrain(val, 10, 20);
      Serial.print("[CONFIG] Density Updated: "); Serial.println(densityTimeB);
    }
  }
}

void setLights(char activeLane) {
  digitalWrite(laneA[0], LOW); digitalWrite(laneA[1], HIGH);
  digitalWrite(laneB[0], LOW); digitalWrite(laneB[1], HIGH);
  digitalWrite(laneC[0], LOW); digitalWrite(laneC[1], HIGH);

  if (activeLane == 'A') { digitalWrite(laneA[0], HIGH); digitalWrite(laneA[1], LOW); }
  if (activeLane == 'B') { digitalWrite(laneB[0], HIGH); digitalWrite(laneB[1], LOW); }
  if (activeLane == 'C') { digitalWrite(laneC[0], HIGH); digitalWrite(laneC[1], LOW); }
}

void handleEmergencySequence() {
  // Clear junction warning [cite: 18]
  for (int i = 5; i > 0; i--) {
    sendSyncStatus('E', i); // 'E' for Emergency Warning mode
    lcd.clear();
    lcd.setCursor(0, 0); lcd.print("!! EMERGENCY !!");
    lcd.setCursor(0, 1); lcd.print("WAIT: "); lcd.print(i); lcd.print("s...");
    delay(1000); 
  }

  setLights('B'); [cite: 21]
  lcd.clear();
  lcd.print("LANE B: EMERGENCY");

  while (digitalRead(IR_SENSOR) == HIGH) { [cite: 26, 30]
    sendSyncStatus('B', 999); // 999 signals indefinite green
    delay(100);
  }

  lcd.clear();
  lcd.print("VEHICLE EXITED");
  delay(2000);
  emergencyMode = false; [cite: 31]
}