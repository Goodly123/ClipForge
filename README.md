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

## YouTube and voiceovers

Paste a public YouTube watch, Shorts, or youtu.be URL and choose **Import**. Use only videos you own or have permission to download. The app retrieves one video up to 1080p with yt-dlp, ignoring playlists and timestamp parameters. Live streams, login-only content, and videos YouTube restricts may fail. For those, choose a local copy you are allowed to use. URL imports need internet access. Transcription and rendering stay local.

Under **Voice type**, keep the original audio or choose Samantha, Daniel, Karen, Moira, Aman, or Fred. In the editor, press play to hear the selected voice. The Mac reads the edited English captions in timed phrases, replacing all original audio including music. Turning off visible captions still allows narration. Add captions manually if the clip has no speech. Voices depend on macOS speech availability.

If upgrading from an earlier clone, stop the previous server, run `npm run setup` to install the new Python dependency and run `npm run dev` to rebuild and start the app.

## Workflow

- Set a target of 15, 30 or 60 seconds. Import a local video up to 4 GB and two hours.
- [The engine](engine.py) decodes audio in five-minute windows and uses faster-whisper for English word timestamps. A heuristic ranks passages by speech density, openers, sentence endings and proximity to the target. Review the suggestions for context. Silent footage gets consecutive time ranges.
- Adjust start and end times in seconds for clips up to two minutes. The framing slider moves the crop horizontally. Framing is manual and fixed for the clip.
- Click a caption time to seek, edit the text, or add a caption in a gap. Preview inside the editor. Choose a caption color or switch captions off.
- Export H.264 MP4 with AAC when audio exists. The portrait, square and landscape sizes are 1080×1920, 1080×1080 and 1920×1080. Caption timing is quantized to tenths of a second during rendering.

## Data and scope

ClipForge is a single-user localhost app. Keep the server bound to loopback and use trusted files. The [server](studio.py) stores media, transcripts and exports in the ignored `.projects/` directory. Browser storage holds draft edits, so reopen the same address in the same browser to continue. Use Projects to delete the local project copy. Your original file and downloaded MP4s are independent. Leave enough disk space for the imported copy, optional browser preview and exports.

No paid API keys, hosted accounts, or billing are required. The built-in voice sample is for local testing. The studio artwork is AI-generated.
