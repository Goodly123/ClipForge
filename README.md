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

## Workflow

- Set a target of 15, 30 or 60 seconds. Import a local video up to 4 GB and two hours.
- [The engine](engine.py) decodes audio in five-minute windows and uses faster-whisper for English word timestamps. A heuristic ranks passages by speech density, openers, sentence endings and proximity to the target. Review the suggestions for context. Silent footage gets consecutive time ranges.
- Adjust start and end times in seconds for clips up to two minutes. The framing slider moves the crop horizontally. Framing is manual and fixed for the clip.
- Click a caption time to seek, edit the text, or add a caption in a gap. Preview inside the editor. Choose a caption color or switch captions off.
- Export H.264 MP4 with AAC when audio exists. The portrait, square and landscape sizes are 1080×1920, 1080×1080 and 1920×1080. Caption timing is quantized to tenths of a second during rendering.

## Data and scope

ClipForge is a single-user localhost app. Keep the server bound to loopback and use trusted files. The [server](studio.py) stores media, transcripts and exports in the ignored `.projects/` directory. Browser storage holds draft edits, so reopen the same address in the same browser to continue. Use Projects to delete the local project copy. Your original file and downloaded MP4s are independent. Leave enough disk space for the imported copy, optional browser preview and exports.

No paid API keys, hosted accounts, or billing are required. The built-in voice sample is for local testing. The studio artwork is AI-generated.
