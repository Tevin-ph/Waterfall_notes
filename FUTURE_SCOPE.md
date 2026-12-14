# Findings and future scope (audit of 2026-12-14)

Measured on this laptop (RTX 3050 4 GB, piano/split/homr environments installed). Everything under "Ran" was run here; "Only read" was not run.

## Findings

### 1. Where notes go missing on the sheet-music page (the bug you reported)
`musicxml.js` does not delete notes. With good input it keeps 94-100% of them. What happened instead was this: when the written tempo is too slow for how fast the notes are played, every note that finds its grid cell taken is pushed to the next free cell, and a fast passage pushes everything after it. Notes then land bars away from where they were played, so the page looks as if notes are missing and the rest is wrong.

Measured (`eval/score_loss.mjs`, 3 real MAESTRO piano recordings, Transkun notes against the true MIDI; a note counts as kept when a notehead of the same pitch starts within a sixteenth of the true onset; recall / precision, %):

| Piece | Written at | Before | After (written at) |
|---|---|---|---|
| Schubert | 71 BPM | 96.8 / 96.1 | 99.5 / 98.7 (142) |
| Debussy | 100 BPM (the page's default) | 94.3 / 95.8 | 98.2 / 99.8 (200) |
| Debussy | 79 BPM | **21.7 / 22.1** | 98.2 / 99.8 (157) |
| Scarlatti | 100 BPM | 98.0 / 98.3 | 99.7 / 100 (200) |
| Scarlatti | 45 BPM | **22.7 / 22.7** | 99.7 / 100 (181) |

Sweep before the fix (requested tempo 30 / 50 / 70 / 100 / 150 BPM): Schubert 16 / 23 / 94 / 100 / 100, Debussy 11 / 14 / 17 / 94 / 98, Scarlatti 17 / 23 / 64 / 98 / 100. The page uses 100 BPM when the tempo estimate is not trustworthy, and the estimate was below its own 0.2 trust line on all three real recordings (fit 0.02-0.06), so real-performance songs mostly got the default. A user tapping or auto-detecting a half-time tempo (the README says tempo is exact on only 3 of 6 test sounds, the rest half or double) hit the collapse.

**Fix** (`musicxml.js`, `index.html`): count how many notes had to be pushed; if more than 3%, write the same music at twice the tempo (finer cells, longer note values), up to two doublings. The page says so ("then doubled so the fast notes each get their own place"). After the fix every tested tempo gives 98-100%.

Controls, 21 ASAP scores at their own tempo (exact timing), notes-weighted: recall 98.9% to 99.4%, precision 99.5% to 100%; 4 of the 21 got rewritten at a finer tempo.

Still missing after the fix: **39 of 668 notes in Schumann Kreisleriana 4 (5.8%)**. They are the same pitch played twice in one hand at the same moment (two voices sharing a note). The writer makes one chord per hand, so the second copy is dropped. Confirmed by counting: exactly 39 such duplicates.

The drawing itself is not the problem: OpenSheetMusicDisplay drew every note of Debussy and Scarlatti (0 render errors; noteheads in the SVG were at least the number in the XML).

### 2. Other places where notes are lost (ranked by how much the user sees)
1. **In-browser detector (Basic Pitch) is the silent fallback and is weak on real piano.** Measured on 45 s of each recording against true MIDI (50 ms onset window): recall 83% / 68% / 94% and precision 72% / 73% / 83% (Schubert / Debussy / Scarlatti). That is 6-32% of notes missing and about a quarter false. The page falls back to it quietly when the piano model is not ready. No number for this was in the docs.
2. **Sheet music to notes (scanner)** is the other way a song can lose "half its notes". One clean page (Bach prelude, 12 bars) read at 99.5% F1 here, but the README already records dense pages at 46-68% (Schumann, Mozart).
3. **Piano model is slow:** a 20 s excerpt took 84 s through the helper (while another test was running on the same CPU), giving 196 notes.
4. **Scanner is slow:** one 12-bar page took 107 s (same caveat).

## Future scope (ranked by effect on the user)

| # | Item | Effect on the user | Effort | First step |
|---|---|---|---|---|
| 1 | Say which detector was used, and warn when it is Basic Pitch | Stops silent 6-32% missing notes | S | Show the engine name in the import message and a "install the piano model" note when falling back |
| 2 | Real tempo / beat tracking for expressive music | Sheet music and metronome are messy because the estimate is rejected on real playing (fit 0.02-0.06) | L | Try a beat tracker (e.g. librosa) in the helper and score it against the ASAP/MAESTRO beats |
| 3 | Two voices per hand in the written score | Recovers unison notes (5.8% on Schumann) and shows long held notes under moving ones instead of cutting them short | M | Split each staff's notes into two voices by overlap in `buildScore`, then re-run `eval/score_loss.mjs` |
| 4 | Faster piano model | A 4-minute song would take minutes, not tens of minutes | M | Time Transkun on the GPU (4 GB) against CPU; keep the 4-window batching |
| 5 | Dense-page scanning | Mozart/Schumann pages lose half their notes | L | Per-page choice between homr and Audiveris, and a "check these bars" view in Edit notes |
| 6 | Sheet music: keep the original tempo and use finer note values instead of doubling the BPM | The score reads closer to what the user expects | M | Allow 64th notes or tuplets in `NOTE_TYPES`; keep doubling as the fallback |
| 7 | Put the round-trip comparison in the repo | The README's 97.4% figure cannot be reproduced from the repo (the compare script is not committed) | S | `eval/score_loss.mjs` now covers this; make the README quote its numbers |
| 8 | A one-command test run | Nothing runs the evals together; `eval/tempo_test.mjs` takes several minutes | S | Add a `run_all` script that runs `score_loss.mjs` and a short tempo check |
| 9 | Choir (SATB) splitting | Not in the app; the only public model fails on real recordings | L | See `eval/README.md`; the next step there is fine-tuning on real choirs |

## What I ran, and what I only read

**Ran:** `eval/score_loss.mjs` (new) on 3 MAESTRO recordings and all 21 ASAP scores, before and after the fix; a tempo sweep; the app in the browser pane (page loads without console errors; OSMD drawing of two full pieces; Basic Pitch on 45 s of each of 3 recordings); the piano helper on a 20 s excerpt; the scanner on one benchmark page, scored against its answer key.

**Only read (not run here):** the Split instruments page and its models, the falling-note view and practice features, Edit notes, Reel export, key detection, choir splitting, `setup_*.ps1`, and the sheet page driven through its own buttons (I tested the same code through the browser, not the page's UI). `eval/tempo_test.mjs` was started but I stopped waiting; `tempo.js` was not changed, so its results cannot have changed.

**Not verified:** the fix on notes from a recording of *your* songs; the sheet page's look after doubling for a real user; hands assignment after the change (it does not touch hands).
