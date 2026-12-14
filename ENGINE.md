# ClipForge editing engine

## What changed

| Files | Responsibility |
| --- | --- |
| `studio.py`, `engine.py` | Keep existing uploads, YouTube, narration and project routes. Persist analyses and export reports. Assemble one FFmpeg render and run checks. |
| `speech.py` | Retain Whisper words, timestamps, confidence, per-word energy, measured silences and anonymous voice estimates. Form readable clauses. Suggest recurring name spellings for review. |
| `editorial.py`, `review.py` | Compare the source transcript, build contiguous candidates, score, remove duplicates and suggest variations. Optional second pass through local Ollama. |
| `Analyze.swift`, `build_vision.sh`, `framing.py` | Local English sentence embeddings and face, lip, eye and upper-body observations. Cache scene evidence for later edits. |
| `finishing.py`, `meme.py` | Styled timed captions, square-on-black layout, pause planning, audio filters and decoded output checks. |
| `index.html`, `src/app.ts`, `src/style.css` | Existing editor with score explanations, alternative cuts, presets, draft settings, manual controls, final video playback and warnings. |
| `package.json`, `.gitignore`, `README.md` | Build integration, local-only caches and instructions. |
| `test_engine.py`, `test_editorial.py`, `test_finishing.py` | Update the repeated-question expectation and test selection, captions, camera stability, cut timing, actual rendered pixels and streams. |

## Decisions and fallbacks

The heuristic weighs hook 25%, standalone clarity 15%, emotion 15%, payoff 15%, shareability 10%, novelty 10%, pacing 5% and audiovisual quality 5%. Thresholds are 90 exceptional, 80 strong, 70 needs refinement and 60 backup. Lower scores are rejected. The editor may show an unranked range for manual review. Component scores describe the initial cut, not subsequent manual changes. Ranked alternatives are contiguous. Appearance-only changes inherit the same story and have no separate performance prediction.

Sentence vectors compare topics and categories. Rarity and delivery are relative to the recording. Neighbor checks discourage fragments and cutting off qualifications. Category durations are soft preferences. This is not reliable fact checking or human comprehension. The optional model sees all sentences for inputs that fit its limit. A human should review source context, especially arguments and irony. The software does not splice quotes into manufactured openings or remove internal speech, stutters or tangents automatically. It can skip some opening filler and attenuate the impact of repetition by rejecting candidates.

The tracker samples up to three frames per second, once a second after four minutes and every two seconds after twenty minutes. It combines screen position, mouth change, approximate voice clusters, scene changes and a deadband. These estimates can fail on overlapping speech, occlusion, jump cuts, motion, similar voices or off-screen narration. Static two-person splits favor stable positions. The wide view preserves slides, hands and objects when tracking is uncertain. For a close crop, check the export and adjust manually. There is no independent object recognition, verified identity tracking or dedicated neural speaker separation.

Silence shortening requires a quiet stretch in an actual word gap. It leaves breathing room, skips comedy, emotional storytelling, motivation and voice replacements, and applies short audio fades. Audio finishing uses high-pass filtering, light denoising, compression, de-essing, loudness control and a limiter. Disable enhancement for music or deliberate dynamics. The editor does not supply music, music ducking, stock footage, generated diagrams, synthetic reactions, automatic punch-ins or external visual overlays. Content-driven emphasis is in the captions and camera selection.

Viral, educational and dynamic captions emphasize selected terms, especially numbers. Clean and cinematic presets favor subtlety. The Meme preset uses a manually positioned square crop, a 1080 × 1920 black canvas and a fixed or timed outlined caption. Emoji coverage depends on installed fonts. Preview typography may differ from the final render. The current build uses the source average frame rate from 12 through 60 fps, otherwise 30 fps. It renders H.264 with AAC where audio exists. VideoToolbox is probed locally, with a software fallback. Hardware and software output sizes vary.

Final validation probes codec, dimensions, duration, stream offsets, clipping risk, dark or frozen intervals, silence and decode errors. It also flags transcript or trim risks, potential overlap with earlier exports and some framing uncertainties. Fatal failures prevent the export from being registered. It cannot prove lip sync, detect every artifact, establish licensing or editorial fairness, or guarantee text accuracy. Review warnings and the final playback. Imported media and original-source rights remain the editor's responsibility.

## Measured comparison on this Mac

A 34.96-second synthetic two-voice interview contains a greeting, a pricing question, a three-second pause, an explanation and a lesson. Both runs used the same 30-second preference and local English Whisper model. The source picture was a generated waveform. This isolates timing and caption behavior. The baseline was tag `pre-editor-upgrade-20261214`. The new run included the native scan and decoded checks, with optional Llama off.

| Metric | Before | After |
| --- | --- | --- |
| Source range | 6.66–34.56 s | 6.14–34.62 s |
| Opening on retranscription | “Did your company lose…” | “Why did your company lose…” |
| Explanation and final lesson | Present | Present |
| Output length | 27.90 s nominal | 25.92 s |
| Long pause | 3.215 s | 2.56 s removed, about 0.66 s left |
| Source captions | 26 groups, 10 Hz overlay | 22 groups, 24 Hz overlay, word timing retained |
| Frame rate | 30 | 25, matching source |
| Integrated loudness / true peak | −16.8 LUFS / −1.8 dBTP | −15.6 LUFS / −1.8 dBTP |
| Total elapsed | 6.37 s | 8.06 s |
| Peak process memory, Python / largest child | 567 / 382 MB | 541 / 603 MB |

One run per configuration. Process peaks are separate and should not be added. The two transcript passes conveyed the same core claims. There is no independently measured caption accuracy improvement. The new output kept the original question and shortened a verified quiet section. The optional local Llama check took about 13 seconds in a separate cold run. There is no per-clip API fee. Longer videos use more CPU, memory and local storage. There was no existing cloud processing configuration to migrate.

## Validation scope

Run `npm test` and `npm run build`. The test suite includes a generated MP4 and decoded-frame assertions. A repeated unanswered question formerly had to produce eight clips. The updated test requires an unscored manual fallback.

Additional local checks used generated narration, a waveform, a moving portrait fixture, repeated copies of a generated face for panel geometry, deliberate darkness, noise, a silent test pattern and fixed text with emoji. Face detection found the expected counts on 12 sampled frames of each one-, two- and three-face fixture. The first split showed both faces in each pane. The narrower crop was inspected again after correction. Quiet, static and dark warnings were observed. A legacy Mint caption and Daniel voiceover rendered in square format. Chrome exercised importing, score details, alternative cuts, preview, export, download and restored drafts.

Story, comedy, debate and technology examples are scripted transcript tests. Fast delivery and turn switching have synthetic timing and landmark tests. These examples are not evidence of accuracy on live podcasts, real interruptions, accented speech, real screen recordings or a broad video corpus. No audience testing or platform performance claims.
