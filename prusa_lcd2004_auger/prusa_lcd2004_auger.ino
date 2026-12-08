/*
 * ============================================================================
 * DOSATORE A COCLEA NEMA 17 — ARDUINO MEGA 2560 + RAMPS 1.4 + DISPLAY LCD 2004
 * ============================================================================
 * 100% Plug & Play coi componenti originali di una Prusa i3 (ZERO saldature!):
 *   - Display LCD 2004 : Collegato con i 2 cavi piatti EXP1 ed EXP2 all'adattatore RAMPS 1.4
 *   - Motore NEMA 17   : Connettore 4 pin su asse "X" della RAMPS 1.4 (driver A4988/DRV8825 su X)
 *   - Endstop esterno  : (Opzionale) Connettore su "X-MIN" (pin S e -) per pulsante rapido sul banco;
 *                        in alternativa puoi erogare direttamente col tasto frontale sotto la manopola
 *                        dell'LCD 2004 oppure dal menu!
 *   - Alimentatore 12V : Morsetto verde 5A nell'angolo esterno della RAMPS 1.4
 *
 * FUNZIONI SUL DISPLAY LCD 2004:
 *   - Gira manopola sulla Home : Imposta direttamente i GRANI (0.5 .. 120.0 gr, passo 0.1 gr)!
 *   - Premi tasto sotto manopola (o Endstop X-MIN): EROGA SUBITO la dose impostata + retract anti-goccia!
 *   - Click manopola -> MENU:
 *       1. Eroga Dose Ora
 *       2. Memorie Calibri (6 memorie modificabili salvate in EEPROM: .223 Trick, .223 Full, .308, 6.5CM, 9mm, Custom)
 *       3. Calibra (10 giri) -> fa 10 giri esatti, inserisci il peso letto sulla bilancia Lee e salva gr/giro!
 *       4. Svuota Tramoggia  -> rotazione continua per svuotare la polvere nel barattolo
 *       5. Salva Peso in Mem -> salva i grani attuali nella memoria attiva (M1..M6)
 *       6. Inverti Motore    -> inverte il verso della coclea via software senza girare lo spinotto!
 *       7. Microstep (16/32) -> seleziona 1/16 (A4988 standard Prusa), 1/32 (DRV8825) o 1/1
 */

#include <Arduino.h>
#include <EEPROM.h>
#include <LiquidCrystal.h>

// --- Pin standard RAMPS 1.4 (Asse X) ---
const int X_STEP_PIN   = 54;
const int X_DIR_PIN    = 55;
const int X_ENABLE_PIN = 38; // LOW = attivo, HIGH = spento (motore freddo)
const int X_MIN_PIN    = 3;  // Endstop esterno opzionale
const int LED_PIN      = 13;

// --- Pin standard RepRapDiscount Smart Controller (LCD 2004 su RAMPS 1.4) ---
const int LCD_RS       = 16;
const int LCD_EN       = 17;
const int LCD_D4       = 23;
const int LCD_D5       = 25;
const int LCD_D6       = 27;
const int LCD_D7       = 29;

const int BTN_EN1      = 31; // Rotazione encoder A
const int BTN_EN2      = 33; // Rotazione encoder B
const int BTN_ENC      = 35; // Click manopola (LOW quando premuto)
const int BEEPER_PIN   = 37; // Buzzer integrato dietro LCD 2004
const int KILL_PIN     = 41; // Pulsantino frontale sotto la manopola su LCD 2004 (LOW quando premuto)

LiquidCrystal lcd(LCD_RS, LCD_EN, LCD_D4, LCD_D5, LCD_D6, LCD_D7);

// --- Configurazione salvata in EEPROM ---
struct AugerConfig {
  uint16_t magic;
  float    grainsPerRev;   // Tarato col wizard "Calibra (10 giri)"
  float    presets[6];     // 6 memorie in grani
  uint8_t  activePreset;   // 0..5
  uint8_t  microsteps;     // 16 (A4988), 32 (DRV8825), 1
  bool     invertDir;      // Verso rotazione coclea
  uint8_t  retractDeg;     // Retrazione anti-goccia a fine dose (gradi)
};

const uint16_t CFG_MAGIC = 0x4155; // "AU"
AugerConfig cfg;

const char* const PRESET_NAMES[6] = {
  ".223 Trick",
  ".223 Full ",
  ".308 Win  ",
  "6.5 Creed ",
  "9x19 Pist ",
  "Custom    "
};

float targetGrains = 21.8f;
int endstopIdle = HIGH;
bool hasKillBtn = false;

// --- Gestione Encoder Quadratura ---
uint8_t encLastState = 0;
int8_t  encSubCount  = 0;
unsigned long lastStepAtMs = 0;

// Tabella di transizione Gray-code (anti-rimbalzo hardware/software)
const int8_t ENC_TABLE[16] = {
   0, -1,  1,  0,
   1,  0,  0, -1,
  -1,  0,  0,  1,
   0,  1, -1,  0
};

enum UiScreen {
  SCR_HOME = 0,
  SCR_MENU,
  SCR_PRESETS,
  SCR_CAL_READY,
  SCR_CAL_INPUT
};

UiScreen screen = SCR_HOME;
int menuIdx = 0;
const int MENU_COUNT = 8;
float calMeasuredTenRevs = 38.0f;
bool uiDirty = true;

void beep(unsigned int freq, unsigned int durMs) {
  tone(BEEPER_PIN, freq, durMs);
}

void saveConfig() {
  EEPROM.put(0, cfg);
}

void loadConfig() {
  EEPROM.get(0, cfg);
  if (cfg.magic != CFG_MAGIC || isnan(cfg.grainsPerRev) || cfg.grainsPerRev < 0.2f || cfg.grainsPerRev > 30.0f) {
    cfg.magic        = CFG_MAGIC;
    cfg.grainsPerRev = 3.80f;  // Valore iniziale medio (~3.8 gr/giro); si tara al 100% dal menu Calibra!
    cfg.presets[0]   = 21.8f;  // .223 Rem per rifinitura col telefono a 23.1 gr
    cfg.presets[1]   = 23.1f;  // .223 Rem carica intera
    cfg.presets[2]   = 41.5f;  // .308 Win
    cfg.presets[3]   = 40.0f;  // 6.5 Creedmoor
    cfg.presets[4]   = 4.2f;   // 9x19mm
    cfg.presets[5]   = 15.0f;  // Custom
    cfg.activePreset = 0;
    cfg.microsteps   = 16;
    cfg.invertDir    = false;
    cfg.retractDeg   = 18;
    saveConfig();
  }
  if (cfg.activePreset > 5) cfg.activePreset = 0;
  targetGrains = cfg.presets[cfg.activePreset];
}

int pollEncoderSteps() {
  uint8_t a = (digitalRead(BTN_EN1) == LOW) ? 1 : 0;
  uint8_t b = (digitalRead(BTN_EN2) == LOW) ? 1 : 0;
  uint8_t cur = (a << 1) | b;
  uint8_t idx = (encLastState << 2) | cur;
  encLastState = cur;
  int8_t delta = ENC_TABLE[idx];
  if (delta != 0) {
    encSubCount += delta;
    if (encSubCount >= 4) {
      encSubCount = 0;
      return 1;
    } else if (encSubCount <= -4) {
      encSubCount = 0;
      return -1;
    }
  }
  return 0;
}

bool consumeEncoderClick() {
  static bool lastDown = false;
  static unsigned long downSince = 0;
  bool down = (digitalRead(BTN_ENC) == LOW);
  if (down && !lastDown) {
    downSince = millis();
  } else if (!down && lastDown) {
    if (millis() - downSince >= 25) {
      lastDown = false;
      beep(1400, 25);
      return true;
    }
  }
  lastDown = down;
  return false;
}

bool isDispenseTriggerPressed() {
  bool ext = (digitalRead(X_MIN_PIN) != endstopIdle);
  bool front = hasKillBtn && (digitalRead(KILL_PIN) == LOW);
  return ext || front;
}

bool isAnyStopPressed() {
  return (digitalRead(BTN_ENC) == LOW) || isDispenseTriggerPressed();
}

void enableMotor(bool on) {
  digitalWrite(X_ENABLE_PIN, on ? LOW : HIGH);
  if (on) delay(5);
}

long revsToSteps(float revs) {
  return (long)(revs * 200.0f * (float)cfg.microsteps + 0.5f);
}

unsigned int fastDelayUs() {
  // ~4.0 giri/secondo (fluido, silenzioso e preciso; 21.8 gr = ~5.7 giri = ~1.5 secondi!)
  if (cfg.microsteps == 32) return 40;
  if (cfg.microsteps == 16) return 80;
  return 1250;
}

// Esegue N step con rampa fluida, barra avanzamento LCD e ritorno anti-goccia
bool runAugerSteps(long totalSteps, bool forward, const char* titleLine, bool doRetract) {
  if (totalSteps <= 0) return true;
  digitalWrite(LED_PIN, HIGH);
  enableMotor(true);

  bool hwDir = forward ? !cfg.invertDir : cfg.invertDir;
  digitalWrite(X_DIR_PIN, hwDir ? HIGH : LOW);
  delayMicroseconds(10);

  // Attendi che eventuale pulsante appena premuto venga rilasciato prima di abilitare lo stop
  unsigned long tWait = millis();
  while (isAnyStopPressed() && (millis() - tWait < 350)) {
    delay(5);
  }

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(titleLine);
  lcd.setCursor(0, 3);
  lcd.print(F("[Premi]=STOP SUBITO"));

  unsigned int minUs = fastDelayUs();
  unsigned int startUs = minUs * 4;
  if (startUs > 2500) startUs = 2500;

  long rampIn  = min(totalSteps / 4, (long)(120L * cfg.microsteps / 16L));
  // Rallenta dolcemente nell'ultimo mezzo giro per precisione costante
  long rampOut = min(totalSteps / 2, (long)(140L * cfg.microsteps / 16L));

  int lastPctShown = -1;
  bool aborted = false;

  for (long i = 0; i < totalSteps; i++) {
    if ((i & 63) == 0) {
      if (i > 200 && isAnyStopPressed()) {
        aborted = true;
        break;
      }
      int pct = (int)((i * 100L) / totalSteps);
      if (pct >= lastPctShown + 8) {
        lastPctShown = pct;
        int bars = (pct * 14) / 100;
        lcd.setCursor(0, 1);
        lcd.print('[');
        for (int b = 0; b < 14; b++) lcd.print(b < bars ? '#' : '.');
        lcd.print(F("] "));
        if (pct < 10) lcd.print(' ');
        lcd.print(pct);
        lcd.print('%');
      }
    }

    unsigned int d = minUs;
    if (i < rampIn && rampIn > 0) {
      d = startUs - (unsigned int)((long)(startUs - minUs) * i / rampIn);
    } else if (i >= totalSteps - rampOut && rampOut > 0) {
      long rem = totalSteps - 1 - i;
      unsigned int endUs = minUs * 3;
      d = endUs - (unsigned int)((long)(endUs - minUs) * rem / rampOut);
    }

    digitalWrite(X_STEP_PIN, HIGH);
    delayMicroseconds(4);
    digitalWrite(X_STEP_PIN, LOW);
    delayMicroseconds(d);
  }

  // Retrazione anti-goccia (come estrusore stampante 3D: tira indietro di 18 gradi!)
  if (!aborted && doRetract && cfg.retractDeg > 0) {
    delay(25);
    long retSteps = revsToSteps((float)cfg.retractDeg / 360.0f);
    bool revDir = !hwDir;
    digitalWrite(X_DIR_PIN, revDir ? HIGH : LOW);
    delayMicroseconds(10);
    unsigned int retUs = minUs * 2;
    for (long r = 0; r < retSteps; r++) {
      digitalWrite(X_STEP_PIN, HIGH);
      delayMicroseconds(4);
      digitalWrite(X_STEP_PIN, LOW);
      delayMicroseconds(retUs);
    }
  }

  delay(30);
  enableMotor(false); // Motore spento e freddo!
  digitalWrite(LED_PIN, LOW);

  while (isAnyStopPressed()) delay(20);

  if (aborted) {
    beep(400, 180);
  } else {
    beep(1760, 55);
    delay(70);
    beep(2093, 75);
  }
  uiDirty = true;
  return !aborted;
}

void dispenseTargetCharge() {
  // Se nella dose precedente abbiamo retratto di retractDeg, li recuperiamo in automatico!
  float revs = (targetGrains / cfg.grainsPerRev) + ((float)cfg.retractDeg / 360.0f);
  long steps = revsToSteps(revs);
  char title[21];
  char numBuf[8];
  dtostrf(targetGrains, 4, 1, numBuf);
  snprintf(title, sizeof(title), "Erogo %s gr...", numBuf);
  runAugerSteps(steps, true, title, true);
}

void runDrainHopper() {
  lcd.clear();
  lcd.setCursor(0, 0); lcd.print(F("SVUOTA TRAMOGGIA"));
  lcd.setCursor(0, 1); lcd.print(F("Rotazione continua.."));
  lcd.setCursor(0, 3); lcd.print(F("[Premi tasto]=FERMA"));

  while (isAnyStopPressed()) delay(20);
  digitalWrite(LED_PIN, HIGH);
  enableMotor(true);
  bool hwDir = !cfg.invertDir;
  digitalWrite(X_DIR_PIN, hwDir ? HIGH : LOW);
  unsigned int d = fastDelayUs();

  while (true) {
    for (int k = 0; k < 80; k++) {
      digitalWrite(X_STEP_PIN, HIGH);
      delayMicroseconds(4);
      digitalWrite(X_STEP_PIN, LOW);
      delayMicroseconds(d);
    }
    if (isAnyStopPressed()) break;
  }

  enableMotor(false);
  digitalWrite(LED_PIN, LOW);
  beep(1200, 90);
  while (isAnyStopPressed()) delay(20);
  screen = SCR_HOME;
  uiDirty = true;
}

void padPrint(const char* s, int width = 20) {
  int n = 0;
  while (*s && n < width) {
    lcd.print(*s++);
    n++;
  }
  while (n++ < width) lcd.print(' ');
}

void drawHome() {
  char line[22], gBuf[9], calBuf[8];
  dtostrf(targetGrains, 4, 1, gBuf);
  dtostrf(cfg.grainsPerRev, 4, 2, calBuf);

  lcd.setCursor(0, 0);
  snprintf(line, sizeof(line), "Dose:%s gr [M%d]", gBuf, cfg.activePreset + 1);
  padPrint(line);

  lcd.setCursor(0, 1);
  snprintf(line, sizeof(line), "%s %sg/r", PRESET_NAMES[cfg.activePreset], calBuf);
  padPrint(line);

  lcd.setCursor(0, 2);
  padPrint("Gira=Peso Click=Menu");

  lcd.setCursor(0, 3);
  padPrint("[TASTO/ENDST]=EROGA!");
}

const char* menuLabel(int idx, char* buf) {
  switch (idx) {
    case 0: return "Eroga Dose Ora";
    case 1: return "Memorie Calibri M1-6";
    case 2: return "Calibra (10 giri)";
    case 3: return "Svuota Tramoggia";
    case 4: snprintf(buf, 20, "Salva in M%d", cfg.activePreset + 1); return buf;
    case 5: snprintf(buf, 20, "Verso: %s", cfg.invertDir ? "INVERSO" : "NORMALE"); return buf;
    case 6: snprintf(buf, 20, "Step: 1/%d", cfg.microsteps); return buf;
    default: return "< Torna a Home";
  }
}

void drawMenu() {
  int first = 0;
  if (menuIdx >= 3) first = menuIdx - 2;
  if (first > MENU_COUNT - 4) first = MENU_COUNT - 4;

  char tmp[22], row[22];
  for (int r = 0; r < 4; r++) {
    int i = first + r;
    lcd.setCursor(0, r);
    const char* lbl = menuLabel(i, tmp);
    snprintf(row, sizeof(row), "%c %s", (i == menuIdx) ? '>' : ' ', lbl);
    padPrint(row);
  }
}

void drawPresets() {
  int first = (cfg.activePreset >= 3) ? (cfg.activePreset - 2) : 0;
  if (first > 2) first = 2;
  char row[22], gBuf[8];
  for (int r = 0; r < 4; r++) {
    int i = first + r;
    dtostrf(cfg.presets[i], 4, 1, gBuf);
    snprintf(row, sizeof(row), "%cM%d %s%sg", (i == cfg.activePreset) ? '>' : ' ', i + 1, PRESET_NAMES[i], gBuf);
    lcd.setCursor(0, r);
    padPrint(row);
  }
}

void drawCalReady() {
  lcd.setCursor(0, 0); padPrint("CALIBRAZIONE POLVERE");
  lcd.setCursor(0, 1); padPrint("Metti piattino vuoto");
  lcd.setCursor(0, 2); padPrint("sotto il beccuccio.");
  lcd.setCursor(0, 3); padPrint("[Click]=Fai 10 giri");
}

void drawCalInput() {
  char row[22], wBuf[8];
  dtostrf(calMeasuredTenRevs, 4, 1, wBuf);
  lcd.setCursor(0, 0); padPrint("Pesa i 10 giri sulla");
  lcd.setCursor(0, 1); padPrint("bilancia Lee:");
  snprintf(row, sizeof(row), "Letto: > %s gr <", wBuf);
  lcd.setCursor(0, 2); padPrint(row);
  lcd.setCursor(0, 3); padPrint("[Click]=Salva Tarat.");
}

void setup() {
  pinMode(X_STEP_PIN, OUTPUT);
  pinMode(X_DIR_PIN, OUTPUT);
  pinMode(X_ENABLE_PIN, OUTPUT);
  digitalWrite(X_ENABLE_PIN, HIGH);
  pinMode(LED_PIN, OUTPUT);

  pinMode(BTN_EN1, INPUT_PULLUP);
  pinMode(BTN_EN2, INPUT_PULLUP);
  pinMode(BTN_ENC, INPUT_PULLUP);
  pinMode(KILL_PIN, INPUT_PULLUP);
  pinMode(BEEPER_PIN, OUTPUT);
  pinMode(X_MIN_PIN, INPUT_PULLUP);

  delay(150);
  endstopIdle = digitalRead(X_MIN_PIN);
  // Se KILL_PIN legge HIGH a riposo, il pulsantino frontale LCD 2004 e' presente e funzionante!
  hasKillBtn = (digitalRead(KILL_PIN) == HIGH);

  uint8_t a = (digitalRead(BTN_EN1) == LOW) ? 1 : 0;
  uint8_t b = (digitalRead(BTN_EN2) == LOW) ? 1 : 0;
  encLastState = (a << 1) | b;

  Serial.begin(115200);
  loadConfig();

  lcd.begin(20, 4);
  lcd.clear();
  lcd.setCursor(0, 0); padPrint(" DOSATORE A COCLEA  ");
  lcd.setCursor(0, 1); padPrint("  NEMA 17 PRUSA i3  ");
  lcd.setCursor(0, 3); padPrint("   Pronto all'uso!  ");
  beep(1318, 60); delay(70); beep(1760, 80);
  delay(900);
  uiDirty = true;
}

void loop() {
  int step = pollEncoderSteps();
  bool clicked = consumeEncoderClick();

  if (screen == SCR_HOME) {
    if (step != 0) {
      unsigned long now = millis();
      float mult = (now - lastStepAtMs < 45) ? 0.5f : 0.1f; // Accelerazione se giri veloce!
      lastStepAtMs = now;
      targetGrains = constrain(targetGrains + step * mult, 0.5f, 120.0f);
      uiDirty = true;
    }
    if (isDispenseTriggerPressed()) {
      delay(30);
      if (isDispenseTriggerPressed()) {
        dispenseTargetCharge();
      }
    } else if (clicked) {
      menuIdx = 0;
      screen = SCR_MENU;
      uiDirty = true;
    }
  } else if (screen == SCR_MENU) {
    if (step != 0) {
      menuIdx = (menuIdx + step + MENU_COUNT) % MENU_COUNT;
      uiDirty = true;
    }
    if (clicked) {
      if (menuIdx == 0) {
        screen = SCR_HOME;
        dispenseTargetCharge();
      } else if (menuIdx == 1) {
        screen = SCR_PRESETS;
      } else if (menuIdx == 2) {
        screen = SCR_CAL_READY;
      } else if (menuIdx == 3) {
        runDrainHopper();
      } else if (menuIdx == 4) {
        cfg.presets[cfg.activePreset] = targetGrains;
        saveConfig();
        beep(1900, 90);
        screen = SCR_HOME;
      } else if (menuIdx == 5) {
        cfg.invertDir = !cfg.invertDir;
        saveConfig();
      } else if (menuIdx == 6) {
        if (cfg.microsteps == 16) cfg.microsteps = 32;
        else if (cfg.microsteps == 32) cfg.microsteps = 1;
        else cfg.microsteps = 16;
        saveConfig();
      } else {
        screen = SCR_HOME;
      }
      uiDirty = true;
    }
  } else if (screen == SCR_PRESETS) {
    if (step != 0) {
      int next = ((int)cfg.activePreset + step + 6) % 6;
      cfg.activePreset = (uint8_t)next;
      uiDirty = true;
    }
    if (clicked) {
      targetGrains = cfg.presets[cfg.activePreset];
      saveConfig();
      screen = SCR_HOME;
      uiDirty = true;
    }
  } else if (screen == SCR_CAL_READY) {
    if (clicked) {
      float revs = 10.0f + ((float)cfg.retractDeg / 360.0f);
      if (runAugerSteps(revsToSteps(revs), true, "Calibro: 10.0 giri..", true)) {
        calMeasuredTenRevs = cfg.grainsPerRev * 10.0f;
        screen = SCR_CAL_INPUT;
      } else {
        screen = SCR_HOME;
      }
      uiDirty = true;
    }
  } else if (screen == SCR_CAL_INPUT) {
    if (step != 0) {
      unsigned long now = millis();
      float mult = (now - lastStepAtMs < 45) ? 0.5f : 0.1f;
      lastStepAtMs = now;
      calMeasuredTenRevs = constrain(calMeasuredTenRevs + step * mult, 2.0f, 300.0f);
      uiDirty = true;
    }
    if (clicked) {
      cfg.grainsPerRev = calMeasuredTenRevs / 10.0f;
      saveConfig();
      beep(2093, 120);
      screen = SCR_HOME;
      uiDirty = true;
    }
  }

  if (uiDirty) {
    uiDirty = false;
    switch (screen) {
      case SCR_HOME:      drawHome(); break;
      case SCR_MENU:      drawMenu(); break;
      case SCR_PRESETS:   drawPresets(); break;
      case SCR_CAL_READY: drawCalReady(); break;
      case SCR_CAL_INPUT: drawCalInput(); break;
    }
  }
}
