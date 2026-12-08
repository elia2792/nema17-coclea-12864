/*
 * Dosatore Volumetrico a Coclea NEMA 17 + RAMPS 1.4 + Display 12864 (ST7920)
 * + Controllo Diretto USB-OTG per App Android VibraTrickler
 *
 * Hardware Prusa i3:
 *  - Arduino Mega 2560 + RAMPS 1.4
 *  - 1x Driver stepper A4988 / DRV8825 nello slot X (3 jumper sotto X = 1/16)
 *  - Motore NEMA 17 su connettore X
 *  - Display RepRapDiscount Full Graphic Smart Controller (12864 ST7920) su EXP1/EXP2
 *  - Alimentazione 12V su morsetto 5A della RAMPS 1.4
 *
 * ZERO librerie esterne richieste: driver ST7920 SPI integrato.
 * Protocollo USB-OTG (115200 baud, newline '\n'):
 *  - PING           -> PONG OK
 *  - STATUS         -> STATUS TARGET=21.8 CAL=6.50 DIR=0 STATE=IDLE
 *  - DOSE 21.8      -> START 21.8 ... poi DONE 21.8
 *  - STOP           -> STOPPED
 *  - DRAIN          -> DRAIN_ON / DRAIN_OFF
 *  - CAL 6.50       -> CAL_OK 6.50
 */

#include <Arduino.h>
#include <EEPROM.h>

// --- Pin RAMPS 1.4 ---
#define X_STEP_PIN    54
#define X_DIR_PIN     55
#define X_ENABLE_PIN  38

// --- Pin RepRapDiscount Full Graphic Smart Controller (12864 ST7920) ---
#define ST7920_CS_PIN   16   // LCD_RS
#define ST7920_DAT_PIN  17   // LCD_EN (SID/MOSI)
#define ST7920_CLK_PIN  23   // LCD_D4 (SCLK)
#define BTN_EN1         31
#define BTN_EN2         33
#define BTN_ENC         35
#define BEEPER_PIN      37
#define KILL_PIN        41   // Tasto STOP frontale

// --- Meccanica NEMA 17 + Coclea ---
#define STEPS_PER_REV      3200L   // 200 * 16 microstep (3 jumper su RAMPS X)
#define RETRACT_STEPS       160L   // -18 gradi anti-caduta grani a fine dose
#define MIN_DELAY_US        320    // Velocita' crociera sicura (~1 giro/s a 1/16, coppia alta)
#define MAX_DELAY_US       1100    // Rampa avvio/frenata dolce
#define RAMP_STEPS          320L

// --- EEPROM ---
#define EEPROM_MAGIC 0xA752
struct ConfigData {
  uint16_t magic;
  float grainsPerRev;
  float targetGrains;
  uint8_t invertDir;
  float presets[6];
};

ConfigData cfg;

// --- Stato UI ---
enum ScreenMode { SCR_MAIN, SCR_PRESETS, SCR_MENU, SCR_CAL_WAIT };
ScreenMode screenMode = SCR_MAIN;
int menuIdx = 0;
int presetIdx = 0;
bool dirtyDisplay = true;
bool emergencyStop = false;
bool draining = false;

// --- Encoder ---
int8_t encLast = 0;
int8_t encAccum = 0;
bool lastEncBtn = HIGH;
unsigned long lastEncPressMs = 0;
bool lastKillBtn = HIGH;
unsigned long lastKillPressMs = 0;

// --- Buffer seriale USB-OTG ---
String serialLine = "";

// =====================================================================
// Driver ST7920 12864 (SPI Software 3-wire, Character Mode 4x16 grandi)
// =====================================================================
void st7920SendByte(uint8_t b) {
  for (uint8_t i = 0; i < 8; i++) {
    digitalWrite(ST7920_DAT_PIN, (b & 0x80) ? HIGH : LOW);
    digitalWrite(ST7920_CLK_PIN, HIGH);
    delayMicroseconds(2);
    digitalWrite(ST7920_CLK_PIN, LOW);
    b <<= 1;
  }
}

void st7920Write(uint8_t rs, uint8_t val) {
  digitalWrite(ST7920_CS_PIN, HIGH);
  st7920SendByte(rs ? 0xFA : 0xF8);
  st7920SendByte(val & 0xF0);
  st7920SendByte((val << 4) & 0xF0);
  digitalWrite(ST7920_CS_PIN, LOW);
  delayMicroseconds(80);
}

void st7920Init() {
  pinMode(ST7920_CS_PIN, OUTPUT);
  pinMode(ST7920_DAT_PIN, OUTPUT);
  pinMode(ST7920_CLK_PIN, OUTPUT);
  digitalWrite(ST7920_CS_PIN, LOW);
  digitalWrite(ST7920_CLK_PIN, LOW);
  delay(50);
  st7920Write(0, 0x30);
  delay(2);
  st7920Write(0, 0x30);
  delay(2);
  st7920Write(0, 0x0C);
  delay(2);
  st7920Write(0, 0x01);
  delay(12);
  st7920Write(0, 0x06);
  delay(2);
}

void lcdPrintRow(uint8_t row, const char* txt) {
  static const uint8_t rowAddr[4] = {0x80, 0x90, 0x88, 0x98};
  st7920Write(0, rowAddr[row & 3]);
  uint8_t i = 0;
  while (i < 16 && txt[i] != '\0') {
    st7920Write(1, (uint8_t)txt[i]);
    i++;
  }
  while (i < 16) {
    st7920Write(1, ' ');
    i++;
  }
}

void beep(uint16_t ms = 35) {
  digitalWrite(BEEPER_PIN, HIGH);
  delay(ms);
  digitalWrite(BEEPER_PIN, LOW);
}

// =====================================================================
// EEPROM
// =====================================================================
void loadConfig() {
  EEPROM.get(0, cfg);
  if (cfg.magic != EEPROM_MAGIC || isnan(cfg.grainsPerRev) || cfg.grainsPerRev < 0.5f || cfg.grainsPerRev > 50.0f) {
    cfg.magic = EEPROM_MAGIC;
    cfg.grainsPerRev = 6.50f;
    cfg.targetGrains = 21.8f;
    cfg.invertDir = 0;
    cfg.presets[0] = 4.2f;   // 9x19
    cfg.presets[1] = 21.8f;  // .223 Base (poi VibraTrickler -> 23.1)
    cfg.presets[2] = 23.1f;  // .223 Full
    cfg.presets[3] = 42.0f;  // .308 Base
    cfg.presets[4] = 43.5f;  // .308 Full
    cfg.presets[5] = 5.0f;   // Test
    EEPROM.put(0, cfg);
  }
}

void saveConfig() {
  EEPROM.put(0, cfg);
}

// =====================================================================
// Motore Coclea NEMA 17
// =====================================================================
void setMotorEnable(bool en) {
  digitalWrite(X_ENABLE_PIN, en ? LOW : HIGH);
}

void setMotorForward(bool fwd) {
  bool level = fwd ? (cfg.invertDir == 0) : (cfg.invertDir != 0);
  digitalWrite(X_DIR_PIN, level ? HIGH : LOW);
}

void stepPulse(uint16_t delayUs) {
  digitalWrite(X_STEP_PIN, HIGH);
  delayMicroseconds(4);
  digitalWrite(X_STEP_PIN, LOW);
  delayMicroseconds(delayUs);
}

bool checkAbortSerialOrStop() {
  if (digitalRead(KILL_PIN) == LOW) {
    emergencyStop = true;
    return true;
  }
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      serialLine.trim();
      if (serialLine.equalsIgnoreCase("STOP")) {
        serialLine = "";
        emergencyStop = true;
        return true;
      }
      serialLine = "";
    } else if (serialLine.length() < 48) {
      serialLine += c;
    }
  }
  return false;
}

void moveSteps(long totalSteps, bool fwd, bool showProgress) {
  if (totalSteps <= 0) return;
  emergencyStop = false;
  setMotorEnable(true);
  setMotorForward(fwd);
  delayMicroseconds(100);

  for (long i = 0; i < totalSteps; i++) {
    if ((i & 63) == 0 && checkAbortSerialOrStop()) {
      break;
    }
    long dFromStart = i;
    long dFromEnd = totalSteps - 1 - i;
    long rampPos = min(dFromStart, dFromEnd);
    uint16_t delayUs = MIN_DELAY_US;
    if (rampPos < RAMP_STEPS) {
      delayUs = MAX_DELAY_US - (uint16_t)(((long)(MAX_DELAY_US - MIN_DELAY_US) * rampPos) / RAMP_STEPS);
    }
    stepPulse(delayUs);

    if (showProgress && (i % 400 == 0)) {
      int pct = (int)((i * 100L) / totalSteps);
      char buf[17];
      snprintf(buf, sizeof(buf), "DOSAGGIO %3d%%", pct);
      lcdPrintRow(2, buf);
    }
  }
}

void dispenseGrains(float grains, bool fromSerial) {
  if (grains < 0.1f) grains = 0.1f;
  if (grains > 120.0f) grains = 120.0f;

  char row1[17];
  char gStr[8];
  dtostrf(grains, 4, 1, gStr);
  snprintf(row1, sizeof(row1), "Target:%s gr", gStr);
  lcdPrintRow(0, "=== EROGAZIONE =");
  lcdPrintRow(1, row1);
  lcdPrintRow(2, "DOSAGGIO   0%");
  lcdPrintRow(3, "[STOP]=Annulla");

  if (fromSerial) {
    Serial.print("START ");
    Serial.println(grains, 1);
  }

  long steps = lroundf((grains / cfg.grainsPerRev) * (float)STEPS_PER_REV);
  moveSteps(steps, true, true);

  if (!emergencyStop) {
    moveSteps(RETRACT_STEPS, false, false);  // Anti-caduta -18 deg
    setMotorEnable(false);
    beep(60);
    lcdPrintRow(2, "COMPLETATO 100%");
    if (fromSerial) {
      Serial.print("DONE ");
      Serial.println(grains, 1);
    }
    delay(450);
  } else {
    setMotorEnable(false);
    beep(150);
    lcdPrintRow(2, "FERMATO (STOP)");
    Serial.println("STOPPED");
    delay(600);
  }
  dirtyDisplay = true;
}

void runCalibration10Turns() {
  lcdPrintRow(0, "TARATURA 10 GIRI");
  lcdPrintRow(1, "Metti bicchiere");
  lcdPrintRow(2, "Esecuzione...");
  lcdPrintRow(3, "[STOP]=Annulla");
  moveSteps(STEPS_PER_REV * 10L, true, false);
  setMotorEnable(false);
  if (!emergencyStop) {
    beep(80);
    screenMode = SCR_CAL_WAIT;
    dirtyDisplay = true;
  } else {
    screenMode = SCR_MAIN;
    dirtyDisplay = true;
  }
}

// =====================================================================
// Aggiornamento Display
// =====================================================================
void renderScreen() {
  if (!dirtyDisplay) return;
  dirtyDisplay = false;
  char b0[17], b1[17], b2[17], b3[17];
  char f1[8], f2[8];

  if (screenMode == SCR_MAIN) {
    dtostrf(cfg.targetGrains, 5, 1, f1);
    dtostrf(cfg.grainsPerRev, 4, 2, f2);
    snprintf(b0, 17, "COCLEA PRUSA OTG");
    snprintf(b1, 17, "DOSE:%s gr", f1);
    snprintf(b2, 17, "Cal:%s gr/g", f2);
    snprintf(b3, 17, draining ? "SVUOTA: ON [OK]" : "[OK]=DOSA [Hold]");
    lcdPrintRow(0, b0);
    lcdPrintRow(1, b1);
    lcdPrintRow(2, b2);
    lcdPrintRow(3, b3);
  } else if (screenMode == SCR_PRESETS) {
    static const char* pNames[6] = {"9x19", ".223 Base", ".223 Full", ".308 Base", ".308 Full", "Test"};
    dtostrf(cfg.presets[presetIdx], 5, 1, f1);
    snprintf(b0, 17, "PRESET %d/6", presetIdx + 1);
    snprintf(b1, 17, "%s", pNames[presetIdx]);
    snprintf(b2, 17, "Carica:%s gr", f1);
    snprintf(b3, 17, "[OK]=Seleziona");
    lcdPrintRow(0, b0);
    lcdPrintRow(1, b1);
    lcdPrintRow(2, b2);
    lcdPrintRow(3, b3);
  } else if (screenMode == SCR_MENU) {
    const char* items[5] = {"1.Torna Home", "2.Preset Calibri", "3.Tara 10 Giri", "4.Svuota Coclea", "5.Inverti Motore"};
    snprintf(b0, 17, "=== MENU ===");
    snprintf(b1, 17, ">%s", items[menuIdx]);
    snprintf(b2, 17, " %s", items[(menuIdx + 1) % 5]);
    snprintf(b3, 17, "Dir:%s", cfg.invertDir ? "INV" : "STD");
    lcdPrintRow(0, b0);
    lcdPrintRow(1, b1);
    lcdPrintRow(2, b2);
    lcdPrintRow(3, b3);
  } else if (screenMode == SCR_CAL_WAIT) {
    float total10 = cfg.grainsPerRev * 10.0f;
    dtostrf(total10, 5, 1, f1);
    dtostrf(cfg.grainsPerRev, 4, 2, f2);
    snprintf(b0, 17, "PESA I 10 GIRI");
    snprintf(b1, 17, "Totale:%s gr", f1);
    snprintf(b2, 17, "-> %s gr/giro", f2);
    snprintf(b3, 17, "[OK]=Salva");
    lcdPrintRow(0, b0);
    lcdPrintRow(1, b1);
    lcdPrintRow(2, b2);
    lcdPrintRow(3, b3);
  }
}

// =====================================================================
// Comandi Serial USB-OTG da VibraTrickler.apk
// =====================================================================
void handleSerialCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // Rimuovi eventuale prefisso N<num> e checksum *<xx> inviati da OctoPrint
  int starIdx = cmd.indexOf('*');
  if (starIdx >= 0) cmd = cmd.substring(0, starIdx);
  if (cmd.startsWith("N") || cmd.startsWith("n")) {
    int sp = cmd.indexOf(' ');
    if (sp > 0) cmd = cmd.substring(sp + 1);
  }
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd.equalsIgnoreCase("PING")) {
    Serial.println("PONG OK");
  } else if (cmd.startsWith("M115") || cmd.startsWith("m115")) {
    Serial.println("FIRMWARE_NAME:Prusa_Auger_12864 PROTOCOL_VERSION:1.0 MACHINE_TYPE:AugerDispenser EXTRUDER_COUNT:0");
    Serial.println("ok");
  } else if (cmd.startsWith("M105") || cmd.startsWith("m105")) {
    Serial.println("ok T:25.0 /0.0 B:25.0 /0.0");
  } else if (cmd.startsWith("M114") || cmd.startsWith("m114")) {
    Serial.println("X:0.00 Y:0.00 Z:0.00 E:0.00");
    Serial.println("ok");
  } else if (cmd.startsWith("G1 ") || cmd.startsWith("g1 ") || cmd.startsWith("G0 ") || cmd.startsWith("g0 ")) {
    int xIdx = cmd.indexOf('X');
    if (xIdx < 0) xIdx = cmd.indexOf('x');
    if (xIdx >= 0) {
      float g = cmd.substring(xIdx + 1).toFloat();
      if (g >= 0.1f && g <= 120.0f) {
        draining = false;
        cfg.targetGrains = g;
        saveConfig();
        dispenseGrains(g, true);
      }
    }
    Serial.println("ok");
  } else if (cmd.startsWith("M18") || cmd.startsWith("m18") || cmd.startsWith("M84") || cmd.startsWith("m84")) {
    draining = false;
    setMotorEnable(false);
    Serial.println("ok");
    dirtyDisplay = true;
  } else if (cmd.charAt(0) == 'G' || cmd.charAt(0) == 'g' || cmd.charAt(0) == 'M' || cmd.charAt(0) == 'm') {
    Serial.println("ok");
  } else if (cmd.equalsIgnoreCase("STATUS")) {
    Serial.print("STATUS TARGET=");
    Serial.print(cfg.targetGrains, 1);
    Serial.print(" CAL=");
    Serial.print(cfg.grainsPerRev, 2);
    Serial.print(" DIR=");
    Serial.print(cfg.invertDir);
    Serial.print(" STATE=");
    Serial.println(draining ? "DRAIN" : "IDLE");
  } else if (cmd.equalsIgnoreCase("STOP")) {
    draining = false;
    setMotorEnable(false);
    Serial.println("STOPPED");
    dirtyDisplay = true;
  } else if (cmd.equalsIgnoreCase("DRAIN")) {
    draining = !draining;
    setMotorEnable(draining);
    setMotorForward(true);
    Serial.println(draining ? "DRAIN_ON" : "DRAIN_OFF");
    dirtyDisplay = true;
  } else if (cmd.startsWith("DOSE ") || cmd.startsWith("dose ")) {
    float g = cmd.substring(5).toFloat();
    if (g >= 0.1f && g <= 120.0f) {
      draining = false;
      cfg.targetGrains = g;
      saveConfig();
      dispenseGrains(g, true);
    } else {
      Serial.println("ERR RANGE");
    }
  } else if (cmd.startsWith("CAL ") || cmd.startsWith("cal ")) {
    float c = cmd.substring(4).toFloat();
    if (c >= 0.5f && c <= 50.0f) {
      cfg.grainsPerRev = c;
      saveConfig();
      Serial.print("CAL_OK ");
      Serial.println(cfg.grainsPerRev, 2);
      dirtyDisplay = true;
    } else {
      Serial.println("ERR CAL");
    }
  } else {
    Serial.println("ERR CMD");
  }
}

void pollSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      handleSerialCommand(serialLine);
      serialLine = "";
    } else if (serialLine.length() < 64) {
      serialLine += c;
    }
  }
}

// =====================================================================
// Setup & Loop
// =====================================================================
void setup() {
  Serial.begin(115200);

  pinMode(X_STEP_PIN, OUTPUT);
  pinMode(X_DIR_PIN, OUTPUT);
  pinMode(X_ENABLE_PIN, OUTPUT);
  setMotorEnable(false);

  pinMode(BTN_EN1, INPUT_PULLUP);
  pinMode(BTN_EN2, INPUT_PULLUP);
  pinMode(BTN_ENC, INPUT_PULLUP);
  pinMode(KILL_PIN, INPUT_PULLUP);
  pinMode(BEEPER_PIN, OUTPUT);
  digitalWrite(BEEPER_PIN, LOW);

  loadConfig();
  st7920Init();
  beep(30);
  Serial.println("READY PRUSA_12864_AUGER");
  dirtyDisplay = true;
}

void loop() {
  pollSerial();

  // Svuotamento continuo se attivo
  if (draining) {
    stepPulse(300);
  }

  // Lettura quadrature encoder
  int8_t msb = digitalRead(BTN_EN1);
  int8_t lsb = digitalRead(BTN_EN2);
  int8_t encoded = (msb << 1) | lsb;
  if (encoded != encLast) {
    int8_t sum = (encLast << 2) | encoded;
    if (sum == 0b1101 || sum == 0b0100 || sum == 0b0010 || sum == 0b1011) encAccum++;
    if (sum == 0b1110 || sum == 0b0111 || sum == 0b0001 || sum == 0b1000) encAccum--;
    encLast = encoded;

    if (encAccum >= 2 || encAccum <= -2) {
      int8_t dir = (encAccum > 0) ? -1 : 1;  // Senso orario = + / avanti
      encAccum = 0;
      if (screenMode == SCR_MAIN) {
        cfg.targetGrains = constrain(cfg.targetGrains + dir * 0.1f, 0.5f, 120.0f);
      } else if (screenMode == SCR_PRESETS) {
        presetIdx = (presetIdx + dir + 6) % 6;
      } else if (screenMode == SCR_MENU) {
        menuIdx = (menuIdx + dir + 5) % 5;
      } else if (screenMode == SCR_CAL_WAIT) {
        float tot = constrain(cfg.grainsPerRev * 10.0f + dir * 0.1f, 5.0f, 500.0f);
        cfg.grainsPerRev = tot / 10.0f;
      }
      dirtyDisplay = true;
    }
  }

  // Click manopola encoder: breve = OK / DOSA; lungo (>=650ms) = MENU
  bool encBtn = digitalRead(BTN_ENC);
  static bool encHoldHandled = false;
  if (lastEncBtn == HIGH && encBtn == LOW) {
    lastEncPressMs = millis();
    encHoldHandled = false;
  }
  if (encBtn == LOW && !encHoldHandled && (millis() - lastEncPressMs >= 650)) {
    encHoldHandled = true;
    beep(50);
    if (draining) {
      draining = false;
      setMotorEnable(false);
    } else if (screenMode == SCR_MAIN) {
      menuIdx = 0;
      screenMode = SCR_MENU;
    } else {
      screenMode = SCR_MAIN;
    }
    dirtyDisplay = true;
  }
  if (lastEncBtn == LOW && encBtn == HIGH && !encHoldHandled && (millis() - lastEncPressMs > 40)) {
    beep(25);
    if (draining) {
      draining = false;
      setMotorEnable(false);
    } else if (screenMode == SCR_MAIN) {
      saveConfig();
      dispenseGrains(cfg.targetGrains, false);
    } else if (screenMode == SCR_PRESETS) {
      cfg.targetGrains = cfg.presets[presetIdx];
      saveConfig();
      screenMode = SCR_MAIN;
    } else if (screenMode == SCR_MENU) {
      if (menuIdx == 0) {
        screenMode = SCR_MAIN;
      } else if (menuIdx == 1) {
        screenMode = SCR_PRESETS;
      } else if (menuIdx == 2) {
        runCalibration10Turns();
      } else if (menuIdx == 3) {
        draining = true;
        setMotorEnable(true);
        setMotorForward(true);
        screenMode = SCR_MAIN;
      } else if (menuIdx == 4) {
        cfg.invertDir = cfg.invertDir ? 0 : 1;
        saveConfig();
      }
    } else if (screenMode == SCR_CAL_WAIT) {
      saveConfig();
      screenMode = SCR_MAIN;
    }
    dirtyDisplay = true;
  }
  lastEncBtn = encBtn;

  // Tasto STOP frontale -> Ferma tutto o apri Menu rapido da Home
  bool killBtn = digitalRead(KILL_PIN);
  if (lastKillBtn == HIGH && killBtn == LOW && (millis() - lastKillPressMs > 300)) {
    lastKillPressMs = millis();
    if (draining) {
      draining = false;
      setMotorEnable(false);
      dirtyDisplay = true;
    }
  }
  lastKillBtn = killBtn;

  renderScreen();
}
