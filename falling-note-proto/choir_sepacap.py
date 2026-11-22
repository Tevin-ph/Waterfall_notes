"""SATB separation with SepACap (ETH Zurich, arXiv 2509.26580), run in the split environment.

The model takes 24 kHz mono, works on 4 s windows and returns 7 slots. Code: ~/.waterfall-notes/sepacap-src (github.com/ETH-DISCO/SepACap, no licence file in the
repo); weights: ~/.waterfall-notes/models/sepacap (huggingface.co/Tino3141/sepacap, an unofficial upload that declares MIT, SHA-256 checked in setup_split.ps1).
The checkpoint is a pickle, so it is only ever opened with weights_only=True.
"""
import os
import sys

import numpy as np
import torch

HOME = os.path.join(os.path.expanduser("~"), ".waterfall-notes")
SRC = os.path.join(HOME, "sepacap-src")
MODEL_DIR = os.path.join(HOME, "models", "sepacap")
CKPT_SHA256 = "423b2c7225dfe7b14e7370a651959c09aaa3301f60483b5548686341b2eacc43"
RATE = 24000
WIN = 96000                      # 4 s, the length the model was trained on
SILENT = 1e-5                    # a window quieter than this (RMS) is treated as silence
SLOTS = ["alto", "bass", "finger_snap", "lead_vocal", "soprano", "tenor", "vocal_percussion"]   # the README's order; checked against real data in eval/choir_eval.py


def available():
    return all(os.path.exists(p) for p in (os.path.join(SRC, "src", "model.py"), os.path.join(MODEL_DIR, "SepACap.pth"), os.path.join(MODEL_DIR, "modelMusicSep.yaml")))


def load(device="cpu"):
    from loguru import logger
    logger.remove()                                         # the library logs every call at DEBUG, which makes it far slower
    sys.path.insert(0, SRC)
    import yaml
    from src.model import Model
    with open(os.path.join(MODEL_DIR, "modelMusicSep.yaml")) as f:
        cfg = yaml.safe_load(f)["config"]
    model = Model(**cfg["model"])
    state = torch.load(os.path.join(MODEL_DIR, "SepACap.pth"), map_location="cpu", weights_only=True)["model_state"]
    model.load_state_dict({k.replace("module.", "", 1): v for k, v in state.items()}, strict=True)
    model = model.eval().to(device)
    return model.half() if device == "cuda" else model        # half precision is needed to fit a 4 GB card (3.9 GB peak, 2.6 s per 4 s window); the CPU takes 18-28 s per window


@torch.no_grad()
def separate(model, x, device="cpu", progress=None, batch=1, hop=WIN // 2):
    """x: float32 numpy (samples,) mono at 24 kHz -> (7, samples) float32. Windows of 4 s, `hop` apart (half a window by default), Hann cross-fade."""
    n = len(x)
    pad = np.zeros(max(WIN, ((n + hop - 1) // hop) * hop + hop), dtype=np.float32)
    pad[:n] = x
    starts = list(range(0, len(pad) - WIN + 1, hop))
    win = torch.hann_window(WIN, periodic=False).clamp(min=1e-3).numpy()
    out = np.zeros((len(SLOTS), len(pad)), dtype=np.float32)
    norm = np.zeros(len(pad), dtype=np.float32)
    for b in range(0, len(starts), batch):
        idx = starts[b:b + batch]
        chunk = torch.from_numpy(np.stack([pad[s:s + WIN] for s in idx])).to(device)
        est = model(chunk.half() if device == "cuda" else chunk)[0]
        est = torch.nan_to_num(torch.stack([e.float() for e in est], dim=1)).cpu().numpy()          # (batch, slots, WIN)
        for s, e in zip(idx, est):
            if np.sqrt(np.mean(pad[s:s + WIN] ** 2)) < SILENT:       # digital silence (also the padding after the end): half precision divides 0 by 0 there, and the answer is silence anyway
                e = np.zeros_like(e)
            out[:, s:s + WIN] += e * win
            norm[s:s + WIN] += win
        if progress:
            progress(min(1.0, (b + batch) / len(starts)))
    return (out / np.maximum(norm, 1e-6))[:, :n]
