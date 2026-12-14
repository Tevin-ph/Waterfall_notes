// How many notes survive "notes -> written music" (musicxml.js buildScore)? Counts notes at each stage and matches them to the true notes.
// Run from falling-note-proto/:  node eval/score_loss.mjs            (needs _test/maestro/*.midi + *.tkw.json and _test/asap_json/*.json)
// Stages: truth -> detected (Transkun json) -> handed to buildScore -> noteheads in the MusicXML -> noteheads read back and matched to the true notes.
// A note "survives" when a notehead with the same pitch starts within `tol` of the true onset (one-to-one matching). Extra noteheads count against precision.
import fs from "node:fs"; import { buildScore } from "../musicxml.js"; import { estimateTempo } from "../tempo.js";

// ---- true notes from a .mid file (tempo map honoured; no dependencies) ----
export function readMidi(path) {
  const b = fs.readFileSync(path); let p = 0; const u32 = () => { const v = b.readUInt32BE(p); p += 4; return v; }, u16 = () => { const v = b.readUInt16BE(p); p += 2; return v; };
  if (b.toString("latin1", 0, 4) !== "MThd") throw new Error("not a midi file"); p = 4; u32(); u16(); const ntr = u16(), div = u16(); const tempos = [[0, 500000]], raw = [];
  for (let t = 0; t < ntr; t++) {
    p += 4; const len = u32(), end = p + len; let tick = 0, run = 0; const open = {};
    const vlq = () => { let v = 0, c; do { c = b[p++]; v = (v << 7) | (c & 0x7f); } while (c & 0x80); return v; };
    while (p < end) {
      tick += vlq(); let s = b[p]; if (s & 0x80) { run = s; p++; } else s = run;
      if (s === 0xff) { const type = b[p++], l = vlq(); if (type === 0x51) tempos.push([tick, b.readUIntBE(p, 3)]); p += l; }
      else if (s === 0xf0 || s === 0xf7) { p += vlq(); }
      else { const hi = s & 0xf0, d1 = b[p++], d2 = (hi === 0xc0 || hi === 0xd0) ? 0 : b[p++];
        if (hi === 0x90 && d2 > 0) { (open[d1] = open[d1] || []).push([tick, d2]); }
        else if (hi === 0x80 || (hi === 0x90 && d2 === 0)) { const o = (open[d1] || []).shift(); if (o) raw.push({ m: d1, on: o[0], off: tick, v: o[1] }); } }
    }
    p = end;
  }
  tempos.sort((a, b) => a[0] - b[0]); const sec = tick => { let s = 0, lt = 0, us = 500000; for (const [tt, u] of tempos) { if (tt > tick) break; s += (tt - lt) / div * us / 1e6; lt = tt; us = u; } return s + (tick - lt) / div * us / 1e6; };
  return raw.map(n => ({ m: n.m, t: sec(n.on), d: sec(n.off) - sec(n.on), v: n.v / 127 })).sort((a, b) => a.t - b.t || a.m - b.m);
}

// ---- noteheads back out of the MusicXML text (what a reader/OSMD would draw) ----
const STEP = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
export function readXml(xml, score, bpm) {
  const out = [], beatSec = 60 / bpm, bar = score.beats * 8; let measureNo = 0;
  for (const mm of xml.matchAll(/<measure number="\d+">([\s\S]*?)<\/measure>/g)) {
    const base = measureNo++ * bar; let pos = base, lastOn = base;
    for (const tok of mm[1].matchAll(/<note>([\s\S]*?)<\/note>|<backup><duration>(\d+)<\/duration><\/backup>/g)) {
      if (tok[2]) { pos -= +tok[2]; continue; }
      const x = tok[1], dur = +/<duration>(\d+)<\/duration>/.exec(x)[1], chord = x.includes("<chord/>"), on = chord ? lastOn : pos;
      if (!chord) lastOn = on;
      if (!x.includes("<rest") && x.includes("<pitch>")) {
        const step = /<step>(\w)/.exec(x)[1], alter = /<alter>(-?\d)/.exec(x), oct = +/<octave>(\d)/.exec(x)[1], staff = +/<staff>(\d)/.exec(x)[1];
        out.push({ m: 12 * (oct + 1) + STEP[step] + (alter ? +alter[1] : 0), cell: on, tieStop: x.includes('<tie type="stop"/>'), staff, t: score.origin + on * beatSec / 8 });
      }
      if (!chord) pos += dur;
    }
  }
  return out;
}

// one-to-one matching on pitch + onset within tol seconds (greedy by time; both lists sorted by t)
export function match(truth, got, tol) {
  const byM = new Map(); got.forEach((g, i) => { if (!byM.has(g.m)) byM.set(g.m, []); byM.get(g.m).push(i); });
  const used = new Uint8Array(got.length); let hit = 0;
  for (const t of truth) {
    const cand = byM.get(t.m) || []; let best = -1, bd = tol + 1e-9;
    for (const i of cand) { if (used[i]) continue; const d = Math.abs(got[i].t - t.t); if (d <= bd) { bd = d; best = i; } }
    if (best >= 0) { used[best] = 1; hit++; }
  }
  return { hit, truth: truth.length, got: got.length, recall: hit / truth.length, precision: hit / Math.max(1, got.length) };
}

function runOne(name, truth, input, bpm, off, label) {
  const sc = buildScore(input, { bpm, off, beats: 4, title: name, ...(process.env.PUSHMAX != null ? { pushMax: +process.env.PUSHMAX } : {}) }); if (!sc) return null;
  const heads = readXml(sc.xml(), sc, sc.bpm), starts = heads.filter(h => !h.tieStop);
  const sixteenth = 60 / bpm / 4;
  const r = { name, label, bpm: Math.round(bpm * 10) / 10, writtenAt: Math.round(sc.bpm * 10) / 10, bars: sc.measures, truth: truth.length, input: input.length, xmlHeads: heads.length, xmlStarts: starts.length,
    endToEnd: match(truth, starts, sixteenth), vsInput: match(input, starts, sixteenth), pitchOnly: null };
  const pc = (a, k) => { const c = new Map(); a.forEach(n => c.set(n[k], (c.get(n[k]) || 0) + 1)); return c; };
  const tm = pc(truth, "m"), sm = pc(starts, "m"); let ph = 0; for (const [m, c] of tm) ph += Math.min(c, sm.get(m) || 0); r.pitchOnly = ph / truth.length;
  return r;
}

const pct = x => (100 * x).toFixed(1).padStart(5) + "%";
function configs(input) {
  const est = estimateTempo(input), first = Math.min(...input.map(n => n.t)), cfg = [];
  if (est && est.fit >= 0.2) cfg.push(["page: estimated tempo (fit " + est.fit + ")", est.bpm, est.off]);
  else cfg.push(["page: default 100 BPM (estimate fit " + (est ? est.fit : "n/a") + ")", 100, first]);
  if (est) { cfg.push(["estimate x0.5", est.bpm / 2, est.off]); cfg.push(["estimate x2", est.bpm * 2, est.off]); }
  cfg.push(["forced 100 BPM", 100, first]);
  return cfg;
}

if (process.argv[1] && process.argv[1].endsWith("score_loss.mjs")) {
  const rows = [], dirM = "_test/maestro/", dirA = "_test/asap_json/";
  const inputs = [];
  for (const n of ["schubert", "debussy", "scarlatti"]) {
    if (!fs.existsSync(dirM + n + ".midi") || !fs.existsSync(dirM + n + ".tkw.json")) continue;
    const truth = readMidi(dirM + n + ".midi"), det = JSON.parse(fs.readFileSync(dirM + n + ".tkw.json", "utf8")).notes.slice().sort((a, b) => a.t - b.t);
    inputs.push({ name: "maestro/" + n + " (Transkun notes)", truth, input: det, detected: match(truth, det, 0.05) });
    inputs.push({ name: "maestro/" + n + " (TRUE midi notes)", truth, input: truth, detected: match(truth, truth, 0.05) });
  }
  for (const n of (process.argv[2] || "Schumann__Kreisleriana__4,Mozart__Piano_Sonatas__12-2,Bach__Fugue__bwv_846").split(",")) {
    if (!fs.existsSync(dirA + n + ".json")) continue;
    const t = JSON.parse(fs.readFileSync(dirA + n + ".json", "utf8")); inputs.push({ name: "asap/" + n, truth: t, input: t, detected: match(t, t, 0.05) });
  }
  const bpmTrue = fs.existsSync("_test/asap_tempo.json") ? JSON.parse(fs.readFileSync("_test/asap_tempo.json", "utf8")) : {};
  for (const I of inputs) {
    console.log("\n== " + I.name + ": truth " + I.truth.length + " notes, handed to buildScore " + I.input.length + " (detector vs truth: recall " + pct(I.detected.recall) + ", precision " + pct(I.detected.precision) + ")");
    const cf = configs(I.input); const key = I.name.startsWith("asap/") ? I.name.slice(5) + ".json" : null;
    if (key && bpmTrue[key]) cf.unshift(["score's true tempo", bpmTrue[key], 0]);
    for (const [label, bpm, off] of cf) {
      const r = runOne(I.name, I.truth, I.input, bpm, off, label); if (!r) continue; rows.push(r);
      console.log("  " + label.padEnd(44) + String(r.bpm).padStart(6) + " BPM" + (r.writtenAt !== r.bpm ? " ->" + String(r.writtenAt).padStart(6) : "         ") + "  bars " + String(r.bars).padStart(4) + "  heads " + String(r.xmlStarts).padStart(5) + "  end-to-end recall " + pct(r.endToEnd.recall) + " precision " + pct(r.endToEnd.precision) + "  pitch-only recall " + pct(r.pitchOnly) + "  (vs input: recall " + pct(r.vsInput.recall) + ")");
    }
  }
  fs.writeFileSync("_test/score_loss_" + (process.env.TAG || "run") + ".json", JSON.stringify(rows, null, 1));
}
