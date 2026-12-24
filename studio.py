from pathlib import Path
import json, shutil, subprocess, threading, traceback, uuid
from typing import Literal
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
import engine, media, framing, descriptions, typography
from fastapi.responses import Response

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
root = Path(".projects")
root.mkdir(exist_ok=True)
pool = ThreadPoolExecutor(max_workers=1)
export_pool = ThreadPoolExecutor(max_workers=1)
lock = threading.RLock()
jobs = {}
queue_entries = {}
pending = {}


def enqueue(key, name, kind, folder, worker, *args):
    # Register and submit under the same lock to keep displayed order FIFO.
    with lock:
        jobs[key] = {"status": "Queued"}
        queue_entries[key] = dict(id=key, project=folder.name, name=name, kind=kind)
        executor = export_pool if kind == "Export" else pool
        future = executor.submit(worker, folder, *args)
        pending[key] = future

        def finished(_):
            with lock:
                pending.pop(key, None)

        future.add_done_callback(finished)


@app.get("/api/queue")
def queue():
    with lock:
        result = []
        positions = {True: 0, False: 0}
        for key, entry in queue_entries.items():
            state = jobs[key]
            item = {**entry, **{k: v for k, v in state.items() if k != "report"}}
            if state.get("status") == "Queued":
                lane = entry["kind"] == "Export"
                positions[lane] += 1
                item["position"] = positions[lane]
            result.append(item)
        return result


@app.delete("/api/queue/{key}")
def remove_job(key: uuid.UUID):
    job = key.hex
    with lock:
        entry = queue_entries.get(job)
        if not entry:
            return {"ok": True}
        state = jobs[job]
        if not (state.get("done") or state.get("error")):
            future = pending.get(job)
            if not future or not future.cancel():
                raise HTTPException(409, "This job has already started.")
            if entry["kind"] != "Export":
                shutil.rmtree(root / entry["project"], ignore_errors=True)
            jobs[job] = {"error": "Canceled"}
        queue_entries.pop(job)
        return {"ok": True}


@app.middleware("http")
async def local(request: Request, call_next):
    if request.method != "GET" and request.headers.get("x-clipforge") != "studio":
        return JSONResponse({"detail": "Use the local studio"}, 403)
    return await call_next(request)


class Word(BaseModel):
    start: float
    end: float
    text: str
    confidence: float = 1


class Line(BaseModel):
    speaker: int | None = None
    words: list[Word] = Field(default_factory=list, max_length=100)

    start: float = Field(ge=0, le=7201)
    end: float = Field(gt=0, le=7201)
    text: str = Field(max_length=300)


class Exclusion(BaseModel):
    start: float = Field(ge=0, le=7201)
    end: float = Field(gt=0, le=7201)


class Edit(BaseModel):
    exportLabel: str = Field("", max_length=100)
    pairId: str = Field("", max_length=40)
    variant: Literal["", "A", "B"] = ""
    exclude: list[Exclusion] = Field(default_factory=list, max_length=600)
    opening: typography.Opening = Field(default_factory=typography.Opening)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    focus: int = Field(ge=0, le=100)
    ratio: Literal["9:16", "16:9", "1:1"]
    vertical: int = Field(default=25, ge=0, le=100)
    meme: str = Field(default="", max_length=100)
    style: Literal[
        "Meme",
        "Auto",
        "Viral",
        "Premium",
        "Cinematic",
        "Dynamic",
        "Educational",
        "Bold",
        "Mint",
        "Gold",
        "Off",
    ]
    framing: Literal["Auto", "Manual", "Follow", "Wide", "Duo"] = "Auto"
    zone: int = Field(default=68, ge=20, le=80)
    design: typography.Design | None = None
    tighten: bool = True
    enhance: bool = True
    voice: media.Voice = "Original"
    lines: list[Line] = Field(max_length=600)


def save(folder, data):
    (folder / "pending.json").write_text(json.dumps(data))
    (folder / "pending.json").replace(folder / "project.json")


def load(folder):
    try:
        return json.loads((folder / "project.json").read_text())
    except FileNotFoundError:
        raise HTTPException(404, "Project not found")


def sample(folder):
    if not shutil.which("say"):
        raise ValueError("The sample needs macOS speech. Import a video instead.")
    audio = folder / "voice.aiff"
    subprocess.run(
        [
            "say",
            "-v",
            "Samantha",
            "-o",
            audio,
            "What makes a great short video? Here is the secret. Start with a question that someone really wants answered. Cut the long introduction. Show the result first. Then explain how you did it. And finally, give your audience one simple thing to try today.",
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            audio,
            "-filter_complex",
            "[0:a]showwaves=s=1280x720:mode=cline:colors=0xff6633:r=25,format=yuv420p[v]",
            "-map",
            "[v]",
            "-map",
            "0:a",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            folder / "sample.mp4",
        ],
        check=True,
    )
    audio.unlink()
    (folder / "sample.mp4").rename(folder / "original")


def analyze(folder, name, target, url=None):
    id = folder.name

    def update(s):
        jobs[id] = dict(status=s)

    try:
        path = folder / "original"
        if url:
            update("Importing from YouTube")
            name = media.download_youtube(folder, url)
            with lock:
                if id in queue_entries:
                    queue_entries[id]["name"] = name
        elif not path.exists():
            update("Creating sample narration")
            sample(folder)
        update("Reading video")
        length, audio, compatible = engine.inspect(path)
        if not compatible:
            update("Preparing browser preview")
            subprocess.run(
                [
                    *engine.FF,
                    "-i",
                    path,
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0?",
                    "-vf",
                    "scale=1280:1280:force_original_aspect_ratio=decrease:force_divisible_by=2",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    folder / "preview.mp4",
                ],
                check=True,
            )
        lines = engine.transcribe(path, length, update) if audio else []
        analysis = framing.scan(path, length, update)
        (folder / "camera.json").write_text(json.dumps(analysis))
        update("Comparing stories and reviewing context")
        clips = engine.moments(lines, length, target, framing.quality_index(analysis))
        if not lines:
            for clip in clips:
                clip.update(manual=True, title="Manual review")
        save(
            folder,
            dict(
                id=id,
                name=name,
                duration=round(length, 2),
                lines=lines,
                clips=clips,
                exports=[],
            ),
        )
        jobs[id] = {"done": True}
    except media.MediaError as e:
        jobs[id] = {"error": str(e)}
        shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        traceback.print_exc()
        jobs[id] = {
            "error": "Could not process this video. Check the format, length, FFmpeg and English model availability."
        }
        shutil.rmtree(folder, ignore_errors=True)


class Youtube(BaseModel):
    url: str = Field(max_length=2048)
    target: Literal["15", "30", "60"]


@app.post("/api/youtube")
def youtube(request: Youtube):
    try:
        url = media.youtube_url(request.url)
    except media.MediaError as e:
        raise HTTPException(400, str(e))
    id = uuid.uuid4().hex
    folder = root / id
    folder.mkdir()
    enqueue(
        id,
        "YouTube video",
        "YouTube",
        folder,
        analyze,
        "YouTube video",
        int(request.target),
        url,
    )
    return {"id": id}


@app.post("/api/narration")
def listen(edit: Edit):
    if not 0.25 <= edit.end - edit.start <= 120 or edit.voice == "Original":
        raise HTTPException(400, "Select a voice and a clip up to 120 seconds.")
    try:
        return Response(media.narration(edit), media_type="audio/wav")
    except media.MediaError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(
            400, "Speech generation failed. Check the selected voice in macOS."
        )


@app.post("/api/import")
async def upload(
    request: Request,
    name: str = "Sample",
    target: Literal["15", "30", "60"] = "30",
    demo: bool = False,
):
    id = uuid.uuid4().hex
    folder = root / id
    folder.mkdir()
    try:
        if not demo:
            with (folder / "original").open("wb") as f:
                async for block in request.stream():
                    if f.tell() + len(block) > 4 * 1024**3:
                        raise HTTPException(413, "Maximum file size is 4 GB.")
                    f.write(block)
        enqueue(
            id,
            name[:200],
            "Sample" if demo else "Import",
            folder,
            analyze,
            name[:200],
            int(target),
        )
        return {"id": id}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


@app.get("/api/jobs/{id}")
def status(id: str):
    return jobs.get(id, {"error": "Job interrupted. Please try again."})


@app.get("/api/projects")
def projects():
    with lock:
        items = []
        for file in sorted(
            root.glob("*/project.json"), key=lambda p: p.stat().st_mtime, reverse=True
        ):
            data = load(file.parent)
            items.append({k: data[k] for k in ("id", "name", "duration", "exports")})
        return items


@app.get("/api/projects/{id}")
def detail(id: uuid.UUID):
    return load(root / id.hex)


@app.get("/api/projects/{id}/video")
def preview(id: uuid.UUID):
    folder = root / id.hex
    load(folder)
    path = folder / "preview.mp4"
    return FileResponse(
        path if path.exists() else folder / "original", media_type="video/mp4"
    )


@app.get("/api/projects/{id}/export/{key}")
def download(id: uuid.UUID, key: uuid.UUID, preview: bool = False):
    folder = root / id.hex
    if key.hex not in load(folder)["exports"]:
        raise HTTPException(404)
    return FileResponse(
        folder / (key.hex + ".mp4"),
        filename=None if preview else "ClipForge-" + key.hex[:6] + ".mp4",
    )


@app.delete("/api/projects/{id}")
def delete(id: uuid.UUID):
    with lock:
        if any(
            item["project"] == id.hex and key in pending
            for key, item in queue_entries.items()
        ):
            raise HTTPException(409, "Wait for the export to finish.")
        folder = root / id.hex
        load(folder)
        shutil.rmtree(folder)
        for key, item in list(queue_entries.items()):
            if item["project"] == id.hex:
                queue_entries.pop(key)


def export(folder, key, edit):
    path = folder / (key + ".mp4")
    track = folder / (key + ".wav")
    result = {"error": "Export interrupted."}
    try:
        if edit.voice != "Original":
            jobs[key] = {"status": "Generating " + edit.voice + " narration"}
            track.write_bytes(media.narration(edit))
        jobs[key] = {"status": "Rendering your clip"}
        project = load(folder)
        cache = folder / "camera.json"
        if not cache.exists():
            analysis = framing.scan(
                folder / "original",
                project["duration"],
                lambda msg: jobs.update({key: {"status": msg}}),
            )
            cache.write_text(json.dumps(analysis))
        else:
            analysis = json.loads(cache.read_text())
        clip = max(
            project["clips"],
            key=lambda c: min(c["end"], edit.end) - max(c["start"], edit.start),
            default=None,
        )
        if clip and (clip["end"] <= edit.start or clip["start"] >= edit.end):
            clip = None
        report = engine.render(
            folder / "original",
            path,
            edit,
            track if track.exists() else None,
            analysis,
            project["lines"],
            clip,
        )
        if any(
            min(e["end"], edit.end) - max(e["start"], edit.start)
            > 0.85 * min(e["end"] - e["start"], edit.end - edit.start)
            for e in project.get("reports", {}).values()
            if "start" in e
        ):
            report["warnings"].append(
                "This range overlaps a previous export. Compare versions before sharing."
            )
        report.update(start=edit.start, end=edit.end)
        with lock:
            data = load(folder)
            data.setdefault("reports", {})[key] = report
            data["exports"].append(key)
            save(folder, data)
        result = {"done": True, "report": report}
    except media.MediaError as e:
        result = {"error": str(e)}
    except Exception:
        traceback.print_exc()
        path.unlink(missing_ok=True)
        result = {"error": "Export failed. Check FFmpeg and available disk space."}
    finally:
        track.unlink(missing_ok=True)
        with lock:
            jobs[key] = result


@app.post("/api/projects/{id}/export")
def create_export(id: uuid.UUID, edit: Edit):
    folder = root / id.hex
    with lock:
        data = load(folder)
        if edit.style == "Meme" and edit.ratio != "9:16":
            raise HTTPException(400, "Meme uses a vertical 9:16 canvas.")
        if (
            not 0.25 <= edit.end - edit.start <= 120
            or edit.end > data["duration"]
            or any(c.start >= c.end for c in edit.lines)
        ):
            raise HTTPException(
                400, "Check the clip and caption times. Clips can be up to 120 seconds."
            )
        key = uuid.uuid4().hex
        enqueue(key, data["name"], "Export", folder, export, key, edit)
        queue_entries[key].update(
            detail=edit.exportLabel, pair=edit.pairId, variant=edit.variant
        )
        return {"id": key}


@app.post("/api/opening")
def opening(heading: typography.Opening, ratio: Literal["9:16", "1:1", "16:9"]):
    if not heading.text.strip():
        raise HTTPException(400, "Add a headline.")
    return Response(
        typography.title_png(heading, *engine.SIZES[ratio]), media_type="image/png"
    )


@app.post("/api/layout")
def layout(edit: Edit):
    if (
        not edit.design
        or edit.style in ("Off", "Meme")
        or not 0.25 <= edit.end - edit.start <= 120
    ):
        raise HTTPException(400, "Check caption settings.")
    return typography.plan(edit, *engine.SIZES[edit.ratio], edit.style)


@app.post("/api/descriptions")
def describe(source: descriptions.Source):
    try:
        return descriptions.generate(source)
    except ValueError as e:
        raise HTTPException(400, str(e))


app.mount("/", StaticFiles(directory="dist", html=True))
