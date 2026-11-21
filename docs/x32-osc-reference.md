# X32 OSC reference (for the webmix browser mixer)

Source: Patrick-Gilles Maillot, "Unofficial X32/M32 OSC Remote Protocol", doc version 4.02-01 (12 Jan 2020, "applies to FW 4.0 and later").
Read as text from https://tostibroeders.nl/wp-content/uploads/2020/02/X32-OSC.pdf . Other mirrors: static.makemusic.tn, wiki.munichmakerlab.de, zikinf.com. Author: https://sites.google.com/site/patrickmaillot/x32 , repo https://github.com/pmaillot/X32-Behringer .
The Behringer official OSC doc was NOT read (the unofficial one is a superset).

- `p.N` = page number printed in the PDF footer. `~p.N` = inferred from footer position (+/-1). PDF appendix tables are about pp.129-157.
- Desk is FW 4.09; the document stops at 4.02. Anything added in 4.03-4.09 is not covered.
- `[UNCONFIRMED]` = not stated in the PDF text I read, or my inference. `[DERIVED]` = worked out from the PDF's tables/formulas and checked against its sample values.

## 0. Wire format and value types (p.11-15)

| Item | Fact |
|---|---|
| Transport | UDP, desk port 10023. Replies go to the sender's source IP:port (p.7) |
| Message | OSC 1.0: address padded to 4, type tag (`,f` `,i` `,s` `,b`) padded to 4, big-endian args. A message with no type tag is also accepted (p.12) |
| Get | send the address with no args; desk replies with address + value (p.8) |
| Set | address + value. Value is snapped to the nearest legal step (p.13) |
| Float params | always 0.0..1.0 on the wire; real units come from the formulas below (p.12) |
| Enum | send int OR string name (`/ch/01/gate/mode ,i 3` == `,s GATE`). Replies/echoes are ints (p.13). Exception: `keysrc` is a plain int 0..64, no strings (p.13) |
| Bool | enum {OFF, ON} = int 0/1 |
| `%int` | bitmap int |
| `level` | float 0..1, 161 steps (sends, mlevel, solo/talk/osc level) |
| `linf` `[min,max,step]` | `v = min + f*(max-min)`; `f = (v-min)/(max-min)` |
| `logf` `[min,max,steps]` | `v = min*(max/min)^f`; `f = ln(v/min)/ln(max/min)` [DERIVED, matches p.150+ tables] |

### Fader / level curve (p.129)

```
// float f (0..1) -> dB            // dB -> float
f >= 0.5    : d = f*40  - 30       d <  -60 : f = (d+90)/480
f >= 0.25   : d = f*80  - 50       d <  -30 : f = (d+70)/160
f >= 0.0625 : d = f*160 - 70       d <  -10 : f = (d+50)/80
else        : d = f*480 - 90       else     : f = (d+30)/40    // d <= +10
// snap: f = int(f*1023.5)/1023    (fader: 1024 steps)
```
- f=0 is -oo (shown as -90). f=0.75 = 0 dB, f=1.0 = +10 dB (p.129). Doc sample: +3 dB = 0.8250 (p.14).
- `level` params (161 steps) use the same 4 segments, step 1/160: 3 dB steps below -60, 1 dB to -30, 0.5 dB to -10, 0.25 dB above [DERIVED from table ~p.155: 0.0063 -> -87, 0.0688 -> -59]. Snap `round(f*160)/160` [UNCONFIRMED].
- Node-style text set (`/ ,s "ch/01/mix/fader -5"`) takes real dB (p.14).

### Mappings used below

| Kind | f -> real | real -> f |
|---|---|---|
| Freq 201 steps 20..20k Hz (eq f, gate/dyn filter f) | `20*1000^f` | `ln(F/20)/ln(1000)` |
| Freq 121 steps 20..20k (osc f1/f2) | same | same |
| hpf 101 steps 20..400 Hz | `20*20^f` | `ln(F/20)/ln(20)` |
| EQ Q 72 steps, 10..0.3 | `10*0.03^f` | `ln(Q/10)/ln(0.03)` |
| Hold 101 steps 0.02..2000 ms | `0.02*100000^f` | `ln(h/0.02)/ln(100000)` |
| Release 101 steps 5..4000 ms | `5*800^f` | `ln(r/5)/ln(800)` |
| EQ gain -15..+15 step 0.25 | `-15+30f` | `(g+15)/30` |
| Pan -100..+100 step 2 | `-100+200f` (0.5 = centre) | `(p+100)/200` |
| Preamp trim -18..+18 step 0.25 | `-18+36f` | `(t+18)/36` |
| Headamp gain -12..+60 step 0.5 | `-12+72f` | `(g+12)/72` |
| Delay 0.3..500 ms step 0.1 | `0.3+499.7f` | `(t-0.3)/499.7` |

Checks from the PDF: `/ch/01/eq/1 ,ifff 2 0.2650 0.5000 0.4648` = PEQ, 20*1000^0.265 = 124 Hz, 0 dB, Q 10*0.03^0.4648 = 1.96 (p.13). Table points that match: 0.0050 -> 20.7 Hz; Q 0.0141 -> 9.5; hold 0.1 -> 0.06; release 0.25 -> 27 ms; hpf 0.25 -> 42 Hz.
Full step tables (fader 1024, freq 201/121/101, Q 72, hold, release, level 161, RTA decay, mgain, automix weight, trim, headamp, gate range, EQ gain, solo dim) are in the PDF appendix pp.~130-156.

## 1. Strips

### 1.1 Which sections each strip has (pp.26-38)

| Strip | Address | Count | Channel id (meters/6, selidx) | config | preamp | delay | gate | dyn | insert | eq bands | sends |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Input | `/ch/NN` | 01..32 | 0..31 | name icon color source | trim invert hpon hpslope hpf | yes | yes | yes | yes | 4 | 16 buses |
| Aux in | `/auxin/NN` | 01..08 | 32..39 | name icon color source | trim invert | no | no | no | no | 4 | 16 buses |
| FX return | `/fxrtn/NN` | 01..08 | 40..47 | name icon color | no | no | no | no | no | 4 | 16 buses |
| Bus | `/bus/NN` | 01..16 | 48..63 | name icon color | no | no | no | yes | yes | 6 | 6 matrices |
| Matrix | `/mtx/NN` | 01..06 | 64..69 | name icon color; `config/preamp/invert` | no | no | no | yes | yes | 6 | none |
| Main LR | `/main/st` | - | 70 | name icon color | no | no | no | yes | yes | 6 | 6 matrices |
| Main M/C | `/main/m` | - | 71 | name icon color | no | no | no | yes | yes | 6 | 6 matrices |
| DCA | `/dca/N` | 1..8 | - | name icon color | | | | | | | `/dca/N/on`, `/dca/N/fader` |

- Bus, matrix, main have no gate. `dyn/keysrc` is printed only for ch and bus [as printed; UNCONFIRMED on desk].
- `mix/st`, `mix/mono`, `mix/mlevel` exist for ch, auxin, fxrtn, bus; not for mtx or main.
- `/main/m/mix/pan` is not listed; `/main/st/mix/pan` is.
- grp/dca and grp/mute exist on ch, auxin, fxrtn, bus only.

### 1.2 Config (p.26, 29, 30)

| Address | Tag | Range / meaning |
|---|---|---|
| `config/name` | `,s` | up to 12 chars |
| `config/icon` | `,i` | 1..74 (icon names in PDF appendix ~p.139; not extracted) |
| `config/color` | `,i` | 0..15: `0 OFF, 1 RD, 2 GN, 3 YE, 4 BL, 5 MG, 6 CY, 7 WH, 8 OFFi, 9 RDi, 10 GNi, 11 YEi, 12 BLi, 13 MGi, 14 CYi, 15 WHi` (i = inverted) |
| `/ch/NN/config/source`, `/auxin/NN/config/source` | `,i` | 0..64: `0 OFF, 1..32 In01..32, 33..38 Aux1..6, 39 USB L, 40 USB R, 41..48 Fx1L,1R,...4L,4R, 49..64 Bus01..16` [index numbers DERIVED by counting the list order]. Strip input choice, not physical routing (see 4) |

Node form `/ch/01/config` = `name icon color source` (p.79). Do not send `,siii` to `/ch/NN/config` as plain OSC (p.13 note 7).

### 1.3 Preamp, headamp, delay (p.26, 43)

| Address | Tag | Range / mapping |
|---|---|---|
| `/ch/NN/preamp/trim` | `,f` | linf -18..+18 dB step 0.25 (digital sources only) |
| `preamp/invert` | `,i` | 0/1 |
| `/ch/NN/preamp/hpon` | `,i` | 0/1 low-cut on. PDF row also says "Sets Phantom power off or on", almost certainly a copy error; phantom is `/headamp/NNN/phantom` [UNCONFIRMED] |
| `/ch/NN/preamp/hpslope` | `,i` | enum {12, 18, 24} = int 0,1,2 |
| `/ch/NN/preamp/hpf` | `,f` | logf 20..400 Hz, 101 steps |
| `delay/on` | `,i` | 0/1 |
| `delay/time` | `,f` | linf 0.3..500 ms |
| `/headamp/NNN/gain` | `,f` | linf -12..+60 dB step 0.5. NNN = 000..127 (3 digits) |
| `/headamp/NNN/phantom` | `,i` | 0/1 (+48V) |
| `/-ha/NN/index` | `,i` | READ-ONLY. NN = 00..39 (00..31 = ch01..32, 32..39 = aux in 1..8). Gives the headamp index (0..127) feeding that strip; -1 when the source is not a headamp (card, internal) (p.43) |

Headamp index map (p.43): 000..031 local XLR 1..32, 032..079 AES50 port A devices (48), 080..127 AES50 port B devices (48).
ch -> headamp: do not assume ch N = headamp N-1; read `/-ha/NN/index` (follows `config/source` and `/config/routing/IN`). Default routing gives ch N -> N-1 [UNCONFIRMED for this desk]. `/node ,s headamp/124` answers `/headamp/124 +0.0 OFF` = gain dB, phantom (p.80).

### 1.4 Gate (ch only; p.26)

| Address | Tag | Range / mapping |
|---|---|---|
| `gate/on` | `,i` | 0/1 |
| `gate/mode` | `,i` | 0..4: `EXP2, EXP3, EXP4, GATE, DUCK` |
| `gate/thr` | `,f` | linf -80..0 dB step 0.5: `-80+80f` |
| `gate/range` | `,f` | linf 3..60 dB step 1: `3+57f` |
| `gate/attack` | `,f` | linf 0..120 ms: `120f` |
| `gate/hold` | `,f` | logf 0.02..2000 ms |
| `gate/release` | `,f` | logf 5..4000 ms |
| `gate/keysrc` | `,i` | 0..64, list as `config/source` (int only) |
| `gate/filter/on` | `,i` | 0/1 |
| `gate/filter/type` | `,i` | 0..8: `LC6, LC12, HC6, HC12, 1.0, 2.0, 3.0, 5.0, 10.0` (last five = band filter Q) |
| `gate/filter/f` | `,f` | logf 20..20k, 201 steps |

### 1.5 Dynamics (ch, bus, mtx, main/st, main/m; p.26-27, 32-37)

| Address | Tag | Range / mapping |
|---|---|---|
| `dyn/on` | `,i` | 0/1 |
| `dyn/mode` | `,i` | 0/1 `COMP, EXP` |
| `dyn/det` | `,i` | 0/1 `PEAK, RMS` |
| `dyn/env` | `,i` | 0/1 `LIN, LOG` |
| `dyn/thr` | `,f` | linf -60..0 dB step 0.5: `-60+60f` |
| `dyn/ratio` | `,i` | 0..11: `1.1, 1.3, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10, 20, 100` |
| `dyn/knee` | `,f` | linf 0..5 step 1: `5f` |
| `dyn/mgain` | `,f` | linf 0..24 dB step 0.5: `24f` |
| `dyn/attack` | `,f` | linf 0..120 ms: `120f` |
| `dyn/hold` | `,f` | logf 0.02..2000 ms |
| `dyn/release` | `,f` | logf 5..4000 ms |
| `dyn/pos` | `,i` | 0/1 `PRE, POST` |
| `dyn/keysrc` | `,i` | 0..64 (ch, bus) |
| `dyn/mix` | `,f` | linf 0..100 % step 5: `100f` |
| `dyn/auto` | `,i` | 0/1 |
| `dyn/filter/on|type|f` | | same as gate filter |

### 1.6 Insert (p.27)

| Address | Tag | Range |
|---|---|---|
| `insert/on` | `,i` | 0/1 |
| `insert/pos` | `,i` | 0/1 `PRE, POST` |
| `insert/sel` | `,i` | 0..22: `0 OFF, 1 FX1L, 2 FX1R, ... 16 FX8R, 17 AUX1 ... 22 AUX6` |
| `/-insert/fx[1-8]L|R`, `/-insert/aux[1-6]` | `,i` | which strip the FX/aux input is inserted into (p.43); node order fx1L,fx1R..fx8R,aux1..6 |

### 1.7 EQ (p.27, 29-37)

| Address | Tag | Range / mapping |
|---|---|---|
| `eq/on` | `,i` | 0/1 |
| `eq/B/type` | `,i` | ch/auxin/fxrtn/bus: 0..5 `LCut, LShv, PEQ, VEQ, HShv, HCut`. mtx/main: 0..13 adds `BU6, BU12, BS12, LR12, BU18, BU24, BS24, LR24`. "eq 2 and 5 may be ignored" on mtx/main (p.34-35) |
| `eq/B/f` | `,f` | logf 20..20k, 201 steps: `20*1000^f` |
| `eq/B/g` | `,f` | linf -15..+15 dB step 0.25: `-15+30f` |
| `eq/B/q` | `,f` | logf 10..0.3, 72 steps: `Q = 10*0.03^f` (f=0 narrow Q 10, f=1 wide Q 0.3) |

B = 1..4 for ch/auxin/fxrtn, 1..6 for bus/mtx/main. Desk band names: Low, Low2, Lo-Mid, Hi-Mid, High2, High (`/-stat/eqband` 0..5, p.61; Low2/High2 only on 6-band strips).
Node form sets all: `/ch/01/eq/1 ,ifff type f g q` (p.13).

### 1.8 Mix (p.27-28)

| Address | Tag | Range / mapping |
|---|---|---|
| `mix/on` | `,i` | 0/1. 1 = channel ON (unmuted) [standard X32 behaviour, UNCONFIRMED in this PDF text] |
| `mix/fader` | `,f` | level, 1024 steps |
| `mix/st` | `,i` | 0/1 to main LR |
| `mix/pan` | `,f` | linf -100..+100 step 2 |
| `mix/mono` | `,i` | 0/1 to M/C |
| `mix/mlevel` | `,f` | level 161 (M/C send level) |
| `mix/MM/on` | `,i` | MM = 01..16 (ch, auxin, fxrtn); 01..06 (bus, main) |
| `mix/MM/level` | `,f` | level, 161 steps |
| `mix/MM/pan` | `,f` | linf -100..+100; only odd MM (01,03..15; 01,03,05 for bus/main) |
| `mix/MM/type` | `,i` | only odd MM. ch/auxin/fxrtn 0..5 `IN/LC, <-EQ, EQ->, PRE, POST, GRP`; bus/main 0..4 (no GRP) |
| `mix/MM/panFollow` | `,i` | FW 4.0+, odd MM; 0/1 |
| `/dca/N/on`, `/dca/N/fader` | | DCA on, fader (1024 level) |

`type` = tap point of the send (input/low-cut, pre-EQ, post-EQ, pre-fader, post-fader, subgroup). Even-numbered MM follow the odd partner [UNCONFIRMED].
Sends-on-faders state: `/-stat/sendsonfader`, `/-stat/bussendbank` (p.61).

### 1.9 Groups (p.28)

| Address | Tag | Value |
|---|---|---|
| `grp/dca` | `,i` | %int 0..255, bit0 = DCA1 ... bit7 = DCA8 [bit order UNCONFIRMED] |
| `grp/mute` | `,i` | %int 0..63, bit0 = mute group 1 ... bit5 = group 6 [bit order UNCONFIRMED] |
| `automix/group` | `,i` | ch 01..08 only: 0 OFF, 1 X, 2 Y |
| `automix/weight` | `,f` | ch 01..08 only: linf -12..+12 dB step 0.5 |

## 2. Mute groups, solo, selection

| Address | Tag | Meaning (page) |
|---|---|---|
| `/config/mute/N` | `,i` | N = 1..6. Mute-group master 0/1, "Mute Group selection" (p.22). 1 = group engaged (members muted) [UNCONFIRMED wording; test on a spare channel] |
| `/ch/NN/grp/mute` | `,i` | membership bitmask (1.9) |
| `/-stat/solosw/NN` | `,i` | solo switch 0/1, NN = 01..80 (p.65): `01-32 Ch, 33-40 Auxin1-8, 41-48 FxRtn1-8, 49-64 Bus1-16, 65-70 Matrix1-6, 71 L/R, 72 Mono/Center, 73-80 DCA1-8` (two digits). Other page (p.128) says 01..70 for fader strips |
| `/-stat/solo` | `,i` | READ ONLY: 1 if any solo is on (CLEAR SOLO lamp) (p.61) |
| `/-action/clearsolo` | `,i` | 1 = clear all solos (p.68) |
| `/-stat/selidx` | `,i` | selected strip 0..71 (0-31 Ch, 32-39 Aux in, 40-47 FxRtn, 48-63 Bus, 64-69 Matrix, 70 L/R, 71 M/C). Desk sends it for all except L/R when `/-prefs/autosel` is on; DCA not reported (p.61) |
| `/config/solo/level` | `,f` | level 161 steps |
| `/config/solo/source` | `,i` | 0..6 `OFF, LR, LR+C, LRPFL, LRAFL, AUX56, AUX78` |
| `/config/solo/sourcetrim` | `,f` | linf -18..+18 step 0.5 |
| `/config/solo/chmode` `busmode` `dcamode` | `,i` | 0 PFL, 1 AFL |
| `/config/solo/exclusive` `followsel` `followsolo` `dim` `mono` `delay` `masterctrl` `mute` `dimpfl` | `,i` | 0/1 |
| `/config/solo/dimatt` | `,f` | linf -40..0 dB step 1 |
| `/config/solo/delaytime` | `,f` | linf 0.3..500 ms |
| `/config/chlink/1-2 ... 31-32`, `auxlink`, `fxlink`, `buslink`, `mtxlink` | `,i` | 0/1 stereo link of odd/even pair (p.21); address has a hyphen e.g. `/config/chlink/1-2` |

Soloing on the desk changes what the operator hears; per D-001 ask before writing solo.

## 3. FX (p.40, 87-102, appendix ~p.157)

### 3.1 Slots

| Address | Tag | Notes |
|---|---|---|
| `/fx/N/type` | `,i` | N = 1..4: 0..60 (list 3.2). N = 5..8: 0..33 (list 3.3) |
| `/fx/N/source/l`, `/fx/N/source/r` | `,i` | printed for N = 1..4 only [5-8 UNCONFIRMED]. 0..17: `0 INS, 1..16 MIX1..MIX16, 17 M/C` |
| `/fx/N/par/PP` | `,f` or `,i` | PP = 01..64 (2 digits). Meaning depends on type. Floats: linf/logf per table; enum/on-off pars are ints (the PDF type string, e.g. DLY `ffiiifffffff`, shows which) |

FX 1-4 vs 5-8:
- FX 1-4 accept all 61 types; used as send effects (reverb, delay, chorus...) fed by `source/l|r` (a mix bus, or INS).
- FX 5-8 accept only the 34 types in 3.3 (EQ, dynamics, enhancers, amps, phaser, filter, panner, suboctaver). No reverb or delay. These are insert-style (see `/-insert/fx5L..8R`).
- The two enum lists use DIFFERENT numbering (GEQ2 = 27 on 1-4, 0 on 5-8). Read `/fx/N/type` first and use the matching list [as printed p.40; UNCONFIRMED on desk].
- Par meanings are the same for the same effect on any slot.
- FX meters: `/meters/9`, `/10`, `/14`, `/15` (section 6).
- Changing `type` loads that type's par set; read pars after changing type [UNCONFIRMED].

### 3.2 `/fx/1-4/type` enum (p.40)

```
 0 HALL  1 AMBI  2 RPLT  3 ROOM  4 CHAM  5 PLAT  6 VREV  7 VRM   8 GATE  9 RVRS
10 DLY  11 3TAP 12 4TAP 13 CRS  14 FLNG 15 PHAS 16 DIMC 17 FILT 18 ROTA 19 PAN
20 SUB  21 D/RV 22 CR/R 23 FL/R 24 D/CR 25 D/FL 26 MODD 27 GEQ2 28 GEQ  29 TEQ2
30 TEQ  31 DES2 32 DES  33 P1A  34 P1A2 35 PQ5  36 PQ5S 37 WAVD 38 LIM  39 CMB
40 CMB2 41 FAC  42 FAC1M 43 FAC2 44 LEC 45 LEC2 46 ULC  47 ULC2 48 ENH2 49 ENH
50 EXC2 51 EXC  52 IMG  53 EDI  54 SON  55 AMP2 56 AMP  57 DRV2 58 DRV  59 PIT2
60 PIT
```
Long names (appendix): HALL Hall Reverb, AMBI Ambiance, RPLT Rich Plate, ROOM Room, CHAM Chamber, PLAT Plate, VREV Vintage Reverb, VRM Vintage Room, GATE Gated Reverb, RVRS Reverse Reverb, DLY Stereo Delay, 3TAP 3-Tap Delay, 4TAP Rhythm Delay, CRS Stereo Chorus, FLNG Stereo Flanger, PHAS Stereo Phaser, DIMC Dimension-C, FILT Mood Filter, ROTA Rotary Speaker, PAN Tremolo/Panner, SUB Suboctaver, D/RV Delay+Chamber, CR/R Chorus+Chamber, FL/R Flanger+Chamber, D/CR Delay+Chorus, D/FL Delay+Flanger, MODD Modulation Delay, GEQ2 Dual GEQ, GEQ Stereo GEQ, TEQ2 Dual TrueEQ, TEQ Stereo TrueEQ, DES2 Dual DeEsser, DES Stereo DeEsser, P1A/P1A2 Xtec EQ1, PQ5/PQ5S Xtec EQ5, WAVD Wave Designer, LIM Precision Limiter, CMB/CMB2 Combinator, FAC/FAC1M/FAC2 Fair Comp, LEC/LEC2 Leisure Comp, ULC/ULC2 Ultimo Comp, ENH/ENH2 Enhancer, EXC/EXC2 Exciter, IMG Imager, EDI Edison EX1, SON Sound Maxer, AMP/AMP2 Guitar Amp, DRV/DRV2 Tube Stage, PIT/PIT2 Pitch Shifter.

### 3.3 `/fx/5-8/type` enum (p.40)

```
 0 GEQ2  1 GEQ  2 TEQ2  3 TEQ  4 DES2  5 DES  6 P1A  7 P1A2  8 PQ5  9 PQ5S
10 WAVD 11 LIM 12 FAC  13 FAC1M 14 FAC2 15 LEC 16 LEC2 17 ULC 18 ULC2 19 ENH2
20 ENH  21 EXC2 22 EXC 23 IMG  24 EDI  25 SON  26 AMP2 27 AMP  28 DRV2 29 DRV
30 PHAS 31 FILT 32 PAN 33 SUB
```

### 3.4 Parameters by type (`/fx/N/par/PP`, p.87-102)

`lin a..b` = `a+(b-a)f`; `log a..b` = `a*(b/a)^f`; `int` = send `,i`.

| Type (page) | par 01..N: name range |
|---|---|
| HALL (87) | 01 Pre Delay lin 0..200 ms; 02 Decay log 0.2..5 s; 03 Size lin 2..100; 04 Damping log 1k..20k Hz; 05 Diffuse lin 1..30; 06 Level lin -12..+12 dB; 07 Lo Cut log 10..500 Hz; 08 Hi Cut log 200..20k Hz; 09 Bass Multi log 0.5..2; 10 Spread lin 0..50; 11 Shape lin 0..250; 12 Mod Speed lin 0..100 |
| PLAT (88) | 01 Pre Delay 0..200; 02 Decay log 0.2..10; 03 Size lin 2..100; 04 Damping log 1k..20k; 05 Diffuse 1..30; 06 Level -12..+12; 07 Lo Cut; 08 Hi Cut; 09 Bass Multi log 0.5..2; 10 Xover log 10..500; 11 Mod lin 0..50; 12 Mod Speed lin 0..100 |
| AMBI (88) | 01 Pre Delay 0..200; 02 Decay log 0.2..7.3; 03 Size 2..100; 04 Damping log 1k..20k; 05 Diffuse 1..30; 06 Level -12..+12; 07 Lo Cut; 08 Hi Cut; 09 Modulate lin 0..100; 10 Tail Gain lin 0..100 |
| ROOM (89) | 01 Pre Delay 0..200; 02 Decay log 0.3..29; 03 Size lin 4..72; 04 Damping log 1k..20k; 05 Diffuse 1..30; 06 Level -12..+12; 07 Lo Cut; 08 Hi Cut; 09 Bass Multi log 0.25..4; 10 Spread 0..50; 11 Shape 0..250; 12 Spin 0..100; 13 Echo L lin 0..1200 ms; 14 Echo R 0..1200; 15 Echo Feed L -100..+100; 16 Echo Feed R -100..+100 (PDF prints L twice) |
| RPLT (89) | like ROOM but 03 Size lin 4..39 and 11 Attack lin 0..100 (instead of Shape) |
| CHAM (90) | like ROOM, but 13/14 Reflection L/R lin 0..500, 15/16 Reflection Gain L/R lin 0..100 |
| DLY Stereo Delay (93) | 01 Mix lin 0..100 %; 02 Time lin 0..3000 ms; 03 Mode int {ST, X, M}; 04 Factor L int; 05 Factor R int; 06 Offset L/R lin -100..+100; 07 Lo Cut log 10..500; 08 Hi Cut log 200..20k; 09 Feed Lo Cut log 10..500; 10 Feed Left lin 1..100 %; 11 Feed Right lin 1..100 %; 12 Feed Hi Cut log 200..20k. Factor enum (0..8): `1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3` (multiplier on Time) |
| CRS Stereo Chorus (95) | 01 Speed log 0.05..5 Hz; 02 Depth L lin 0..100; 03 Depth R 0..100; 04 Delay L log 0.5..20 ms; 05 Delay R log 0.5..20; 06 Mix lin 0..100; 07 Lo Cut log 10..500; 08 Hi Cut log 200..20k; 09 Phase lin 0..180; 10 Wave lin 0..100; 11 Spread lin 0..100 |
| FLNG Stereo Flanger (95) | 01 Speed log 0.05..5; 02 Depth L 0..100; 03 Depth R 0..100; 04 Delay L log 0.5..20; 05 Delay R log 0.5..20; 06 Mix 0..100; 07 Lo Cut; 08 Hi Cut; 09 Phase 0..180; 10 Feed Lo Cut log 10..500; 11 Feed Hi Cut log 200..20k; 12 Feed lin -90..+90 |
| GEQ2 / TEQ2 dual (102) | 64 pars: 01..31 band level A lin -15..+15 dB; 32 Master A; 33..63 band level B; 64 Master B. 31 third-octave bands, 20 Hz..20 kHz [centre list not extracted; UNCONFIRMED] |
| GEQ / TEQ stereo (102) | 32 pars: 01..31 band levels lin -15..+15 dB; 32 Master |

Not tabulated here (see PDF): 3TAP (94), 4TAP (90), VREV/VRM (91), GATE/RVRS (92), PHAS/DIMC/FILT (96), ROTA, SUB, PAN, combos, MODD, DES, P1A/PQ5, LIM, CMB, FAC, LEC, ULC, ENH, EXC, IMG, AMP, DRV, PIT, WAVD (pp.96-110).
Reverb Level (par 06) is inside the effect, separate from `/fxrtn/NN/mix/fader`.

## 4. Routing

### 4.1 `/config/routing` (p.22-24), all `,i`

| Address | Range | Values |
|---|---|---|
| `/config/routing/routswitch` | 0/1 | `REC, PLAY` (selects live block: `IN` vs `PLAY`) |
| `IN/1-8`, `IN/9-16`, `IN/17-24`, `IN/25-32` | 0..23 | `0 AN1-8, 1 AN9-16, 2 AN17-24, 3 AN25-32, 4 A1-8, 5 A9-16, 6 A17-24, 7 A25-32, 8 A33-40, 9 A41-48, 10 B1-8, 11 B9-16, 12 B17-24, 13 B25-32, 14 B33-40, 15 B41-48, 16 CARD1-8, 17 CARD9-16, 18 CARD17-24, 19 CARD25-32, 20 UIN1-8, 21 UIN9-16, 22 UIN17-24, 23 UIN25-32` (AN = local analog, A/B = AES50 A/B, CARD = expansion card, UIN = user in patch) |
| `IN/AUX` | 0..15 | `AUX1-4 (really 1-6), AN1-2, AN1-4, AN1-6, A1-2, A1-4, A1-6, B1-2, B1-4, B1-6, CARD1-2, CARD1-4, CARD1-6, UIN1-2, UIN1-4, UIN1-6` |
| `AES50A/1-8, 9-16, 17-24, 25-32, 33-40, 41-48` and `AES50B/...` | 0..35 | `AN1-8, AN9-16, AN17-24, AN25-32, A1-8 .. A41-48, B1-8 .. B41-48, CARD1-8 .. CARD25-32, OUT1-8, OUT9-16, P161-8, P169-16, AUX1-6/Mon, AuxIN1-6/TB, UOUT1-8 .. UOUT41-48, UIN1-8 .. UIN25-32` (36 entries, printed order) |
| `CARD/1-8, 9-16, 17-24, 25-32` | 0..35 | same list as AES50 |
| `OUT/1-4`, `OUT/9-12` | 0..35 | `AN1-4, AN9-12, AN17-20, AN25-28, A1-4, A9-12, A17-20, A25-28, A33-36, A41-44, B1-4, B9-12, B17-20, B25-28, B33-36, B41-44, CARD1-4, CARD9-12, CARD17-20, CARD25-28, OUT1-4, OUT9-12, P161-4, P169-12, AUX/CR, AUX/TB, UOUT1-4, UOUT9-12, UOUT17-20, UOUT25-28, UOUT33-36, UOUT41-44, UIN1-4, UIN9-12, UIN17-20, UIN25-28` (PDF misprints B33-46) |
| `OUT/5-8`, `OUT/13-16` | 0..35 | same with the other quad (AN5-8, AN13-16, ...) |
| `PLAY/1-8 .. 25-32`, `PLAY/AUX` | 0..23, 0..15 | same lists as IN and IN/AUX |
| `/config/userrout/in/01..32` | 0..168 | FW 4.0+: `0 OFF, 1-32 Local In, 33-80 AES50-A 1-48, 81-128 AES50-B 1-48, 129-160 Card In 1-32, 161-166 Aux In 1-6, 167 TB Internal, 168 TB External` |
| `/config/userrout/out/01..48` | 0..208 | FW 4.0+: same plus `169-184 Outputs 1-16, 185-200 P16 1-16, 201-206 AUX 1-6, 207 Monitor L, 208 Monitor R` |

### 4.2 Output patch (p.41-43)

Families: `/outputs/main/01..16`, `/outputs/aux/01..06`, `/outputs/p16/01..16`, `/outputs/aes/01..02`, `/outputs/rec/01..02`.

| Address | Tag | Values |
|---|---|---|
| `.../src` | `,i` | 0..76: `0 OFF, 1 Main L, 2 Main R, 3 M/C, 4..19 MixBus 01..16, 20..25 Matrix 1..6, 26..57 DirectOut Ch 01..32, 58..65 DirectOut Aux 1..8, 66..73 DirectOut FX 1L..4R, 74 Monitor L, 75 Monitor R, 76 Talkback` [index numbers DERIVED by counting: 77 entries] |
| `.../pos` | `,i` | 0..8: `IN/LC, IN/LC+M, <-EQ, <-EQ+M, EQ->, EQ->+M, PRE, PRE+M, POST` |
| `.../invert` | `,i` | 0/1 |
| `/outputs/main/NN/delay/on`, `delay/time` | `,i`, `,f` | main outs only: 0/1; linf 0.3..500 ms |
| `/outputs/p16/NN/iQ/group|speaker|eq|model` | `,i` | Turbosound iQ control (p.41-42); not needed |

Physical input of a channel = `/ch/NN/config/source` + `/config/routing/IN/..` (+ `AES50x/..` for stage boxes). `/-ha/NN/index` gives the final headamp.

## 5. Scenes and shows (p.44-53, 61-62, 68-70)

Slot paths use 3 digits: `scene/000`..`scene/099` (100 slots; slot 0 always exists, has no safes).

| Operation | Message | Notes |
|---|---|---|
| Name | get `/-show/showfile/scene/NNN/name` | `,s` |
| Note | `/-show/showfile/scene/NNN/notes` | `,s` |
| Has data | `/-show/showfile/scene/NNN/hasdata` | `,i` 0/1 |
| Scene safes | `/-show/showfile/scene/NNN/safes` | `%int`: PDF lists bit1 Talkback, bit2 Effects, bit3 Mix Buses, bit4 Chan Process, bit5 Configuration, bit6 Preamp (HA), bit7 Output Patch, bit8 Routing I/O. Its sample 0x106 = "Routing I/O, Talkback, Effects" implies value 2^n for bit n (Talkback 0x002, Effects 0x004, Routing 0x100) [DERIVED] |
| List all | `/showdump` (no args) | returns many `node` text lines like `/-show/showfile/scene/001 "AAA" "aaa" %110000000 1` (name, note, safes, hasdata). Large; can overrun UDP on Wi-Fi (p.54). Cheaper: get `.../name` and `.../hasdata` per slot |
| Current scene | `/-show/prepos/current` `,i` | highlighted line in the Scenes page, "[1-099]" (p.45); meaning depends on `/-prefs/show_control` (cues/scenes/snippets). It is the page cursor, not guaranteed to be the last-loaded scene [UNCONFIRMED how to read the loaded scene] |
| Recall | `/-action/goscene ,i N` | N = 0..99 (p.69). Replaces desk state except safes. D-001: needs explicit yes |
| Recall cue / snippet | `/-action/gocue ,i N`, `/-action/gosnippet ,i N` | 0..99 |
| Alt recall | `/load ,si scene N` | reply `/load ,si scene 1` = ok (not necessarily finished) (p.51) |
| Save | `/save ,siss scene N "name" "note"` | tags `,siss`; args `scene`, slot int 0..99, name, note. Example (p.51): `/save ,siss scene 45 test note`. Reply `/save ,si scene 1` (1 ok, 0 fail). Overwrites an existing slot. Safes are not saved with it |
| Rename | `/rename ,sis scene N "name"` | |
| Copy | `/copy ,sii scene SRC DST` | |
| Delete | `/delete ,si scene N` | |
| Undo | `/-action/undopt ,i 1` creates the checkpoint; `/-action/doundo ,i 1` undoes; `/-undo/time` `,s` = "HH:MM:SS", empty = no undo step. Only ONE undo step (p.69-70). Desk sets the time itself "for example in selecting a scene" [UNCONFIRMED that goscene makes a checkpoint] |
| Save state | `/-action/savestate ,i 1` | write autosave state |

Show-level safes (p.46-47), all `%int`, under `/-show/showfile/show/`: `inputs` (bit0 Preamp, 1 Config, 2 EQ, 3 Gate&Comp, 4 Insert, 5 Groups, 6 Faders/Pan, 7 Mute), `mxsends` (bit per mix 1-16), `mxbuses` (same bits as inputs), `console` (bit0 Config, 1 Solo, 2 Routing, 3 Outpatch), `chan16`, `chan32` (bit per channel), `return` (bit0-7 Aux1-8, 8-15 Fx1L-4R), `buses` (Mix1-16), `lrmtxdca` (Mtx1-6, L/R, M/C, DCA1-8), `effects` (FX1-8).
Cues: `.../cue/NNN/numb|name|skip|scene|bit|miditype|midichan|midipara1|midipara2` (`numb` = xxx.x.x as int, 10327 = cue 103.2.7). Snippets: `.../snippet/NNN/name|eventtyp|channels|auxbuses|maingrps|hasdata`; `/save ,sis snippet N "name"`.
- FW 4.02+ loads `CustomBootState.scn` from USB root at boot (p.44).
- Scene file = `/node` text, ~2105 lines; line 1 `#2.7# "name" "note" %safes 1` (p.130).
- Load/save/copy status may arrive before the operation is finished (p.50-52).

## 6. Meters (p.17-20)

Request: `/meters ,si <path> <int...>`; PDF examples use the string `/meters/6` plus time factor as last int (p.17), and elsewhere `,s meters/1` without slash (p.8). Send the path with leading slash. `/meters/5` takes 2 extra ints (chn_meter_id, grp_meter_id); `/meters/6` takes 1 (channel id); the last int is the time factor.
- Reply address is the meter path, tag `,b`. Blob: `int1` = byte length (BIG endian), `int2` = float count (LITTLE endian), then `count` float32 LITTLE endian (not normal OSC byte order).
- Update ~50 ms x time_factor (1..99; outside = 1). Lasts 10 s: renew with `/renew ,s meters/N` or resend `/meters`. 10 s window: tf 1 = ~200 messages, 2 = ~100, 40 = ~5, 80..99 = ~3.
- Value = linear amplitude, 1.0 = full scale, up to ~8.0 (+18 dBFS). `dB = 20*log10(v)`.
- Alternative `/batchsubscribe ,ssiii /alias /meters/N p1 p2 tf` (p.9).

| Bank | Floats | Contents (in order) |
|---|---|---|
| `/meters/0` | 70 | 32 ch, 8 aux in, 8 FX returns (4 stereo), 16 bus, 6 matrix |
| `/meters/1` | 96 | 32 ch, 32 gate gain reductions, 32 dyn gain reductions |
| `/meters/2` | 49 | 16 bus, 6 mtx, 2 main L/R, 1 M/C, then dyn GR: 16 bus, 6 mtx, 1 L/R, 1 M/C [49 = 25+24, so GR for L/R is one value; UNCONFIRMED] |
| `/meters/3` | 22 | 6 aux sends, 8 aux returns, 8 FX returns |
| `/meters/4` | 82 | 32 ch, 8 aux returns, 16 outputs, 16 P16, 6 aux sends, 2 AES/EBU, 2 monitor |
| `/meters/5 c g` | 27 | surface VU: 16 channel meters (c: 0 ch1-16, 1 ch17-32, 2 aux/fx returns, 3 bus masters) + 8 group meters (g: 1 bus1-8, 2 bus9-16, 3 matrix) + 2 main L/R + 1 M/C |
| `/meters/6 id` | 4 | strip: post-gain/trim, gate GR, dyn GR, post-fade; id = 0..71 (ids in 1.1) |
| `/meters/7` | 16 | bus sends 1..16 |
| `/meters/8` | 6 | matrix sends 1..6 |
| `/meters/9` | 32 | per FX slot 1..8: 4 values (2 send, 2 return) |
| `/meters/10` | 32 | de-esser / fair comp effect meters |
| `/meters/11` | 5 | Mon L, Mon R, Talk A/B level, Threshold/GR, Osc tone level |
| `/meters/12` | 4 | RecIn L/R, Playback L/R |
| `/meters/13` | 48 | 32 ch, 8 aux in, 8 FX returns |
| `/meters/14` | 80 | limiter / combinator / fair comp effect meters |
| `/meters/15` | 50 words = 100 int16 | RTA / GEQ analyser. int16 little endian, `dB = int16/256` (-128..0; 0 = clip). 100 bands 20 Hz..18.66 kHz (freq list p.19) |
| `/meters/16` | 48 words | 32 gate gains, 32 comp gains, 16 bus comp, 6 mtx comp, 2 L/R+Mono comp as int16 LE, `v = int16/32767` (0..1); last 4 words = 8 automix gains as int16, `log2(v)*256` [PDF text says "first 44 values" but 88 shorts = 44 words; as printed] |

Gain reduction: gate GR and dyn GR are linear gain, 1.0 = no reduction, lower = more; `GR_dB = 20*log10(v)` [INFERRED from the `/meters/6` sample "0.00 1.00 1.00 0.00" for a quiet channel (p.77); never stated in words].

## 7. /node, /xremote, subscriptions, write caveats

| Topic | Fact (page) |
|---|---|
| `/xremote` | no args. Desk pushes parameter changes made elsewhere (desk, other clients) to the sender for 10 s; renew before 10 s (about every 8 s). Max 4 active clients (p.9-10) |
| Echo | pushed form is the normal address message, e.g. `/ch/01/mix/fader ,f 0.7` (p.10). Local-only desk actions (view buttons) are not reported |
| `/node ,s "path"` | bulk read. Path normally WITHOUT leading slash (p.80). Reply address is `node` (no slash, not OSC-compliant), one string arg ending in `\n`: `node ,s "/headamp/124 +0.0 OFF\n"`. Floats in REAL units (dB, Hz, %), enums as NAME strings, strings quoted. `/ch/01/config` gives `"Kick Drum" 3 YE 1` (name icon color source) |
| `/ ,s "path v1 v2..."` | bulk write, address is a single slash. Partial lists allowed (leading fields only), real units, enums as names or ints. Desk echoes the line (p.78-79). Good for exact dB |
| Node list | pp.80-86 list accepted `/node` paths (ch/NN/{config,delay,preamp,gate,gate/filter,dyn,dyn/filter,insert,eq,eq/N,mix,mix/MM,grp,automix}, auxin, fxrtn, bus, mtx, main/st, main/m, dca/N, fx/N, fx/N/source, fx/N/par, outputs/..., headamp/NNN, -insert, -show..., -libs..., -prefs..., -stat..., -action..., -urec...) |
| Multi-value plain OSC | `/ch/01/eq/1 ,ifff 2 0.265 0.5 0.4648` = four separate sets (p.13). Tag letter must match the field (i for enum, f for float) |
| Enum as string | allowed on plain OSC enum fields (`,s GATE`); not for keysrc; not for node addresses (p.13) |
| `,siii` to node address | does not work on X32 (works on XAir) (p.13 note 7) |
| Write types | enums/bools/ints: send `,i`. floats: `,f` in 0..1. Int-only fields: `icon` 1..74, `keysrc` 0..64, `config/source` 0..64, `insert/sel`, `outputs/*/src`. Strings: `,s`, name max 12 chars. Sending `,f` to enum/bool addresses: avoid [UNCONFIRMED, ints are the documented form] |
| Off-grid values | snapped to nearest legal step; treat the echo/reply as truth (p.13) |
| UDP | no delivery guarantee; replies can be lost, retry gets. Avoid floods of `/node` or gets on Wi-Fi (p.7, p.54) |
| `/info`, `/xinfo`, `/status` | `/info` -> `,ssss` (version, server name, model, firmware); `/status` -> `,sss` ("active", IP, name). Use as liveness/FW check (p.10) |
| Subscribe family | `/subscribe ,si <addr> <tf>`; `/formatsubscribe ,ss..iii alias addr(* wildcards) i0 i1 tf` returns a packed blob (e.g. all `/ch/**/mix/on`); `/batchsubscribe` (meters); `/renew ,s alias`; `/unsubscribe [alias]` (p.75-78). All forgotten after 10 s without renew. Strings inside blobs are fixed 32 bytes |
| Write safety | Every SET changes the live desk: faders, mutes, scenes, `/save`, `/-action/*` (`setip`, `initall`, `initshow` are destructive), routing, headamp gain and phantom (+48V). Gets are safe. D-001: explicit yes per change during a show |

## 8. Verify with read-only gets on the real desk (FW 4.09)

1. `/info` firmware string; that `/node ,s "ch/01/config"` returns the format above.
2. `/ch/01/mix/on` polarity (1 = unmuted); mute-group ON meaning; `grp/mute` and `grp/dca` bit order.
3. Whether `mix/MM/level` snaps on 161 steps (read sends set to known dB).
4. Headamp index each used channel returns via `/-ha/NN/index` (AES50 box vs local XLR).
5. FX 5-8 type numbering and whether `/fx/5..8/source/*` exists.
6. Meter blob decode (endianness) and gate/dyn GR convention with a live signal.
7. How to read the currently loaded scene (`/-show/prepos/current` is the page cursor).
8. Anything new in FW 4.03-4.09 (not in the 4.02 document).
