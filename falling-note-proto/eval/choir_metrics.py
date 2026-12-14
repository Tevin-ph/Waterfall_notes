"""Scores a choir separation against the true parts. Metrics and the pass bar were fixed before any result was looked at (see PLAN in README: "Split choir").

refs: dict part -> 1-D float array (the true part, e.g. the sum of its singers), same length and rate as ests
ests: dict part -> 1-D float array (what the splitter gave for that part)
Parts are "soprano", "alto", "tenor", "bass".

  sdr         mir_eval bss_eval SDR (allows a 512-tap filter, the usual "SDR" in the papers)
  si_sdr      scale-invariant SDR, strict: no filter allowance
  sdr_mix     SDR when the mix itself is used as the estimate of that part; sdri = sdr - sdr_mix (what the splitter added)
  leak        4x4: row = output track, column = true voice, share of that track's energy that comes from that voice (least-squares fit)
  rpa         raw pitch accuracy of the output vs the true voice's pitch (within 50 cents, on frames where the true voice sings)
  swap        share of frames where the output's pitch is a neighbouring voice's, not its own (frames where both are voiced; octave-equivalent matches ignored)
"""
import numpy as np

PARTS = ["soprano", "alto", "tenor", "bass"]
FMIN = {"soprano": 200.0, "alto": 140.0, "tenor": 90.0, "bass": 60.0}
FMAX = {"soprano": 1200.0, "alto": 800.0, "tenor": 600.0, "bass": 400.0}

# pass bar for "useful for practice" (fixed in advance): every part, not the average
BAR = {"sdr_min": 6.0, "rpa_min": 0.85, "swap_max": 0.05}


def si_sdr(ref, est):
    ref, est = ref - ref.mean(), est - est.mean()
    a = np.dot(est, ref) / (np.dot(ref, ref) + 1e-12)
    t = a * ref
    return float(10 * np.log10((np.sum(t ** 2) + 1e-12) / (np.sum((est - t) ** 2) + 1e-12)))


def bss_sdr(refs, ests):
    """mir_eval SDR for each part (one call with all parts, as the benchmark does)."""
    import mir_eval
    R = np.stack([refs[p] for p in PARTS])
    E = np.stack([ests[p] for p in PARTS])
    sdr, _, _, _ = mir_eval.separation.bss_eval_sources(R, E, compute_permutation=False)
    return dict(zip(PARTS, [float(v) for v in sdr]))


def leakage(refs, ests):
    R = np.stack([refs[p] for p in PARTS], axis=1)           # (n, 4)
    out = np.zeros((4, 4))
    for j, p in enumerate(PARTS):
        a, *_ = np.linalg.lstsq(R, ests[p], rcond=None)
        e = (a ** 2) * np.sum(R ** 2, axis=0)
        out[j] = e / (e.sum() + 1e-12)
    return out


def f0_track(x, sr, part=None, hop=512):
    """pYIN pitch (Hz, nan where unvoiced). The range is that of the voice type when given."""
    import librosa
    f0, voiced, _ = librosa.pyin(np.asarray(x, dtype=np.float32), fmin=FMIN.get(part, 60.0), fmax=FMAX.get(part, 1200.0), sr=sr, frame_length=2048, hop_length=hop)
    f0 = np.where(voiced, f0, np.nan)
    return f0


def pitch_scores(ref_f0, est_f0):
    """ref_f0, est_f0: dict part -> f0 arrays (same hop). Returns {part: {"rpa", "swap"}}."""
    cents = lambda a, b: 1200 * np.abs(np.log2(a / b))
    res = {}
    n = min(len(v) for v in list(ref_f0.values()) + list(est_f0.values()))
    for p in PARTS:
        r, e = ref_f0[p][:n], est_f0[p][:n]
        rv = ~np.isnan(r)
        ok = rv & ~np.isnan(e)
        hit = np.zeros(n, bool)
        hit[ok] = cents(r[ok], e[ok]) < 50
        rpa = float(hit[rv].sum() / max(rv.sum(), 1))
        swapped = tot = 0
        for i in np.where(ok)[0]:
            own = cents(r[i], e[i])
            others = [cents(ref_f0[q][:n][i], e[i]) for q in PARTS if q != p and not np.isnan(ref_f0[q][:n][i])]
            others = [o for o in others if o < 50]              # est is on another voice's pitch (and not its own octave)
            tot += 1
            if others and own >= 50:
                swapped += 1
        res[p] = {"rpa": rpa, "swap": swapped / max(tot, 1)}
    return res


def verdict(sdr, rpa, swap):
    """Does every part pass the bar? Returns (bool, [reasons])."""
    why = []
    for p in PARTS:
        if sdr[p] < BAR["sdr_min"]:
            why.append("%s SDR %.1f < %.1f" % (p, sdr[p], BAR["sdr_min"]))
        if rpa[p] < BAR["rpa_min"]:
            why.append("%s pitch accuracy %.0f%% < %.0f%%" % (p, 100 * rpa[p], 100 * BAR["rpa_min"]))
        if swap[p] > BAR["swap_max"]:
            why.append("%s swapped %.1f%% > %.0f%%" % (p, 100 * swap[p], 100 * BAR["swap_max"]))
    return (not why), why
