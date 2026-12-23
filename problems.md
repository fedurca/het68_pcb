# Otevřené body před výrobou

Stav k tagu **v7.5.0** (23. prosince 2026). DRC všech pěti desek je 0 chyb a 0 otevřených párů. ERC schémat je 0 chyb. Gerber zipy v [`kicad/jlc/`](kicad/jlc/) jsou z téže mědi. Tohle jsou body, které před objednávkou pořád zůstávají.

## Než se zadá zakázka

Ve formuláři nechat flying probe a u osmi vrstev i čtyřbodový Kelvin test. Ten ověří, že síť vede, ne že mikrofon nebo LVDS funguje. Rozměry: Core 118 × 142 mm, satelit 50 × 50 mm, silové desky 140 × 77 mm. Všechny jsou 8 vrstev, ENIG.

SK6812 na satelitu je na 3,3 V. Katalog chce 3,7–5,5 V, takže řetěz se nemusí rozsvítit ani když je měď v pořádku. Na desce jiné napájení LED není.

DRC nechává varování, ne chyby: překrytý potisk, visící stopy a prokovy, úzké měděné třísky. Na satelitu je navíc text na zadní straně bez zrcadlení.

## Co kabel mezi Core a silovou deskou neveze

RJ45 nese jen 5 V, GND a I2C. Piny RP2350B `ADC_I`, `ADC_ROGO`, `ADC_PT1000`, `ADC_HARVEST`, `PG_5V` a `BURDEN_EN` na Core nemají protějšek na kabelu. `I2C0_ALERT` končí na silové desce u INA3221. Proud a harvest se dají číst z INA3221 po I2C. Teplota PT1000 a power-good 5 V se po tomto kabelu na Core nedostanou. `+3V3_RF` zůstává na silové desce; na Core z něj zbývá jen land stampu DNP.

Délky LVDS párů, `WAKE_DSP`, `QSPI_SS` a dat LED na Core nejsou srovnané. Spoj je uzavřený, časování páru ne.

## Testovatelnost

Core nemá žádnou testovací plošku. Satelit má plošku na 27 z 38 sítí, silové desky na každé síti. Na Core se sonda po osazení k napájení, SWD a I2C bez plošky dostane jen na pady součástek.

Fiducialy pro osazovací stroj na deskách nejsou. Satelit se osazuje z obou stran, takže tři fiducialy na každé straně pořád chybí.

## Odolnost proti rušení

Výroba by měla jezdit jen v diferenciálním režimu. Jednostranná 3,3 V a přímých 1,8 V vrací proud po stínění a po vnější mědi. LVDS, společné tlumivky, TVS a ferit 600 Ω na 3,3 V na deskách jsou.

Data LED na satelitu jedou bez sériového odporu u `DIN` první diody. Odpor 22–33 Ω a zemní prokov vedle té stopy omezí vyzáření víc než další vrstva.

Impedanci 100 Ω u JLC na první sérii neobjednávat. Na Core, kde LVDS běží přes zmenšenou desku 118 × 142 mm, má smysl až kontrola geometrie páru proti skutečné osmivrstvé skladbě JLC, a to až budou délky srovnané.
