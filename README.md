# ClipForge

Turn a long English video into captioned MP4s on your Mac. Import a recording, choose a suggested passage, correct the transcript, and export a vertical, square, or landscape cut.

![ClipForge studio](preview.png)

## Run locally

Requires Node.js 22.12+ or 24+, Python 3.12, and FFmpeg 8 with ffprobe and libx264. On macOS you can install these with Homebrew.

```sh
brew install node python@3.12 ffmpeg
git clone https://github.com/Goodly123/ClipForge.git
cd ClipForge
npm ci
npm run setup
npm run dev
```

Open [127.0.0.1:5180](http://127.0.0.1:5180). Try the sample to generate a narrated waveform with the macOS Samantha voice, or choose your own file. The first transcription downloads the English Whisper base model if it isn't cached. Source video and audio stay local.

| Command | Action |
| --- | --- |
| `npm run dev` | Build the interface and launch the local server |
| `npm run build` | Type-check TypeScript and bundle into dist |
| `npm start` | Serve the existing build |
| `npm test` | Run the Python tests |

## Batch uploads and queue

Choose **Choose videos** or drop several files into Studio. Each file can be up to 4 GB and two hours long. **Queue** shows transfer percentages, waiting positions, processing stages and results. Use **Add videos** or drop another batch onto the queue. Each video becomes a separate project with the settings selected at import. YouTube links can also be submitted one at a time.

Keep the browser tab open until all transfers finish. The local server processes one import and one export at a time while you work on ready projects. You can cancel waiting imports. A failed file does not block later videos. Retry from the original tab while the file is available, or select it again after reloading. **Clear finished** clears queue entries without deleting projects. Queue history and pending jobs last for the current server session. Completed projects and exports stay on disk.

## Export queue

Use **Queue MP4** to save the current cut for rendering. Change the settings or choose another clip and queue it again. Each job captures the trim, cuts, opening, captions, framing and voice as they were when queued. Use **View exports** or **Queue → Exports** to monitor jobs, cancel waiting renders and preview or download completed MP4s. **Clear finished** only clears entries in the selected filter. It leaves the files in Projects.

**Edit hook → Queue both versions** adds two snapshots. Once both finish, choose **Compare** on version B for side-by-side playback. Review warnings before sharing. You can keep editing during rendering. A project cannot be deleted while its server jobs are queued or running.

Keep the tab open while jobs say **Waiting to submit**. The browser saves those snapshots locally and resumes submission when reopened at the same address. After submission, keep the server running until the exports finish. If you are upgrading during an import, an older server will run exports behind existing jobs. Let those finish before restarting with `npm run dev` to enable independent import and export processing.

## YouTube and voiceovers

Paste a public YouTube watch, Shorts, or youtu.be URL and choose **Import**. Use only videos you own or have permission to download. The app retrieves one video up to 1080p with yt-dlp, ignoring playlists and timestamp parameters. Live streams, login-only content, and videos YouTube restricts may fail. For those, choose a local copy you are allowed to use. URL imports need internet access. Transcription and rendering stay local.

Under **Voice type**, keep the original audio or choose Samantha, Daniel, Karen, Moira, Aman, or Fred. In the editor, press play to hear the selected voice. The Mac reads the edited English captions in timed phrases, replacing all original audio including music. Turning off visible captions still allows narration. Add captions manually if the clip has no speech. Voices depend on macOS speech availability.

If upgrading from an earlier clone, stop the previous server, run `npm run setup` to install the new Python dependency and run `npm run dev` to rebuild and start the app.

## Keep the whole picture

Choose **Aspect ratio → 9:16 · Fit full video** before importing or in the editor. The source keeps its proportions, centered inside a 1080 × 1920 canvas. Landscape recordings get black bars above and below. Portrait sources that already fill the canvas need no bars. The setting also works with fixed Meme text. Select **9:16 · Vertical** to switch back to automatic framing. To keep the bars empty, use **Caption height** at 50% or turn captions off.

## Caption studio

Open **Caption studio** above the transcript. Try **Burst** for short hits, **Story** for longer thoughts or **Karaoke** for word-by-word highlighting. **Reset** returns to the base caption style. **Save look** stores one reusable style in the browser, including caption height. Use **Apply saved** on another project.

- Each transcript entry accepts 300 characters. The display groups timed words across entries, breaking on pauses, punctuation or speaker changes. Choose 1–20 words, 1–4 lines and a 1–10 second grouping window. The defaults are 10 words, 3 lines and 5 seconds. Long phrases may shrink to fit.
- Adjust typeface, case, alignment, size, outline, text and accent colors, box color and opacity. Highlight the active word, enter keywords or let the app choose a keyword. Try pop, fade or still text.
- Shift the overlay by up to one second in either direction. Positive timing delays the captions. Caption grouping and offset leave narration timing and cuts alone. Edited phrases distribute their words evenly over the original time span.
- **Meme** uses its separate two-line layout and **No captions** hides the overlay. Switch to a timed style for Caption studio. Preview and export share line breaks. Check the rendered MP4 for exact font edges and framing.

## Draft social descriptions

Choose a clip and click **Descriptions** beside Queue MP4. Correct the subtitles first. Add optional context for things seen on screen, especially clips without speech. Choose a length and tone, add an optional call to action and toggle hashtags. Click **Generate all three** for TikTok, Instagram and YouTube drafts, including a separate YouTube title. Try different opening lines drawn from the transcript, undo the last opening change, then edit or copy each one. Long mode uses more supporting detail when available. A short source may still produce a short post. Drafts are saved in this browser per project and clip. Regenerate after changing the cut or its text. Nothing is posted.

The generator uses local Ollama with the installed `llama3.2:3b` model. When the default model files are installed but the service is stopped, ClipForge starts a temporary loopback-only Ollama process and closes it afterward. No download or API key is required. Without the model, it assembles drafts from clip excerpts and simple topical tags. Set `CLIPFORGE_DESCRIPTIONS=offline` to always use excerpts. Some unsupported numbers trigger a fallback, but drafts can still misstate facts. Review before posting.

## Upgraded editor

Start with a new import to get word timing, selection scores and automatic profiles. Older projects still open, retain their original cuts, and get a camera scan on first export. Reimport the original if you want it ranked again.

1. Choose **Auto · by content** or a caption preset. For a screenshot-style layout choose **Meme · square on black**. This switches the project to 9:16. Type a fixed line or two in **Meme text** after import, or leave it empty to show timed captions. Use Control + Command + Space for emoji. Use the framing slider for landscape inputs and vertical crop for portrait inputs. Switching the aspect ratio away from 9:16 restores Auto.
2. Check **Why this cut?** for the original suggestion's category, hook, closing thought, strengths, concerns and eight component scores. Treat “Manual review” as an editable starting point. No score predicts views.
3. Choose a **Cut variation** if available. The recommended cut and any shorter opening keep the original word order. Style alternatives change the presentation. Only the current version renders.
4. Hover over **Verify** to see uncertain words and occasional alternate spellings. Double-check all names, numbers and quotes. Voice numbers estimate turns within this recording. They can change for the same person.
5. Look under **Finishing controls** for automatic framing, a fixed crop, tracking, portrait split, full view, dialogue processing and pause shortening. Moving the horizontal slider selects manual framing. The source player shows an approximation. Watch the actual MP4 in the export dialog for final framing, cuts, typography and audio.
6. Review any warnings before downloading. A finished render is saved to Projects. A hard decode or stream validation failure blocks that render.

The build uses Swift command line tools for on-device Vision and Natural Language on macOS. Without native analysis the editor uses lexical scoring and stable full-view framing. The first native build may take longer. No new paid service or API key is required.

**Optional local second opinion.** With Ollama already serving the installed `llama3.2:3b` model on localhost, run `CLIPFORGE_REVIEW=1 npm run dev`. This sends the transcript only to the local Ollama process. It can reject shortlisted cuts but cannot rewrite speech or move boundaries. Long prompts above 15,500 characters or an unavailable model use the normal selection path. Set `CLIPFORGE_CPU=1` to disable VideoToolbox.

See [engine notes and measured results](ENGINE.md) for the benchmark, fallbacks and test coverage.

## Workflow

- Set a target of 15, 30 or 60 seconds. Import a local video up to 4 GB and two hours.
- [The engine](engine.py) decodes audio in five-minute windows and uses faster-whisper for English word timestamps. The selector ranks contiguous excerpts across the transcript and removes temporal and topical duplicates. Review the suggestions for context. Silent footage gets consecutive time ranges.
- Adjust start and end times in seconds for clips up to two minutes. The framing slider remains available for manual crops.
- Click a caption time to seek, edit the text, or add a caption in a gap. Preview inside the editor. Choose a caption color or switch captions off.
- Export H.264 MP4 with AAC when audio exists. The portrait, square and landscape sizes are 1080×1920, 1080×1080 and 1920×1080. Caption overlays sample the source timeline at 24 Hz before any pause cuts.

## Data and scope

ClipForge is a single-user localhost app. Keep the server bound to loopback and use trusted files. The [server](studio.py) stores media, transcripts and exports in the ignored `.projects/` directory. Browser storage holds draft edits, so reopen the same address in the same browser to continue. Use Projects to delete the local project copy. Your original file and downloaded MP4s are independent. Leave enough disk space for the imported copy, optional browser preview and exports.

No paid API keys, hosted accounts, or billing are required. The built-in voice sample is for local testing. The studio artwork is AI-generated.

## Find and test a stronger opening

1. Open **Find a moment**. Search for words anywhere in a sentence, including across caption rows. Filter for questions, numbers or contrast words such as “instead”. Selecting a result adds a clip to the browser draft. The editor looks for a sentence ending within five seconds of the target duration. Check the ending manually if no nearby boundary exists.
2. Use **Cut** beside a caption to skip that time range in the picture and sound. The orange marks show removed intervals on the source timeline. **Restore** brings footage back. **×** removes only the caption text. Transcript edits apply across the project, while footage cuts belong to the selected clip. Recheck context after every cut.
3. Use **First 3s** to audition the opening. Turn on **Safe area** for an approximate preview of space occupied by social controls. The guide stays out of the export. App layouts vary. The preview skips manual cuts, while camera tracking, audio processing and automatic pause trims are finalized at export.
4. In **Edit hook**, write two short headlines or pick a sentence from the cut. Choose a theme and duration for each version. Leave one blank to compare against the original footage. **Queue both versions** saves two MP4s in Projects. Use **Compare** in the export queue. The regular export uses only the selected opening. A headline can change the meaning of a quote, so check it against the full recording.
5. Compare the same audience and time window when reviewing results. Track how often viewers stayed, average view duration, percentage watched and shares. A pair of public posts is an informal comparison, since delivery and audience can differ. ClipForge does not post, collect platform analytics or predict views.

### Research behind these controls

- [YouTube Shorts discovery](https://support.google.com/youtube/answer/11914225?co=YOUTUBE._YTVideoType%3Dshorts&hl=en) describes viewer choice, time watched and satisfaction. The opening preview and reversible cuts help review where an idea starts and ends.
- [TikTok creative guidance](https://ads.tiktok.com/resources/help/article/creative-best-practices?lang=en) recommends testing early hooks and keeping content clear of interface controls. This guidance is for advertising. The three-second check is an editing exercise, with no guarantee of organic reach.
- [Descript transcript editing](https://help.descript.com/getting-started/edit-like-a-doc) inspired separate actions for removing words and cutting footage. [OpusClip moment discovery](https://help.opus.pro/docs/article/clip-anything-prompt-manual) inspired search beyond the ranked shortlist. ClipForge searches transcript text locally. It cannot identify unspoken visual events through this search.
