# Repo research: how others turn piano audio/video into notes

34 repos read (README and front page only; papers and code were not read, and nothing was installed or run from them).
Verdicts are for this app: a local web page plus a small Python helper, on casual phone or Instagram piano videos shot from any angle.
Facts come from each README; "unsure" means the page did not say.

## Piano transcription models (audio to notes)
| Repo | What | Licence | CPU? | Verdict |
|---|---|---|---|---|
| bytedance/piano_transcription | Regression model with pedal, MAESTRO test frame AP 0.9285 (archived Dec 2025) | Apache-2.0 | yes (inference) | **In use** (via #2) |
| qiuqiangkong/piano_transcription_inference | pip package running the ByteDance weights | not stated | yes | **In use**; confirm licence before shipping to others |
| Yujia-Yan/Transkun | Neural semi-CRF piano transcriber; trained weights ship inside the pip package; note lengths are real key holds, not pedal-extended | code MIT (the weights' licence is not stated) | yes, about 0.7x real time | **Adopted as the preferred engine** (see the measured results below); the ByteDance model stays as the fallback |
| EleutherAI/aria-amt | Seq-to-seq piano transcription, "preliminary" weights | Apache-2.0 | unsure, Python 3.11 | Skip for now |
| sony/hFT-Transformer | Frequency-time transformer, ISMIR 2023 | code MIT, checkpoints CC BY-NC-SA | unsure | Skip: non-commercial weights |
| spotify/basic-pitch | Light, any-instrument transcription | Apache-2.0 | yes | **In use** as the in-browser fallback |
| jongwook/onsets-and-frames | PyTorch Onsets and Frames, no pretrained weights | MIT | no (trains on GPU) | Learn from |
| magenta onsets_frames_transcription | TF original, "currently inactive" | unsure | unsure | Learn from |
| magenta/mt3 | Multi-instrument T5X model | Apache-2.0 | unsure | Skip: heavy, hard to run |

## Reading the piano from video, hand tracking
| Repo | What | Licence | Verdict |
|---|---|---|---|
| yonghyunk1m/V2N | Top-view video to key press/release (onset F1 94.7, +offset 89.5 at 50 ms on PianoVAM). Needs the keyboard corners marked per video; collapses on other camera setups | MIT code, CC BY 4.0 weights | Learn from. Not usable for sideways or angled links |
| maxschridde1494/Beethoven | Two detectors: find the keys, then find pressed keys; no accuracy stated | MIT | Learn from (two-stage idea) |
| itsJvmes/Virtual-Piano | MediaPipe fingertip speed triggers notes (virtual piano) | not stated | Learn from the relative-velocity idea; it detects air motion, not key contact |
| google-ai-edge/mediapipe | Hand tracking building block | Apache-2.0 | Possible building block only |
| emilamaj/SynToMid | Falling-notes video to MIDI, "very buggy" | not stated | Skip: we already read falling-notes videos (`picture.js`) |
| andrewmourcos/SharpMusic | Archived prototype, white keys only | not stated | Skip |
| CynapticsAI/AnywherePiano, RonitSachdev/AirChords | Webcam virtual piano / chord triggers | not stated / unverified | Skip: not transcription |

## Beat, tempo, separation, evaluation
| Repo | What | Licence | Verdict |
|---|---|---|---|
| CPJKU/beat_this | Beat and downbeat tracker, small model about 8 MB, CPU works | MIT | Not tried: no recording here has a known true tempo, so it could only be compared with other guesses, not scored. The note-based Auto tempo already refuses unsteady music |
| CPJKU/madmom | DBN beat tracking | code BSD, models CC BY-NC-SA | Learn from |
| mir-aidj/all-in-one | Tempo/beats/structure, heavy Windows install | MIT | Skip |
| librosa/librosa | Audio analysis; used by the helper | ISC | In use |
| facebookresearch/demucs | Source separation (a 6-source model has a piano stem, "a lot of bleeding"); repo archived | MIT | Not tried: there is no recording with a real backing track and a known answer to test it on, and a synthetic backing would not be honest evidence. Revisit if videos with music behind the piano turn out to be common |
| deezer/spleeter | Separation, lower reported quality than Demucs | MIT | Skip |
| mir_eval | Standard scoring code | MIT | Dev only; our scripts compute the same numbers directly |
| MTG/essentia | C++ audio analysis | AGPL-3.0 | Skip: licence |

## Browser audio and MIDI
| Repo | What | Licence | Verdict |
|---|---|---|---|
| Signalsmith-Audio/signalsmith-stretch | Pitch and time shifting, WASM/AudioWorklet build, multi-octave pitch shift | MIT | **Adopted** (`vendor/signalsmith-stretch.mjs`, loaded on demand): transposing now shifts a video's own sound |
| urtzurd/html-audio | Small granular pitch shifter | MIT | Learn from; quality unverified |
| Tonejs/Tone.js | Web Audio framework (PitchShift docs not read) | MIT | Skip |
| Tonejs/Midi | MIDI read/write in the browser | MIT | Possible for MIDI export; our own writer works |
| ryohey/signal | Browser MIDI editor | MIT | Learn from |
| mido, pretty-midi, JZZ | MIDI libraries | MIT | Skip for the page; mido is used in the test scripts |
| Audiveris | Sheet-music recognition | AGPL-3.0 | **In use** as a separate program; not bundled |

## What I measured and decided
Test data: three MAESTRO performances (not in the model's training set) with real key-off times, plus phone-style copies of them (room echo, 12 dB hiss, 150-6000 Hz band, light compression). Scripts: `falling-note-proto/eval`.

* **Key-release guess** (`piano_worker.held_length`): half the gap to the next note in the same hand, 0.15-0.6 s. 88.5% of notes within 150 ms of the real release; the model's own length 49%. Kept.
* **Learned key-release model** (boosted trees, ridge; trained on two pieces, tested on the third): 87-88% within 150 ms, worse than the rule. **Not built.**
* **Pitch-aware release rule**: no better than ignoring pitch. **Dropped.**
* **False-note filter**: on phone-style audio 5.6-11% of the model's notes are false (0.1-2.4% on clean audio). No simple rule (short, quiet, isolated, overtone, echo) removes more false notes than real ones, and a learned filter removed 10% of the false notes at best while losing 1.4% of real ones. The old Clean up levels removed about 5 real notes for each false one, so **they were removed**. Rule of thumb from this: fixing false notes needs a better model or cleaner audio, not a filter.
* **Tempo detector** (`falling-note-proto/tempo.js`, the Auto button next to Tap): lays a beat grid over the note starts and scores each tempo against what random timing would score. On 300 made-up songs with known tempo it is right within 3% on 89.7% (the old fixed 100 BPM: 3.3%). **On real expressive piano it is not reliable**: three MAESTRO performances scored a "fit" of 0.02-0.05, below even random note timing (0.11-0.18) and far below steady playing (0.27-0.49), so the button refuses (fit under 0.2) and tells the user to Tap. A first version tuned only on made-up songs returned 190 BPM (the top of its range) on all three real pieces; the made-up test had hidden that. No true tempo exists for the real pieces, so only the made-up songs measure accuracy.
* **Noise reduction before transcription** (`piano_worker._denoise`, runs only when a recording measures as noisy): on the phone-style copies, F1 went 91.1% to 91.7% overall (false notes 373 to 322) and on the Schubert piece 92.4% to 93.7%. A small gain, not a fix. It is skipped for clean recordings (measured noisiness 0.0014-0.0018 clean, 0.0035-0.0037 phone-style, cut-off 0.0026) because it was not tested on clean audio. Real phone clips will sit somewhere in between; the cut-off is a guess there.

## Transkun and signalsmith-stretch: tested after approval
**Transkun** (installed from PyPI into the helper's environment; run through the helper on 16 kHz mono clips, the way the app sends audio; 3 held-out MAESTRO pieces, 4290+ real notes; scripts: `eval/eval_engines.py`):

| Engine | Audio | F1 | False notes | Missed | Key hold within 150 ms of real | Mean bar |
|---|---|---|---|---|---|---|
| ByteDance + our key-hold guess | clean | 98.3% | 59 | 93 | 88.5% | 0.16 s |
| ByteDance + our key-hold guess | phone-style | 91.1% | 373 | 403 | 85.3% | 0.18 s |
| **Transkun** | clean | **99.2%** | 20 | 46 | **94.8%** | 0.14 s |
| **Transkun** | phone-style | **98.4%** | 31 | 105 | **93.6%** | 0.15 s |

It is better on every measure, and by a wide margin on noisy audio, with no key-hold guessing needed (its lengths are the key holds). It takes about 0.7x real time on this CPU (113 s of music in 76 s), like the other model. So the helper now prefers Transkun and falls back to the ByteDance model if Transkun is not installed or fails. The noise-reduction step is not used with Transkun (it was not tested with it and the results above were already good). Caveats: the pretrained weights' licence is not stated (fine for personal use, check before sharing the app), three classical pieces is a small sample, and the phone-style copies are simulated, not real Instagram audio.

**signalsmith-stretch** (v1.3.2, MIT): in the app, a 440 Hz "video sound" transposed by -3, +2 and +7 semitones came out at 369.1, 495.1 and 659.2 Hz (expected 370.0, 493.9, 659.3), and at 0 the shifter switches off. It delays the sound by 0.12 s, so the video runs 0.12 s ahead while shifted to keep the sound on the notes. Only pitch was measured, not how it sounds on real music.

## Still not tried
* Demucs and beat_this (see the table for why). Anything that watches the hands: only works for top-down camera views (V2N), so it can't be the base.
* Anything that watches the hands: only works for top-down camera views (V2N), so it can't be the base.

## Left and right hand model
The old rule ("below middle C is left") is right for 84.4% of notes in 21 piano scores whose staves give the true hands (ASAP dataset, MusicXML, 8.9 MB, non-commercial licence; scripts in `falling-note-proto/eval`). `hands.js` replaces it for audio and single-track MIDI imports: notes that start together are split between the hands at the cheapest point (a beam search over the whole piece) using what hands can do: at most about an octave of stretch and five keys (counting keys still held), limited speed of movement, rare crossing, and a weak pitch preference. Settings were tuned on half of the pieces and scored on the other half:

| | C4 rule | best single split pitch per song (uses the answers) | hand model |
|---|---|---|---|
| pieces not used for tuning (10) | 83.7% | 92.4% | **94.4%** |
| pieces used for tuning (11) | 85.2% | 90.0% | 90.4% |
| all 21 | 84.4% | 91.2% | **92.4%** |

With 20-40 ms timing jitter, 3-8% missed and false notes, or pedal-length bars it still scores 90-92%.

Second round (asked to be more accurate): a "local register" preference (a note's rank among the notes played within 3 s of it: lower ones lean left, higher ones right) added +0.4 overall and +0.5 on unseen pieces, so it is in. A "register memory" (running average of where each hand has been playing) raised the tuned half (90.1% to 91.4%) but lowered the unseen half (93.9% to 93.3%), and widening the local-register search did the same, so both were left out as overfitting. The mistakes that remain are scattered single notes (mostly left-hand notes in the middle register given to the right hand), not swapped passages; getting past about 92-94% probably needs more labelled scores than the 21 used here. Weak spots: Beethoven 7-3 (79%), Chopin op. 10/1 (87%, wide fast right-hand arpeggios), a few pieces where the hands share a register. The truth is the staff, not the actual hand, so crossings are counted against the model.

## Small, quiet notes
Transkun finds 97.6% of the notes in phone-style audio; of the 105 it misses (3 pieces), 71% last under 0.1 s and their median velocity is 32 against about 50-60 for all notes. Tried: (1) feeding it 44.1 kHz instead of 16 kHz: identical results; (2) adding the ByteDance model's extra notes that Transkun lacks: 419 extras, 19 real (5%), so about 20 false notes per real one even when restricted to short or loud ones; (3) lowering the decoder's "no note" score by 1.5: F1 98.4% to 52.7%, and by 0.25: 98.4% to 94.3% (false notes 31 to 231, missed 105 to 268). No setting helped, so nothing changed (`eval/tk_sensitivity.py`, `eval/extra_notes_from_other_model.py`).

## Splitting a song into instruments (stems), key, tempo, instrument identification (read 2026-11-07)
Papers and repos read for the Splitter page. Numbers are as the sources give them; most are the authors' or a vendor's own, on different test sets, so they are not directly comparable.

**Separation models**
* **HT Demucs / Demucs v4** (Rouard, Massa, Défossez, ICASSP 2023, arXiv 2211.08553; github.com/adefossez/demucs): 9.0 dB average SDR on MUSDB18-HQ (4 stems) with 800 extra songs; `htdemucs_ft` is the same model fine-tuned per stem, 4x slower. Code is MIT; the README says the licence of the weights is "not clear" and that the 6-stem model, trained on Meta's internal data, "likely" carries a non-commercial licence. README on `htdemucs_6s`: "okay quality for guitar, but a lot of bleeding and artifacts for the piano source"; it gives no SDR for it. Speed claim: about 1.5x the track length on CPU (ours: 18 s for 30 s, so about 0.6x, including model load). **Installed and working here.**
* **BS-RoFormer** (Lu, Wang, Kong, Hung, arXiv 2309.02612; first in the Sound Demixing Challenge 2023): band-split spectrogram plus Transformers with rotary position embeddings; 9.80 dB on MUSDB18-HQ alone, higher with extra data. **Mel-RoFormer** (arXiv 2310.01809) uses mel-scale bands: better on vocals, drums, other, worse on bass in the paper's own comparison.
* **SDX23 summary** (Fabbro et al., arXiv 2308.06979): top score about 9.97 dB, up 1.64 dB from the 2021 winner; most top entries were ensembles of several models.
* **ZFTurbo/Music-Source-Separation-Training** (MIT): training and inference code for most of these architectures plus a model list. On its Multisong table: vocals BS Roformer 10.87, MelBand Roformer 10.98, BS PolarFormer 11.00 against HTDemucs4 8.78; its only 6-stem entry is the Demucs one (bass 11.22, drums 10.22, vocals 8.05, piano and guitar not measured).
* **BS-RoFormer SW, 6 stems** (bass, drums, other, vocals, guitar, piano; MVSEP news 2025-09-15): MVSEP's own figures: vocals 11.30, bass 14.62, drums 14.11, guitar 9.05, piano 7.83, other 8.71 (Multisong, and the piano/guitar leaderboards). That would be 3 to 4 dB better than Demucs 6s on vocals, bass and drums, with guitar and piano actually measured. Catches: the checkpoint is a 699 MB mirror (original author's Hugging Face account was deleted), the page says it declares **no licence**, it is not in ZFTurbo's pretrained list, and no CPU timing was found anywhere (a q8 GGUF of 188 MB runs in BSRoformer.cpp; the one speed figure is 12 s of audio in 2.75 s on Apple Metal). Not tried here yet.
* **audio-separator** (nomadkaraoke, wraps Ultimate Vocal Remover's MDX-Net, VR, Demucs and Roformer models) and **Spleeter / Open-Unmix** (about 5.9 and 5.3 dB in Demucs's own table): older or wrappers, not adopted.
* 4-stem benchmarks (MUSDB18, 150 tracks) are the standard; guitar and piano have no equivalent public benchmark (MoisesDB, 240 multitracks, was made to go beyond four stems), which is why the 6-stem numbers are scarce and vendor-supplied.

**Key:** Korzeniowski and Widmer's CNN (arXiv 1706.02921): MIREX weighted score 74.3 (67.9% exactly right) on GiantSteps against 70.1 (63.7% right) for the best earlier system; a later deep model (InceptionKeyNet) reports 75.68 accuracy there. So about three songs in four, with relative major/minor and fifth confusions common, is the state of the art on dance music; a classical profile method is similar on classical. Here: a plain FFT chroma with Krumhansl profiles got 2 of 9 test sounds; librosa's harmonic part plus CQT chroma with tuning estimate got 7 of 9 (Krumhansl) and 8 of 9 (Temperley profiles) on the same 9 (6 synthetic, 3 real piano pieces), a small sample.

**Tempo and beats:** Beat This! (Foscarin, Schlüter, Widmer, ISMIR 2024, arXiv 2407.21658; github.com/CPJKU/beat_this): beat F1 89.1 and downbeat F1 78.3 on GTZAN, no DBN post-processing; 78 MB (or 8 MB small) model, PyTorch; no CPU speed given. Here librosa's tempo got 3 of 6 test click tracks exactly and 2 more at half or double tempo (a known ambiguity); my own first attempt got 4 of 6.

**Instrument identification:** no ready tool for "which instruments are in this song". The usual route is an AudioSet tagger (PANNs CNN14, 527 classes, mAP 0.43; `panns_inference`; Zenodo checkpoints; licence not checked) or OpenMIC-style instrument classifiers (weak clip-level labels). The cheaper route used here: the separation model's fixed stems, plus a rule on how much of the song's energy each stem carries (3% share, audible in 4% of seconds), tested on one synthetic mix only.

Sources: arxiv.org/abs/2211.08553, 2309.02612, 2310.01809, 2308.06979, 2305.07489, 1706.02921, 2407.21658; github.com/adefossez/demucs, github.com/ZFTurbo/Music-Source-Separation-Training, github.com/CPJKU/beat_this, github.com/nomadkaraoke/python-audio-separator; mvsep.com/news/64; huggingface.co/FractalSurfer/BS-RoFormer-SW-6stem.

## Splitting a choir into soprano, alto, tenor and bass (read 2026-11-22)
Papers and repos read for the "Split choir" feature. Numbers are as the authors give them, on different data, so they are not directly comparable. The point of the survey: blind SATB separation is an open problem, and the good-looking numbers come from easier set-ups than a real choir.

* **Petermann, Chandna, Cuesta, Bonada, Gómez, ISMIR 2020** (arXiv 2008.07645, "Deep learning based source separation applied to choir ensembles"): a U-Net told each voice's pitch (F0) beats the same U-Net without it. On the Choral Singing Dataset (CSD) the average SIR is 12.1 dB and SAR 7.2 dB for the best variant (Table 1), against 9.3 / 5.7 for a plain U-Net. **The test used the true pitch of every voice ("oracle F0")**, so it is not an end-to-end system; the authors say combining it with a multi-pitch tracker is future work. Bass was the worst voice (it shares the most harmonics with the others). No code is linked; audio examples and models are on the authors' page.
* **Chandna, Cuesta, Petermann, Gómez, Frontiers in Signal Processing 2022** (10.3389/frsip.2022.808594): blind U-Net, Wave-U-Net, Open-Unmix and Conv-TasNet on real choirs, tested on the ESMUC choir (13 singers). Average SDR between about -5 and +3.8 dB; U-Net trained on choir data was best (2.9 to 3.8 dB). **Tenor was the weakest voice for every model (-5 to -16 dB SDR)** because alto and tenor ranges overlap; cross-section pitch confusion was up to 56-58%. Listeners rated the results better than the numbers suggest. (Read from a partial copy of the page; table values as printed there.)
* **Chen et al., ISMIR 2022** (arXiv 2209.02871; code and synthetic data github.com/RetroCirce/Choral_Music_Separation, MIT): a Spec-U-Net trained on Bach chorales rendered with paid sample libraries (8.2 h), then fine-tuned on real recordings. Average SDR on real data 1.4 to 7.6 dB depending on how much real data is used for fine-tuning (CSD 2.0 to 7.5, Cantoria 1.4 to 5.7). The synthetic-pretrained model needs real data of the target kind to fine-tune. No pretrained weights in the repo.
* **Gover and Depalle, ISMIR 2020** ("Score-informed source separation of choral music"): a Wave-U-Net given the score; the abstract reports a median SDR gain of 6.2 to 8.1 dB over an NMF baseline. Needs an aligned score. (Abstract only; the paper's tables could not be read here.)
* **SepACap, Lanzendörfer, Pinkl, Grötschla (ETH Zurich), arXiv 2509.26580 / ICASSP 2026:** a waveform Transformer (SepReformer with Snake activations and a mel + STFT + L1 loss) that outputs lead vocal, soprano, alto, tenor, bass and vocal percussion, and learned to output silence for parts that are absent (trained on every subset of the stems). On JaCappella (35 Japanese a cappella songs, 34 minutes, one singer per part, studio) the paper gives SDRi of soprano 13.1, alto 14.6, tenor 17.0, bass 23.2, lead 13.0 dB, ahead of X-UMX, DPTNet, MRDLA and a Mel-Band RoFormer trained on the same data. **Not tested by the authors:** several singers per part, non-studio audio, or any dataset but JaCappella (and the augmented training data is made from the same 35 clips). Weights: `Tino3141/sepacap` on Hugging Face (161 MB, MIT per its page, but an unofficial upload not linked from the paper; the code repo github.com/ETH-DISCO/SepACap has no licence file). The `.pth` is a pickle, so it is opened with `weights_only=True`. 13.3 M parameters; it needs about 3.9 GB of graphics memory in half precision per 4 s window.
* **Datasets with the individual parts (ground truth):** Choral Singing Dataset (Cuesta et al. 2018; 3 songs, 16 singers, 4 per part, each recorded alone; CC BY-NC 4.0; zenodo.org/record/2649950), Cantoria (Cuesta 2022; 11 songs by a professional SATB quartet, each singer on their own track, plus quartet mixes with and without organ; CC BY-NC 4.0; zenodo.org/record/5878677), ESMUC Choir Dataset (12 singers; leakage between microphones), Dagstuhl ChoirSet (amateur choir, 5.1 GB), ChoralSynth (synthetic, non-commercial). **Pitch tools:** Cuesta, McFee, Gómez (ISMIR 2020, arXiv 2009.04172) and the voice-assignment follow-up (TISMIR 2022) find several pitch tracks in an SATB mix; the 2019 SMC paper reports a total error of almost 40% for the best method then.
* **Not found:** a maintained, ready-to-run, blind SATB separator with weights other than SepACap; the UPF repo github.com/pc2752/choir_separation_f0_analysis has code but no licence or weights. Separating the individual singers inside a section (several tenors) is not attempted by any of these: all treat a section as one source.

Sources: arxiv.org/abs/2008.07645, 2209.02871, 2509.26580, 2009.04172; doi.org/10.3389/frsip.2022.808594; archives.ismir.net/ismir2020/paper/000135.pdf; github.com/RetroCirce/Choral_Music_Separation, github.com/ETH-DISCO/SepACap, github.com/pc2752/choir_separation_f0_analysis; huggingface.co/Tino3141/sepacap; zenodo.org/record/2649950, 5878677.
