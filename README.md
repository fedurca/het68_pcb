# het68_pcb

Zadání a KiCad návrh PCB pro **het68** (akustická detekce dronů).

Co ještě zbývá před zadáním do výroby, včetně testovatelnosti a odolnosti proti rušení: [problems.md](problems.md).

Aktuální verze: **[v7.6.0](https://github.com/fedurca/het68_pcb/releases/tag/v7.6.0)** — viz [CHANGELOG.md](CHANGELOG.md). Kusovník sady: [kicad/BOM_KIT.csv](kicad/BOM_KIT.csv). Po deskách: [kicad/BOM_v4.csv](kicad/BOM_v4.csv).

Firmware a geometrie pole: [fedurca/het68](https://github.com/fedurca/het68). Zadání: [docs/ZADANI_PCB.md](docs/ZADANI_PCB.md). Projekty v KiCadu: [kicad/README.md](kicad/README.md). Propojení Core a silové desky: [docs/INTERCONNECT_v4.md](docs/INTERCONNECT_v4.md).

## Co to je

v4 je sada **Core 8L + vyměnitelná silová deska + šest satelitů**. Na měď nepřijde 230 V, 22 kV ani 110 kV.

**Core** (`kicad/het68-core`) je 118 × 142 mm. Nese nativní RP2350B, flash, PSRAM, USB-C, šest RJ45 s LVDS (tři na horní hraně, tři nad spodní řadou filtrů), piezo, env senzor, stavovou SK6812, tlačítka RESET / BOOT / USER a `J_MESH` na Heltec WiFi LoRa 32 V3 (868 MHz). Sedmý RJ45 `J_PWR` jde na silovou desku a veze jen `+5V_ALWAYS`, GND a I2C. Spodní jacky `J4`–`J6` mají stejné natočení jako horní, takže CMC, TVS, pojistka a ferit zůstávají pod konektorem a deska kvůli nim sahá až k 142 mm. Akcelerometr na desce není. MeshCore běží na Heltecu, takže uzel v síti žije, i když DSP spí. `WAKE_DSP` zapíná `+3V3_DIG`.

**Silová deska** má tři SKU se stejným RJ45: NN (multiplex CT), VN (silnější GDT/TVS), VVN (harvest CT + Rogowski). Společný front-end je jen sekundár: GDT, TVS, LC, burden, crowbar, MPPT, článek 21700 (LiFePO4/LTO), 5 V a vždyživý `+3V3_RF` pro INA3221. Proud, harvest a související měření zůstávají na silové desce a čtou se po I2C. Analogové ADC piny Core kabelem neprocházejí.

**Satelit** je šest čtverců 50 × 50 mm, 8L. Mikrofon je uprostřed, kolem něj kruh **8× SK6812**. Svislý RJ45 a konfigurační propojky jsou na zadní straně co nejblíž středu. Režim linky volí propojka: diferenciální LVDS, jednostranných 3,3 V, nebo 1,8 V přímo na T5848. Význam propojek a postup osazení: [docs/SATELIT.md](docs/SATELIT.md). Mapa [`docs/PINOUT_SAT_v4.csv`](docs/PINOUT_SAT_v4.csv).

## Prototyp

Náhledy jsou z mědi v7.6.0. U Core se změnily testovací plošky; ostatní desky zůstávají z v7.5.0.

![Core, tři RJ45 nahoře, tři nad spodními filtry a J_PWR vpravo](docs/img/v760/core-3d.png)

![Core z boku: zástrčka míří kolmo z desky](docs/img/v760/core-side.png)

![Satelit, čtverec 50 mm: kruh LED kolem středu](docs/img/v760/sat-front-3d.png)

![Satelit zezadu: RJ45, mikrofon a propojky](docs/img/v760/sat-back-3d.png)

![Satelit z boku: konektor sedí u desky](docs/img/v760/sat-side.png)

![Silová NN, jeden RJ45 k Core](docs/img/v760/pwr-nn-3d.png)

![Silová VN](docs/img/v760/pwr-vn-3d.png)

![Silová VVN](docs/img/v760/pwr-vvn-3d.png)

Měď: [Core](docs/img/v760/core-top.svg) · [Core zespodu](docs/img/v760/core-bottom.svg) · [satelit ven](docs/img/v760/sat-front.svg) · [satelit zadek](docs/img/v760/sat-back.svg) · [NN](docs/img/v760/pwr-nn-top.svg) · [VN](docs/img/v760/pwr-vn-top.svg) · [VVN](docs/img/v760/pwr-vvn-top.svg). Maska venkovní strany satelitu: [SVG](docs/img/v760/sat-front-mask.svg). Schémata: [Core](docs/img/v760/core-sch.pdf) · [satelit](docs/img/v760/sat-sch.pdf) · [NN](docs/img/v760/pwr-nn-sch.pdf) · [VN](docs/img/v760/pwr-vn-sch.pdf) · [VVN](docs/img/v760/pwr-vvn-sch.pdf). Gerbery a nastavení formuláře: [`kicad/jlc/`](kicad/jlc/) · [NASTAVENI.md](kicad/jlc/NASTAVENI.md).

![Sestava v7.6.0](docs/img/v760/sestava.svg)

## Vyrobitelnost

Na měď nejde 230 V / 22 kV / 110 kV. Gerbery z `kicad-cli` v `kicad/*/fab/` a v [`kicad/jlc/`](kicad/jlc/). TPV: JLC / standardní výroba, ENIG na 8L, ≥ 0603, ne BGA. QFN-80 0,4 mm a LGA chtějí ENIG.

| Deska | Rozměr | ERC error | DRC | Objednat? |
|---|---|---|---|---|
| Core | 118 × 142 mm, 8L Faraday, ENIG | 0 | 0 zkratů, 0 mezer, 0 otevřených párů | měď ano; testovací plošky na 154 z 158 sítí |
| Satelit | 50 × 50 mm, 8L, ven jen LED | 0 | 0 zkratů, 0 mezer, 0 otevřených párů | měď ano; testovací plošky na 27 z 38 sítí |
| Silová NN/VN/VVN | 140 × 77 mm, 8L, vnější měď 2 oz pokud kalkulace umí | 0 | 0 zkratů, 0 mezer, 0 otevřených párů | měď ano; každá síť má testovací plošku (NN/VN 34, VVN 35) |

Schémata jsou elektricky uzavřená (ERC 0 chyb). Core je 8vrstvá: mezi GND_L5 a GND_L7 je SIG_L6. Prokov je 0,30/0,15 mm. Satelit je čtverec 50 mm, 8 vrstev, prokov 0,60/0,20 mm. Mikrofon je ve středu, RJ45 a režimové propojky jsou na zadní straně hned u něj. Silové desky jsou 8vrstvé: ke skladbě přibyly zemní plochy GND_L6 a GND_L7. Silové stopy jsou na vnější mědi, I2C a sense na vnitřní vrstvě. Stitch prokov je 1,00/0,50 mm, únik z jemného rastru 0,80/0,40 mm.

Délky párů LVDS a hodin nejsou srovnané. DRC hlásí varování potisku, visících stop a prokovů a úzkých měděných třísek; zkrat, mezera ani otevřený pár mezi nimi není.

## VF / EMC (silné rušení)

- Core je 8L Faraday: L2, L5 a L7 jsou souvislá GND, L4 je plocha `+3V3_DIG`. L6 je signál mezi dvěma zeměmi. Satelit je 8L se stejným principem: SIG_L6 leží mezi GND_L5 a GND_L7. Silová deska je 8L: pod GND_L5 jsou další dvě zemní plochy. Sense a I2C jdou mezi GND_L2 a GND_L5.
- Diferenciální režim vozí I²S po LVDS (T568B páry). Propojka na satelitu umí i jednostranných 3,3 V a 1,8 V. Stínění je na GND na Core i na satelitu.
- CMC na SCK, WS i SD na obou koncích; nízko-kapacitní TVS napříč párem; 100 Ω u přijímače (SN65LVDS2 / SN65LVDS32 nemají vnitřní zakončení).
- Ferit 600 Ω na 3V3 každého jacku a na satelitu za PPTC.
- Krystal 12 MHz s C0G 15 pF. Sériové 33 Ω na I²S u MCU, 22 Ω + ESD na UART MeshCore.
- Rádio (SX1262) je na Heltecu mimo DSP. Heltec bere 5 V z `J_MESH`. `+3V3_DIG` je hradlované.

## Co je ještě potřeba

1. **Firmware.** DSP = RP2350B. MeshCore na Heltecu: `Heltec_lora32_v3`, UART GPIO5/6, WAKE GPIO7. Měření ze silové desky jde po I2C na INA3221, ne po ADC pinech Core.
2. **Měď je spojená.** QFN, LVDS i silová deska mají 0 otevřených párů. Osazení silové desky a satelitu čeká na katalogové LCSC, kódy se nedoplňují odhadem.
3. **Heltec je lab.** ~40–80 mA. Stamp nRF52 později. LTO povinná, minimální SOC repeateru 30 %.
4. **110 kV.** Žádný externí kabel ze sféry. Anténa U.FL do slotu u stampu.
5. **RGB na 3,3 V.** SK6812 na satelitu je na `+3V3`. Katalog chce vyšší napětí, takže řetěz se nemusí rozsvítit.

## Sestava

Kleště / CT jsou na jednom izolovaném vodiči. Na desku jde jen sekundár (burden, LC, crowbar). Panel a článek LiFePO4/LTO jsou u silové desky. Na Core jde z ní jeden RJ45: 5 V a I2C. Šest satelitů je na vlastních RJ45.
