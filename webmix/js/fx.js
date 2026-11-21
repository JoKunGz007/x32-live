// FX tab (engineer only): the rack of 8 FX slots, and an editor for one slot.
// Values: docs/x32-osc-reference.md section 3. Slots 1-4 take every type and are fed by source L/R
// (send effects, returns on FX Ret 2N-1/2N); slots 5-8 take the 34 insert types and use other numbers.
import * as C from "./core.js";

function css(name) {   // this tab's stylesheet, once
  if (document.querySelector('link[data-wm="' + name + '"]')) return;
  const l = document.createElement("link");
  l.rel = "stylesheet"; l.href = "css/" + name + ".css"; l.dataset.wm = name;
  document.head.appendChild(l);
}
css("fx");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// ------------------------------------------------------------ type lists (reference 3.2, 3.3)
const TYPES_1_4 = ("HALL AMBI RPLT ROOM CHAM PLAT VREV VRM GATE RVRS DLY 3TAP 4TAP CRS FLNG PHAS DIMC FILT ROTA PAN " +
  "SUB D/RV CR/R FL/R D/CR D/FL MODD GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM CMB " +
  "CMB2 FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PIT2 PIT").split(" ");
const TYPES_5_8 = ("GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 " +
  "ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PHAS FILT PAN SUB").split(" ");
const LONG = {
  HALL: "Hall Reverb", AMBI: "Ambiance", RPLT: "Rich Plate", ROOM: "Room", CHAM: "Chamber", PLAT: "Plate",
  VREV: "Vintage Reverb", VRM: "Vintage Room", GATE: "Gated Reverb", RVRS: "Reverse Reverb", DLY: "Stereo Delay",
  "3TAP": "3-Tap Delay", "4TAP": "Rhythm Delay", CRS: "Stereo Chorus", FLNG: "Stereo Flanger", PHAS: "Stereo Phaser",
  DIMC: "Dimension-C", FILT: "Mood Filter", ROTA: "Rotary Speaker", PAN: "Tremolo/Panner", SUB: "Suboctaver",
  "D/RV": "Delay+Chamber", "CR/R": "Chorus+Chamber", "FL/R": "Flanger+Chamber", "D/CR": "Delay+Chorus",
  "D/FL": "Delay+Flanger", MODD: "Modulation Delay", GEQ2: "Dual GEQ", GEQ: "Stereo GEQ", TEQ2: "Dual TrueEQ",
  TEQ: "Stereo TrueEQ", DES2: "Dual DeEsser", DES: "Stereo DeEsser", P1A: "Xtec EQ1", P1A2: "Dual Xtec EQ1",
  PQ5: "Xtec EQ5", PQ5S: "Stereo Xtec EQ5", WAVD: "Wave Designer", LIM: "Precision Limiter", CMB: "Combinator",
  CMB2: "Dual Combinator", FAC: "Fair Comp", FAC1M: "Fair Comp M/S", FAC2: "Dual Fair Comp", LEC: "Leisure Comp",
  LEC2: "Dual Leisure Comp", ULC: "Ultimo Comp", ULC2: "Dual Ultimo Comp", ENH2: "Dual Enhancer", ENH: "Stereo Enhancer",
  EXC2: "Dual Exciter", EXC: "Stereo Exciter", IMG: "Imager", EDI: "Edison EX1", SON: "Sound Maxer",
  AMP2: "Dual Guitar Amp", AMP: "Stereo Guitar Amp", DRV2: "Dual Tube Stage", DRV: "Stereo Tube Stage",
  PIT2: "Dual Pitch Shifter", PIT: "Stereo Pitch Shifter",
};
const typesOf = n => (n <= 4 ? TYPES_1_4 : TYPES_5_8);
const typeName = (n, v) => (Number.isInteger(v) ? typesOf(n)[v] : undefined);
const typeLabel = short => (short ? (LONG[short] || short) : "…");

// ------------------------------------------------------------ parameters by type (reference 3.4)
// Row: [par, name, "l"|"g" (lin|log), min, max, unit?] -> knob on the 0..1 float; [par, name, options] -> select
// sending the option index as an int (x32map.FX_INT_PARS). GEQ/TEQ types use the band editor below.
const fmtUnit = (v, u, a, b) => {
  if (u === "Hz") return C.fmtHz(v);
  if (u === "ms") return (v < 10 ? v.toFixed(1) : Math.round(v)) + " ms";
  if (u === "s") return v.toFixed(v < 10 ? 2 : 1) + " s";
  if (u === "dB") return (v > 0 ? "+" : "") + v.toFixed(1) + " dB";
  if (u === "%") return Math.round(v) + "%";
  if (u === "deg") return Math.round(v) + "°";
  if (u === "cents") return (v > 0 ? "+" : "") + Math.round(v) + " ct";
  if (u === "semitones") return (v > 0 ? "+" : "") + Math.round(v) + " st";
  const span = Math.abs(b - a), d = span <= 2 ? 2 : span <= 20 ? 1 : 0;
  return (a < 0 && v > 0 ? "+" : "") + v.toFixed(d);
};
const lin = (n, name, a, b, u = "") => ({ n, name, fmt: f => fmtUnit(C.linScale(f, a, b), u, a, b) });
const log = (n, name, a, b, u = "") => ({ n, name, fmt: f => fmtUnit(C.logScale(f, a, b), u, a, b) });
const enm = (n, name, opts) => ({ n, name, opts });

// generated from docs/x32-osc-reference.md section 3.4 (scratch genpars.py); types sharing a table share a key
const O = [
  ["1/4", "3/8", "1/2", "2/3", "1", "4/3", "3/2", "2", "3"],
  ["OFF", "ON"],
  ["FRONT", "REAR"],
  ["ST", "X", "M"],
  ["M", "ST"],
  ["LP", "HP", "BP", "NO"],
  ["TRI", "SIN", "SAW", "SAW-", "RMP", "SQU", "RND"],
  ["1/4", "1/3", "3/8", "1/2", "2/3", "3/4", "1", "1/4X", "1/3X", "3/8X", "1/2X", "2/3X", "3/4X", "1X"],
  ["LO", "MID", "HI"],
  ["1", "1/2", "2/3", "3/2"],
  ["PAR", "SER"],
  ["AMB", "CLUB", "HALL"],
  ["FEM", "MALE"],
  ["ST", "M/S"],
  ["0", "30", "60", "100"],
  ["3k", "4k", "5k", "8k", "10k", "12k", "16k"],
  ["5k", "10k", "20k"],
  ["200", "300", "500", "700", "1000"],
  ["200", "300", "500", "700", "1k", "1k5", "2k", "3k", "4k", "5k", "7k"],
  ["1k5", "2k", "3k", "4k", "5k"],
  ["OFF", "Bd1", "Bd2", "Bd3", "Bd4", "Bd5"],
  ["12", "48"],
  ["1.1", "1.2", "1.3", "1.5", "1.7", "2", "2.5", "3", "3.5", "4", "5", "7", "10", "LIM"],
  ["0", "1"],
  ["GR", "SBC", "PEAK"],
  ["COMP", "LIM"],
  ["4", "8", "12", "20", "ALL"],
];
const TABLE = {
  // HALL
  "HALL": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.2,5,"s"],[3,"Size","l",2,100],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Bass Multi","g",0.5,2],[10,"Spread","l",0,50],
    [11,"Shape","l",0,250],[12,"Mod Speed","l",0,100],],
  // PLAT
  "PLAT": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.2,10,"s"],[3,"Size","l",2,100],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Bass Multi","g",0.5,2],
    [10,"Xover","g",10,500,"Hz"],[11,"Mod","l",0,50],[12,"Mod Speed","l",0,100],],
  // AMBI
  "AMBI": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.2,7.3,"s"],[3,"Size","l",2,100],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Modulate","l",0,100],
    [10,"Tail Gain","l",0,100],],
  // RPLT
  "RPLT": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.3,29,"s"],[3,"Size","l",4,39],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Bass Multi","g",0.25,4],
    [10,"Spread","l",0,50],[11,"Attack","l",0,100],[12,"Spin","l",0,100],[13,"Echo L","l",0,1200,"ms"],
    [14,"Echo R","l",0,1200,"ms"],[15,"Echo Feed L","l",-100,100],[16,"Echo Feed R","l",-100,100],],
  // ROOM
  "ROOM": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.3,29,"s"],[3,"Size","l",4,72],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Bass Multi","g",0.25,4],
    [10,"Spread","l",0,50],[11,"Shape","l",0,250],[12,"Spin","l",0,100],[13,"Echo L","l",0,1200,"ms"],
    [14,"Echo R","l",0,1200,"ms"],[15,"Echo Feed L","l",-100,100],[16,"Echo Feed R","l",-100,100],],
  // CHAM
  "CHAM": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",0.3,29,"s"],[3,"Size","l",4,72],
    [4,"Damping","g",1000,20000,"Hz"],[5,"Diffuse","l",1,30],[6,"Level","l",-12,12,"dB"],
    [7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],[9,"Bass Multi","g",0.25,4],
    [10,"Spread","l",0,50],[11,"Shape","l",0,250],[12,"Spin","l",0,100],[13,"Reflection L","l",0,500,"ms"],
    [14,"Reflection R","l",0,500,"ms"],[15,"Reflection Gain L","l",0,100],[16,"Reflection Gain R","l",0,100],],
  // 4TAP
  "4TAP": [
    [1,"Time","l",1,3000,"ms"],[2,"Gain Base","l",0,100],[3,"Feedback","l",0,100],[4,"Lo Cut","g",10,500,"Hz"],
    [5,"Hi Cut","g",200,20000,"Hz"],[6,"Spread","l",0,6],[7,"Factor A",O[0]],[8,"Gain A","l",0,100],
    [9,"Factor B",O[0]],[10,"Gain B","l",0,100],[11,"Factor C",O[0]],[12,"Gain C","l",0,100],
    [13,"Cross Feed",O[1]],[14,"Mono",O[1]],[15,"Dry",O[1]],],
  // VREV
  "VREV": [
    [1,"Pre Delay","l",0,120,"ms"],[2,"Decay","g",0.3,4.5,"s"],[3,"Modulate","l",0,10],[4,"Vintage",O[1]],
    [5,"Position",O[2]],[6,"Level","l",-12,12,"dB"],[7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],
    [9,"Lo Multiply","g",0.5,2],[10,"Hi Multiply","g",0.25,1],],
  // VRM
  "VRM": [
    [1,"Reverb Delay","l",0,20],[2,"Decay","g",0.1,20,"s"],[3,"Size","l",0,10],[4,"Density","l",1,30],
    [5,"ER Level","l",0,190],[6,"Level","l",-12,12,"dB"],[7,"Lo Multiply","g",0.1,10],[8,"Hi Multiply","g",0.1,10],
    [9,"Lo Cut","g",10,500,"Hz"],[10,"Hi Cut","g",200,20000,"Hz"],[11,"ER Left","l",0,10],[12,"ER Right","l",0,10],
    [13,"Freeze",O[1]],],
  // GATE
  "GATE": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",140,1000,"ms"],[3,"Attack","l",0,30],[4,"Density","l",1,30],
    [5,"Spread","l",0,100],[6,"Level","l",-12,12,"dB"],[7,"Lo Cut","g",10,500,"Hz"],
    [8,"Hi Cut","g",200,20000,"Hz"],[9,"Hi Shv Gain","l",-30,0,"dB"],[10,"Diffuse","l",1,30],],
  // RVRS
  "RVRS": [
    [1,"Pre Delay","l",0,200,"ms"],[2,"Decay","g",140,1000,"ms"],[3,"Rise","l",0,50],[4,"Diffuse","l",1,30],
    [5,"Spread","l",1,100],[6,"Level","l",-12,12,"dB"],[7,"Lo Cut","g",10,500,"Hz"],
    [8,"Hi Cut","g",200,20000,"Hz"],[9,"Hi Shv Gain","l",-30,0,"dB"],],
  // DLY
  "DLY": [
    [1,"Mix","l",0,100,"%"],[2,"Time","l",0,3000,"ms"],[3,"Mode",O[3]],[4,"Factor L",O[0]],[5,"Factor R",O[0]],
    [6,"Offset L/R","l",-100,100],[7,"Lo Cut","g",10,500,"Hz"],[8,"Hi Cut","g",200,20000,"Hz"],
    [9,"Feed Lo Cut","g",10,500,"Hz"],[10,"Feed Left","l",1,100],[11,"Feed Right","l",1,100],
    [12,"Feed Hi Cut","g",200,20000,"Hz"],],
  // 3TAP
  "3TAP": [
    [1,"Time","l",0,3000,"ms"],[2,"Gain Base","l",0,100],[3,"Pan Base","l",-100,100],[4,"Feedback","l",0,100],
    [5,"Lo Cut","g",10,500,"Hz"],[6,"Hi Cut","g",200,20000,"Hz"],[7,"Factor A",O[0]],[8,"Gain A","l",0,100],
    [9,"Pan A","l",-100,100],[10,"Factor B",O[0]],[11,"Gain B","l",0,100],[12,"Pan B","l",-100,100],
    [13,"Cross Feed",O[1]],[14,"Mono",O[1]],[15,"Dry",O[1]],],
  // CRS
  "CRS": [
    [1,"Speed","g",0.05,5,"Hz"],[2,"Depth L","l",0,100],[3,"Depth R","l",0,100],[4,"Delay L","g",0.5,20,"ms"],
    [5,"Delay R","g",0.5,20,"ms"],[6,"Mix","l",0,100,"%"],[7,"Lo Cut","g",10,500,"Hz"],
    [8,"Hi Cut","g",200,20000,"Hz"],[9,"Phase","l",0,180,"deg"],[10,"Wave","l",0,100],[11,"Spread","l",0,100],],
  // FLNG
  "FLNG": [
    [1,"Speed","g",0.05,5,"Hz"],[2,"Depth L","l",0,100],[3,"Depth R","l",0,100],[4,"Delay L","g",0.5,20,"ms"],
    [5,"Delay R","g",0.5,20,"ms"],[6,"Mix","l",0,100,"%"],[7,"Lo Cut","g",10,500,"Hz"],
    [8,"Hi Cut","g",200,20000,"Hz"],[9,"Phase","l",0,180,"deg"],[10,"Feed Lo Cut","g",10,500,"Hz"],
    [11,"Feed Hi Cut","g",200,20000,"Hz"],[12,"Feed","l",-90,90],],
  // PHAS
  "PHAS": [
    [1,"Speed","g",0.05,5,"Hz"],[2,"Depth","l",0,100],[3,"Resonance","l",0,80],[4,"Base","l",0,50],
    [5,"Stages","l",2,12],[6,"Mix","l",0,100,"%"],[7,"Wave","l",-50,50],[8,"Phase","l",0,180,"deg"],
    [9,"Env. Modulation","l",-100,100],[10,"Attack","g",10,1000,"ms"],[11,"Hold","g",1,2000,"ms"],
    [12,"Release","g",10,1000,"ms"],],
  // DIMC
  "DIMC": [
    [1,"Active",O[1]],[2,"Mode",O[4]],[3,"Dry",O[1]],[4,"Mode 1",O[1]],[5,"Mode 2",O[1]],[6,"Mode 3",O[1]],
    [7,"Mode 4",O[1]],],
  // FILT
  "FILT": [
    [1,"Speed","g",0.05,20,"Hz"],[2,"Depth","l",0,100],[3,"Resonance","l",0,100],[4,"Base","g",10,15000,"Hz"],
    [5,"Mode",O[5]],[6,"Mix","l",0,100,"%"],[7,"Wave",O[6]],[8,"Phase","l",0,180,"deg"],
    [9,"Env. Modulation","l",-100,100],[10,"Attack","g",10,250,"ms"],[11,"Release","g",10,500,"ms"],
    [12,"Drive","l",0,100],[13,"4 Pole",O[1]],[14,"Side Chain",O[1]],],
  // ROTA
  "ROTA": [
    [1,"Lo Speed","g",0.1,4,"Hz"],[2,"Hi Speed","g",2,10,"Hz"],[3,"Accelerate","l",0,100],[4,"Distance","l",0,100],
    [5,"Balance","l",-100,100],[6,"Mix","l",0,100,"%"],[7,"Stop",O[1]],[8,"Slow",O[1]],],
  // PAN
  "PAN": [
    [1,"Speed","g",0.05,4,"Hz"],[2,"Phase","l",0,180,"deg"],[3,"Wave","l",-50,50],[4,"Depth","l",0,100],
    [5,"Env. Speed","l",0,100],[6,"Env. Depth","l",0,100],[7,"Attack","g",10,1000,"ms"],[8,"Hold","g",1,2000,"ms"],
    [9,"Release","g",10,1000,"ms"],],
  // D/RV
  "D/RV": [
    [1,"Time","l",1,3000,"ms"],[2,"Pattern",O[7]],[3,"Feed Hi Cut","g",1000,20000,"Hz"],[4,"Feedback","l",0,100],
    [5,"Cross Feed","l",0,100],[6,"Balance","l",-100,100],[7,"Pre Delay","l",0,200,"ms"],[8,"Decay","g",0.1,5,"s"],
    [9,"Size","l",2,100],[10,"Damping","g",1000,20000,"Hz"],[11,"Lo Cut","g",10,500,"Hz"],[12,"Mix","l",0,100,"%"],],
  // SUB
  "SUB": [
    [1,"Active",O[1]],[2,"Range",O[8]],[3,"Dry","l",0,100],[4,"Octave -1","l",0,100],[5,"Octave -2","l",0,100],
    [6,"Active",O[1]],[7,"Range",O[8]],[8,"Dry","l",0,100],[9,"Octave -1","l",0,100],[10,"Octave -2","l",0,100],],
  // D/CR
  "D/CR": [
    [1,"Time","l",1,3000,"ms"],[2,"Pattern",O[7]],[3,"Feed Hi Cut","g",1000,20000,"Hz"],[4,"Feedback","l",0,100],
    [5,"Cross Feed","l",0,100],[6,"Balance","l",-100,100],[7,"Speed","g",0.05,4,"Hz"],[8,"Depth","l",0,100],
    [9,"Delay","g",0.5,50,"ms"],[10,"Phase","l",0,180,"deg"],[11,"Wave","l",0,100],[12,"Mix","l",0,100,"%"],],
  // D/FL
  "D/FL": [
    [1,"Time","l",1,3000,"ms"],[2,"Pattern",O[7]],[3,"Feed Hi Cut","g",1000,20000,"Hz"],[4,"Feedback","l",0,100],
    [5,"Cross Feed","l",0,100],[6,"Balance","l",-100,100],[7,"Speed","g",0.05,4,"Hz"],[8,"Depth","l",0,100],
    [9,"Delay","g",0.5,20,"ms"],[10,"Phase","l",0,180,"deg"],[11,"Feed","l",-90,90],[12,"Mix","l",0,100,"%"],],
  // CR/R
  "CR/R": [
    [1,"Speed","g",0.05,4,"Hz"],[2,"Depth","l",0,100],[3,"Delay","g",0.5,50,"ms"],[4,"Phase","l",0,180,"deg"],
    [5,"Wave","l",0,100],[6,"Balance","l",-100,100],[7,"Pre Delay","l",0,200,"ms"],[8,"Decay","g",0.1,5,"s"],
    [9,"Size","l",2,100],[10,"Damping","g",1000,20000,"Hz"],[11,"Lo Cut","g",10,500,"Hz"],[12,"Mix","l",0,100,"%"],],
  // FL/R
  "FL/R": [
    [1,"Speed","g",0.05,4,"Hz"],[2,"Depth","l",0,100],[3,"Delay","g",0.5,20,"ms"],[4,"Phase","l",0,180,"deg"],
    [5,"Feed","l",-90,90],[6,"Balance","l",-100,100],[7,"Pre Delay","l",0,200,"ms"],[8,"Decay","g",0.1,5,"s"],
    [9,"Size","l",2,100],[10,"Damping","g",1000,20000,"Hz"],[11,"Lo Cut","g",10,500,"Hz"],[12,"Mix","l",0,100,"%"],],
  // MODD
  "MODD": [
    [1,"Time","l",1,3000,"ms"],[2,"Delay",O[9]],[3,"Feed","l",0,100],[4,"Lo Cut","g",10,500,"Hz"],
    [5,"Hi Cut","g",200,20000,"Hz"],[6,"Depth Rate","l",0,100],[7,"Rate","g",0.05,10,"Hz"],[8,"Setup",O[10]],
    [9,"Type",O[11]],[10,"Decay","l",1,10],[11,"Damping","g",1000,20000,"Hz"],[12,"Balance","l",-100,100],
    [13,"Mix","l",0,100,"%"],],
  // DES
  "DES": [
    [1,"Lo Band L","l",0,50],[2,"Hi Band L","l",0,50],[3,"Lo Band R","l",0,50],[4,"Hi Band R","l",0,50],
    [5,"Voice",O[12]],[6,"Mode",O[13]],],
  // DES2
  "DES2": [
    [1,"Lo Band A","l",0,50],[2,"Hi Band A","l",0,50],[3,"Lo Band B","l",0,50],[4,"Hi Band B","l",0,50],
    [5,"Voice A",O[12]],[6,"Voice B",O[12]],],
  // LIM
  "LIM": [
    [1,"Input Gain","l",0,18,"dB"],[2,"Out Gain","l",-18,18,"dB"],[3,"Squeeze","l",0,100],[4,"Knee","l",0,10],
    [5,"Attack","g",0.05,1,"ms"],[6,"Release","g",20,2000,"ms"],[7,"Stereo Link",O[1]],[8,"Auto Gain",O[1]],],
  // P1A
  "P1A": [
    [1,"Active",O[1]],[2,"Gain","l",-12,12,"dB"],[3,"Lo Boost","l",0,10],[4,"Lo Freq",O[14]],
    [5,"Mid Width","l",0,10],[6,"Mid Boost","l",0,10],[7,"Mid Freq",O[15]],[8,"Hi Attenuation","l",0,10],
    [9,"Hi Freq",O[16]],[10,"Transformer",O[1]],],
  // P1A2
  "P1A2": [
    [1,"Active A",O[1]],[2,"Gain A","l",-12,12,"dB"],[3,"Lo Boost A","l",0,10],[4,"Lo Freq A",O[14]],
    [5,"Mid Width A","l",0,10],[6,"Mid Boost A","l",0,10],[7,"Mid Freq A",O[15]],[8,"Hi Attenuation A","l",0,10],
    [9,"Hi Freq A",O[16]],[10,"Transformer A",O[1]],[11,"Active B",O[1]],[12,"Gain B","l",-12,12,"dB"],
    [13,"Lo Boost B","l",0,10],[14,"Lo Freq B",O[14]],[15,"Mid Width B","l",0,10],[16,"Mid Boost B","l",0,10],
    [17,"Mid Freq B",O[15]],[18,"Hi Attenuation B","l",0,10],[19,"Hi Freq B",O[16]],[20,"Transformer B",O[1]],],
  // PQ5
  "PQ5": [
    [1,"Active",O[1]],[2,"Gain","l",-12,12,"dB"],[3,"Lo Freq",O[17]],[4,"Lo Boost","l",0,10],[5,"Mid Freq",O[18]],
    [6,"Mid Boost","l",0,10],[7,"Hi Freq",O[19]],[8,"Hi Boost","l",0,10],[9,"Transformer",O[1]],],
  // PQ5S
  "PQ5S": [
    [1,"Active A",O[1]],[2,"Gain A","l",-12,12,"dB"],[3,"Lo Freq A",O[17]],[4,"Lo Boost A","l",0,10],
    [5,"Mid Freq A",O[18]],[6,"Mid Boost A","l",0,10],[7,"Hi Freq A",O[19]],[8,"Hi Boost A","l",0,10],
    [9,"Transformer A",O[1]],[10,"Active B",O[1]],[11,"Gain B","l",-12,12,"dB"],[12,"Lo Freq B",O[17]],
    [13,"Lo Boost B","l",0,10],[14,"Mid Freq B",O[18]],[15,"Mid Boost B","l",0,10],[16,"Hi Freq B",O[19]],
    [17,"Hi Boost B","l",0,10],[18,"Transformer B",O[1]],],
  // CMB
  "CMB": [
    [1,"Active",O[1]],[2,"Band Solo",O[20]],[3,"Mix","l",0,100,"%"],[4,"Attack","l",0,19],
    [5,"Release","g",20,3000,"ms"],[6,"Autorelease",O[1]],[7,"SBC speed","l",0,10],[8,"SBC ON",O[1]],
    [9,"Xover","l",-50,50],[10,"Xover Slope",O[21]],[11,"Ratio",O[22]],[12,"Threshold","l",-40,0,"dB"],
    [13,"Gain","l",-10,10,"dB"],[14,"Band 1 Threshold","l",-10,10,"dB"],[15,"Band 1 Gain","l",-10,10,"dB"],
    [16,"Band 1 Lock",O[23]],[17,"Band 2 Threshold","l",-10,10,"dB"],[18,"Band 2 Gain","l",-10,10,"dB"],
    [19,"Band 2 Lock",O[23]],[20,"Band 3 Threshold","l",-10,10,"dB"],[21,"Band 3 Gain","l",-10,10,"dB"],
    [22,"Band 3 Lock",O[23]],[23,"Band 4 Threshold","l",-10,10,"dB"],[24,"Band 4 Gain","l",-10,10,"dB"],
    [25,"Band 4 Lock",O[23]],[26,"Band 5 Threshold","l",-10,10,"dB"],[27,"Band 5 Gain","l",-10,10,"dB"],
    [28,"Band 5 Lock",O[23]],[29,"Meter Mode",O[24]],],
  // CMB2
  "CMB2": [
    [1,"Active A",O[1]],[2,"Band Solo A",O[20]],[3,"Mix A","l",0,100,"%"],[4,"Attack A","l",0,19],
    [5,"Release A","g",20,3000,"ms"],[6,"Autorelease A",O[1]],[7,"SBC speed A","l",0,10],[8,"SBC ON A",O[1]],
    [9,"Xover A","l",-50,50],[10,"Xover Slope A",O[21]],[11,"Ratio A",O[22]],[12,"Threshold A","l",-40,0,"dB"],
    [13,"Gain A","l",-10,10,"dB"],[14,"Band 1 Threshold A","l",-10,10,"dB"],[15,"Band 1 Gain A","l",-10,10,"dB"],
    [16,"Band 1 Lock A",O[23]],[17,"Band 2 Threshold A","l",-10,10,"dB"],[18,"Band 2 Gain A","l",-10,10,"dB"],
    [19,"Band 2 Lock A",O[23]],[20,"Band 3 Threshold A","l",-10,10,"dB"],[21,"Band 3 Gain A","l",-10,10,"dB"],
    [22,"Band 3 Lock A",O[23]],[23,"Band 4 Threshold A","l",-10,10,"dB"],[24,"Band 4 Gain A","l",-10,10,"dB"],
    [25,"Band 4 Lock A",O[23]],[26,"Band 5 Threshold A","l",-10,10,"dB"],[27,"Band 5 Gain A","l",-10,10,"dB"],
    [28,"Band 5 Lock A",O[23]],[29,"Meter Mode A",O[24]],[30,"Active B",O[1]],[31,"Band Solo B",O[20]],
    [32,"Mix B","l",0,100,"%"],[33,"Attack B","l",0,19],[34,"Release B","g",20,3000,"ms"],
    [35,"Autorelease B",O[1]],[36,"SBC speed B","l",0,10],[37,"SBC ON B",O[1]],[38,"Xover B","l",-50,50],
    [39,"Xover Slope B",O[21]],[40,"Ratio B",O[22]],[41,"Threshold B","l",-40,0,"dB"],
    [42,"Gain B","l",-10,10,"dB"],[43,"Band 1 Threshold B","l",-10,10,"dB"],[44,"Band 1 Gain B","l",-10,10,"dB"],
    [45,"Band 1 Lock B",O[23]],[46,"Band 2 Threshold B","l",-10,10,"dB"],[47,"Band 2 Gain B","l",-10,10,"dB"],
    [48,"Band 2 Lock B",O[23]],[49,"Band 3 Threshold B","l",-10,10,"dB"],[50,"Band 3 Gain B","l",-10,10,"dB"],
    [51,"Band 3 Lock B",O[23]],[52,"Band 4 Threshold B","l",-10,10,"dB"],[53,"Band 4 Gain B","l",-10,10,"dB"],
    [54,"Band 4 Lock B",O[23]],[55,"Band 5 Threshold B","l",-10,10,"dB"],[56,"Band 5 Gain B","l",-10,10,"dB"],
    [57,"Band 5 Lock B",O[23]],[58,"Meter Mode B",O[24]],],
  // FAC
  "FAC": [
    [1,"Active",O[1]],[2,"Input Gain","l",-20,20,"dB"],[3,"Threshold","l",0,10],[4,"Time","l",0,6,"ms"],
    [5,"Bias","l",0,100],[6,"Gain","l",-18,6,"dB"],[7,"Balance","l",-100,100],],
  // FAC2 FAC1M
  "FAC2 FAC1M": [
    [1,"Active",O[1]],[2,"Input Gain","l",-20,20,"dB"],[3,"Threshold","l",0,10],[4,"Time","l",0,6,"ms"],
    [5,"Bias","l",0,100],[6,"Gain","l",-18,6,"dB"],[7,"Balance","l",-100,100],[8,"Active",O[1]],
    [9,"Input Gain","l",-20,20,"dB"],[10,"Threshold","l",0,10],[11,"Time","l",0,6,"ms"],[12,"Bias","l",0,100],
    [13,"Gain","l",-18,6,"dB"],[14,"Balance","l",-100,100],],
  // LEC
  "LEC": [
    [1,"Active",O[1]],[2,"Gain","l",0,100],[3,"Peak","l",0,100],[4,"Mode",O[25]],[5,"Gain","l",-18,6,"dB"],],
  // LEC2
  "LEC2": [
    [1,"Active A",O[1]],[2,"Gain A","l",0,100],[3,"Peak A","l",0,100],[4,"Mode A",O[25]],
    [5,"Gain A","l",-18,6,"dB"],[6,"Active B",O[1]],[7,"Gain B","l",0,100],[8,"Peak B","l",0,100],
    [9,"Mode B",O[25]],[10,"Gain B","l",-18,6,"dB"],],
  // EDI
  "EDI": [
    [1,"Active",O[1]],[2,"Stereo Input",O[13]],[3,"Stereo Output",O[13]],[4,"ST Spread","l",-50,50],
    [5,"LMF Spread","l",-50,50],[6,"Balance","l",-50,50],[7,"Center Distance","l",-50,50,"cents"],
    [8,"Out Gain","l",-12,12,"dB"],],
  // ULC
  "ULC": [
    [1,"Active",O[1]],[2,"Input Gain","l",-48,0,"dB"],[3,"Out Gain","l",-48,0,"dB"],[4,"Attack","l",1,7],
    [5,"Release","l",1,7],[6,"Ratio",O[26]],],
  // ULC2
  "ULC2": [
    [1,"Active A",O[1]],[2,"Input Gain A","l",-48,0,"dB"],[3,"Out Gain A","l",-48,0,"dB"],[4,"Attack A","l",1,7],
    [5,"Release A","l",1,7],[6,"Ratio A",O[26]],[7,"Active B",O[1]],[8,"Input Gain B","l",-48,0,"dB"],
    [9,"Out Gain B","l",-48,0,"dB"],[10,"Attack B","l",1,7],[11,"Release B","l",1,7],[12,"Ratio B",O[26]],],
  // SON
  "SON": [
    [1,"Active A",O[1]],[2,"Lo Contour A","l",0,10],[3,"Process A","l",0,10],[4,"Out Gain A","l",-12,12,"dB"],
    [5,"Active B",O[1]],[6,"Lo Contour B","l",0,10],[7,"Process B","l",0,10],[8,"Out Gain B","l",-12,12,"dB"],],
  // ENH
  "ENH": [
    [1,"Out Gain","l",-12,12,"dB"],[2,"Speed","l",0,100],[3,"Bass Gain","l",0,100],[4,"Bass Freq","l",1,50],
    [5,"Mid Gain","l",0,100],[6,"Mid Freq","l",1,50],[7,"Hi Gain","l",0,100],[8,"Hi Freq","l",1,50],
    [9,"Solo",O[1]],],
  // ENH2
  "ENH2": [
    [1,"Out Gain A","l",-12,12,"dB"],[2,"Speed A","l",0,100],[3,"Bass Gain A","l",0,100],
    [4,"Bass Freq A","l",1,50],[5,"Mid Gain A","l",0,100],[6,"Mid Freq A","l",1,50],[7,"Hi Gain A","l",0,100],
    [8,"Hi Freq A","l",1,50],[9,"Solo A",O[1]],[10,"Out Gain B","l",-12,12,"dB"],[11,"Speed B","l",0,100],
    [12,"Bass Gain B","l",0,100],[13,"Bass Freq B","l",1,50],[14,"Mid Gain B","l",0,100],
    [15,"Mid Freq B","l",1,50],[16,"Hi Gain B","l",0,100],[17,"Hi Freq B","l",1,50],[18,"Solo B",O[1]],],
  // EXC
  "EXC": [
    [1,"Tune","g",1000,10000,"Hz"],[2,"Peak","l",0,100],[3,"Zero Fill","l",0,100],[4,"Timbre","l",-50,50],
    [5,"Harmonics","l",0,100],[6,"Mix","l",0,100,"%"],[7,"Solo",O[1]],],
  // EXC2
  "EXC2": [
    [1,"Tune A","g",1000,10000,"Hz"],[2,"Peak A","l",0,100],[3,"Zero Fill A","l",0,100],[4,"Timbre A","l",-50,50],
    [5,"Harmonics A","l",0,100],[6,"Mix A","l",0,100,"%"],[7,"Solo A",O[1]],[8,"Tune B","g",1000,10000,"Hz"],
    [9,"Peak B","l",0,100],[10,"Zero Fill B","l",0,100],[11,"Timbre B","l",-50,50],[12,"Harmonics B","l",0,100],
    [13,"Mix B","l",0,100,"%"],[14,"Solo B",O[1]],],
  // IMG
  "IMG": [
    [1,"Balance","l",-100,100],[2,"Mono Pan","l",-100,100],[3,"Stereo Pan","l",-100,100],
    [4,"Shv Gain","l",0,12,"dB"],[5,"Shv Freq","g",100,1000,"Hz"],[6,"Shv Q","g",1,10],
    [7,"Out Gain","l",-12,12,"dB"],],
  // AMP
  "AMP": [
    [1,"Preamp","l",0,10],[2,"Buzz","l",0,10],[3,"Punch","l",0,10],[4,"Crunch","l",0,10],[5,"Drive","l",0,10],
    [6,"Low","l",0,10],[7,"High","l",0,10],[8,"Level","l",0,10],[9,"Cabinet",O[1]],],
  // AMP2
  "AMP2": [
    [1,"Preamp A","l",0,10],[2,"Buzz A","l",0,10],[3,"Punch A","l",0,10],[4,"Crunch A","l",0,10],
    [5,"Drive A","l",0,10],[6,"Low A","l",0,10],[7,"High A","l",0,10],[8,"Level A","l",0,10],[9,"Cabinet A",O[1]],
    [10,"Preamp B","l",0,10],[11,"Buzz B","l",0,10],[12,"Punch B","l",0,10],[13,"Crunch B","l",0,10],
    [14,"Drive B","l",0,10],[15,"Low B","l",0,10],[16,"High B","l",0,10],[17,"Level B","l",0,10],
    [18,"Cabinet B",O[1]],],
  // DRV
  "DRV": [
    [1,"Drive","l",0,100],[2,"Even Ear","l",0,50],[3,"Odd Ear","l",0,50],[4,"Gain","l",-12,12,"dB"],
    [5,"Lo Cut","g",20,200,"Hz"],[6,"Hi Cut","g",4000,20000,"Hz"],[7,"Lo Gain","l",-12,12,"dB"],
    [8,"Lo Freq","g",50,400,"Hz"],[9,"Hi Gain","l",-12,12,"dB"],[10,"Hi Freq","g",1000,10000,"Hz"],],
  // DRV2
  "DRV2": [
    [1,"Drive A","l",0,100],[2,"Even Ear A","l",0,50],[3,"Odd Ear A","l",0,50],[4,"Gain A","l",-12,12,"dB"],
    [5,"Lo Cut A","g",20,200,"Hz"],[6,"Hi Cut A","g",4000,20000,"Hz"],[7,"Lo Gain A","l",-12,12,"dB"],
    [8,"Lo Freq A","g",50,400,"Hz"],[9,"Hi Gain A","l",-12,12,"dB"],[10,"Hi Freq A","g",1000,10000,"Hz"],
    [11,"Drive B","l",0,100],[12,"Even Ear B","l",0,50],[13,"Odd Ear B","l",0,50],[14,"Gain B","l",-12,12,"dB"],
    [15,"Lo Cut B","g",20,200,"Hz"],[16,"Hi Cut B","g",4000,20000,"Hz"],[17,"Lo Gain B","l",-12,12,"dB"],
    [18,"Lo Freq B","g",50,400,"Hz"],[19,"Hi Gain B","l",-12,12,"dB"],[20,"Hi Freq B","g",1000,10000,"Hz"],],
  // PIT
  "PIT": [
    [1,"Semitone","l",-12,12,"semitones"],[2,"Cent","l",-50,50,"cents"],[3,"Delay","g",1,100,"ms"],
    [4,"Lo Cut","g",10,500,"Hz"],[5,"Hi Cut","g",2000,20000,"Hz"],[6,"Mix","l",0,100,"%"],],
  // PIT2
  "PIT2": [
    [1,"Semitone A","l",-12,12,"semitones"],[2,"Cent A","l",-50,50,"cents"],[3,"Delay A","g",1,100,"ms"],
    [4,"Lo Cut A","g",10,500,"Hz"],[5,"Hi Cut A","g",2000,20000,"Hz"],[6,"Mix A","l",0,100,"%"],
    [7,"Semitone B","l",-12,12,"semitones"],[8,"Cent B","l",-50,50,"cents"],[9,"Delay B","g",1,100,"ms"],
    [10,"Lo Cut B","g",10,500,"Hz"],[11,"Hi Cut B","g",2000,20000,"Hz"],[12,"Mix B","l",0,100,"%"],],
  // WAVD
  "WAVD": [
    [1,"Attack A","l",-100,100],[2,"Sustain A","l",-100,100],[3,"Gain A","l",-24,24,"dB"],
    [4,"Attack B","l",-100,100],[5,"Sustain B","l",-100,100],[6,"Gain B","l",-24,24,"dB"],],
};
const PARS = {};
for (const key in TABLE) {
  const list = TABLE[key].map(r => (Array.isArray(r[2]) ? enm(r[0], r[1], r[2]) : (r[2] === "g" ? log : lin)(r[0], r[1], r[3], r[4], r[5])));
  for (const t of key.split(" ")) PARS[t] = list;
}
// 31 third-octave bands 20 Hz..20 kHz (reference 3.4: 31 bands over that range; ISO centres)
const GEQ_HZ = [20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
  2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000];
const GEQ_TYPES = { GEQ: 1, TEQ: 1, GEQ2: 2, TEQ2: 2 };   // value = sides (A, B)
const GENERIC_FIRST = 16;

// ------------------------------------------------------------ FX source (reference 3.1) and return strips
const SOURCES = ["INS"].concat(Array.from({ length: 16 }, (_, i) => "MIX" + (i + 1)), ["M/C"]);
const busName = n => C.S["/bus/" + C.pad(n) + "/config/name"] || "";
function sourceLabel(v) {
  if (!Number.isInteger(v)) return "…";
  if (v === 0) return "Insert";
  if (v === 17) return "M/C";
  if (v >= 1 && v <= 16) return "Bus " + v + (busName(v) ? " · " + busName(v) : "");
  return String(v);
}

const A = n => ({ type: "/fx/" + n + "/type", srcL: "/fx/" + n + "/source/l", srcR: "/fx/" + n + "/source/r",
  par: k => "/fx/" + n + "/par/" + C.pad(k) });

// ------------------------------------------------------------ view
let root = null, slot = 0, geqSide = 0, showAll = false;
const eng = () => C.role === "engineer";

function render() {
  C.dispose(root); root.innerHTML = "";
  const wrap = el("div", "fxwrap");
  root.appendChild(wrap);
  if (slot) editor(wrap, slot); else rack(wrap);
  C.applyEditable();
}

function rack(wrap) {
  const need = [];
  wrap.appendChild(el("div", "fxhint", "FX 1-4: send effects (reverb, delay…), returned on FX Ret. FX 5-8: insert effects. Tap a slot to edit it."));
  const grid = el("div", "fxrack");
  for (let n = 1; n <= 8; n++) {
    const a = A(n);
    need.push(a.type);
    if (n <= 4) need.push(a.srcL, a.srcR);
    grid.appendChild(card(n));
  }
  wrap.appendChild(grid);
  C.want(need);
}

function card(n) {
  const a = A(n), c = el("div", "fxcard" + (n > 4 ? " ins" : ""));
  const head = el("button", "fxhead");
  const num = el("span", "fxnum", "FX " + n), nm = el("span", "fxname", "…"), sh = el("span", "fxshort", "");
  head.append(num, nm, sh);
  C.own(head, C.bind(a.type, v => { const s = typeName(n, v); nm.textContent = typeLabel(s); sh.textContent = s || ""; }));
  head.onclick = () => { slot = n; geqSide = 0; showAll = false; render(); };
  c.appendChild(head);
  if (n <= 4) {
    const src = el("div", "fxsrc");
    const draw = () => {
      const l = C.S[a.srcL], r = C.S[a.srcR];
      src.textContent = "Source: " + (l === r ? sourceLabel(l) : sourceLabel(l) + " / " + sourceLabel(r));
    };
    C.own(src, C.bind(a.srcL, draw)); C.own(src, C.bind(a.srcR, draw));
    for (let b = 1; b <= 16; b++) C.own(src, C.bind("/bus/" + C.pad(b) + "/config/name", draw));
    draw();
    c.appendChild(src);
    // return strips FX Ret 2n-1 (L) and 2n (R)
    const rt = el("div", "fxret");
    for (const k of [2 * n - 1, 2 * n]) {
      const info = C.strip("fxrtn", k), col = el("div", "fxretcol");
      const lab = el("div", "fxretlab", info.fallback), db = el("div", "fxretdb");
      C.own(lab, C.bind(info.nameAddr, v => { lab.textContent = v || info.fallback; }));
      const body = el("div", "fxretbody");
      for (const [s, i] of info.meters) body.appendChild(C.meterBar(s, i));
      body.appendChild(C.fader(info.fader, db));
      col.append(lab, db, body, C.muteButton(info.on));
      C.own(col, C.bind(info.on, v => col.classList.toggle("off", !v)));
      rt.appendChild(col);
    }
    c.appendChild(rt);
  } else {
    c.appendChild(el("div", "fxsrc", "Insert effect: put it on a channel or bus insert at the desk."));
  }
  const open = el("button", "fxopen", "Edit FX " + n);
  open.onclick = head.onclick;
  c.appendChild(open);
  return c;
}

// a select whose new value only goes out after a hold (used for type and source)
function holdSelect(addr, options, label, holdText) {
  const box = el("div", "fxhs");
  box.appendChild(el("div", "fxlab", label));
  const now = el("div", "fxnow");
  const sel = el("select", "fxsel"); sel.dataset.a = addr; sel.setAttribute("aria-label", label);
  options.forEach(([v, t]) => { const o = el("option", "", t); o.value = v; sel.appendChild(o); });
  const hold = C.holdButton(holdText, () => {
    const v = +sel.value;
    if (C.set(addr, v)) hold.hidden = true;
  });
  hold.classList.add("fxhold"); hold.hidden = true;
  let cur;
  const sync = () => { hold.hidden = !Number.isInteger(cur) || +sel.value === cur; };
  C.own(box, C.bind(addr, v => {
    const pending = Number.isInteger(cur) && +sel.value !== cur;
    cur = v;
    const o = options.find(x => x[0] === v);
    now.textContent = "Now: " + (o ? o[1] : "…");
    if (!pending) sel.value = v;
    sync();
  }));
  sel.onchange = () => {
    if (!C.editable(addr)) { C.toast(C.whyNot()); if (Number.isInteger(cur)) sel.value = cur; return; }
    sync();
  };
  box.append(now, sel, hold);
  return box;
}

function editor(wrap, n) {
  const a = A(n);
  const bar = el("div", "fxbar");
  const back = el("button", "fxback", "‹ Rack");
  back.onclick = () => { slot = 0; render(); };
  const title = el("div", "fxtitle");
  C.own(title, C.bind(a.type, v => { title.textContent = "FX " + n + " · " + typeLabel(typeName(n, v)); }));
  if (!title.textContent) title.textContent = "FX " + n;
  const nav = el("div", "fxnav");
  for (let k = 1; k <= 8; k++) {
    const b = el("button", k === n ? "sel" : "", String(k));
    b.onclick = () => { slot = k; geqSide = 0; showAll = false; render(); };
    nav.appendChild(b);
  }
  bar.append(back, title, nav);
  wrap.appendChild(bar);

  const top = el("div", "fxtop");
  const types = typesOf(n).map((s, i) => [i, C.pad(i) + " " + typeLabel(s) + " (" + s + ")"]);
  top.appendChild(holdSelect(a.type, types, "Effect type", "Hold to change effect"));
  if (n <= 4) {
    const srcOpts = SOURCES.map((s, i) => [i, sourceLabel(i)]);
    top.appendChild(holdSelect(a.srcL, srcOpts, "Source L", "Hold to apply"));
    top.appendChild(holdSelect(a.srcR, srcOpts, "Source R", "Hold to apply"));
  }
  wrap.appendChild(top);

  const parBox = el("div", "fxpars");
  wrap.appendChild(parBox);
  let shown = null;
  const drawPars = v => {
    const s = typeName(n, v) || null;
    if (s === shown && parBox.firstChild) return;
    shown = s; C.dispose(parBox); parBox.innerHTML = "";
    if (s && GEQ_TYPES[s]) geq(parBox, n, GEQ_TYPES[s]);
    else if (s && PARS[s]) named(parBox, n, PARS[s]);
    else generic(parBox, n);
    C.applyEditable();
  };
  // owned by `top`, not parBox: redraws dispose parBox and would drop this bind
  C.own(top, C.bind(a.type, drawPars));
  if (!parBox.firstChild) drawPars(C.S[a.type]);
  C.want([a.type].concat(n <= 4 ? [a.srcL, a.srcR] : []));
  wrap.appendChild(library(n));
}

// ------------------------------------------------------------ FX library (reference 5.1; bridge {t:"libs"|"lib"})
// Wire slot 0..99, shown as 1..100 like the desk's /-libs list. The list is a read; load/save/delete need
// engineer + --allow-write and say so in plain words otherwise.
const LIB_MAX = 12;
const libNum = k => String(k + 1).padStart(3, "0");
function library(n) {
  const box = el("details", "fxlib");
  const sum = el("summary", "", "FX library (presets)");
  box.appendChild(sum);
  const body = el("div", "fxlibbody");
  box.appendChild(body);
  const msg = el("div", "fxhint");
  const list = el("div", "fxliblist");
  const acts = el("div", "fxlibacts");
  const save = el("div", "fxlibsave");
  body.append(msg, list, acts, save);

  let items = null, loading = false, pick = null, timer = null;
  const ok = () => {
    if (!C.editable(A(n).type)) { C.toast(C.whyNot()); return false; }
    return true;
  };
  const request = () => {
    if (!C.send({ t: "libs", kind: "fx" })) { loading = false; msg.textContent = "Not connected to webmix."; return; }
    loading = true; draw();
  };
  const later = (fn, ms) => { clearTimeout(timer); timer = setTimeout(fn, ms); };
  const nameOf = k => { const it = items && items.find(x => x.n === k); return it ? (it.name || "(no name)") : null; };

  function draw() {
    C.dispose(acts); C.dispose(save); list.innerHTML = ""; acts.innerHTML = ""; save.innerHTML = "";
    if (loading) { msg.textContent = "Reading the library…"; return; }
    if (!items) { msg.textContent = "Open to read the presets."; return; }
    msg.textContent = (items.length ? "Tap a preset to load or delete it." : "The library is empty.") +
      (C.canWrite ? "" : " Read-only: loading and saving need webmix started with --allow-write.");
    for (const it of items) {
      const b = el("button", "fxlibitem" + (it.n === pick ? " sel" : ""));
      b.append(el("span", "fxlibn", libNum(it.n)), el("span", "fxlibname", it.name || "(no name)"));
      b.onclick = () => { pick = pick === it.n ? null : it.n; draw(); };
      list.appendChild(b);
    }
    if (pick !== null && nameOf(pick) !== null) {
      const nm = nameOf(pick);
      const ld = C.holdButton("Hold to load \u201c" + nm + "\u201d into FX " + n + " (replaces this effect)", () => {
        if (ok() && C.send({ t: "lib", op: "load", kind: "fx", n: pick, target: "/fx/" + n })) C.toast("Loading " + nm + "…");
      }, { ms: 1500 });
      const del = C.holdButton("Hold to delete \u201c" + nm + "\u201d from the library", () => {
        if (ok() && C.send({ t: "lib", op: "delete", kind: "fx", n: pick })) { C.toast("Deleting " + nm + "…"); pick = null; }
      }, { ms: 1500 });
      ld.classList.add("fxhold"); del.classList.add("fxdel");
      acts.append(ld, del);
    }
    // save this slot to a library slot
    save.appendChild(el("div", "fxlab", "Save FX " + n + " as a preset"));
    const row = el("div", "fxlibrow");
    const slotSel = el("select", "fxsel"); slotSel.setAttribute("aria-label", "Library slot");
    let first = null;
    for (let k = 0; k < 100; k++) {
      const nm = nameOf(k);
      if (nm === null && first === null) first = k;
      const o = el("option", "", libNum(k) + " " + (nm === null ? "(empty)" : nm)); o.value = k; slotSel.appendChild(o);
    }
    slotSel.value = first === null ? 0 : first;
    const name = el("input", "fxlibin"); name.type = "text"; name.maxLength = LIB_MAX; name.placeholder = "Name (1-" + LIB_MAX + ")";
    name.setAttribute("aria-label", "Preset name"); name.autocomplete = "off";
    row.append(slotSel, name);
    const go = el("div", "fxlibgo");
    save.append(row, go);
    const doSave = () => {
      const t = +slotSel.value, nm = name.value.trim();
      if (!nm || nm.length > LIB_MAX || /[\x00-\x1f]/.test(nm)) { C.toast("Preset name is 1 to " + LIB_MAX + " characters."); return; }
      if (ok() && C.send({ t: "lib", op: "save", kind: "fx", n: t, name: nm, source: "/fx/" + n })) C.toast("Saving " + nm + "…");
    };
    const drawGo = () => {
      C.dispose(go); go.innerHTML = "";
      const t = +slotSel.value, cur = nameOf(t);
      let b;
      if (cur === null) { b = el("button", "fxlibbtn", "Save to " + libNum(t)); b.onclick = doSave; }
      else { b = C.holdButton("Hold to overwrite " + libNum(t) + " \u201c" + cur + "\u201d", doSave, { ms: 1500 }); b.classList.add("fxhold"); }
      go.appendChild(b);
    };
    slotSel.onchange = drawGo;
    drawGo();
  }

  const offs = [
    C.onMsg("libs", m => { if (m.kind !== "fx") return; loading = false; items = m.list || []; if (pick !== null && nameOf(pick) === null) pick = null; draw(); }),
    C.onMsg("lib", m => { if (m.kind === "fx" && m.ok) later(request, 900); }),
    C.onMsg("err", () => { if (loading) { loading = false; draw(); } }),
    C.onMsg("ws", m => { if (m.open && box.open) later(request, 600); else if (!m.open) { loading = false; draw(); } }),
  ];
  C.own(box, () => { offs.forEach(f => f()); clearTimeout(timer); });
  box.addEventListener("toggle", () => { if (box.open && !items && !loading) request(); });
  draw();
  return box;
}

function named(box, n, list) {
  const a = A(n), grid = el("div", "fxknobs");
  for (const p of list) {
    const addr = a.par(p.n);
    if (p.opts) {
      const cell = el("label", "fxenum");
      cell.appendChild(el("span", "kl", p.name));
      const sel = el("select", "fxsel"); sel.dataset.a = addr;
      p.opts.forEach((t, i) => { const o = el("option", "", t); o.value = i; sel.appendChild(o); });
      C.own(sel, C.bind(addr, v => { sel.value = Number.isInteger(v) ? v : ""; }));
      sel.onchange = () => { if (!C.set(addr, +sel.value)) sel.value = Number.isInteger(C.S[addr]) ? C.S[addr] : ""; };
      cell.appendChild(sel);
      grid.appendChild(cell);
    } else {
      grid.appendChild(C.knob(addr, { fmt: p.fmt, label: p.name }));
    }
  }
  box.appendChild(grid);
  C.want(list.map(p => a.par(p.n)));
}

function generic(box, n) {
  const a = A(n), grid = el("div", "fxknobs"), count = showAll ? 64 : GENERIC_FIRST, need = [];
  box.appendChild(el("div", "fxhint", "No parameter names for this effect yet: raw values 0..1. Check the sound after each change."));
  for (let k = 1; k <= count; k++) {
    need.push(a.par(k));
    grid.appendChild(C.knob(a.par(k), { label: "Par " + C.pad(k), fmt: v => v.toFixed(2) }));
  }
  box.appendChild(grid);
  if (!showAll) {
    const more = el("button", "fxmore", "Show Par 17-64");
    more.onclick = () => { showAll = true; C.dispose(box); box.innerHTML = ""; generic(box, n); C.applyEditable(); };
    box.appendChild(more);
  }
  C.want(need);
}

function geq(box, n, sides) {
  const a = A(n);
  if (sides === 2) {
    const sw = el("div", "fxnav fxside");
    ["A", "B"].forEach((t, i) => {
      const b = el("button", i === geqSide ? "sel" : "", "Side " + t);
      b.onclick = () => { geqSide = i; C.dispose(box); box.innerHTML = ""; geq(box, n, sides); C.applyEditable(); };
      sw.appendChild(b);
    });
    box.appendChild(sw);
  }
  const base = geqSide * 32, need = [];
  const bands = el("div", "geq");
  GEQ_HZ.forEach((hz, i) => {
    const addr = a.par(base + i + 1), col = el("div", "geqband");
    const db = el("div", "geqdb");
    C.own(db, C.bind(addr, v => { const d = C.linScale(+v || 0, -15, 15); db.textContent = (d > 0 ? "+" : "") + d.toFixed(1); }));
    const f = C.fader(addr);
    f.classList.add("geqf");
    col.append(db, f, el("div", "geqhz", C.fmtHz(hz).replace(" Hz", "")));
    bands.appendChild(col);
    need.push(addr);
  });
  box.appendChild(bands);
  const m = a.par(base + 32);
  const mrow = el("div", "fxknobs");
  mrow.appendChild(C.knob(m, { label: sides === 2 ? "Master " + "AB"[geqSide] : "Master", fmt: v => fmtUnit(C.linScale(v, -15, 15), "dB") }));
  box.appendChild(mrow);
  need.push(m);
  C.want(need);
}

C.registerTab({
  id: "fx", label: "FX", engineerOnly: true,
  mount(e) { root = e; root.classList.add("fxview"); if (!eng()) slot = 0; render(); },
  unmount() { root = null; },
});
