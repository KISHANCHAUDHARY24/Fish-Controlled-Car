// =====================================================================
//  Ultrasonic sensor PIN FINDER for Arduino Mega
//
//  Finds which pins your HC-SR04 sensors are connected to (TRIG and ECHO),
//  so you don't have to trace wires.
//
//  1. Upload this sketch.  2. Open Serial Monitor at 115200 baud.
//  3. Read the "FOUND" lines. Hold your hand ~20 cm in front of a sensor to
//     see which sensor is which (its distance changes).
//  4. Afterwards upload omni_car.ino again.
//
//  Safety: pins 0-9 are never touched (USB serial + your motor drivers).
//  A pin is only pulsed as TRIG if nothing else is driving it.
// =====================================================================

const uint8_t FIRST_PIN = 10, LAST_PIN = 69;   // 10..53 digital, 54..69 = A0..A15
bool drivenLow[70];

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println(F("Ultrasonic pin finder - scanning every 5 seconds"));
}

void loop() {
  scan();
  delay(5000);
}

void scan() {
  Serial.println(F("\n=========== SCAN ==========="));
  for (uint8_t p = FIRST_PIN; p <= LAST_PIN; p++) pinMode(p, INPUT_PULLUP);
  delay(100);

  // A sensor ECHO output pulls its pin LOW when idle. Unconnected pins read HIGH (pull-up).
  Serial.print(F("Pins that look like sensor ECHO outputs: "));
  uint8_t nEcho = 0;
  for (uint8_t p = FIRST_PIN; p <= LAST_PIN; p++) {
    drivenLow[p] = digitalRead(p) == LOW;
    if (drivenLow[p]) { Serial.print(p); Serial.print(' '); nEcho++; }
  }
  Serial.println(nEcho ? "" : "NONE (are the sensors powered? VCC->5V, GND->GND)");

  uint8_t found = 0;
  for (uint8_t t = FIRST_PIN; t <= LAST_PIN; t++) {
    if (drivenLow[t]) continue;              // never drive a pin that a sensor is driving
    pinMode(t, OUTPUT);
    digitalWrite(t, LOW);
    delayMicroseconds(5);
    digitalWrite(t, HIGH);                   // 10 us trigger pulse
    delayMicroseconds(10);
    digitalWrite(t, LOW);

    int echo = -1;
    unsigned long start = micros(), rise = 0, width = 0;
    bool fell = false;
    while (micros() - start < 30000UL) {
      if (echo < 0) {
        for (uint8_t e = FIRST_PIN; e <= LAST_PIN; e++) {
          if (drivenLow[e] && e != t && digitalRead(e) == HIGH) { echo = e; rise = micros(); break; }
        }
      } else if (digitalRead(echo) == LOW) {
        width = micros() - rise; fell = true; break;
      }
    }
    pinMode(t, INPUT_PULLUP);

    if (echo >= 0) {
      found++;
      Serial.print(F("FOUND sensor:  TRIG = ")); Serial.print(t);
      Serial.print(F("   ECHO = ")); Serial.print(echo);
      Serial.print(F("   distance = "));
      if (fell) { Serial.print(width / 58); Serial.println(F(" cm")); }
      else Serial.println(F("more than 4 m (nothing in front)"));
    }
    delay(60);                               // let the echo die out before the next pin
  }

  Serial.print(F("Sensors found: ")); Serial.print(found);
  if (found < nEcho) {
    Serial.print(F("   ("));
    Serial.print(nEcho - found);
    Serial.print(F(" ECHO pin(s) never answered: that sensor's TRIG wire may be loose or on pins 0-9)"));
  }
  Serial.println();
}
