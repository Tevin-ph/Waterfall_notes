# Measuring the key-release guess

How well does the piano helper guess when a finger let go of a key? The truth comes from the MAESTRO dataset
(CC BY-NC-SA 4.0, non-commercial): real piano performances whose MIDI has the actual key-off times.

1. `python -I fetch_maestro.py <folder>` pulls three held-out test pieces (about 50 MB) out of the 108 GB zip with range requests.
   Rename them schubert / debussy / scarlatti (.wav and .midi), and keep the folder out of git (`falling-note-proto/_test/` is ignored).
2. Run the helper on each wav: `python ../piano_worker.py schubert.wav schubert.pred.json` (the piano venv's python).
3. `python eval_release.py 5 0.15 grid` compares the guesses (and searches the settings) against the true releases.
   For the helper's own output, save it as `<name>.new.json` and run `eval_shipped.py` (it reads kd).

Result for the shipped rule (4290 matched notes, three classical pieces): 88.5% of notes land within 150 ms of the real release,
against 49.2% for the model's own note length; the average bar goes from 0.41 s to 0.16 s. Real holds over 0.8 s are about 1% of notes
and the rule gets almost none of them right. Three classical pieces with pedal are a small sample, so casual or pop playing may differ.

## Other experiments (see ../../repo-research.md for the results)
* `learn_hold.py`: learned key-hold models against the rule (leave-one-piece-out). The rule won.
* `degrade.py`, `f1_degraded.py`, `noisiness.py`: make phone-style copies of the test pieces, then score precision/recall/F1 of the transcription on clean, degraded and denoised audio, and the noisiness gauge the helper uses.
* `ghost.py`, `ghost2.py`: how many false notes appear on degraded audio and whether any rule or classifier removes more false notes than real ones (none did).
* `tempo_test.mjs`, `tempo_steadiness.mjs` (run with node): tempo detector on made-up songs with a known tempo; fit score for steady, loose and random timing.
* `eval_engines.py`: Transkun against the ByteDance model (with the key-hold guess) on clean and phone-style 16 kHz mono clips: F1, false and missed notes, key-hold accuracy. Needs each piece's `.tkw.json` (Transkun) and `.pred.json` / `.deg.json` (ByteDance) from running `piano_worker.py` on the clips.
* `asap_to_json.py`, `eval_hands.mjs`, `eval_hands_robust.mjs`: turn ASAP MusicXML scores into notes with true hands, then score the C4 rule, the best single split and the hand model (add `tune` to retune), and test the model on noisy input. Fetch the scores from github.com/fosfrancesco/asap-dataset (`<piece>/xml_score.musicxml`) into a folder first.
* `tk_sensitivity.py`, `extra_notes_from_other_model.py`: the small-note experiments. `xml_roundtrip.mjs`: writes real scores out with `musicxml.js` so `asap_to_json.py` can read them back and compare (97.4% of notes identical).

## Measuring the sheet-music scanner
Needs a throwaway Python environment with `pip install verovio pymupdf pillow numpy`, the ASAP scores (`_test/asap/*.musicxml`) and the helper running.
1. `python omr_bench_pages.py _test/asap _test/bench 12` makes test pages with known notes: the first 12 bars of 8 scores, drawn by Verovio as a 850 px screenshot, a 300 dpi print and a camera-style photo. The `.truth.xml` next to each page is the answer key.
2. `python omr_bench_run.py _test/bench _test/out screen,print,photo` sends each page to the helper's `/scan` and scores it (`omr_score.py`: pitch + place in the bar, and again with note length). `SCAN_ENGINE=audiveris` or `homr` before starting the helper forces one scanner.
3. `python omr_bench_homr.py _test/bench _test/out_homr` does the same with homr alone, on the page as it is.
Findings are in the main README. Things this showed: turning a photo black and white first made Audiveris much worse (Chopin photo 17% against 81% without it); homr gains from the same shadow removal and straightening; a "do the bars add up" self-check cannot tell which scanner is right (even the answer keys fail it).

## Measuring the choir splitter (SATB)
Tests whether a model can split a four-part recording into soprano, alto, tenor and bass, on real recordings whose single parts are known. Result: it cannot, yet (numbers in the main README and SRS.md FR-SPL-10).
Needs the split environment (`setup_split.ps1`) plus `pip install mir_eval loguru` in it, the SepACap code (`git clone https://github.com/ETH-DISCO/SepACap ~/.waterfall-notes/sepacap-src`, no licence file) and weights (`SepACap.pth` 161 MB, `modelMusicSep.yaml` from huggingface.co/Tino3141/sepacap into `~/.waterfall-notes/models/sepacap`; the file's SHA-256 should be `423b2c72...eacc43`; it is a pickle, so `choir_sepacap.py` opens it with `weights_only=True`). Data, unzipped to `~/.waterfall-notes/choir-data/{csd,cantoria}/x`: zenodo.org/record/2649950 (Choral Singing Dataset, 1.07 GB) and zenodo.org/record/5878677 (Cantoria, 863 MB); both CC BY-NC 4.0.
1. `python eval/choir_eval.py run csd` (or `run cantoria --kinds mix`) builds one-minute test mixes (CSD: singer 1 and singer 3 of every part as quartets, and all 16 singers as a choir; every singer scaled to the same loudness; Cantoria: the provided quartet mix), runs SepACap and caches its 7 raw outputs. About 1.3x the audio's length on a 4 GB card.
2. `python eval/choir_eval.py slots csd` shows which of the model's outputs holds which true voice (it is not the README's order on real choirs: in one test the "alto" output held the true tenor).
3. `python eval/choir_eval.py score csd|cantoria [--variant plain|lead_into_soprano] [--no-pitch]` scores with `choir_metrics.py`: mir_eval SDR, scale-invariant SDR, SDR when the unsplit mix is the answer, a leakage matrix, pitch accuracy of each output against the true voice (pYIN, 50 cents) and how often an output sits on a neighbouring voice's pitch. The pass bar, fixed before any run: every part at least 6 dB SDR, 85% pitch accuracy, under 5% swapped.
4. `python eval/choir_harmonic_oracle.py` splits the CSD quartets with harmonic masks built from each singer's true pitch (the dataset's `.f0` files): an upper bound for "find the pitches, then keep each voice's harmonics".
Caveats: the CSD singers were recorded one at a time (no bleed between them, but each track has some interference from others, so references are slightly imperfect); Cantoria has one singer per part, so neither set has a real room full of singers; only a minute of each song was used; the pitch scores were computed on Cantoria only. A bug found on the way: half precision turns a window of pure digital silence into NaN (0/0 in the model's normalisation); `choir_sepacap.py` now skips silent windows.
