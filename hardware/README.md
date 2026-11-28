# Fairy-lights controller PCB

60 × 45 mm, 2-layer, all through-hole. Hosts an ESP-01 (socketed) running the
fairy-lights firmware, a Pololu 3.3 V regulator, and screw terminals for 5 V
in, the LED string and a power-injection feed.

![top](images/top.png)

| File | What |
|---|---|
| `fairy-lights-controller.kicad_pcb` | The board — open in KiCad's PCB Editor |
| `gen_board.py` | Generates the board (placement, nets, routing, pours) |
| `fabrication/fairy-lights-controller-gerbers.zip` | Gerbers + drill, ready to upload to JLCPCB/PCBWay |
| `images/` | Renders |

There is no schematic: the board is generated from the netlist in
`gen_board.py`. To change it, edit the script and regenerate (below) rather than
hand-editing the PCB, or the next regeneration will overwrite your edits.

## Circuit

| Net | Connects | Why |
|---|---|---|
| +5V | J1.1 (in), J2.1 (LED), J3.1 (inject), C1+, C4+, U2 VIN | 2.5 mm tracks between terminals (≈5 A) |
| GND | J1.2, J2.3, J3.2, C1−, C4−, U2 GND, U1 GND, C2−, C3, J4 GND | 2.5 mm track + pours on both layers. A ground feed at the injection point matters as much as the +5V one |
| +3V3 | U2 VOUT, U1 VCC, C2+, C3, R2–R5 | |
| EN / RST / GPIO0 / GPIO2 | U1 → 10k pull-up each (R2–R5) | Original ESP-01 has no on-board pull-ups; GPIO0 & GPIO2 must be high to boot from flash |
| DIN | GPIO2 → R1 330 Ω → J2.2 | Series resistor damps ringing on the data line |
| TX / RX | U1 → J4 | Serial log only (connect adapter TX/RX/GND, not its 3V3) |

U2 PG and SHDN are not connected (Pololu pulls SHDN up internally).

R5 (GPIO2 pull-up) is optional: the test build booted reliably without it,
since GPIO2 floats high at boot with the LED string attached. Fit it if the
board ever fails to boot with the string connected.

C3 (100 nF at the ESP-01) is also optional: the ESP-01 has its own on-board
decoupling and C2 (470 µF) handles the WiFi current spikes. Fit it if you see
unexplained resets or WiFi drop-outs.

## Parts

| Ref | Part | Footprint |
|---|---|---|
| U1 | ESP-01 in a **2×4 female header** (2.54 mm) | ESP-01 pads, 1.0 mm holes |
| U2 | Pololu 3.3 V 1 A regulator (5-pin PG SHDN VIN GND VOUT) in a **1×5 female header** | PinSocket 1×5 |
| J1, J3 | 2-pole 5.0 mm screw terminal (MaiXu MX126 or similar) | TerminalBlock MX126-5.0-02P |
| J2 | 3-pole 5.0 mm screw terminal | TerminalBlock MX126-5.0-03P |
| J4 | 1×3 pin header 2.54 mm | PinHeader 1×3 |
| C1 | 1000 µF 10 V electrolytic, 10 mm dia, 5 mm pitch | CP_Radial D10 P5.00 |
| C2 | 470 µF 10 V electrolytic, 8 mm dia, 3.5 mm pitch | CP_Radial D8 P3.50 |
| C4 | 47 µF 10 V electrolytic, 6.3 mm dia, 2.5 mm pitch | CP_Radial D6.3 P2.50 |
| C3 | 100 nF ceramic, 2.5 mm pitch, **optional** (any 10 nF–1 µF ceramic) | C_Disc P2.50 |
| R1 | 330 Ω ¼ W | Axial, 10.16 mm |
| R2–R4 | 10 kΩ ¼ W (EN, RST, GPIO0 pull-ups) | Axial, 10.16 mm |
| R5 | 10 kΩ ¼ W, **optional** — GPIO2 pull-up | Axial, 10.16 mm |
| H1–H4 | M3 mounting holes | |

## Before ordering: check the ESP-01 orientation

The socket is laid out for the module **component side up, antenna overhanging
the top edge**, with pins (top view):

```
   antenna (off the board edge)
   GND   IO2   IO0   RX      <- row nearer the module body
   TX    EN    RST   VCC     <- row at the module's edge
```

VCC is diagonally opposite GND. Compare with the pin labels printed on your
module before ordering — a mirrored footprint would put 3.3 V on GND.

Likewise the regulator socket reads PG SHDN VIN GND VOUT left to right when
viewed from the terminal edge, i.e. the regulator's front (labelled side)
faces the terminals.

## Assembly notes

- Fit the lowest parts first: resistors, C3, then headers/sockets, then the
  electrolytics (mind polarity: the square pad / `+` is positive), then the
  terminals.
- Check there is no short between +5V and GND, and between +3V3 and GND,
  before inserting the ESP-01 and regulator. Power up with only the regulator
  fitted and check 3.3 V at the ESP socket's VCC pin.
- Run the LED string's +5V and GND from J3 to the far end (or the last ~50
  LEDs) of the string — data is never injected.

## Regenerating

```sh
cd hardware
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 gen_board.py
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
$CLI pcb drc --refill-zones --save-board --severity-all fairy-lights-controller.kicad_pcb
$CLI pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
  -o fabrication/gerbers/ fairy-lights-controller.kicad_pcb
$CLI pcb export drill --format excellon --excellon-units mm -o fabrication/gerbers/ fairy-lights-controller.kicad_pcb
(cd fabrication/gerbers && zip -r ../fairy-lights-controller-gerbers.zip .)
```

The DRC should report 0 errors and 0 unconnected items. Its remaining warnings
(silkscreen overlaps, and the ESP-01 outline crossing the board edge) are
cosmetic.
