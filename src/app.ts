import "@fontsource-variable/inter/index.css";
import "@fontsource/anton/index.css";
import "./style.css";
import {
  createIcons,
  Clapperboard,
  FolderOpen,
  CircleHelp,
  Sparkles,
  Upload,
  CirclePlay,
  SlidersHorizontal,
  Plus,
  ArrowLeft,
  Download,
  Play,
  Pause,
  Clock3,
  Ratio,
  Captions,
  ChevronDown,
  Trash2,
  Mic,
  ArrowRight,
} from "lucide";
const icons = () =>
  createIcons({
    icons: {
      Clapperboard,
      FolderOpen,
      CircleHelp,
      Sparkles,
      Upload,
      CirclePlay,
      SlidersHorizontal,
      Plus,
      ArrowLeft,
      Download,
      Play,
      Pause,
      Clock3,
      Ratio,
      Captions,
      ChevronDown,
      Trash2,
      Mic,
      ArrowRight,
    },
  });
const $ = (id: string) => document.getElementById(id)!;
const input = (id: string) => $(id) as HTMLInputElement;
const video = $("video") as HTMLVideoElement,
  modal = $("modal") as HTMLDialogElement;
type Range = { start: number; end: number };
type Line = Range & { text: string };
type Project = {
  name: string;
  id: string;
  duration: number;
  clips: Range[];
  lines: Line[];
  exports: string[];
};
let project: Project,
  lines: Line[] = [],
  busy = false,
  selected = 0;
let settings = {
  voice: "Original",
  target: "30",
  ratio: "9:16",
  style: "Gold",
};
const timestamp = (n: number) =>
  Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
function options(container: string) {
  const node = $(container);
  node.replaceChildren();
  function option(
    key: keyof typeof settings,
    title: string,
    icon: string,
    choices: Record<string, string>,
  ) {
    const label = document.createElement("label");
    label.className = "opt";
    label.innerHTML =
      '<i data-lucide="' +
      icon +
      '"></i><span>' +
      title +
      '<strong></strong></span><i data-lucide="chevron-down"></i>';
    const select = document.createElement("select");
    select.setAttribute("aria-label", title);
    for (const [value, text] of Object.entries(choices))
      select.add(new Option(text, value));
    select.value = settings[key];
    label.querySelector("strong")!.textContent = choices[select.value];
    select.onchange = () => {
      if (key === "voice") {
        video.pause();
        narration.pause();
      }
      settings[key] = select.value;
      label.querySelector("strong")!.textContent = choices[select.value];
      if (container === "custom") {
        refresh();
        saveDraft();
      }
    };
    label.append(select);
    node.append(label);
  }
  if (container === "defaults")
    option("target", "Clip length", "clock-3", {
      "15": "15 seconds",
      "30": "30 seconds",
      "60": "60 seconds",
    });
  option("ratio", "Aspect ratio", "ratio", {
    "9:16": "9:16 · Vertical",
    "1:1": "1:1 · Square",
    "16:9": "16:9 · Landscape",
  });
  option("style", "Caption style", "captions", {
    Gold: "Bold yellow",
    Bold: "Bold white",
    Mint: "Mint green",
    Off: "No captions",
  });
  option("voice", "Voice type", "mic", {
    Original: "Original audio",
    Samantha: "Samantha · US",
    Daniel: "Daniel · UK",
    Karen: "Karen · AU",
    Moira: "Moira · IE",
    Aman: "Aman · IN",
    Fred: "Fred · US",
  });
  icons();
}
function saveDraft() {
  if (!project || $("edit").hidden) return;
  try {
    localStorage.setItem(
      "draft:" + project.id,
      JSON.stringify({
        lines,
        clips: project.clips,
        focus: input("focus").value,
        settings,
        selected,
      }),
    );
  } catch {
    $("filename").textContent = project.name + " · Draft not saved";
  }
}
window.addEventListener("pagehide", saveDraft);
function show(id: string) {
  if (id !== "edit") saveDraft();

  video.pause();
  for (const section of ["home", "library", "edit"])
    $(section).hidden = section !== id;
  $("studio").classList.toggle("active", id !== "library");
  $("projects").classList.toggle("active", id === "library");
  if (id === "home") options("defaults");
  window.scrollTo(0, 0);
}
function message(title: string, description = "", progress = false) {
  busy = progress;
  $("message").innerHTML =
    (progress ? '<div class="spin"></div>' : "") + "<h2></h2><p></p>";
  $("message").querySelector("h2")!.textContent = title;
  $("message").querySelector("p")!.textContent = description;
  $("close").hidden = progress;
  if (!modal.open) modal.showModal();
}
modal.oncancel = (e) => {
  if (busy) e.preventDefault();
};
$("close").onclick = () => modal.close();
$("help").onclick = () =>
  message(
    "How ClipForge works",
    "Choose an English video up to 2 hours long. Whisper transcribes it locally. ClipForge suggests up to eight moments using speech density, sentence breaks and opening phrases. Review the cut, fix any captions and export an MP4. Projects keep source files and finished exports on this Mac. Draft edits autosave in this browser.",
  );
async function api(path: string, method = "GET", body?: BodyInit) {
  const response = await fetch("/api/" + path, {
    method,
    body,
    headers: {
      "X-ClipForge": "studio",
      ...(typeof body === "string"
        ? { "Content-Type": "application/json" }
        : {}),
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : "Check the video and clip settings and try again.",
    );
  }
  return response.json();
}
function fail(e: unknown) {
  message(
    "Something went wrong",
    e instanceof Error ? e.message : "Try again.",
  );
}
async function wait(id: string) {
  for (;;) {
    const state = await api("jobs/" + id);
    if (state.error) throw new Error(state.error);
    if (state.done) return;
    message(
      state.status,
      "Processing locally. Longer videos may take several minutes.",
      true,
    );
    await new Promise((r) => setTimeout(r, 650));
  }
}
$("youtube").onsubmit = (e) => {
  e.preventDefault();
  const url = input("url").value.trim();
  if (url) start(undefined, url);
};
async function start(file?: File, url?: string) {
  try {
    if (file && file.size > 4 * 1024 ** 3)
      throw new Error("Maximum file size is 4 GB.");
    message("Preparing video", "Keeping your video on this device.", true);
    const { id } = url
      ? await api(
          "youtube",
          "POST",
          JSON.stringify({ url, target: settings.target }),
        )
      : await api(
          "import?target=" +
            settings.target +
            (file
              ? "&name=" + encodeURIComponent(file.name)
              : "&demo=true&name=Short+video+tips"),
          "POST",
          file,
        );
    await wait(id);
    busy = false;
    modal.close();
    await openProject(id);
  } catch (e) {
    fail(e);
  }
}
$("pick").onclick = () => input("file").click();
input("file").onchange = () => {
  const file = input("file").files?.[0];
  if (file) start(file);
  input("file").value = "";
};
$("sample").onclick = () => start();
$("drop").ondragover = (e) => {
  e.preventDefault();
  $("drop").classList.add("over");
};
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = (e) => {
  e.preventDefault();
  $("drop").classList.remove("over");
  const file = e.dataTransfer?.files[0];
  if (file) start(file);
};
$("studio").onclick =
  $("brand").onclick =
  document.querySelector<HTMLButtonElement>(".new")!.onclick =
    () => show("home");
$("projects").onclick = document.querySelector<HTMLButtonElement>(
  ".back",
)!.onclick = library;
function link(id: string, key: string, text: string) {
  const a = document.createElement("a");
  a.href = "/api/projects/" + id + "/export/" + key;
  a.download = "ClipForge-" + key.slice(0, 6) + ".mp4";
  a.textContent = text;
  return a;
}
async function library() {
  show("library");
  try {
    const items: Project[] = await api("projects");
    $("list").innerHTML = items.length
      ? ""
      : "<p>Your projects will appear here. Choose a video or try the sample in Studio.</p>";
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "project";
      row.innerHTML =
        "<button></button><small>" +
        timestamp(item.duration) +
        '</small><span class="spacer"></span>';
      const btn = row.querySelector("button")!;
      btn.textContent = item.name;
      btn.onclick = () => openProject(item.id);
      item.exports.forEach((key, i) =>
        row.append(link(item.id, key, "MP4 " + (i + 1))),
      );
      const remove = document.createElement("button");
      remove.title = "Delete project";
      remove.innerHTML = '<i data-lucide="trash-2"></i>';
      remove.onclick = async () => {
        if (
          !confirm(
            "Delete this local project, its imported copy and all its exports?",
          )
        )
          return;
        try {
          await api("projects/" + item.id, "DELETE");
          localStorage.removeItem("draft:" + item.id);
          await library();
        } catch (e) {
          fail(e);
        }
      };
      row.append(remove);
      $("list").append(row);
    }
    icons();
  } catch (e) {
    fail(e);
  }
}
const startAt = () => input("start").valueAsNumber,
  endAt = () => input("end").valueAsNumber;
const visible = () =>
  lines.filter((line) => line.end > startAt() && line.start < endAt());
async function openProject(id: string) {
  try {
    project = await api("projects/" + id);
    const draft = JSON.parse(localStorage.getItem("draft:" + id) || "null");
    if (draft) {
      project.clips = draft.clips;
      settings = { voice: "Original", ...draft.settings };
    }
    lines = draft?.lines ?? project.lines;
    $("filename").textContent = project.name;
    input("focus").value = draft?.focus ?? "50";
    show("edit");
    video.src = "/api/projects/" + id + "/video";
    options("custom");
    $("moments").replaceChildren();
    project.clips.forEach(({ start, end }, i) => {
      const b = document.createElement("button");
      b.textContent =
        "#" + (i + 1) + "　" + timestamp(start) + " – " + timestamp(end);
      b.onclick = () => {
        selected = i;
        Array.from($("moments").children).forEach((el) =>
          el.classList.toggle("active", el === b),
        );
        input("start").value = String(start);
        input("end").value = String(end);
        trim();
      };
      $("moments").append(b);
    });
    $("moments").querySelectorAll("button")[draft?.selected ?? 0].click();
  } catch (e) {
    fail(e);
  }
}
function trim() {
  video.pause();
  const a = startAt(),
    b = endAt();
  if (!(a >= 0 && b <= project.duration && b - a >= 0.25 && b - a <= 120)) {
    const original = project.clips[selected];
    input("start").value = String(original.start);
    input("end").value = String(original.end);
    message(
      "Check the trim",
      "Use a range between 0.25 and 120 seconds, within the source duration of " +
        project.duration +
        " seconds.",
    );
    return;
  }
  project.clips[selected] = { start: a, end: b };
  $("moments").children[selected].textContent =
    "#" + (selected + 1) + "　" + timestamp(a) + " – " + timestamp(b);
  input("seek").min = String(a);
  input("seek").max = String(b);
  video.currentTime = a;
  rows();
  refresh();
  saveDraft();
}
function rows() {
  const displayed = visible();
  $("lines").innerHTML = displayed.length
    ? ""
    : "<p>No speech detected here. Move the playhead and click Add to create a caption.</p>";
  for (const c of displayed) {
    const row = document.createElement("div");
    row.innerHTML =
      '<footer><button></button><button aria-label="Remove caption">×</button></footer><input maxlength="80" aria-label="Caption text">';
    const [seek, remove] = row.querySelectorAll("button");
    seek.textContent = timestamp(c.start);
    seek.onclick = () => {
      video.pause();
      video.currentTime = Math.max(startAt(), c.start);
    };
    remove.onclick = () => {
      lines = lines.filter((x) => x !== c);
      rows();
      refresh();
      saveDraft();
    };
    const field = row.querySelector("input")!;
    field.value = c.text;
    field.onchange = saveDraft;
    field.oninput = () => {
      c.text = field.value;
      refresh();
    };
    $("lines").append(row);
  }
}
$("add").onclick = () => {
  video.pause();
  const start = video.currentTime;
  if (lines.some((c) => c.start <= start && c.end > start)) {
    message(
      "Caption already here",
      "Edit the highlighted caption or move the playhead into a gap.",
    );
    return;
  }
  const end = Math.min(
    start + 2,
    endAt(),
    lines.find((c) => c.start > start)?.start ?? Infinity,
  );
  if (end - start < 0.1) return;
  const c = { start, end, text: "" };
  lines.push(c);
  lines.sort((a, b) => a.start - b.start);
  rows();
  refresh();
  saveDraft();
  $("lines").children[visible().indexOf(c)]?.querySelector("input")?.focus();
};
function refresh() {
  $("voiceNote").hidden = settings.voice === "Original";
  const [w, h] = settings.ratio.split(":").map(Number);
  const stage = $("stage");
  stage.style.aspectRatio = w + "/" + h;
  stage.style.width = "min(100cqw," + (100 * w) / h + "cqh)";
  video.style.objectPosition = input("focus").value + "% center";
  sub();
}
let active: Line | undefined;
function sub() {
  const t = video.currentTime;
  const cue = lines.find((c) => c.start <= t && c.end > t);
  const caption = $("sub");
  caption.textContent = settings.style === "Off" ? "" : cue?.text || "";
  caption.style.color =
    settings.style === "Gold"
      ? "#ffdb3d"
      : settings.style === "Mint"
        ? "#66ffc2"
        : "white";
  const width = $("stage").clientWidth;
  const size = Math.min(width * 0.092, $("stage").clientHeight * 0.075);
  caption.style.fontSize = size + "px";
  if (caption.scrollWidth > width * 0.88)
    caption.style.fontSize = (size * width * 0.88) / caption.scrollWidth + "px";
  const index = cue ? visible().indexOf(cue) : -1;
  Array.from($("lines").children).forEach((row, i) =>
    row.classList.toggle("current", i === index),
  );
  if (
    active !== cue &&
    index >= 0 &&
    !video.paused &&
    !$("lines").contains(document.activeElement)
  ) {
    const row = $("lines").children[index] as HTMLElement;
    const panel = $("lines").parentElement!;
    const delta =
      row.getBoundingClientRect().top - panel.getBoundingClientRect().top;
    if (delta > panel.clientHeight - 90 || delta < 0)
      panel.scrollTop += delta - 70;
  }
  active = cue;
  input("seek").value = String(t);
  $("time").textContent =
    timestamp(Math.max(0, t - startAt())) +
    " / " +
    timestamp(endAt() - startAt());
}
function tick() {
  if (video.paused) return;
  if (video.currentTime >= endAt()) {
    video.pause();
    video.currentTime = startAt();
  }
  sub();
  if (!video.paused) requestAnimationFrame(tick);
}
video.onplay = () => {
  $("play").innerHTML = '<i data-lucide="pause"></i>';
  icons();
  tick();
};
video.onpause = () => {
  $("play").innerHTML = '<i data-lucide="play"></i>';
  icons();
};
video.onseeked = sub;
video.onloadedmetadata = () => {
  video.currentTime = startAt();
  refresh();
};
video.onerror = () =>
  message(
    "Preview unavailable",
    "This browser cannot play the source. Try opening ClipForge in Chrome.",
  );
new ResizeObserver(() => {
  if (!$("edit").hidden) sub();
}).observe($("stage"));
$("start").onchange = $("end").onchange = trim;
$("focus").oninput = refresh;
$("focus").onchange = saveDraft;
$("seek").oninput = () => {
  video.currentTime = input("seek").valueAsNumber;
};
function editData() {
  return {
    start: startAt(),
    end: endAt(),
    focus: input("focus").valueAsNumber,
    ratio: settings.ratio,
    style: settings.style,
    voice: settings.voice,
    lines: visible(),
  };
}
const narration = new Audio();
let lastSpeech = "";
video.addEventListener("pause", () => narration.pause());
video.addEventListener("seeked", () => {
  if (!narration.paused)
    narration.currentTime = Math.max(0, video.currentTime - startAt());
});
$("play").onclick = video.onclick = async () => {
  if (!video.paused) {
    video.pause();
    return;
  }
  if (video.currentTime >= endAt() - 0.01) video.currentTime = startAt();
  video.muted = settings.voice !== "Original";
  try {
    if (video.muted) {
      const payload = JSON.stringify(editData());
      if (lastSpeech !== payload) {
        message(
          "Preparing voice preview",
          settings.voice + " is reading your edited captions.",
          true,
        );
        const response = await fetch("/api/narration", {
          method: "POST",
          headers: {
            "X-ClipForge": "studio",
            "Content-Type": "application/json",
          },
          body: payload,
        });
        if (!response.ok)
          throw new Error(
            (await response.json()).detail || "Voice preview failed.",
          );
        const audio = await response.blob();
        if (narration.src) URL.revokeObjectURL(narration.src);
        narration.src = URL.createObjectURL(audio);
        lastSpeech = payload;
        busy = false;
        modal.close();
      }
      narration.currentTime = Math.max(0, video.currentTime - startAt());
      await Promise.all([video.play(), narration.play()]);
    } else await video.play();
  } catch (e) {
    video.pause();
    narration.pause();
    if (!(e instanceof DOMException && e.name === "AbortError")) fail(e);
  }
};
$("export").onclick = async () => {
  video.pause();
  try {
    const body = editData();
    message("Preparing export", "", true);
    const { id } = await api(
      "projects/" + project.id + "/export",
      "POST",
      JSON.stringify(body),
    );
    await wait(id);
    message(
      "Your clip is ready",
      "Saved in Projects. Download a copy to share it.",
    );
    $("message").append(link(project.id, id, "Download MP4"));
  } catch (e) {
    fail(e);
  }
};
show("home");
