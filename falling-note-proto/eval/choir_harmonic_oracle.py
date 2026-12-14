"""How far could a pitch-guided method go? Splits the CSD one-singer-per-part quartet mixes with harmonic masks built from each singer's TRUE pitch (the dataset's .f0 files),
no training involved. This is an upper bound for "find each voice's pitch, then keep only its harmonics"; a real system would have to estimate those pitches first.

usage: python choir_harmonic_oracle.py [--sigma 0.012] [--floor 0.1] [--harmonics 20]
Needs the cached mixes from `choir_eval.py run csd` (the true parts are stored with them).
"""
import argparse
import glob
import os
import sys

import numpy as np
from scipy.signal import istft, stft

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import choir_metrics as M  # noqa: E402

DATA = os.path.join(os.path.expanduser("~"), ".waterfall-notes", "choir-data")
CSD = os.path.join(DATA, "csd", "x", "ChoralSingingDataset")
RATE = 24000
NFFT, HOP = 4096, 512


def read_f0(code, part, k):
    a = np.loadtxt(os.path.join(CSD, "CSD_%s_%s_%d.f0" % (code, part, k)))
    return a[:, 0], a[:, 1]


def masks(code, k, n_frames, times, sigma, harmonics):
    """one soft mask per part: Gaussians at the harmonics of that singer's true pitch."""
    freqs = np.fft.rfftfreq(NFFT, 1 / RATE)
    out = {}
    for p in M.PARTS:
        t, f = read_f0(code, p, k)
        f0 = np.interp(times + 10.0, t, f)                     # the test excerpt starts 10 s into the recording
        f0[np.interp(times + 10.0, t, (f > 0).astype(float)) < 0.99] = 0
        m = np.zeros((len(freqs), n_frames), np.float32)
        for h in range(1, harmonics + 1):
            c = h * f0[None, :]
            s = h * f0[None, :] * sigma + 8.0
            m += np.where(c > 0, np.exp(-0.5 * ((freqs[:, None] - c) / s) ** 2), 0).astype(np.float32)
        out[p] = np.minimum(m, 1.0)
    return out


def split(mix, mk, floor):
    f, t, X = stft(mix, RATE, nperseg=NFFT, noverlap=NFFT - HOP)
    den = sum(mk.values()) + floor
    est = {}
    for p in M.PARTS:
        _, y = istft(X * (mk[p] / den), RATE, nperseg=NFFT, noverlap=NFFT - HOP)
        est[p] = y[: len(mix)].astype(np.float32)
    return est, t


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sigma", type=float, default=0.012)
    ap.add_argument("--floor", type=float, default=0.1)
    ap.add_argument("--harmonics", type=int, default=20)
    a = ap.parse_args()
    rows = []
    for f in sorted(glob.glob(os.path.join(DATA, "cache", "csd_*_quartet_*.npz"))):
        name = os.path.basename(f)[4:-4]
        code, k = name.split("_")[0], int(name.split("_")[-1])
        d = np.load(f)
        mix = d["mix"]
        refs = {p: d["ref_" + p] for p in M.PARTS}
        _, _, X = stft(mix[:NFFT * 2], RATE, nperseg=NFFT, noverlap=NFFT - HOP)
        n_frames = 1 + (len(mix) + NFFT - HOP) // HOP
        times = np.arange(n_frames) * HOP / RATE - NFFT / 2 / RATE
        mk = masks(code, k, n_frames + 4, np.arange(n_frames + 4) * HOP / RATE - NFFT / 2 / RATE, a.sigma, a.harmonics)
        f_, t_, Xf = stft(mix, RATE, nperseg=NFFT, noverlap=NFFT - HOP)
        mk = {p: v[:, :Xf.shape[1]] for p, v in mk.items()}
        est, _ = split(mix, mk, a.floor)
        sdr = M.bss_sdr(refs, est)
        si = {p: M.si_sdr(refs[p], est[p]) for p in M.PARTS}
        rows.append((name, sdr, si))
        print(name, "SDR", {p: round(sdr[p], 1) for p in M.PARTS}, "SI-SDR", {p: round(si[p], 1) for p in M.PARTS}, flush=True)
    print("mean SDR   ", {p: round(float(np.mean([r[1][p] for r in rows])), 1) for p in M.PARTS})
    print("mean SI-SDR", {p: round(float(np.mean([r[2][p] for r in rows])), 1) for p in M.PARTS})
