# Interconnect Core ↔ silová deska (v7.5.0)

Jeden stíněný RJ45 (`J_PWR` na Core, `J_CORE` na silové desce). Stejný pinout u NN, VN i VVN. Kabel vede jen I2C a jeden pár 5 V. Analogové sense, `PG_5V`, `BURDEN_EN` a `I2C0_ALERT` na kabelu nejsou: na silové desce končí na testovací plošce, na Core zůstávají jen piny MCU.

Mechanika: zástrčka RJ45, stínění na GND. Kabely u 110 kV **neopustí** sféru.

Napájení `+5V_ALWAYS` žije, i když je DSP vypnutý. `+3V3_DIG` a `+1V8_AUDIO` si Core vyrábí sám z `+5V_ALWAYS`, enable je `WAKE_DSP`.

## Pinout (T568B)

| Pin | Net | Směr | Poznámka |
|---:|---|---|---|
| 1 | `+5V_ALWAYS` | PWR → Core | boost z článku, nebo USB-C na silové desce |
| 2 | `GND` | — | |
| 3 | `I2C0_SCL` | bidir | INA3221 na silové desce; pull-up na Core `+3V3_DIG` |
| 4 | `I2C0_SDA` | bidir | totéž |
| 5 | `GND` | — | |
| 6 | `GND` | — | |
| 7 | `GND` | — | |
| 8 | `GND` | — | |
| SH | `GND` | — | košile konektoru |

Proud, harvest a teplotu čte INA3221 na silové desce. Core se k ní dostane po I2C, až `+3V3_DIG` žije. ADC piny RP2350B (`ADC_I`, `ADC_ROGO`, `ADC_PT1000`, `ADC_HARVEST`) a `PG_5V` / `BURDEN_EN` kabelem neprocházejí.

## Domény

| Net | Kdy žije | Kdo ho vyrábí |
|---|---|---|
| `+5V_ALWAYS` | vždy (USB, článek, harvest) | silová deska; Core USB-C diodou OR |
| `+3V3_RF` | vždy, na silové desce | LDO na silové z `+5V_ALWAYS`; na Core jen land `J_STAMP` DNP a `R_ENRF` |
| `+3V3_DIG` | jen když Heltec drží `WAKE_DSP` | LDO na Core |
| `+1V8_AUDIO` | totéž co DIG | LDO na Core, EN z `WAKE_DSP` |
| I²C0 | jen když DIG žije | pull-up na DIG — INA se čte po probuzení |

Heltec na `J_MESH` bere 5 V, ne `+3V3_RF`.

## PT1000

Svorka je na silové desce (`J_RTD`). Druhý vodič je `PT1000_RTN`. Na Core je dělič `R_PT` 1 kΩ z `+3V3_DIG` a můstek `R_PT2`, ale kabel RJ45 ten signál nenese. Teplotu vodiče tedy z pinu ADC na Core po tomto kabelu nepřečteš.

## Zkrat a crowbar

Dimenzovat stopy sekundáru a crowbaru na odražený proud (`I_pri / n`), ne na 16 kA. U SCT-013-000: 16 kA → ~8 A, 40 kA → ~20 A na sekundáru.
