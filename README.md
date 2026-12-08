# Dosatore Volumetrico NEMA 17 + RAMPS 1.4 + Display 12864 + USB-OTG

Stazione All-In-One compatta con **Arduino Mega 2560 + RAMPS 1.4 + RepRapDiscount Full Graphic Smart Controller (12864 ST7920)** controllabile **sia via cavo USB-OTG da `VibraTrickler_USB_OTG.apk`**, sia in autonomia dal display 12864.

## 1. File pronti nella cartella
- **Progetto Bambu Lab P1P (0% supporti, piatto unico):** `Stazione_AllInOne_Coclea_12864_P1P.3mf`
- **STL singoli:** `01_auger_screw.stl`, `02_auger_barrel.stl`, `03_hopper_funnel.stl`, `04_hopper_lid.stl`, `05_console_box_12864.stl`, `06_top_cradle_lid.stl`, `07_drop_spout_nozzle.stl`
- **Firmware Arduino Mega (zero librerie esterne):** `prusa_12864_auger/prusa_12864_auger.ino`
- **App Android con controllo USB-OTG:** `VibraTrickler_USB_OTG.apk`

## 2. Montaggio Elettronica (Zero Saldature)
1. **IMPORTANTE (dalla foto della tua RAMPS 1.4):** gli slot dei driver sono attualmente vuoti! Inserisci **1 driver stepper** (es. `A4988` o `DRV8825`, controllando l'orientamento del pin `GND/EN`) nello **slot `X`** della RAMPS 1.4 (i 3 jumper sotto `X` sono già inseriti = `1/16` microstep).
2. Collega il motore **NEMA 17** al connettore **X** della RAMPS 1.4.
3. Monta l'adattatore Smart Controller su **AUX-3 / AUX-4** della RAMPS e collega i due cavi piatti **EXP1** e **EXP2** al display **12864**.
4. Alimentazione **12V** nel morsetto **5A** della RAMPS 1.4.
5. Collega l'Arduino Mega al Redmi Note 7 con un adattatore/cavo **USB-C OTG**.

## 3. Come funziona con l'APK (`VibraTrickler_USB_OTG.apk`)
1. Apri `VibraTrickler`, avvia fotocamera e imposta **ZERO** e **BRACCIO** sulla bilancia Lee.
2. Nella card **🌀 Coclea USB-OTG**, tocca **🔌 Collega Arduino** e conferma il permesso USB.
3. Imposta i grani di sgrossatura (es. `21.8 gr` per poi finire a `23.1 gr`).
4. Premi **⚡ Sgrossa + Trickle Auto**:
   - Il telefono manda `DOSE 21.8` ad Arduino via cavo USB.
   - Il NEMA 17 eroga ~21.8 gr in ~1.5s e fa `-18°` di ritrazione anti-goccia.
   - Arduino risponde `DONE`, il telefono aspetta `0.9s` e avvia da solo il **Vibra-Trickler** fino allo ZERO perfetto!
