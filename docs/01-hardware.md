# HC-LINK V5 — hardware

Tags: **[obs]** measured on a unit or read from its firmware · **[inf]** inferred · **[?]** unknown.
Unit examined: PCB silk `LINK_V5.0.0.0`, `2024-05-07`, QR label `2610_0826`, firmware `LINK V1.0.0.14`,
bootloader `LINK_IAP V2.00`.

![front](img/board-front.jpg) ![back](img/board-back.jpg)

## 1. Parts

| Ref | Part | Role |
|---|---|---|
| U? (LQFP64) | **STM32F103RCT6** — DBGMCU 0x10036414, 256 KB flash, 48 KB RAM **[obs]** | everything |
| Y1 | 8 MHz crystal | HSE → PLL ×9 = 72 MHz, USB 48 MHz **[obs]** (RCC_CFGR 0x001DC40A) |
| U2 (SOP8) | MXIC MX25L… SPI NOR | offline image store **[inf]** (SPI1) |
| U3 (TSSOP20) | TI LVC245A | target-side buffer **[obs]** marking |
| U1 (SC70-6) | I²C digital potentiometer at 0x2F (MCP4017/18-type) | target VDD level **[inf]** (written byte 0x5E = address 0x2F, write) |
| L1, L2 + transistors | — | adjustable VDD regulator and VPP boost **[inf]** |
| 1117 (SOT-223) | 3.3 V LDO | board supply **[obs]** marking |
| LEDs | red "FAIL" (PA10), green "OK" (PA9) | active low, undriven = off **[obs]** |
| button | tact switch (PA0) | starts offline (standalone) programming **[obs]** (code) |
| USB | USB-A plug and USB-C socket on the same bus | 0d29:0204 |

## 2. Headers

**P1** (top edge): `GND · VDD · SCK · SDA` = the STM32's own SWD (SCK = SWCLK PA14, SDA = SWDIO PA13) **[obs]**.
P1 VDD is the board's 3.3 V rail. RDP is off on shipped units **[obs]**, so the flash can be backed up and
rewritten here with any SWD probe.

**P2** (10-pin box header, target side). Back-side silk, two columns:

| left column | right column |
|---|---|
| TCK | VPP |
| TMS | TDI |
| RST | GND |
| TX  | VDD |
| TDO | RX  |

Pin numbering is not printed; odd = left column is the usual box-header convention **[inf]**.

Signal use **[obs]**:
- two-wire (HC89 "SWD" in Holychip's papers): SCK = **TCK**, SDA = **TDO**;
- ARM SWD (the CMSIS-DAP side): SWCLK = **TCK**, SWDIO = **TDO** (not TMS!), nRESET = RST;
- OTP/MTP (VPP) programming: PGC = **TCK**, PGD = **TDO**, plus VPP ([30-otp-mtp.md](30-otp-mtp.md));
- RISC-V (HC32W) ISP and the UART bridge: TX/RX ([40-riscv-hc32w.md](40-riscv-hc32w.md)).
- UART bridge: TX/RX. On the examined unit + test board the working wiring was target TX → the pin used as
  the HC-LINK's receive line after swapping once; check with a loopback before relying on the labels.

## 3. MCU pin map

From live GPIO register snapshots taken over P1 while sending one USB command at a time (P2 empty), plus code.

### Target signals
| Pin | Function | Evidence |
|---|---|---|
| PC5 | TCK / SWCLK / two-wire SCK, push-pull | toggled by DAP_SWJ_Pins bit 0 **[obs]** |
| PC8 | TDO / SWDIO / two-wire SDA, bidirectional | DAP_SWJ_Pins bit 1; input with pull-up for reads **[obs]** |
| PC9 | buffer direction for PC8: **1 = target → MCU**, 0 = MCU → target | **[obs]** |
| PB2 | nRESET, push-pull through the buffer | DAP_SWJ_Pins bit 7 **[obs]** |
| PB0 / PB1 | TDI / TMS of the JTAG-style routines | code **[obs]**; not driven by CMSIS-DAP TDI **[obs]** |
| PB10 / PB11 | USART3 TX / RX (UART bridge) | **[obs]** |

Direction switching as the stock firmware does it **[obs]**: to read, set PC9 = 1 first, then PC8 = input with
pull-up (ODR bit = 1); to write, set PC9 = 0 first, then PC8 = output.

### Target supply (P2 VDD)
| Pin | off | 3.3 V mode | 5 V mode |
|---|---|---|---|
| PC6 | 0 | 1 | 1 |
| PA1 | 0 | 1 | 1 |
| PA2 | 1 | 0 | 0 |
| PB6 | 1 | 0 | 0 |
| PB12 | input | output 0 | input |
| PB9 | input | input | output 0 |
| PC0 | 0 | 0 | 1 |
| pot (I²C 0x2F) | — | 0x7F | 0x5A |
| PC4 (input, VDD sense, ADC IN14) | 0 | (0 at 3.14 V) | 1 |

Sequence used by the firmware (FUN_080253fc 3.3 V / FUN_08025480 5 V / FUN_080256d8 off) **[obs]**:
`on`: level-select pin output low, PC6 = 1, write pot, PC0 = mode, PA2 = 0, PA1 = 1, PB6 = 0, settle;
`off`: PC6 = 0, PC0 = 0, PA1 = 0, PA2 = 1, PB6 = 1, wait 50 ms.

Pot I²C, bit-banged **[obs]**: SDA = PC1, SCL = PC2. Start (SDA 1, SCL 1, SDA 0, SCL 0); byte MSB first
(SCL 0, data, SCL 1); ACK by switching PC1 to input; stop (SCL 0, SDA 0, SCL 1, SDA 1). Frame:
`0x5E, level`.

### Programming voltage (P2 VPP)
| Pin | VPP off | VPP on |
|---|---|---|
| PC7 | 0 | 1 (enable) |
| PA3 | 1 | 0 |
| PB7 | 1 | 0 |
| PB13 / PB14 / PB15 | input | one of them output 0 = level select |
| PA4 (input, VPP sense, ADC IN4) | 0 | 1 |

Second pot = VPP level, on its own bit-banged I²C bus: **SDA = PC13** (FUN_08025ddc, ACK read FUN_08025da8),
**SCL = PC14** (FUN_08025d88); same frame `0x5E, level` (FUN_08026d50); both lines stay high after the stop
condition **[obs]**. Values: level 1 / default → PB14, 0x45; level 2 → PB13,
0x42; level 3 → PB15, 0x7F **[obs]**.

### Internals
| Pin | Function |
|---|---|
| PB3 / PB4 / PB5 | SPI1 SCK / MISO / MOSI (AFIO SPI1_REMAP = 1) → NOR flash **[obs]**/**[inf]** |
| PA15 | NOR chip select **[inf]** |
| PA9 / PA10 | green / red LED, active low (other pin floating = off) **[obs]** |
| PA13 / PA14 | MCU SWD (P1) |
| PA0 | offline-program **button**, active low, 10 ms debounce **[obs]** (code, FUN_08010dec) |
| PC10 | **USB D+ pull-up switch**: high = disconnected (set early in `main` and before reboots), low = connected **[obs]** (code, FUN_08022cc4) |
| PA6 | low during the driver-0 JTAG connect, high during driver-1 RC calibration; header pin unknown **[obs]**/**[?]** |
| PA8, PB8 | **[?]** (PA8 and PA15 are not the USB pull-up control: pulsing them did not disconnect USB **[obs]**) |

## 4. Measured voltages (no load, 2026-12-11) **[obs]**

| State | P2 VDD | P2 VPP |
|---|---|---|
| all off | 0.001 V | 0.003 V |
| VDD 3.3 V mode | 3.138 V | — |
| VDD 5 V mode | 5.146 V | — |
| VPP level 1 (default) | 5.146 V | 8.536 V |
| VPP level 2 | — | 8.857 V |
| VPP level 3 | — | 5.458 V |
| VPP off, VDD on | — | 0.003 V |

**The target-side I/O level follows the HC-LINK's own VDD** (the buffer runs from that rail) **[obs]**:

| VDD | TCK high | TCK low |
|---|---|---|
| off | ≈ 0 V (nothing driven) | — |
| 3.14 V | 2.80 V | 0.11 V |
| 5.15 V | 4.78 V | — |

Consequences:
- no target signals at all unless the HC-LINK powers VDD — that is why the stock firmware switches VDD on at
  `DAP_Connect` (and leaves it on after `DAP_Disconnect`) **[obs]**; never wire P2 VDD to a board that has its own,
  different supply;
- 5 V mode means 5 V signals;
- **RST is driven push-pull**: with RST wired, an STM32 target cannot perform a software reset (SYSRESETREQ needs
  to pull its own NRST low; RCC_CSR stayed 0). Without the RST wire the same reset works (RCC_CSR = 0x14000000)
  **[obs]**.
