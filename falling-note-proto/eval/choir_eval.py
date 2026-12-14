"""Tests the SATB splitter (SepACap) on real choir recordings with a known answer. Run from the repo with the split environment's Python:

  python falling-note-proto/eval/choir_eval.py run   csd|cantoria [--seconds 60]     # builds the test mixes, runs the model, caches its raw 7 outputs
  python falling-note-proto/eval/choir_eval.py score csd|cantoria [--variant NAME]    # turns the cached outputs into S/A/T/B and scores them (choir_metrics.py)

Data (not in the repo, CC BY-NC 4.0, from Zenodo): ~/.waterfall-notes/choir-data/{csd,cantoria}/x
  csd       Choral Singing Dataset (Cuesta et al. 2018): 3 songs, 16 singers (4 per part), each recorded alone. Test items are built here:
            "quartet_k" = singer k of every part (one singer per part), "choir" = all 16 (4 singers per part, the section is the sum of its 4 singers).
            Every singer is scaled to the same loudness first; singers were recorded one at a time, so there is no bleed between them (easier than a real room).
  cantoria  Cantoria (Cuesta 2022): 11 songs by a professional SATB quartet, each singer on their own track, plus the quartet mix ("mix") and the mix with the organ ("organ").
Each item is cut to `--seconds` (default 60, starting 10 s in, or the whole file if shorter) and scored at 24 kHz mono.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import choir_metrics as M          # noqa: E402

DATA = os.path.join(os.path.expanduser("~"), ".waterfall-notes", "choir-data")
CACHE = os.path.join(DATA, "cache")
RATE = 24000
PARTS = M.PARTS
CSD_SONGS = {"ER": "El Rossinyol", "LI": "Locus Iste", "ND": "Nino Dios"}


def load24(path, start, seconds):
    from scipy.signal import resample_poly
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(1)
    a, b = int(start * sr), int((start + seconds) * sr) if seconds else len(x)
    x = x[a:b]
    g = np.gcd(RATE, sr)
    return resample_poly(x, RATE // g, sr // g).astype(np.float32)


def rms(x):
    return float(np.sqrt(np.mean(x ** 2)) + 1e-9)


def csd_items(seconds):
    base = os.path.join(DATA, "csd", "x", "ChoralSingingDataset")
    items = []
    for code in CSD_SONGS:
        singers = {p: [load24(os.path.join(base, "CSD_%s_%s_%d.wav" % (code, p, k)), 10, seconds) for k in range(1, 5)] for p in PARTS}
        n = min(len(v) for p in PARTS for v in singers[p])
        singers = {p: [v[:n] / rms(v[:n]) for v in singers[p]] for p in PARTS}          # same loudness for every singer
        combos = {"quartet_1": [0], "quartet_3": [2], "choir": [0, 1, 2, 3]}
        for name, ks in combos.items():
            refs = {p: sum(singers[p][k] for k in ks) for p in PARTS}
            mix = sum(refs.values())
            g = 0.9 / max(np.abs(mix).max(), 1e-6)
            items.append(("csd_%s_%s" % (code, name), mix * g, {p: v * g for p, v in refs.items()}, {p: [s * g for s in (singers[p][k] for k in ks)] for p in PARTS}))
    return items


def cantoria_items(seconds):
    base = os.path.join(DATA, "cantoria", "x", "Audio")
    items = []
    for f in sorted(glob.glob(os.path.join(base, "Cantoria_*_Mix.wav"))):
        song = os.path.basename(f)[len("Cantoria_"):-len("_Mix.wav")]
        refs = {p: load24(os.path.join(base, "Cantoria_%s_%s.wav" % (song, k)), 10 if seconds else 0, seconds) for p, k in zip(PARTS, "STAB")}
        for kind, suffix in (("mix", "Mix"), ("organ", "MixOrgan")):
            mix = load24(os.path.join(base, "Cantoria_%s_%s.wav" % (song, suffix)), 10 if seconds else 0, seconds)
            n = min(len(mix), *[len(v) for v in refs.values()])
            items.append(("cantoria_%s_%s" % (song, kind), mix[:n], {p: v[:n] for p, v in refs.items()}, {p: [v[:n]] for p, v in refs.items()}))
    return items


KINDS = None          # --kinds mix|organ limits the Cantoria items to the quartet mix or the mix with organ


def get_items(ds, seconds):
    items = csd_items(seconds) if ds == "csd" else cantoria_items(seconds)
    return [it for it in items if not KINDS or it[0].endswith("_" + KINDS) or ds == "csd"]


def cmd_run(ds, seconds, device, hop):
    import choir_sepacap as cs
    import torch
    os.makedirs(CACHE, exist_ok=True)
    model = cs.load(device)
    items = get_items(ds, seconds)
    for i, (name, mix, refs, singers) in enumerate(items):
        out = os.path.join(CACHE, name + ".npz")
        if os.path.exists(out):
            print("cached", name, flush=True)
            continue
        import time
        t = time.time()
        raw = cs.separate(model, mix.astype(np.float32), device, hop=hop)
        np.savez_compressed(out, raw=raw.astype(np.float16), mix=mix.astype(np.float32), **{"ref_" + p: refs[p].astype(np.float32) for p in PARTS})
        print("%d/%d %s %.0f s of audio in %.0f s" % (i + 1, len(items), name, len(mix) / RATE, time.time() - t), flush=True)
        if device == "cuda":
            torch.cuda.empty_cache()


VARIANTS = {
    # name: how the 7 model slots (alto, bass, finger_snap, lead_vocal, soprano, tenor, vocal_percussion) become S/A/T/B
    "plain": {"soprano": ["soprano"], "alto": ["alto"], "tenor": ["tenor"], "bass": ["bass"]},
    "lead_into_soprano": {"soprano": ["soprano", "lead_vocal"], "alto": ["alto"], "tenor": ["tenor"], "bass": ["bass"]},
}
SLOTS = ["alto", "bass", "finger_snap", "lead_vocal", "soprano", "tenor", "vocal_percussion"]


def cmd_slots(ds):
    """Which model slot holds which true voice: share of each slot's energy explained by each true part (least squares). Checks the slot order."""
    for f in sorted(glob.glob(os.path.join(CACHE, "%s_*.npz" % ds)))[:4]:
        d = np.load(f)
        R = np.stack([d["ref_" + p] for p in PARTS], axis=1).astype(np.float64)
        raw = d["raw"].astype(np.float64)
        print(os.path.basename(f))
        print("  slot               " + "  ".join("%7s" % p[:7] for p in PARTS) + "   slot energy vs mix")
        for j, s in enumerate(SLOTS):
            a, *_ = np.linalg.lstsq(R, raw[j], rcond=None)
            e = a ** 2 * np.sum(R ** 2, axis=0)
            print("  %-18s " % s + "  ".join("%7.2f" % v for v in e / (e.sum() + 1e-12)) + "   %6.1f dB" % (10 * np.log10(np.sum(raw[j] ** 2) / np.sum(d["mix"].astype(np.float64) ** 2) + 1e-12)))


def f0_cached(name, tag, x, part):
    os.makedirs(os.path.join(CACHE, "f0"), exist_ok=True)
    p = os.path.join(CACHE, "f0", "%s__%s.npy" % (name, tag))
    if os.path.exists(p):
        return np.load(p)
    f = M.f0_track(x, RATE, part)
    np.save(p, f)
    return f


def ref_pitch(name, part, singers):
    """True pitch of a part: pYIN of the single singer, or for a section of several singers the median over the singers that are voiced (at least 2)."""
    tr = [f0_cached(name, "ref_%s_%d" % (part, k), s, part) for k, s in enumerate(singers)]
    if len(tr) == 1:
        return tr[0]
    n = min(len(t) for t in tr)
    A = np.stack([t[:n] for t in tr])
    with np.errstate(all="ignore"):
        med = np.nanmedian(A, axis=0)
    med[(~np.isnan(A)).sum(0) < 2] = np.nan
    return med


def cmd_score(ds, variant, pitch=True, seconds=None):
    items = {n: (mix, refs, singers) for n, mix, refs, singers in get_items(ds, seconds)} if pitch else {}
    rows = []
    for f in sorted(glob.glob(os.path.join(CACHE, "%s_*.npz" % ds))):
        name = os.path.basename(f)[:-4]
        d = np.load(f)
        raw = d["raw"].astype(np.float32)
        refs = {p: d["ref_" + p] for p in PARTS}
        mix = d["mix"]
        ests = {p: sum(raw[SLOTS.index(s)] for s in VARIANTS[variant][p]) for p in PARTS}
        sdr = M.bss_sdr(refs, ests)
        sdr_mix = M.bss_sdr(refs, {p: mix for p in PARTS})
        si = {p: M.si_sdr(refs[p], ests[p]) for p in PARTS}
        row = {"item": name, "sdr": sdr, "sdr_mix": sdr_mix, "si_sdr": si, "leak": M.leakage(refs, ests).round(3).tolist()}
        if pitch and name in items:
            singers = items[name][2]
            rf = {p: ref_pitch(name, p, singers[p]) for p in PARTS}
            ef = {p: M.f0_track(ests[p], RATE, p) for p in PARTS}
            ps = M.pitch_scores(rf, ef)
            row["rpa"] = {p: ps[p]["rpa"] for p in PARTS}
            row["swap"] = {p: ps[p]["swap"] for p in PARTS}
        rows.append(row)
        print(name, "SDR", {p: round(sdr[p], 1) for p in PARTS}, "(mix as estimate: %s)" % {p: round(sdr_mix[p], 1) for p in PARTS},
              "RPA %s" % {p: round(row["rpa"][p], 2) for p in PARTS} if "rpa" in row else "", flush=True)
    out = os.path.join(CACHE, "score_%s_%s.json" % (ds, variant))
    with open(out, "w") as fh:
        json.dump(rows, fh)
    summarise(rows)


def summarise(rows):
    def mean(key, p, group):
        v = [r[key][p] for r in rows if group(r["item"]) and key in r]
        return float(np.mean(v)) if v else float("nan")
    groups = {"all": lambda n: True, "one singer per part": lambda n: "quartet" in n or n.endswith("_mix"),
              "choir (4 per part)": lambda n: n.endswith("choir"), "with organ": lambda n: n.endswith("_organ")}
    print("\nmean over items (dB for SDR; share for pitch):")
    print("%-24s %s" % ("group", "  ".join("%-30s" % p for p in PARTS)))
    for g, fn in groups.items():
        sel = [r for r in rows if fn(r["item"])]
        if not sel:
            continue
        cells = []
        for p in PARTS:
            sdr = np.mean([r["sdr"][p] for r in sel]); sdri = np.mean([r["sdr"][p] - r["sdr_mix"][p] for r in sel])
            rpa = np.mean([r["rpa"][p] for r in sel if "rpa" in r]) if any("rpa" in r for r in sel) else float("nan")
            sw = np.mean([r["swap"][p] for r in sel if "swap" in r]) if any("swap" in r for r in sel) else float("nan")
            cells.append("%5.1f (+%4.1f) rpa %3.0f%% sw %2.0f%%" % (sdr, sdri, 100 * rpa, 100 * sw))
        print("%-24s %s   n=%d" % (g, "  ".join("%-30s" % c for c in cells), len(sel)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "slots", "score"])
    ap.add_argument("dataset", choices=["csd", "cantoria"])
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--variant", default="plain", choices=sorted(VARIANTS))
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--hop", type=int, default=48000)
    ap.add_argument("--no-pitch", action="store_true")
    ap.add_argument("--kinds", choices=["mix", "organ"], help="Cantoria only: the quartet mix, or the mix with the organ")
    a = ap.parse_args()
    KINDS = a.kinds
    if a.cmd == "run":
        cmd_run(a.dataset, a.seconds, a.device, a.hop)
    elif a.cmd == "slots":
        cmd_slots(a.dataset)
    else:
        cmd_score(a.dataset, a.variant, pitch=not a.no_pitch, seconds=a.seconds)
