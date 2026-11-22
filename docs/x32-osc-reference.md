# X32 OSC reference (for the webmix browser mixer)
Status: current, checked 2026-11-22 (doc-derived; §8 mostly not yet checked on the real desk)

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
| `/config/chlink/1-2 ... 31-32` (16), `auxlink/1-2 ... 7-8` (4), `fxlink/1-2 ... 7-8` (4), `buslink/1-2 ... 15-16` (8), `mtxlink/1-2 3-4 5-6` (3) | `,i` | 0/1 stereo link of odd/even pair (p.20-21); ASCII hyphen on the wire, e.g. `/config/buslink/1-2` in the p.76 trace (the PDF text prints a typographic hyphen). What linking does to the two strips' settings is not described [UNCONFIRMED: assumed the desk copies the odd side to the even side] |
| `/config/linkcfg/hadly` `eq` `dyn` `fdrmute` | `,i` | 0/1: a link also links Delay+HA / EQ / Dynamics / Mute+Fader (p.21) |
| `/config/mono/mode` | `,i` | 0/1 `LR+M, LCR`; `/config/mono/link` 0/1 M/C depends on Main L/R (p.21) [not in x32map] |
| `/config/talk/enable` | `,i` | 0/1 (p.21) |
| `/config/talk/source` | `,i` | 0/1 `INT, EXT` (p.21) |
| `/config/talk/A/level`, `B/level` | `,f` | level 161 steps (p.21) |
| `/config/talk/A/latch`, `B/latch`, `A/dim`, `B/dim` | `,i` | 0/1 (p.21) |
| `/config/talk/A/destmap`, `B/destmap` | `,i` | %int 0..262143 (18-bit map). Which bit is which destination is NOT in the PDF [UNCONFIRMED: probably Bus 1-16, LR, M/C; check on the desk] |
| `/-stat/talk/A`, `/-stat/talk/B` | `,i` | 0/1 the TALK A / TALK B buttons (p.65; surface map p.126 lists them under Monitor/Talkback) |
| `/config/osc/level` `f1` `f2` `fsel` `type` `dest` | | oscillator (p.21) [not in x32map] |

Node order used by x32map/fakedesk (printed order, [UNCONFIRMED] against a real `/node` reply): `config/solo` = level source sourcetrim chmode busmode dcamode exclusive followsel followsolo dimatt dim mono delay delaytime masterctrl mute dimpfl; `config/talk` = enable source; `config/talk/A|B` = level latch dim destmap.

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

### 3.4 Parameters by type (`/fx/N/par/PP`, p.87-116)

Every FX type in 3.2 / 3.3, parsed from the PDF's parameter chapter (pp.87-116; the 4.02 PDF has no other FX parameter table in its appendix). Same table layout for every type, so a page can be built from it:

- Heading `#### NAME [NAME...]`: the type names from 3.2 / 3.3 that share the table (e.g. `GEQ2 TEQ2`). Next line: long name, page, the PDF's type string (one letter per par: `i` int, `f` float; `64f` = 64 floats).
- `par`: `/fx/N/par/PP` number, two digits. A range `01-31` = one par per band, all with that row's scale.
- `tag`: wire type. `i` = send `,i` (enum: index into `options`, first = 0); `f` = send `,f` 0.0..1.0. `x32map.FX_INT_PARS` holds every `i` row (lo 0, hi = options - 1).
- `scale`: `lin` = `min + (max-min)*f`; `log` = `min * (max/min)^f`; `enum` = int index. `min`/`max` as printed (`k` = x1000).
- `unit`: [INFERRED from the parameter name and range; the PDF's FX tables print no units]. Empty = no unit given or obvious (sizes, %-like 0..100 amounts, 0..10 knobs).
- Step counts are not printed per parameter [UNCONFIRMED]; the desk snaps to its own steps (0, Set).

PDF quirks: P1A / P1A2 type strings (`iffifffifii`, `iffifffifiiiffifffifii`) have one `f` too many against their 10 / 20 parameters; the tables (enum = `i`) are used. RPLT / ROOM par 16 and CHAM par 16 are printed as the L side twice; shown here as R. DES/DES2/EDI enum options print as `FEM / MALE`, `ST / M/S`. FILT Wave prints `SQU. RND` (= `SQU, RND`). LIM Attack, EXC Tune print a missing `[`. The PDF names WAVD's table `WAV`. Reverb Level (par 06) is inside the effect, separate from `/fxrtn/NN/mix/fader`. GEQ/TEQ band centre frequencies are not listed in the PDF [UNCONFIRMED: 31 third-octave bands 20 Hz..20 kHz].

#### HALL
HALL = hall reverb, p.87, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.2 | 5 | s |  |
| 03 | Size | f | lin | 2 | 100 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Bass Multi | f | log | 0.5 | 2 |  |  |
| 10 | Spread | f | lin | 0 | 50 |  |  |
| 11 | Shape | f | lin | 0 | 250 |  |  |
| 12 | Mod Speed | f | lin | 0 | 100 |  |  |

#### PLAT
PLAT = plate reverb, p.88, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.2 | 10 | s |  |
| 03 | Size | f | lin | 2 | 100 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Bass Multi | f | log | 0.5 | 2 |  |  |
| 10 | Xover | f | log | 10 | 500 | Hz |  |
| 11 | Mod | f | lin | 0 | 50 |  |  |
| 12 | Mod Speed | f | lin | 0 | 100 |  |  |

#### AMBI
AMBI = ambiance reverb, p.88, PDF type string `ffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.2 | 7.3 | s |  |
| 03 | Size | f | lin | 2 | 100 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Modulate | f | lin | 0 | 100 |  |  |
| 10 | Tail Gain | f | lin | 0 | 100 |  |  |

#### RPLT
RPLT = rich plate reverb, p.89, PDF type string `ffffffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.3 | 29 | s |  |
| 03 | Size | f | lin | 4 | 39 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Bass Multi | f | log | 0.25 | 4 |  |  |
| 10 | Spread | f | lin | 0 | 50 |  |  |
| 11 | Attack | f | lin | 0 | 100 |  |  |
| 12 | Spin | f | lin | 0 | 100 |  |  |
| 13 | Echo L | f | lin | 0 | 1200 | ms |  |
| 14 | Echo R | f | lin | 0 | 1200 | ms |  |
| 15 | Echo Feed L | f | lin | -100 | +100 |  |  |
| 16 | Echo Feed R | f | lin | -100 | +100 |  |  |

#### ROOM
ROOM = room reverb, p.89, PDF type string `ffffffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.3 | 29 | s |  |
| 03 | Size | f | lin | 4 | 72 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Bass Multi | f | log | 0.25 | 4 |  |  |
| 10 | Spread | f | lin | 0 | 50 |  |  |
| 11 | Shape | f | lin | 0 | 250 |  |  |
| 12 | Spin | f | lin | 0 | 100 |  |  |
| 13 | Echo L | f | lin | 0 | 1200 | ms |  |
| 14 | Echo R | f | lin | 0 | 1200 | ms |  |
| 15 | Echo Feed L | f | lin | -100 | +100 |  |  |
| 16 | Echo Feed R | f | lin | -100 | +100 |  |  |

#### CHAM
CHAM = chamber reverb, p.90, PDF type string `ffffffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 0.3 | 29 | s |  |
| 03 | Size | f | lin | 4 | 72 |  |  |
| 04 | Damping | f | log | 1k | 20k | Hz |  |
| 05 | Diffuse | f | lin | 1 | 30 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Bass Multi | f | log | 0.25 | 4 |  |  |
| 10 | Spread | f | lin | 0 | 50 |  |  |
| 11 | Shape | f | lin | 0 | 250 |  |  |
| 12 | Spin | f | lin | 0 | 100 |  |  |
| 13 | Reflection L | f | lin | 0 | 500 | ms |  |
| 14 | Reflection R | f | lin | 0 | 500 | ms |  |
| 15 | Reflection Gain L | f | lin | 0 | 100 |  |  |
| 16 | Reflection Gain R | f | lin | 0 | 100 |  |  |

#### 4TAP
4TAP = 4-tap delay, p.90, PDF type string `ffffffifififiii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 1 | 3000 | ms |  |
| 02 | Gain Base | f | lin | 0 | 100 |  |  |
| 03 | Feedback | f | lin | 0 | 100 |  |  |
| 04 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 05 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 06 | Spread | f | lin | 0 | 6 |  |  |
| 07 | Factor A | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 08 | Gain A | f | lin | 0 | 100 |  |  |
| 09 | Factor B | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 10 | Gain B | f | lin | 0 | 100 |  |  |
| 11 | Factor C | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 12 | Gain C | f | lin | 0 | 100 |  |  |
| 13 | Cross Feed | i | enum | 0 | 1 |  | OFF, ON |
| 14 | Mono | i | enum | 0 | 1 |  | OFF, ON |
| 15 | Dry | i | enum | 0 | 1 |  | OFF, ON |

#### VREV
VREV = vintage reverb, p.91, PDF type string `fffiifffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 120 | ms |  |
| 02 | Decay | f | log | 0.3 | 4.5 | s |  |
| 03 | Modulate | f | lin | 0 | 10 |  |  |
| 04 | Vintage | i | enum | 0 | 1 |  | OFF, ON |
| 05 | Position | i | enum | 0 | 1 |  | FRONT, REAR |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Lo Multiply | f | log | 0.5 | 2 |  |  |
| 10 | Hi Multiply | f | log | 0.25 | 1 |  |  |

#### VRM
VRM = vintage room, p.91, PDF type string `ffffffffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Reverb Delay | f | lin | 0 | 20 |  |  |
| 02 | Decay | f | log | 0.1 | 20 | s |  |
| 03 | Size | f | lin | 0 | 10 |  |  |
| 04 | Density | f | lin | 1 | 30 |  |  |
| 05 | ER Level | f | lin | 0 | 190 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Multiply | f | log | 0.1 | 10 |  |  |
| 08 | Hi Multiply | f | log | 0.1 | 10 |  |  |
| 09 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 10 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 11 | ER Left | f | lin | 0 | 10 |  |  |
| 12 | ER Right | f | lin | 0 | 10 |  |  |
| 13 | Freeze | i | enum | 0 | 1 |  | OFF, ON |

#### GATE
GATE = gated reverb, p.92, PDF type string `ffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 140 | 1000 | ms |  |
| 03 | Attack | f | lin | 0 | 30 |  |  |
| 04 | Density | f | lin | 1 | 30 |  |  |
| 05 | Spread | f | lin | 0 | 100 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Hi Shv Gain | f | lin | -30 | 0 | dB |  |
| 10 | Diffuse | f | lin | 1 | 30 |  |  |

#### RVRS
RVRS = reverse reverb, p.92, PDF type string `fffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 02 | Decay | f | log | 140 | 1000 | ms |  |
| 03 | Rise | f | lin | 0 | 50 |  |  |
| 04 | Diffuse | f | lin | 1 | 30 |  |  |
| 05 | Spread | f | lin | 1 | 100 |  |  |
| 06 | Level | f | lin | -12 | +12 | dB |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Hi Shv Gain | f | lin | -30 | 0 | dB |  |

#### DLY
DLY = stereo delay, p.93, PDF type string `ffiiifffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Mix | f | lin | 0 | 100 | % |  |
| 02 | Time | f | lin | 0 | 3000 | ms |  |
| 03 | Mode | i | enum | 0 | 2 |  | ST, X, M |
| 04 | Factor L | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 05 | Factor R | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 06 | Offset L/R | f | lin | -100 | +100 |  |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Feed Lo Cut | f | log | 10 | 500 | Hz |  |
| 10 | Feed Left | f | lin | 1 | 100 |  |  |
| 11 | Feed Right | f | lin | 1 | 100 |  |  |
| 12 | Feed Hi Cut | f | log | 200 | 20k | Hz |  |

#### 3TAP
3TAP = 3-tap delay, p.94, PDF type string `ffffffiffiffiii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 0 | 3000 | ms |  |
| 02 | Gain Base | f | lin | 0 | 100 |  |  |
| 03 | Pan Base | f | lin | -100 | +100 |  |  |
| 04 | Feedback | f | lin | 0 | 100 |  |  |
| 05 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 06 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 07 | Factor A | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 08 | Gain A | f | lin | 0 | 100 |  |  |
| 09 | Pan A | f | lin | -100 | +100 |  |  |
| 10 | Factor B | i | enum | 0 | 8 |  | 1/4, 3/8, 1/2, 2/3, 1, 4/3, 3/2, 2, 3 |
| 11 | Gain B | f | lin | 0 | 100 |  |  |
| 12 | Pan B | f | lin | -100 | +100 |  |  |
| 13 | Cross Feed | i | enum | 0 | 1 |  | OFF, ON |
| 14 | Mono | i | enum | 0 | 1 |  | OFF, ON |
| 15 | Dry | i | enum | 0 | 1 |  | OFF, ON |

#### CRS
CRS = stereo chorus, p.95, PDF type string `fffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 5 | Hz |  |
| 02 | Depth L | f | lin | 0 | 100 |  |  |
| 03 | Depth R | f | lin | 0 | 100 |  |  |
| 04 | Delay L | f | log | 0.5 | 20 | ms |  |
| 05 | Delay R | f | log | 0.5 | 20 | ms |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Phase | f | lin | 0 | 180 | deg |  |
| 10 | Wave | f | lin | 0 | 100 |  |  |
| 11 | Spread | f | lin | 0 | 100 |  |  |

#### FLNG
FLNG = stereo flanger, p.95, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 5 | Hz |  |
| 02 | Depth L | f | lin | 0 | 100 |  |  |
| 03 | Depth R | f | lin | 0 | 100 |  |  |
| 04 | Delay L | f | log | 0.5 | 20 | ms |  |
| 05 | Delay R | f | log | 0.5 | 20 | ms |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 08 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 09 | Phase | f | lin | 0 | 180 | deg |  |
| 10 | Feed Lo Cut | f | log | 10 | 500 | Hz |  |
| 11 | Feed Hi Cut | f | log | 200 | 20k | Hz |  |
| 12 | Feed | f | lin | -90 | +90 |  |  |

#### PHAS
PHAS = stereo Phaser, p.96, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 5 | Hz |  |
| 02 | Depth | f | lin | 0 | 100 |  |  |
| 03 | Resonance | f | lin | 0 | 80 |  |  |
| 04 | Base | f | lin | 0 | 50 |  |  |
| 05 | Stages | f | lin | 2 | 12 |  |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Wave | f | lin | -50 | +50 |  |  |
| 08 | Phase | f | lin | 0 | 180 | deg |  |
| 09 | Env. Modulation | f | lin | -100 | +100 |  |  |
| 10 | Attack | f | log | 10 | 1000 | ms |  |
| 11 | Hold | f | log | 1 | 2000 | ms |  |
| 12 | Release | f | log | 10 | 1000 | ms |  |

#### DIMC
DIMC = dimensional chorus, p.96, PDF type string `iiiiiii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Mode | i | enum | 0 | 1 |  | M, ST |
| 03 | Dry | i | enum | 0 | 1 |  | OFF, ON |
| 04 | Mode 1 | i | enum | 0 | 1 |  | OFF, ON |
| 05 | Mode 2 | i | enum | 0 | 1 |  | OFF, ON |
| 06 | Mode 3 | i | enum | 0 | 1 |  | OFF, ON |
| 07 | Mode 4 | i | enum | 0 | 1 |  | OFF, ON |

#### FILT
FILT = mood filter, p.97, PDF type string `ffffififffffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 20 | Hz |  |
| 02 | Depth | f | lin | 0 | 100 |  |  |
| 03 | Resonance | f | lin | 0 | 100 |  |  |
| 04 | Base | f | log | 10 | 15000 | Hz |  |
| 05 | Mode | i | enum | 0 | 3 |  | LP, HP, BP, NO |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Wave | i | enum | 0 | 6 |  | TRI, SIN, SAW, SAW-, RMP, SQU, RND |
| 08 | Phase | f | lin | 0 | 180 | deg |  |
| 09 | Env. Modulation | f | lin | -100 | +100 |  |  |
| 10 | Attack | f | log | 10 | 250 | ms |  |
| 11 | Release | f | log | 10 | 500 | ms |  |
| 12 | Drive | f | lin | 0 | 100 |  |  |
| 13 | 4 Pole | i | enum | 0 | 1 |  | OFF, ON |
| 14 | Side Chain | i | enum | 0 | 1 |  | OFF, ON |

#### ROTA
ROTA = rotary speaker, p.97, PDF type string `ffffffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Lo Speed | f | log | 0.1 | 4 | Hz |  |
| 02 | Hi Speed | f | log | 2 | 10 | Hz |  |
| 03 | Accelerate | f | lin | 0 | 100 |  |  |
| 04 | Distance | f | lin | 0 | 100 |  |  |
| 05 | Balance | f | lin | -100 | +100 |  |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Stop | i | enum | 0 | 1 |  | OFF, ON |
| 08 | Slow | i | enum | 0 | 1 |  | OFF, ON |

#### PAN
PAN = tremolo / panner, p.98, PDF type string `fffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 4 | Hz |  |
| 02 | Phase | f | lin | 0 | 180 | deg |  |
| 03 | Wave | f | lin | -50 | +50 |  |  |
| 04 | Depth | f | lin | 0 | 100 |  |  |
| 05 | Env. Speed | f | lin | 0 | 100 |  |  |
| 06 | Env. Depth | f | lin | 0 | 100 |  |  |
| 07 | Attack | f | log | 10 | 1000 | ms |  |
| 08 | Hold | f | log | 1 | 2000 | ms |  |
| 09 | Release | f | log | 10 | 1000 | ms |  |

#### D/RV
D/RV = delay / chamber, p.98, PDF type string `fiffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 1 | 3000 | ms |  |
| 02 | Pattern | i | enum | 0 | 13 |  | 1/4, 1/3, 3/8, 1/2, 2/3, 3/4, 1, 1/4X, 1/3X, 3/8X, 1/2X, 2/3X, 3/4X, 1X |
| 03 | Feed Hi Cut | f | log | 1000 | 20000 | Hz |  |
| 04 | Feedback | f | lin | 0 | 100 |  |  |
| 05 | Cross Feed | f | lin | 0 | 100 |  |  |
| 06 | Balance | f | lin | -100 | +100 |  |  |
| 07 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 08 | Decay | f | log | 0.1 | 5 | s |  |
| 09 | Size | f | lin | 2 | 100 |  |  |
| 10 | Damping | f | log | 1000 | 20000 | Hz |  |
| 11 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 12 | Mix | f | lin | 0 | 100 | % |  |

#### SUB
SUB = suboctaver, p.99, PDF type string `iifffiifff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Range | i | enum | 0 | 2 |  | LO, MID, HI |
| 03 | Dry | f | lin | 0 | 100 |  |  |
| 04 | Octave -1 | f | lin | 0 | 100 |  |  |
| 05 | Octave -2 | f | lin | 0 | 100 |  |  |
| 06 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 07 | Range | i | enum | 0 | 2 |  | LO, MID, HI |
| 08 | Dry | f | lin | 0 | 100 |  |  |
| 09 | Octave -1 | f | lin | 0 | 100 |  |  |
| 10 | Octave -2 | f | lin | 0 | 100 |  |  |

#### D/CR
D/CR = delay / chorus, p.99, PDF type string `fiffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 1 | 3000 | ms |  |
| 02 | Pattern | i | enum | 0 | 13 |  | 1/4, 1/3, 3/8, 1/2, 2/3, 3/4, 1, 1/4X, 1/3X, 3/8X, 1/2X, 2/3X, 3/4X, 1X |
| 03 | Feed Hi Cut | f | log | 1000 | 20000 | Hz |  |
| 04 | Feedback | f | lin | 0 | 100 |  |  |
| 05 | Cross Feed | f | lin | 0 | 100 |  |  |
| 06 | Balance | f | lin | -100 | +100 |  |  |
| 07 | Speed | f | log | 0.05 | 4 | Hz |  |
| 08 | Depth | f | lin | 0 | 100 |  |  |
| 09 | Delay | f | log | 0.5 | 50 | ms |  |
| 10 | Phase | f | lin | 0 | 180 | deg |  |
| 11 | Wave | f | lin | 0 | 100 |  |  |
| 12 | Mix | f | lin | 0 | 100 | % |  |

#### D/FL
D/FL = delay / flanger, p.100, PDF type string `fiffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 1 | 3000 | ms |  |
| 02 | Pattern | i | enum | 0 | 13 |  | 1/4, 1/3, 3/8, 1/2, 2/3, 3/4, 1, 1/4X, 1/3X, 3/8X, 1/2X, 2/3X, 3/4X, 1X |
| 03 | Feed Hi Cut | f | log | 1000 | 20000 | Hz |  |
| 04 | Feedback | f | lin | 0 | 100 |  |  |
| 05 | Cross Feed | f | lin | 0 | 100 |  |  |
| 06 | Balance | f | lin | -100 | +100 |  |  |
| 07 | Speed | f | log | 0.05 | 4 | Hz |  |
| 08 | Depth | f | lin | 0 | 100 |  |  |
| 09 | Delay | f | log | 0.5 | 20 | ms |  |
| 10 | Phase | f | lin | 0 | 180 | deg |  |
| 11 | Feed | f | lin | -90 | +90 |  |  |
| 12 | Mix | f | lin | 0 | 100 | % |  |

#### CR/R
CR/R = chorus / chamber, p.100, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 4 | Hz |  |
| 02 | Depth | f | lin | 0 | 100 |  |  |
| 03 | Delay | f | log | 0.5 | 50 | ms |  |
| 04 | Phase | f | lin | 0 | 180 | deg |  |
| 05 | Wave | f | lin | 0 | 100 |  |  |
| 06 | Balance | f | lin | -100 | +100 |  |  |
| 07 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 08 | Decay | f | log | 0.1 | 5 | s |  |
| 09 | Size | f | lin | 2 | 100 |  |  |
| 10 | Damping | f | log | 1k | 20k | Hz |  |
| 11 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 12 | Mix | f | lin | 0 | 100 | % |  |

#### FL/R
FL/R = flanger / chamber, p.101, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Speed | f | log | 0.05 | 4 | Hz |  |
| 02 | Depth | f | lin | 0 | 100 |  |  |
| 03 | Delay | f | log | 0.5 | 20 | ms |  |
| 04 | Phase | f | lin | 0 | 180 | deg |  |
| 05 | Feed | f | lin | -90 | +90 |  |  |
| 06 | Balance | f | lin | -100 | +100 |  |  |
| 07 | Pre Delay | f | lin | 0 | 200 | ms |  |
| 08 | Decay | f | log | 0.1 | 5 | s |  |
| 09 | Size | f | lin | 2 | 100 |  |  |
| 10 | Damping | f | log | 1k | 20k | Hz |  |
| 11 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 12 | Mix | f | lin | 0 | 100 | % |  |

#### MODD
MODD = modulation delay, p.101, PDF type string `fifffffiiffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Time | f | lin | 1 | 3000 | ms |  |
| 02 | Delay | i | enum | 0 | 3 |  | 1, 1/2, 2/3, 3/2 |
| 03 | Feed | f | lin | 0 | 100 |  |  |
| 04 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 05 | Hi Cut | f | log | 200 | 20k | Hz |  |
| 06 | Depth Rate | f | lin | 0 | 100 |  |  |
| 07 | Rate | f | log | 0.05 | 10 | Hz |  |
| 08 | Setup | i | enum | 0 | 1 |  | PAR, SER |
| 09 | Type | i | enum | 0 | 2 |  | AMB, CLUB, HALL |
| 10 | Decay | f | lin | 1 | 10 |  |  |
| 11 | Damping | f | log | 1k | 20k | Hz |  |
| 12 | Balance | f | lin | -100 | +100 |  |  |
| 13 | Mix | f | lin | 0 | 100 | % |  |

#### GEQ2 TEQ2
GEQ2 = dual graphic eq; TEQ2 = true dual graphic eq, p.102, PDF type string `64f`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01-31 | Band Level A (31 bands) | f | lin | -15 | +15 | dB |  |
| 32 | Master Level A | f | lin | -15 | +15 | dB |  |
| 33-63 | Band Level B (31 bands) | f | lin | -15 | +15 | dB |  |
| 64 | Master Level B | f | lin | -15 | +15 | dB |  |

#### GEQ TEQ
GEQ = stereo graphic eq; TEQ = true stereo graphic eq, p.102, PDF type string `32f`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01-31 | Band Level L/R (31 bands) | f | lin | -15 | +15 | dB |  |
| 32 | Master Level L/R | f | lin | -15 | +15 | dB |  |

#### DES
DES = stereo deesser, p.103, PDF type string `ffffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Lo Band L | f | lin | 0 | 50 |  |  |
| 02 | Hi Band L | f | lin | 0 | 50 |  |  |
| 03 | Lo Band R | f | lin | 0 | 50 |  |  |
| 04 | Hi Band R | f | lin | 0 | 50 |  |  |
| 05 | Voice | i | enum | 0 | 1 |  | FEM, MALE |
| 06 | Mode | i | enum | 0 | 1 |  | ST, M/S |

#### DES2
DES2 = dual deesser, p.103, PDF type string `ffffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Lo Band A | f | lin | 0 | 50 |  |  |
| 02 | Hi Band A | f | lin | 0 | 50 |  |  |
| 03 | Lo Band B | f | lin | 0 | 50 |  |  |
| 04 | Hi Band B | f | lin | 0 | 50 |  |  |
| 05 | Voice A | i | enum | 0 | 1 |  | FEM, MALE |
| 06 | Voice B | i | enum | 0 | 1 |  | FEM, MALE |

#### LIM
LIM = precision limiter, p.103, PDF type string `ffffffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Input Gain | f | lin | 0 | 18 | dB |  |
| 02 | Out Gain | f | lin | -18 | +18 | dB |  |
| 03 | Squeeze | f | lin | 0 | 100 |  |  |
| 04 | Knee | f | lin | 0 | 10 |  |  |
| 05 | Attack | f | log | 0.05 | 1 | ms |  |
| 06 | Release | f | log | 20 | 2000 | ms |  |
| 07 | Stereo Link | i | enum | 0 | 1 |  | OFF, ON |
| 08 | Auto Gain | i | enum | 0 | 1 |  | OFF, ON |

#### P1A
P1A = stereo program eq, p.104, PDF type string `iffifffifii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain | f | lin | -12 | +12 | dB |  |
| 03 | Lo Boost | f | lin | 0 | 10 |  |  |
| 04 | Lo Freq | i | enum | 0 | 3 |  | 0, 30, 60, 100 |
| 05 | Mid Width | f | lin | 0 | 10 |  |  |
| 06 | Mid Boost | f | lin | 0 | 10 |  |  |
| 07 | Mid Freq | i | enum | 0 | 6 |  | 3k, 4k, 5k, 8k, 10k, 12k, 16k |
| 08 | Hi Attenuation | f | lin | 0 | 10 |  |  |
| 09 | Hi Freq | i | enum | 0 | 2 |  | 5k, 10k, 20k |
| 10 | Transformer | i | enum | 0 | 1 |  | OFF, ON |

#### P1A2
P1A2 = dual program eq, p.104, PDF type string `iffifffifiiiffifffifii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain A | f | lin | -12 | +12 | dB |  |
| 03 | Lo Boost A | f | lin | 0 | 10 |  |  |
| 04 | Lo Freq A | i | enum | 0 | 3 |  | 0, 30, 60, 100 |
| 05 | Mid Width A | f | lin | 0 | 10 |  |  |
| 06 | Mid Boost A | f | lin | 0 | 10 |  |  |
| 07 | Mid Freq A | i | enum | 0 | 6 |  | 3k, 4k, 5k, 8k, 10k, 12k, 16k |
| 08 | Hi Attenuation A | f | lin | 0 | 10 |  |  |
| 09 | Hi Freq A | i | enum | 0 | 2 |  | 5k, 10k, 20k |
| 10 | Transformer A | i | enum | 0 | 1 |  | OFF, ON |
| 11 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 12 | Gain B | f | lin | -12 | +12 | dB |  |
| 13 | Lo Boost B | f | lin | 0 | 10 |  |  |
| 14 | Lo Freq B | i | enum | 0 | 3 |  | 0, 30, 60, 100 |
| 15 | Mid Width B | f | lin | 0 | 10 |  |  |
| 16 | Mid Boost B | f | lin | 0 | 10 |  |  |
| 17 | Mid Freq B | i | enum | 0 | 6 |  | 3k, 4k, 5k, 8k, 10k, 12k, 16k |
| 18 | Hi Attenuation B | f | lin | 0 | 10 |  |  |
| 19 | Hi Freq B | i | enum | 0 | 2 |  | 5k, 10k, 20k |
| 20 | Transformer B | i | enum | 0 | 1 |  | OFF, ON |

#### PQ5
PQ5 = stereo midrange eq, p.105, PDF type string `ififififi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain | f | lin | -12 | +12 | dB |  |
| 03 | Lo Freq | i | enum | 0 | 4 |  | 200, 300, 500, 700, 1000 |
| 04 | Lo Boost | f | lin | 0 | 10 |  |  |
| 05 | Mid Freq | i | enum | 0 | 10 |  | 200, 300, 500, 700, 1k, 1k5, 2k, 3k, 4k, 5k, 7k |
| 06 | Mid Boost | f | lin | 0 | 10 |  |  |
| 07 | Hi Freq | i | enum | 0 | 4 |  | 1k5, 2k, 3k, 4k, 5k |
| 08 | Hi Boost | f | lin | 0 | 10 |  |  |
| 09 | Transformer | i | enum | 0 | 1 |  | OFF, ON |

#### PQ5S
PQ5S = dual midrange eq, p.105, PDF type string `ififififiififififi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain A | f | lin | -12 | +12 | dB |  |
| 03 | Lo Freq A | i | enum | 0 | 4 |  | 200, 300, 500, 700, 1000 |
| 04 | Lo Boost A | f | lin | 0 | 10 |  |  |
| 05 | Mid Freq A | i | enum | 0 | 10 |  | 200, 300, 500, 700, 1k, 1k5, 2k, 3k, 4k, 5k, 7k |
| 06 | Mid Boost A | f | lin | 0 | 10 |  |  |
| 07 | Hi Freq A | i | enum | 0 | 4 |  | 1k5, 2k, 3k, 4k, 5k |
| 08 | Hi Boost A | f | lin | 0 | 10 |  |  |
| 09 | Transformer A | i | enum | 0 | 1 |  | OFF, ON |
| 10 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 11 | Gain B | f | lin | -12 | +12 | dB |  |
| 12 | Lo Freq B | i | enum | 0 | 4 |  | 200, 300, 500, 700, 1000 |
| 13 | Lo Boost B | f | lin | 0 | 10 |  |  |
| 14 | Mid Freq B | i | enum | 0 | 10 |  | 200, 300, 500, 700, 1k, 1k5, 2k, 3k, 4k, 5k, 7k |
| 15 | Mid Boost B | f | lin | 0 | 10 |  |  |
| 16 | Hi Freq B | i | enum | 0 | 4 |  | 1k5, 2k, 3k, 4k, 5k |
| 17 | Hi Boost B | f | lin | 0 | 10 |  |  |
| 18 | Transformer B | i | enum | 0 | 1 |  | OFF, ON |

#### CMB
CMB = stereo combinator, p.106, PDF type string `iifffififiiffffiffiffiffiffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Band Solo | i | enum | 0 | 5 |  | OFF, Bd1, Bd2, Bd3, Bd4, Bd5 |
| 03 | Mix | f | lin | 0 | 100 | % |  |
| 04 | Attack | f | lin | 0 | 19 |  |  |
| 05 | Release | f | log | 20 | 3000 | ms |  |
| 06 | Autorelease | i | enum | 0 | 1 |  | OFF, ON |
| 07 | SBC speed | f | lin | 0 | 10 |  |  |
| 08 | SBC ON | i | enum | 0 | 1 |  | OFF, ON |
| 09 | Xover | f | lin | -50 | +50 |  |  |
| 10 | Xover Slope | i | enum | 0 | 1 |  | 12, 48 |
| 11 | Ratio | i | enum | 0 | 13 |  | 1.1, 1.2, 1.3, 1.5, 1.7, 2, 2.5, 3, 3.5, 4, 5, 7, 10, LIM |
| 12 | Threshold | f | lin | -40 | 0 | dB |  |
| 13 | Gain | f | lin | -10 | +10 | dB |  |
| 14 | Band 1 Threshold | f | lin | -10 | +10 | dB |  |
| 15 | Band 1 Gain | f | lin | -10 | +10 | dB |  |
| 16 | Band 1 Lock | i | enum | 0 | 1 |  | 0, 1 |
| 17 | Band 2 Threshold | f | lin | -10 | +10 | dB |  |
| 18 | Band 2 Gain | f | lin | -10 | +10 | dB |  |
| 19 | Band 2 Lock | i | enum | 0 | 1 |  | 0, 1 |
| 20 | Band 3 Threshold | f | lin | -10 | +10 | dB |  |
| 21 | Band 3 Gain | f | lin | -10 | +10 | dB |  |
| 22 | Band 3 Lock | i | enum | 0 | 1 |  | 0, 1 |
| 23 | Band 4 Threshold | f | lin | -10 | +10 | dB |  |
| 24 | Band 4 Gain | f | lin | -10 | +10 | dB |  |
| 25 | Band 4 Lock | i | enum | 0 | 1 |  | 0, 1 |
| 26 | Band 5 Threshold | f | lin | -10 | +10 | dB |  |
| 27 | Band 5 Gain | f | lin | -10 | +10 | dB |  |
| 28 | Band 5 Lock | i | enum | 0 | 1 |  | 0, 1 |
| 29 | Meter Mode | i | enum | 0 | 2 |  | GR, SBC, PEAK |

#### CMB2
CMB2 = dual combinator, p.107, PDF type string `iifffififiiffffiffiffiffiffiiiifffififiiffffiffiffiffiffii`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Band Solo A | i | enum | 0 | 5 |  | OFF, Bd1, Bd2, Bd3, Bd4, Bd5 |
| 03 | Mix A | f | lin | 0 | 100 | % |  |
| 04 | Attack A | f | lin | 0 | 19 |  |  |
| 05 | Release A | f | log | 20 | 3000 | ms |  |
| 06 | Autorelease A | i | enum | 0 | 1 |  | OFF, ON |
| 07 | SBC speed A | f | lin | 0 | 10 |  |  |
| 08 | SBC ON A | i | enum | 0 | 1 |  | OFF, ON |
| 09 | Xover A | f | lin | -50 | +50 |  |  |
| 10 | Xover Slope A | i | enum | 0 | 1 |  | 12, 48 |
| 11 | Ratio A | i | enum | 0 | 13 |  | 1.1, 1.2, 1.3, 1.5, 1.7, 2, 2.5, 3, 3.5, 4, 5, 7, 10, LIM |
| 12 | Threshold A | f | lin | -40 | 0 | dB |  |
| 13 | Gain A | f | lin | -10 | +10 | dB |  |
| 14 | Band 1 Threshold A | f | lin | -10 | +10 | dB |  |
| 15 | Band 1 Gain A | f | lin | -10 | +10 | dB |  |
| 16 | Band 1 Lock A | i | enum | 0 | 1 |  | 0, 1 |
| 17 | Band 2 Threshold A | f | lin | -10 | +10 | dB |  |
| 18 | Band 2 Gain A | f | lin | -10 | +10 | dB |  |
| 19 | Band 2 Lock A | i | enum | 0 | 1 |  | 0, 1 |
| 20 | Band 3 Threshold A | f | lin | -10 | +10 | dB |  |
| 21 | Band 3 Gain A | f | lin | -10 | +10 | dB |  |
| 22 | Band 3 Lock A | i | enum | 0 | 1 |  | 0, 1 |
| 23 | Band 4 Threshold A | f | lin | -10 | +10 | dB |  |
| 24 | Band 4 Gain A | f | lin | -10 | +10 | dB |  |
| 25 | Band 4 Lock A | i | enum | 0 | 1 |  | 0, 1 |
| 26 | Band 5 Threshold A | f | lin | -10 | +10 | dB |  |
| 27 | Band 5 Gain A | f | lin | -10 | +10 | dB |  |
| 28 | Band 5 Lock A | i | enum | 0 | 1 |  | 0, 1 |
| 29 | Meter Mode A | i | enum | 0 | 2 |  | GR, SBC, PEAK |
| 30 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 31 | Band Solo B | i | enum | 0 | 5 |  | OFF, Bd1, Bd2, Bd3, Bd4, Bd5 |
| 32 | Mix B | f | lin | 0 | 100 | % |  |
| 33 | Attack B | f | lin | 0 | 19 |  |  |
| 34 | Release B | f | log | 20 | 3000 | ms |  |
| 35 | Autorelease B | i | enum | 0 | 1 |  | OFF, ON |
| 36 | SBC speed B | f | lin | 0 | 10 |  |  |
| 37 | SBC ON B | i | enum | 0 | 1 |  | OFF, ON |
| 38 | Xover B | f | lin | -50 | +50 |  |  |
| 39 | Xover Slope B | i | enum | 0 | 1 |  | 12, 48 |
| 40 | Ratio B | i | enum | 0 | 13 |  | 1.1, 1.2, 1.3, 1.5, 1.7, 2, 2.5, 3, 3.5, 4, 5, 7, 10, LIM |
| 41 | Threshold B | f | lin | -40 | 0 | dB |  |
| 42 | Gain B | f | lin | -10 | +10 | dB |  |
| 43 | Band 1 Threshold B | f | lin | -10 | +10 | dB |  |
| 44 | Band 1 Gain B | f | lin | -10 | +10 | dB |  |
| 45 | Band 1 Lock B | i | enum | 0 | 1 |  | 0, 1 |
| 46 | Band 2 Threshold B | f | lin | -10 | +10 | dB |  |
| 47 | Band 2 Gain B | f | lin | -10 | +10 | dB |  |
| 48 | Band 2 Lock B | i | enum | 0 | 1 |  | 0, 1 |
| 49 | Band 3 Threshold B | f | lin | -10 | +10 | dB |  |
| 50 | Band 3 Gain B | f | lin | -10 | +10 | dB |  |
| 51 | Band 3 Lock B | i | enum | 0 | 1 |  | 0, 1 |
| 52 | Band 4 Threshold B | f | lin | -10 | +10 | dB |  |
| 53 | Band 4 Gain B | f | lin | -10 | +10 | dB |  |
| 54 | Band 4 Lock B | i | enum | 0 | 1 |  | 0, 1 |
| 55 | Band 5 Threshold B | f | lin | -10 | +10 | dB |  |
| 56 | Band 5 Gain B | f | lin | -10 | +10 | dB |  |
| 57 | Band 5 Lock B | i | enum | 0 | 1 |  | 0, 1 |
| 58 | Meter Mode B | i | enum | 0 | 2 |  | GR, SBC, PEAK |

#### FAC
FAC = stereo fair compressor, p.109, PDF type string `iffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Input Gain | f | lin | -20 | +20 | dB |  |
| 03 | Threshold | f | lin | 0 | 10 |  |  |
| 04 | Time | f | lin | 0 | 6 | ms |  |
| 05 | Bias | f | lin | 0 | 100 |  |  |
| 06 | Gain | f | lin | -18 | 6 | dB |  |
| 07 | Balance | f | lin | -100 | +100 |  |  |

#### FAC2 FAC1M
FAC2 = dual fair compressor; FAC1M = m/s fair compressor, p.109, PDF type string `iffffffiffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Input Gain | f | lin | -20 | +20 | dB |  |
| 03 | Threshold | f | lin | 0 | 10 |  |  |
| 04 | Time | f | lin | 0 | 6 | ms |  |
| 05 | Bias | f | lin | 0 | 100 |  |  |
| 06 | Gain | f | lin | -18 | 6 | dB |  |
| 07 | Balance | f | lin | -100 | +100 |  |  |
| 08 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 09 | Input Gain | f | lin | -20 | +20 | dB |  |
| 10 | Threshold | f | lin | 0 | 10 |  |  |
| 11 | Time | f | lin | 0 | 6 | ms |  |
| 12 | Bias | f | lin | 0 | 100 |  |  |
| 13 | Gain | f | lin | -18 | 6 | dB |  |
| 14 | Balance | f | lin | -100 | +100 |  |  |

#### LEC
LEC = stereo leisure compressor, p.110, PDF type string `iffif`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain | f | lin | 0 | 100 |  |  |
| 03 | Peak | f | lin | 0 | 100 |  |  |
| 04 | Mode | i | enum | 0 | 1 |  | COMP, LIM |
| 05 | Gain | f | lin | -18 | 6 | dB |  |

#### LEC2
LEC2 = dual leisure compressor, p.110, PDF type string `iffififfif`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Gain A | f | lin | 0 | 100 |  |  |
| 03 | Peak A | f | lin | 0 | 100 |  |  |
| 04 | Mode A | i | enum | 0 | 1 |  | COMP, LIM |
| 05 | Gain A | f | lin | -18 | 6 | dB |  |
| 06 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 07 | Gain B | f | lin | 0 | 100 |  |  |
| 08 | Peak B | f | lin | 0 | 100 |  |  |
| 09 | Mode B | i | enum | 0 | 1 |  | COMP, LIM |
| 10 | Gain B | f | lin | -18 | 6 | dB |  |

#### EDI
EDI = edison ex1, p.110, PDF type string `iiifffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Stereo Input | i | enum | 0 | 1 |  | ST, M/S |
| 03 | Stereo Output | i | enum | 0 | 1 |  | ST, M/S |
| 04 | ST Spread | f | lin | -50 | +50 |  |  |
| 05 | LMF Spread | f | lin | -50 | +50 |  |  |
| 06 | Balance | f | lin | -50 | +50 |  |  |
| 07 | Center Distance | f | lin | -50 | +50 | cents |  |
| 08 | Out Gain | f | lin | -12 | +12 | dB |  |

#### ULC
ULC = stereo ultimo compressor, p.111, PDF type string `iffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Input Gain | f | lin | -48 | 0 | dB |  |
| 03 | Out Gain | f | lin | -48 | 0 | dB |  |
| 04 | Attack | f | lin | 1 | 7 |  |  |
| 05 | Release | f | lin | 1 | 7 |  |  |
| 06 | Ratio | i | enum | 0 | 4 |  | 4, 8, 12, 20, ALL |

#### ULC2
ULC2 = dual ultimo compressor, p.111, PDF type string `iffffiiffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Input Gain A | f | lin | -48 | 0 | dB |  |
| 03 | Out Gain A | f | lin | -48 | 0 | dB |  |
| 04 | Attack A | f | lin | 1 | 7 |  |  |
| 05 | Release A | f | lin | 1 | 7 |  |  |
| 06 | Ratio A | i | enum | 0 | 4 |  | 4, 8, 12, 20, ALL |
| 07 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 08 | Input Gain B | f | lin | -48 | 0 | dB |  |
| 09 | Out Gain B | f | lin | -48 | 0 | dB |  |
| 10 | Attack B | f | lin | 1 | 7 |  |  |
| 11 | Release B | f | lin | 1 | 7 |  |  |
| 12 | Ratio B | i | enum | 0 | 4 |  | 4, 8, 12, 20, ALL |

#### SON
SON = sound maxer, p.111, PDF type string `ifffifff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Active A | i | enum | 0 | 1 |  | OFF, ON |
| 02 | Lo Contour A | f | lin | 0 | 10 |  |  |
| 03 | Process A | f | lin | 0 | 10 |  |  |
| 04 | Out Gain A | f | lin | -12 | +12 | dB |  |
| 05 | Active B | i | enum | 0 | 1 |  | OFF, ON |
| 06 | Lo Contour B | f | lin | 0 | 10 |  |  |
| 07 | Process B | f | lin | 0 | 10 |  |  |
| 08 | Out Gain B | f | lin | -12 | +12 | dB |  |

#### ENH
ENH = stereo enhancer, p.112, PDF type string `ffffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Out Gain | f | lin | -12 | +12 | dB |  |
| 02 | Speed | f | lin | 0 | 100 |  |  |
| 03 | Bass Gain | f | lin | 0 | 100 |  |  |
| 04 | Bass Freq | f | lin | 1 | 50 |  |  |
| 05 | Mid Gain | f | lin | 0 | 100 |  |  |
| 06 | Mid Freq | f | lin | 1 | 50 |  |  |
| 07 | Hi Gain | f | lin | 0 | 100 |  |  |
| 08 | Hi Freq | f | lin | 1 | 50 |  |  |
| 09 | Solo | i | enum | 0 | 1 |  | OFF, ON |

#### ENH2
ENH2 = dual enhancer, p.112, PDF type string `ffffffffiffffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Out Gain A | f | lin | -12 | +12 | dB |  |
| 02 | Speed A | f | lin | 0 | 100 |  |  |
| 03 | Bass Gain A | f | lin | 0 | 100 |  |  |
| 04 | Bass Freq A | f | lin | 1 | 50 |  |  |
| 05 | Mid Gain A | f | lin | 0 | 100 |  |  |
| 06 | Mid Freq A | f | lin | 1 | 50 |  |  |
| 07 | Hi Gain A | f | lin | 0 | 100 |  |  |
| 08 | Hi Freq A | f | lin | 1 | 50 |  |  |
| 09 | Solo A | i | enum | 0 | 1 |  | OFF, ON |
| 10 | Out Gain B | f | lin | -12 | +12 | dB |  |
| 11 | Speed B | f | lin | 0 | 100 |  |  |
| 12 | Bass Gain B | f | lin | 0 | 100 |  |  |
| 13 | Bass Freq B | f | lin | 1 | 50 |  |  |
| 14 | Mid Gain B | f | lin | 0 | 100 |  |  |
| 15 | Mid Freq B | f | lin | 1 | 50 |  |  |
| 16 | Hi Gain B | f | lin | 0 | 100 |  |  |
| 17 | Hi Freq B | f | lin | 1 | 50 |  |  |
| 18 | Solo B | i | enum | 0 | 1 |  | OFF, ON |

#### EXC
EXC = stereo exciter, p.113, PDF type string `ffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Tune | f | log | 1k | 10k | Hz |  |
| 02 | Peak | f | lin | 0 | 100 |  |  |
| 03 | Zero Fill | f | lin | 0 | 100 |  |  |
| 04 | Timbre | f | lin | -50 | +50 |  |  |
| 05 | Harmonics | f | lin | 0 | 100 |  |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |
| 07 | Solo | i | enum | 0 | 1 |  | OFF, ON |

#### EXC2
EXC2 = dual exciter, p.113, PDF type string `ffffffiffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Tune A | f | log | 1k | 10k | Hz |  |
| 02 | Peak A | f | lin | 0 | 100 |  |  |
| 03 | Zero Fill A | f | lin | 0 | 100 |  |  |
| 04 | Timbre A | f | lin | -50 | +50 |  |  |
| 05 | Harmonics A | f | lin | 0 | 100 |  |  |
| 06 | Mix A | f | lin | 0 | 100 | % |  |
| 07 | Solo A | i | enum | 0 | 1 |  | OFF, ON |
| 08 | Tune B | f | log | 1k | 10k | Hz |  |
| 09 | Peak B | f | lin | 0 | 100 |  |  |
| 10 | Zero Fill B | f | lin | 0 | 100 |  |  |
| 11 | Timbre B | f | lin | -50 | +50 |  |  |
| 12 | Harmonics B | f | lin | 0 | 100 |  |  |
| 13 | Mix B | f | lin | 0 | 100 | % |  |
| 14 | Solo B | i | enum | 0 | 1 |  | OFF, ON |

#### IMG
IMG = stereo imager, p.113, PDF type string `fffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Balance | f | lin | -100 | +100 |  |  |
| 02 | Mono Pan | f | lin | -100 | +100 |  |  |
| 03 | Stereo Pan | f | lin | -100 | +100 |  |  |
| 04 | Shv Gain | f | lin | 0 | 12 | dB |  |
| 05 | Shv Freq | f | log | 100 | 1000 | Hz |  |
| 06 | Shv Q | f | log | 1 | 10 |  |  |
| 07 | Out Gain | f | lin | -12 | +12 | dB |  |

#### AMP
AMP = stereo guitar amp, p.114, PDF type string `ffffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Preamp | f | lin | 0 | 10 |  |  |
| 02 | Buzz | f | lin | 0 | 10 |  |  |
| 03 | Punch | f | lin | 0 | 10 |  |  |
| 04 | Crunch | f | lin | 0 | 10 |  |  |
| 05 | Drive | f | lin | 0 | 10 |  |  |
| 06 | Low | f | lin | 0 | 10 |  |  |
| 07 | High | f | lin | 0 | 10 |  |  |
| 08 | Level | f | lin | 0 | 10 |  |  |
| 09 | Cabinet | i | enum | 0 | 1 |  | OFF, ON |

#### AMP2
AMP2 = dual guitar amp, p.114, PDF type string `ffffffffiffffffffi`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Preamp A | f | lin | 0 | 10 |  |  |
| 02 | Buzz A | f | lin | 0 | 10 |  |  |
| 03 | Punch A | f | lin | 0 | 10 |  |  |
| 04 | Crunch A | f | lin | 0 | 10 |  |  |
| 05 | Drive A | f | lin | 0 | 10 |  |  |
| 06 | Low A | f | lin | 0 | 10 |  |  |
| 07 | High A | f | lin | 0 | 10 |  |  |
| 08 | Level A | f | lin | 0 | 10 |  |  |
| 09 | Cabinet A | i | enum | 0 | 1 |  | OFF, ON |
| 10 | Preamp B | f | lin | 0 | 10 |  |  |
| 11 | Buzz B | f | lin | 0 | 10 |  |  |
| 12 | Punch B | f | lin | 0 | 10 |  |  |
| 13 | Crunch B | f | lin | 0 | 10 |  |  |
| 14 | Drive B | f | lin | 0 | 10 |  |  |
| 15 | Low B | f | lin | 0 | 10 |  |  |
| 16 | High B | f | lin | 0 | 10 |  |  |
| 17 | Level B | f | lin | 0 | 10 |  |  |
| 18 | Cabinet B | i | enum | 0 | 1 |  | OFF, ON |

#### DRV
DRV = stereo tube stage, p.115, PDF type string `ffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Drive | f | lin | 0 | 100 |  |  |
| 02 | Even Ear | f | lin | 0 | 50 |  |  |
| 03 | Odd Ear | f | lin | 0 | 50 |  |  |
| 04 | Gain | f | lin | -12 | +12 | dB |  |
| 05 | Lo Cut | f | log | 20 | 200 | Hz |  |
| 06 | Hi Cut | f | log | 4k | 20k | Hz |  |
| 07 | Lo Gain | f | lin | -12 | +12 | dB |  |
| 08 | Lo Freq | f | log | 50 | 400 | Hz |  |
| 09 | Hi Gain | f | lin | -12 | +12 | dB |  |
| 10 | Hi Freq | f | log | 1k | 10k | Hz |  |

#### DRV2
DRV2 = dual tube stage, p.115, PDF type string `ffffffffffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Drive A | f | lin | 0 | 100 |  |  |
| 02 | Even Ear A | f | lin | 0 | 50 |  |  |
| 03 | Odd Ear A | f | lin | 0 | 50 |  |  |
| 04 | Gain A | f | lin | -12 | +12 | dB |  |
| 05 | Lo Cut A | f | log | 20 | 200 | Hz |  |
| 06 | Hi Cut A | f | log | 4k | 20k | Hz |  |
| 07 | Lo Gain A | f | lin | -12 | +12 | dB |  |
| 08 | Lo Freq A | f | log | 50 | 400 | Hz |  |
| 09 | Hi Gain A | f | lin | -12 | +12 | dB |  |
| 10 | Hi Freq A | f | log | 1k | 10k | Hz |  |
| 11 | Drive B | f | lin | 0 | 100 |  |  |
| 12 | Even Ear B | f | lin | 0 | 50 |  |  |
| 13 | Odd Ear B | f | lin | 0 | 50 |  |  |
| 14 | Gain B | f | lin | -12 | +12 | dB |  |
| 15 | Lo Cut B | f | log | 20 | 200 | Hz |  |
| 16 | Hi Cut B | f | log | 4k | 20k | Hz |  |
| 17 | Lo Gain B | f | lin | -12 | +12 | dB |  |
| 18 | Lo Freq B | f | log | 50 | 400 | Hz |  |
| 19 | Hi Gain B | f | lin | -12 | +12 | dB |  |
| 20 | Hi Freq B | f | log | 1k | 10k | Hz |  |

#### PIT
PIT = stereo pitch, p.116, PDF type string `ffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Semitone | f | lin | -12 | +12 | semitones |  |
| 02 | Cent | f | lin | -50 | +50 | cents |  |
| 03 | Delay | f | log | 1 | 100 | ms |  |
| 04 | Lo Cut | f | log | 10 | 500 | Hz |  |
| 05 | Hi Cut | f | log | 2k | 20k | Hz |  |
| 06 | Mix | f | lin | 0 | 100 | % |  |

#### PIT2
PIT2 = dual pitch, p.116, PDF type string `ffffffffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Semitone A | f | lin | -12 | +12 | semitones |  |
| 02 | Cent A | f | lin | -50 | +50 | cents |  |
| 03 | Delay A | f | log | 1 | 100 | ms |  |
| 04 | Lo Cut A | f | log | 10 | 500 | Hz |  |
| 05 | Hi Cut A | f | log | 2k | 20k | Hz |  |
| 06 | Mix A | f | lin | 0 | 100 | % |  |
| 07 | Semitone B | f | lin | -12 | +12 | semitones |  |
| 08 | Cent B | f | lin | -50 | +50 | cents |  |
| 09 | Delay B | f | log | 1 | 100 | ms |  |
| 10 | Lo Cut B | f | log | 10 | 500 | Hz |  |
| 11 | Hi Cut B | f | log | 2k | 20k | Hz |  |
| 12 | Mix B | f | lin | 0 | 100 | % |  |

#### WAVD
WAVD = wave designer (printed `WAV`), p.116, PDF type string `ffffff`

| par | name | tag | scale | min | max | unit | options |
|---|---|---|---|---|---|---|---|
| 01 | Attack A | f | lin | -100 | +100 |  |  |
| 02 | Sustain A | f | lin | -100 | +100 |  |  |
| 03 | Gain A | f | lin | -24 | +24 | dB |  |
| 04 | Attack B | f | lin | -100 | +100 |  |  |
| 05 | Sustain B | f | lin | -100 | +100 |  |  |
| 06 | Gain B | f | lin | -24 | +24 | dB |  |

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
| Copy | `/copy ,sii scene SRC DST` | first arg `scene`, `libchan`, `libfx`, `librout`, `libmon`; copies a STORED scene/preset slot to another (p.49-50). There is no OSC command to copy/paste a strip's live settings |
| Delete | `/delete ,si scene N` | also `snippet`, `libchan`, `libfx`, `librout`, `libmon`; N 0..99; reply `/delete ,si scene 1` (1 ok, 0 fail) (p.52). FW 4.0 needs a manual screen refresh to show it (p.53). Slot 0 "always exists" (p.45): webmix refuses to delete it |
| Undo | `/-action/undopt ,i 1` creates the checkpoint; `/-action/doundo ,i 1` undoes; `/-undo/time` `,s` = "HH:MM:SS", empty = no undo step. Only ONE undo step (p.69-70). Desk sets the time itself "for example in selecting a scene" [UNCONFIRMED that goscene makes a checkpoint] |
| Save state | `/-action/savestate ,i 1` | write autosave state |

Whether the desk accepts writes to `.../scene/NNN/safes` and the show-level safes over OSC is not stated (they are listed as parameters) [UNCONFIRMED]. `/node` of `-show/showfile/show` = `"name" inputs mxsends mxbuses console chan16 chan32 return buses lrmtxdca effects "version"` [DERIVED from the /showdump samples p.53: name, ten ints, "2.08"].
Show-level safes (p.46-47), all `%int`, under `/-show/showfile/show/`: `inputs` (bit0 Preamp, 1 Config, 2 EQ, 3 Gate&Comp, 4 Insert, 5 Groups, 6 Faders/Pan, 7 Mute), `mxsends` (bit per mix 1-16), `mxbuses` (same bits as inputs), `console` (bit0 Config, 1 Solo, 2 Routing, 3 Outpatch), `chan16`, `chan32` (bit per channel), `return` (bit0-7 Aux1-8, 8-15 Fx1L-4R), `buses` (Mix1-16), `lrmtxdca` (Mtx1-6, L/R, M/C, DCA1-8), `effects` (FX1-8).
Cues: `.../cue/NNN/numb|name|skip|scene|bit|miditype|midichan|midipara1|midipara2` (`numb` = xxx.x.x as int, 10327 = cue 103.2.7). Snippets: `.../snippet/NNN/name|eventtyp|channels|auxbuses|maingrps|hasdata`; `/save ,sis snippet N "name"`.
- FW 4.02+ loads `CustomBootState.scn` from USB root at boot (p.44).
- Scene file = `/node` text, ~2105 lines; line 1 `#2.7# "name" "note" %safes 1` (p.130).
- Load/save/copy status may arrive before the operation is finished (p.50-52).

### 5.1 Libraries: channel, effect, routing presets (p.48-52)

| Item | Message | Notes |
|---|---|---|
| Preset slot data | `/-libs/ch/NNN/...`, `/-libs/fx/NNN/...`, `/-libs/r/NNN/...` (also `/-libs/mon/` AES/DP48, FW 4.0+) | NNN = 001..100. Leaves: `pos` int, `name` string, `type` int, `flags` %int, `hasdata` int 0/1 (p.48-49). Read-only here |
| ch `flags` | `%int` | bit0 phantom ON, bit1 delay ON, bit2 LoCut ON, bit3 Gate ON, bit4 EQ ON, bit5 Dyn ON; bit8..13 preset HAS a preamp / config / LoCut / gate / EQ / dyn section (p.48) |
| fx `flags` | `%int` | effect kind shown next to the name; "int values do not match with FX enums" (p.49) |
| Load channel preset | `/load ,siii libchan N ch scope` | N 0..99; ch = strip id 0..71 (ids as 1.1); scope 0..63 = bit0 Head Amp, 1 Configuration, 2 Gate, 3 Compressor, 4 Equalizer, 5 Sends (p.51) |
| Load effect preset | `/load ,sii libfx N slot` | slot 0..7 = FX1..FX8 (p.51) |
| Load routing preset | `/load ,si librout N` | no other args (p.51) |
| Save | `/save ,sisi libchan N "name" ch`, `/save ,sisi libfx N "name" slot`, `/save ,sis librout N "name"` | N 0..99 ("[000-099]"); ch "starting at 0 / ch01", range not printed [webmix allows 0..71, UNCONFIRMED]; slot 0..7 (p.50) |
| Delete | `/delete ,si libchan|libfx|librout N` | N 0..99 (p.52) |
| Replies | `/load ,si libchan 1` etc. | 1 ok, 0 failed; may come before the operation is finished. FW 4.0: the desk screen needs a manual refresh to show it (p.52-53) |

- Slot numbering: `/-libs` prints 001..100, `/load|/save|/delete` 000..099. webmix assumes wire slot N = `/-libs/<k>/N+1` [UNCONFIRMED: check on the desk; reading `.../pos` may tell].
- Name length for presets is not printed; webmix allows 1..12 characters like scene names [UNCONFIRMED].
- `/rename ,sis <kind> N "name"` and `/copy ,sii <kind> SRC DST` also exist for presets (p.49-52); webmix doesn't send them.

### 5.2 USB recorder (p.24, 59-60, 62, 65, 68-69)

| Address | Tag | Meaning |
|---|---|---|
| `/-stat/tape/state` | `,i` | 0..6 `Stop, Pause, Play, Pause Record, Record, FF, REW` (p.65). Listed as status, not marked read-only (unlike `/-stat/solo`); webmix writes it for transport [UNCONFIRMED that writes drive the recorder] |
| `/-stat/tape/file` | `,s` | file path, e.g. `/dir000/R_20130105-205752.wav` (p.65) |
| `/-stat/tape/etime` | `,i` | elapsed seconds, updated every second (p.65) |
| `/-stat/tape/rtime` | `,i` | remaining seconds; during recording reports dropouts as `-(dropouts + 1)` (p.65) |
| `/-stat/usbmounted` | `,i` | 0/1 USB stick mounted (p.62) |
| `/-usb/path` | `,s` | current folder name (p.59) |
| `/-usb/title` | `,s` | a file name in the current folder (p.59) |
| `/-usb/dir/dirpos`, `/-usb/dir/maxpos` | `,i` | current entry number; number of entries in the folder (p.59) |
| `/-usb/dir/001..999/name` | `,s` | entry name; folders in brackets, e.g. `[…]` (one level up), `[Dblues 48kHz]` (p.59-60) |
| `/-usb/dir/001..999/type` | `,s` | printed as "the name of file" with an empty sample; meaning unclear [UNCONFIRMED] |
| `/-action/playtrack` | `,i` | -1 previous track, 1 next track; 0 = "not playing" (p.68) |
| `/-action/recselect` | `,i` | "Select and execute record N in the current directory", N = 1..n (p.69) |
| `/config/tape/gainL`, `gainR` | `,f` | linf -6..+24 dB step 0.5 (p.24) |
| `/config/tape/autoplay` | `,i` | 0/1 play mode single / folder (p.24) |

- Not in the PDF: how to enter or leave a folder, how to set the record folder or file name, a play/stop action other than writing `tape/state`. `/-prefs/card/URECplayb`, `/-urec/...` and `/-action/selsession` etc. are the X-Live! SD card recorder, not the USB one (p.66-72).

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
| `/meters/2` | 49 | 16 bus, 6 mtx, 2 main L/R, 1 M/C, then dyn GR: 16 bus, 6 mtx, 1 L/R, 1 M/C (p.17, "1 main LR dynamics gain reduction": one value for L/R). Indexes: 0-15 bus, 16-21 mtx, 22-23 L/R, 24 M/C, **25-40 bus 1-16 GR, 41-46 mtx 1-6 GR, 47 L/R GR, 48 M/C GR** [index numbers DERIVED by counting] |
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

`/meters/16` int16 index (after the count): 0-31 ch gate gain, 32-63 ch comp gain, 64-79 bus 1-16 comp, 80-85 mtx 1-6 comp, 86 L/R comp, 87 Mono comp, 88-95 automix ch 1-8 [DERIVED by counting; the L/R-then-Mono order as printed p.19].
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

1. `/info` firmware string (done 2026-11-21: 4.09, `NOTES.md` § Venue network); that `/node ,s "ch/01/config"` returns the format above.
2. `/ch/01/mix/on` polarity (1 = unmuted); mute-group ON meaning; `grp/mute` and `grp/dca` bit order.
3. Whether `mix/MM/level` snaps on 161 steps (read sends set to known dB).
4. Headamp index each used channel returns via `/-ha/NN/index` (AES50 box vs local XLR).
5. FX 5-8 type numbering and whether `/fx/5..8/source/*` exists.
6. Meter blob decode (endianness: works on the real desk 2026-11-21, `x32peek meters`; channel mapping with a real signal still open, D-003) and gate/dyn GR convention with a live signal.
7. How to read the currently loaded scene (`/-show/prepos/current` is the page cursor).
8. Anything new in FW 4.03-4.09 (not in the 4.02 document).
