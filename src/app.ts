import {
  elapsed,
  exclusions,
  findMoments,
  sentences,
  type Span,
} from "./moments";
import {
  initDesign,
  loadDesign,
  readDesign,
  requestLayout,
  draw,
} from "./captions";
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
type Word = Range & { text: string; confidence: number; suggestion?: string };
type Line = Range & { text: string; words?: Word[]; speaker?: number };
type Variant = Range & { label: string; score: number; style: string };
type Opening = { text: string; theme: string; seconds: number };
type Clip = Range & {
  removed?: number[];
  headlines?: Opening[];
  version?: number;
  found?: string;
  score?: number;
  category?: string;
  title?: string;
  band?: string;
  hook?: string;
  takeaway?: string;
  reason?: string;
  scores?: Record<string, number>;
  weaknesses?: string[];
  style?: string;
  variants?: Variant[];
  review?: { reason: string };
  analysis?: string;
};
type Report = {
  warnings: string[];
  resolution: string;
  duration: number;
  layout: string;
  style: string;
  removed: number;
};
type Project = {
  name: string;
  id: string;
  duration: number;
  clips: Clip[];
  lines: Line[];
  exports: string[];
};
let project: Project,
  lines: Line[] = [],
  busy = false,
  selected = 0;
const fit = () => settings.ratio === "fit";
const ratio = () => (fit() ? "9:16" : settings.ratio);
type SocialCopy = {
  tiktok: string;
  instagram: string;
  youtube: string;
  title: string;
  method: string;
};
type Draft = {
  brief: string;
  beforeHook?: Partial<Record<"tiktok" | "instagram" | "youtube", string>>;
  preferences?: ReturnType<typeof preferences>;
  copy?: SocialCopy;
  source?: string;
  edited?: boolean;
};
let drafts: Record<number, Draft> = {};
let settings = {
  voice: "Original",
  target: "30",
  ratio: "9:16",
  style: "Auto",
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
      const wasFit = fit();
      settings[key] = select.value;
      if (key === "ratio" && container === "custom") {
        if (fit()) input("framing").value = "Wide";
        else if (wasFit) input("framing").value = "Auto";
      }
      if (key === "style" && select.value === "Meme" && !fit()) {
        settings.ratio = "9:16";
        options(container);
      }
      if (
        key === "ratio" &&
        select.value !== "9:16" &&
        !fit() &&
        settings.style === "Meme"
      ) {
        settings.style = "Auto";
        options(container);
      }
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
    fit: "9:16 · Fit full video",
    "1:1": "1:1 · Square",
    "16:9": "16:9 · Landscape",
  });
  option("style", "Caption style", "captions", {
    Auto: "Auto · by content",
    Meme: "Meme · square on black",
    Viral: "Viral Bold",
    Premium: "Premium Minimal",
    Dynamic: "Dynamic Entertainment",
    Cinematic: "Cinematic Storytelling",
    Educational: "Educational",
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
        lines: lines.map(({ start, end, text }) => ({ start, end, text })),
        finish: finishSettings(),
        clips: project.clips,
        focus: input("focus").value,
        settings,
        selected,
        drafts,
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
modal.onclose = () =>
  $("message")
    .querySelectorAll("video")
    .forEach((v) => v.pause());
modal.oncancel = (e) => {
  if (busy) e.preventDefault();
};
$("close").onclick = () => modal.close();
$("help").onclick = () =>
  message(
    "How ClipForge works",
    "Choose an English video up to 2 hours long. Whisper transcribes it locally. ClipForge checks opening hooks, complete thoughts, topic overlap and delivery. A score is an editing guide. Voice numbers are estimates. Choose 9:16 · Fit full video to keep the entire picture with black bars. Choose Descriptions to draft social copy for the selected clip. Review the cut, fix any captions and export an MP4. Projects keep source files and finished exports on this Mac. Draft edits autosave in this browser.",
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
    if (state.done) return state.report as Report | undefined;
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
    drafts = draft?.drafts ?? {};
    if (draft) {
      project.clips = draft.clips;
      settings = { voice: "Original", ...draft.settings };
    }
    const byTime = new Map(project.lines.map((l) => [l.start, l]));
    lines =
      draft?.lines?.map((l: Line) => ({ ...byTime.get(l.start), ...l })) ??
      project.lines;
    loadDesign(draft?.finish?.design);
    input("vertical").value = draft?.finish?.vertical ?? 25;
    input("meme").value = draft?.finish?.meme ?? "";
    input("zone").value = draft?.finish?.zone ?? 68;
    input("framing").value = fit()
      ? "Wide"
      : (draft?.finish?.framing ?? (draft ? "Manual" : "Auto"));
    input("enhance").checked = draft?.finish?.enhance ?? true;
    input("tighten").checked = draft?.finish?.tighten ?? true;
    $("filename").textContent = project.name;
    input("focus").value = draft?.focus ?? "50";
    show("edit");
    video.src = "/api/projects/" + id + "/video";
    options("custom");
    populate(draft?.selected ?? 0);
  } catch (e) {
    fail(e);
  }
}
function populate(index: number) {
  $("moments").replaceChildren();
  project.clips.forEach(({ start, end }, i) => {
    const b = document.createElement("button");
    const info = project.clips[i];
    b.textContent =
      (info.score
        ? info.score + "/100 · " + info.category
        : info.found || "Manual review") +
      " · " +
      timestamp(start) +
      " – " +
      timestamp(end);
    b.onclick = () => {
      selected = i;
      previewLimit = Infinity;
      Array.from($("moments").children).forEach((el) =>
        el.classList.toggle("active", el === b),
      );
      input("start").value = String(info.start);
      input("end").value = String(info.end);
      trim();
    };
    $("moments").append(b);
  });
  const chosen = $("moments").querySelectorAll("button")[index];
  chosen.click();
  $("moments").scrollTop =
    chosen.offsetTop -
    ($("moments").firstElementChild as HTMLElement).offsetTop;
}
function finishSettings() {
  return {
    design: readDesign(),
    meme: input("meme").value,
    vertical: Number(input("vertical").value),
    zone: Number(input("zone").value),
    framing: fit() ? "Wide" : input("framing").value,
    enhance: input("enhance").checked,
    tighten: input("tighten").checked,
  };
}
const resolvedStyle = () =>
  settings.style === "Auto"
    ? project.clips[selected].style || "Viral"
    : settings.style;
initDesign(
  () => {
    refresh();
    saveDraft();
  },
  resolvedStyle,
  (style) => {
    settings.style = style;
    options("custom");
  },
);
$("zone").oninput = () => {
  refresh();
  saveDraft();
};
for (const id of ["framing", "enhance", "tighten"])
  $(id).onchange = () => {
    if (id === "framing" && ratio() === "9:16") {
      settings.ratio = input("framing").value === "Wide" ? "fit" : "9:16";
      options("custom");
    }
    refresh();
    saveDraft();
  };
function editorialInfo(clip: Clip) {
  const label = $("moments").children[selected];
  const original = clip.variants?.[0];
  const changed =
    original && (clip.start !== original.start || clip.end !== original.end);
  label.textContent =
    (clip.score
      ? (changed ? "Adjusted · " : clip.score + "/100 · ") + clip.category
      : clip.found || "Manual review") +
    "  ·  " +
    timestamp(clip.start) +
    " – " +
    timestamp(clip.end);
  const body = $("storyBody");
  body.replaceChildren();
  const detail = (s: string) => {
    const p = document.createElement("p");
    p.textContent = s;
    body.append(p);
  };
  if (clip.score) {
    detail(clip.title || "");
    detail(
      clip.band +
        " · " +
        clip.analysis +
        ". Scores refer to the original suggestion and do not predict views.",
    );
    detail(clip.reason || "");
    if (clip.review) detail(clip.review.reason);
    detail("Closing thought — " + clip.takeaway);
    for (const [key, value] of Object.entries(clip.scores || {}))
      detail(key + " · " + value);
  } else
    detail("No ranked suggestion for this range. Review the trim manually.");
  clip.weaknesses?.forEach(detail);
  const menu = $("version") as HTMLSelectElement;
  menu.replaceChildren();
  $("versions").hidden = !clip.score;
  if (!clip.score) return;
  const choices = [...(clip.variants || [])];
  for (const [label, style] of [
    ["Minimal", "Premium"],
    ["High energy", "Dynamic"],
    ["Storytelling", "Cinematic"],
  ])
    if (original && original.style !== style)
      choices.push({ ...original, label, style });
  menu.add(new Option("Choose a version", ""));
  for (const [i, v] of choices.entries())
    menu.add(
      new Option(
        v.label +
          " · " +
          Math.round(v.end - v.start) +
          "s" +
          (v.label === "Shorter opening" ? " · " + v.score + "/100" : ""),
        String(i),
      ),
    );
  menu.onchange = () => {
    if (!menu.value) return;
    const v = choices[Number(menu.value)];
    input("start").value = String(v.start);
    input("end").value = String(v.end);
    settings.style = v.style;
    options("custom");
    trim();
  };
}
function trim() {
  video.pause();
  previewLimit = Infinity;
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
  Object.assign(project.clips[selected], { start: a, end: b });
  editorialInfo(project.clips[selected]);
  input("seek").min = String(a);
  input("seek").max = String(b);
  video.currentTime = a;
  rows();
  refresh();
  saveDraft();
}
const current = () => project.clips[selected];
let cuts: Span[] = [];
let previewLimit = Infinity;
const kept = () =>
  visible().filter((line) => !current().removed?.includes(line.start));
function rows() {
  const removed = (current().removed ??= []);
  cuts = exclusions(visible(), removed, startAt(), endAt());
  $("restore").hidden = !removed.length;
  $("kept").textContent =
    elapsed(endAt(), startAt(), cuts).toFixed(1) + "s before auto trims";
  $("cutBar").replaceChildren();
  for (const cut of cuts) {
    const bar = document.createElement("span");
    bar.style.left =
      ((cut.start - startAt()) * 100) / (endAt() - startAt()) + "%";
    bar.style.width =
      ((cut.end - cut.start) * 100) / (endAt() - startAt()) + "%";
    $("cutBar").append(bar);
  }

  const displayed = visible();
  $("lines").innerHTML = displayed.length
    ? ""
    : "<p>No speech detected here. Move the playhead and click Add to create a caption.</p>";
  for (const c of displayed) {
    const row = document.createElement("div");
    row.innerHTML =
      '<footer><button></button><button aria-label="Remove caption">×</button></footer><textarea rows="2" maxlength="300" aria-label="Caption text"></textarea>';
    const [seek, remove] = row.querySelectorAll("button");
    const disabled = removed.includes(c.start);
    const cut = document.createElement("button");
    cut.textContent = disabled ? "Restore" : "Cut";
    cut.className = "splice";
    cut.title = disabled
      ? "Restore footage"
      : "Remove this time range from video and audio";
    remove.title = "Delete caption only";
    remove.disabled = disabled;
    remove.before(cut);
    row.classList.toggle("removed", disabled);
    cut.onclick = () => {
      video.pause();
      const next = disabled
        ? removed.filter((t) => t !== c.start)
        : [...removed, c.start];
      if (
        elapsed(
          endAt(),
          startAt(),
          exclusions(displayed, next, startAt(), endAt()),
        ) < 0.25
      ) {
        message(
          "Keep at least a quarter second",
          "Restore another section first.",
        );
        return;
      }
      current().removed = next;
      rows();
      refresh();
      saveDraft();
    };
    seek.textContent =
      timestamp(c.start) + (c.speaker ? " · Voice " + c.speaker : "");
    const uncertain = c.words?.filter(
      (w) => w.confidence < 0.55 || w.suggestion,
    );
    if (uncertain?.length) {
      seek.textContent += " · Verify";
      seek.title =
        "Check transcription: " +
        uncertain
          .map((w) =>
            w.suggestion ? w.text + " (possibly " + w.suggestion + ")" : w.text,
          )
          .join(" ");
    }
    seek.onclick = () => {
      video.pause();
      video.currentTime = Math.max(startAt(), c.start);
    };
    remove.onclick = () => {
      if (project.clips.some((clip) => clip.removed?.includes(c.start))) {
        c.text = "";
        rows();
        refresh();
        saveDraft();
        return;
      }
      lines = lines.filter((x) => x !== c);
      rows();
      refresh();
      saveDraft();
    };
    const field = row.querySelector("textarea")!;
    field.disabled = disabled;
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
  $("lines").children[visible().indexOf(c)]?.querySelector("textarea")?.focus();
};
$("vertical").oninput = () => {
  refresh();
  saveDraft();
};
$("meme").oninput = () => {
  sub();
  saveDraft();
};
function refresh() {
  const full = fit() || input("framing").value === "Wide";
  const meme = settings.style === "Meme" && !full;
  $("memePanel").hidden = settings.style !== "Meme";
  input("focus").disabled = full;
  $("stage").classList.toggle("fit", full);
  $("memeY").hidden = !meme || video.videoHeight <= video.videoWidth;
  $("stage").classList.toggle("meme", meme);
  $("stage").classList.toggle("memeText", settings.style === "Meme");
  input("framing").disabled = meme;
  $("voiceNote").hidden = settings.voice === "Original";
  const [w, h] = ratio().split(":").map(Number);
  const stage = $("stage");
  stage.style.aspectRatio = w + "/" + h;
  stage.style.width = "min(100cqw," + (100 * w) / h + "cqh)";
  video.style.objectFit = full ? "contain" : "cover";
  $("sub").style.top =
    meme && input("zone").value === "68" ? "58.5%" : input("zone").value + "%";
  video.style.objectPosition = full
    ? "center"
    : input("focus").value +
      "% " +
      (meme ? input("vertical").value + "%" : "center");
  $("position").textContent = input("zone").value + "%";
  $("art").style.top = $("sub").style.top;
  updateTitle();
  const style = resolvedStyle();
  requestLayout(style, () =>
    api("layout", "POST", JSON.stringify({ ...editData(), style })),
  );
  sub();
}
let active: Line | undefined;
function sub() {
  const t = video.currentTime;
  showTitle(t);
  const cue = lines.find((c) => c.start <= t && c.end > t);
  const caption = $("sub");
  draw(t);
  caption.textContent = "";
  if (settings.style === "Meme") {
    caption.textContent = input("meme").value.trim() || cue?.text || "";
    const width = $("stage").clientWidth;
    caption.style.fontSize = width * 0.0565 + "px";
    let px = width * 0.0565;
    while (px > 5 && caption.scrollHeight > px * 2.9) {
      px -= 0.5;
      caption.style.fontSize = px + "px";
    }
  }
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
  const skipped = cuts.find(
    (c) => video.currentTime >= c.start && video.currentTime < c.end,
  );
  if (skipped) video.currentTime = skipped.end;
  if (
    video.currentTime >= endAt() ||
    elapsed(video.currentTime, startAt(), cuts) >= previewLimit
  ) {
    video.pause();
    video.currentTime = startAt();
  }
  sub();
  if (!video.paused) requestAnimationFrame(tick);
}
video.onended = () => {
  video.currentTime = startAt();
};
video.onplay = () => {
  $("play").innerHTML = '<i data-lucide="pause"></i>';
  icons();
  tick();
};
video.onpause = () => {
  previewLimit = Infinity;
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
$("focus").oninput = () => {
  input("framing").value = "Manual";
  refresh();
};
$("focus").onchange = saveDraft;
$("seek").oninput = () => {
  video.currentTime = input("seek").valueAsNumber;
};
function editData() {
  return {
    start: startAt(),
    end: endAt(),
    ...finishSettings(),
    focus: input("focus").valueAsNumber,
    ratio: ratio(),
    style: resolvedStyle(),
    voice: settings.voice,
    lines: kept(),
    exclude: cuts,
    opening: opening(),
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
async function renderOne(body: ReturnType<typeof editData>) {
  const { id } = await api(
    "projects/" + project.id + "/export",
    "POST",
    JSON.stringify(body),
  );
  const report = await wait(id);

  return { id, report };
}
$("export").onclick = async () => {
  video.pause();
  try {
    if (elapsed(endAt(), startAt(), cuts) < 0.25) {
      message("Restore a section before exporting");
      return;
    }
    message("Preparing export", "", true);
    const { id, report } = await renderOne(editData());
    message(
      report?.warnings.length ? "Review your clip" : "Your clip is ready",
      report
        ? [
            report.resolution,
            report.duration + "s",
            report.layout,
            report.style === report.layout ? "Square on black" : report.style,
            report.removed + "s trimmed",
          ].join(" · ")
        : "Saved in Projects.",
    );
    if (report)
      for (const warning of report.warnings) {
        const p = document.createElement("p");
        p.textContent = warning;
        $("message").append(p);
      }
    const rendered = document.createElement("video");
    rendered.controls = true;
    rendered.playsInline = true;
    rendered.src =
      "/api/projects/" + project.id + "/export/" + id + "?preview=true";
    $("message").append(rendered);
    $("message").append(link(project.id, id, "Download MP4"));
  } catch (e) {
    fail(e);
  }
};
show("home");

const social = $("social") as HTMLDialogElement;
let platform: keyof Pick<SocialCopy, "tiktok" | "instagram" | "youtube"> =
  "tiktok";
const draftForClip = () => (drafts[selected] ??= { brief: "" });
function preferences() {
  return {
    tone: input("tone").value,
    length: input("length").value,
    cta: input("cta").value,
    hashtags: input("hashtags").checked,
  };
}
function sourceText() {
  const words = kept()
    .map((c) => {
      if (c.words?.map((w) => w.text).join(" ") === c.text)
        return c.words
          .filter((w) => w.end > startAt() && w.start < endAt())
          .map((w) => w.text)
          .join(" ");
      return c.text;
    })
    .join(" ")
    .trim();
  return {
    ...preferences(),
    transcript: words,
    headline:
      opening().text || (settings.style === "Meme" ? input("meme").value : ""),
    context: input("brief").value.trim(),
  };
}
function sourceKey() {
  return JSON.stringify([startAt(), endAt(), sourceText()]);
}
const countCopy = () => {
  $("charcount").textContent = input("copyText").value.length + " characters";
};
function displayCopy() {
  const draft = draftForClip();
  const copy = draft.copy;
  $("drafts").hidden = !copy;
  $("undoHook").hidden = !draft.beforeHook?.[platform];
  $("socialstatus").textContent = !copy
    ? ""
    : draft.source !== sourceKey()
      ? "Clip or settings changed. Regenerate to update your drafts."
      : copy.method +
        " · Saved in this browser. Review details before sharing.";
  if (!copy) return;
  input("ytTitle").value = copy.title;
  input("copyText").value = copy[platform];
  $("headlineRow").hidden = $("copyTitle").hidden = platform !== "youtube";
  document
    .querySelectorAll<HTMLButtonElement>("#platforms button")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.name === platform)),
    );
  countCopy();
}
$("describe").onclick = () => {
  video.pause();
  input("brief").value = draftForClip().brief;
  const prefs = draftForClip().preferences;
  input("tone").value = prefs?.tone ?? "Conversational";
  input("length").value = prefs?.length ?? "Detailed";
  input("hashtags").checked = prefs?.hashtags ?? true;
  input("cta").value = prefs?.cta ?? "";
  $("openers").removeAttribute("open");
  $("hooks").replaceChildren();
  const excerpts = sourceText()
    .transcript.split(/(?<=[.!?])\s+/)
    .filter((s) => s.length > 8 && s.length < 180);
  const options = [
    ...new Set(
      [
        excerpts.find((s) => s.endsWith("?")),
        excerpts[0],
        excerpts.find((s) => /\d/.test(s)),
        excerpts.at(-1),
        ...excerpts,
      ].filter(Boolean),
    ),
  ].slice(0, 4);
  $("openers").hidden = !options.length;
  for (const excerpt of options) {
    const b = document.createElement("button");
    b.textContent = excerpt!;
    b.onclick = () => {
      const field = input("copyText");
      const draft = draftForClip();
      draft.beforeHook ??= {};
      draft.beforeHook[platform] = field.value;
      $("undoHook").hidden = false;
      const first = field.value.split(/(?<=[.!?])\s+|\n/)[0];
      field.setSelectionRange(0, first.length);
      if (first !== excerpt) {
        const rest = field.value.slice(first.length);
        if (rest.includes(excerpt!))
          field.value =
            excerpt! + "\n\n" + first + rest.replace(excerpt!, "").trimEnd();
        else field.setRangeText(excerpt!, 0, first.length, "end");
      }
      field.dispatchEvent(new Event("input"));
      field.focus();
    };
    $("hooks").append(b);
  }
  $("socialsource").textContent =
    "Clip " +
    (selected + 1) +
    " · " +
    timestamp(startAt()) +
    " – " +
    timestamp(endAt()) +
    " · " +
    (sourceText().transcript
      ? "Uses your edited captions."
      : "Add context if there’s no dialogue.");
  displayCopy();
  social.showModal();
};
$("undoHook").onclick = () => {
  const draft = draftForClip();
  if (!draft.copy || !draft.beforeHook?.[platform]) return;
  draft.copy[platform] = draft.beforeHook[platform]!;
  delete draft.beforeHook[platform];
  displayCopy();
  saveDraft();
};
$("dismiss").onclick = () => social.close();
for (const key of ["brief", "length", "tone", "hashtags", "cta"])
  $(key).oninput = () => {
    draftForClip().preferences = preferences();
    draftForClip().brief = input("brief").value;
    displayCopy();
    saveDraft();
  };
$("generate").onclick = async () => {
  const draft = draftForClip();
  if (
    draft.edited &&
    !confirm("Replace your edited descriptions for this clip?")
  )
    return;
  const source = sourceText();
  if (!source.transcript && !source.context && !source.headline) {
    $("socialstatus").textContent =
      "Describe the video above to generate captions for a silent clip.";
    return;
  }
  const key = sourceKey();
  const previous = JSON.stringify(draft.copy);
  const owner = drafts;
  const id = selected;
  const button = $("generate") as HTMLButtonElement;
  button.disabled = true;
  $("socialstatus").textContent = "Writing three drafts on your Mac…";
  try {
    const copy = await api("descriptions", "POST", JSON.stringify(source));
    if (
      owner !== drafts ||
      id !== selected ||
      key !== sourceKey() ||
      (previous !== JSON.stringify(draft.copy) &&
        !confirm("Replace your edited descriptions with the new drafts?"))
    )
      return;
    Object.assign(draft, { copy, source: key, edited: false, beforeHook: {} });
    displayCopy();
    saveDraft();
  } catch (e) {
    $("socialstatus").textContent =
      e instanceof Error ? e.message : "Could not generate. Try again.";
  } finally {
    button.disabled = false;
  }
};
document.querySelectorAll<HTMLButtonElement>("#platforms button").forEach(
  (b) =>
    (b.onclick = () => {
      platform = b.dataset.name as typeof platform;
      displayCopy();
    }),
);
$("copyText").oninput = $("ytTitle").oninput = () => {
  const draft = draftForClip();
  if (!draft.copy) return;
  draft.copy[platform] = input("copyText").value;
  draft.copy.title = input("ytTitle").value;
  draft.edited = true;
  countCopy();
  saveDraft();
};
async function copyField(id: string) {
  const field = input(id);
  try {
    await navigator.clipboard.writeText(field.value);
    $("socialstatus").textContent = "Copied to clipboard.";
  } catch {
    field.select();
    $("socialstatus").textContent = "Text selected. Press ⌘C to copy.";
  }
}
$("copyTitle").onclick = () => copyField("ytTitle");
$("copyPost").onclick = () => copyField("copyText");

$("restore").onclick = () => {
  video.pause();
  current().removed = [];
  rows();
  refresh();
  saveDraft();
};
$("showGuides").onclick = () => {
  $("guides").hidden = !$("guides").hidden;
  $("showGuides").setAttribute("aria-pressed", String(!$("guides").hidden));
};
const finder = $("finder") as HTMLDialogElement;
$("findMoment").onclick = () => {
  video.pause();
  input("searchText").value = "";
  input("signal").value = "All speech";
  finder.showModal();
  search();
  input("searchText").focus();
};
$("closeFinder").onclick = () => finder.close();
$("searchText").oninput = $("signal").onchange = search;
function search() {
  const matches = findMoments(
    lines,
    input("searchText").value,
    input("signal").value,
  );
  $("matches").replaceChildren();
  $("matchCount").textContent = matches.length
    ? matches.length + " matches"
    : "No matching speech. Try another word or filter.";
  let offset = 0;
  function more() {
    for (const match of matches.slice(offset, offset + 40)) {
      const button = document.createElement("button"),
        time = document.createElement("strong");
      time.textContent = timestamp(match.start);
      button.append(time, match.text);
      button.onclick = () => {
        const a = Math.max(
          0,
          Math.min(match.start - 0.08, project.duration - 0.25),
        );
        const target = a + Number(input("window").value);
        const ends = sentences(lines).filter(
          (s) => s.end >= a + 0.25 && Math.abs(s.end - target) <= 5,
        );
        const b = Math.min(
          project.duration,
          ends.sort(
            (x, y) => Math.abs(x.end - target) - Math.abs(y.end - target),
          )[0]?.end ?? target,
        );
        project.clips.push({
          start: a,
          end: b,
          found: match.text.slice(0, 34) + (match.text.length > 34 ? "…" : ""),
        });
        finder.close();
        populate(project.clips.length - 1);
      };
      $("matches").append(button);
    }
    offset += 40;
    if (offset < matches.length) {
      const next = document.createElement("button");
      next.textContent = "More results";
      next.onclick = () => {
        next.remove();
        more();
      };
      $("matches").append(next);
    }
  }
  more();
}
const hookLab = $("hookLab") as HTMLDialogElement;
const titleImage = $("headingArt") as HTMLImageElement;
function opening() {
  const clip = current();
  const cards = (clip.headlines ??= ["", ""].map((text) => ({
    text,
    seconds: 3,
    theme: "Paper",
  })));
  return cards[clip.version ?? 0];
}
let titleKey = "",
  titleUrl = "";
function showTitle(t: number) {
  titleImage.hidden =
    !titleUrl || elapsed(t, startAt(), cuts) >= opening().seconds;
}
async function updateTitle() {
  const card = opening();
  const key = JSON.stringify([ratio(), card]);
  $("hookEditor").textContent = card.text.trim()
    ? "Hook " + (current().version ? "B" : "A")
    : "Edit hook";
  if (key === titleKey) return;
  titleKey = key;
  if (titleUrl) URL.revokeObjectURL(titleUrl);
  titleUrl = "";
  titleImage.hidden = true;
  if (!card.text.trim()) return;
  try {
    const res = await fetch(
      "/api/opening?ratio=" + encodeURIComponent(ratio()),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-ClipForge": "studio",
        },
        body: JSON.stringify(card),
      },
    );
    if (!res.ok) throw new Error("Check your headline and local server.");
    const blob = await res.blob();
    if (key !== titleKey) return;
    titleUrl = URL.createObjectURL(blob);
    titleImage.src = titleUrl;
    showTitle(video.currentTime);
  } catch (e) {
    if (key === titleKey) {
      titleKey = "";
      fail(e);
    }
  }
}
function loadHeading() {
  const card = opening();
  input("hookText").value = card.text;
  input("theme").value = card.theme;
  input("hold").value = String(card.seconds);
  const [a, b] = current().headlines!;
  ($("both") as HTMLButtonElement).disabled =
    a.text.trim() === b.text.trim() &&
    (!a.text.trim() || (a.theme === b.theme && a.seconds === b.seconds));
  $("hookA").setAttribute("aria-pressed", String(!current().version));
  $("hookB").setAttribute("aria-pressed", String(!!current().version));
  const first = kept().find((c) => c.text.trim());
  const delay = first
    ? elapsed(Math.max(first.start, startAt()), startAt(), cuts)
    : 0;
  $("openingNote").textContent = [
    first
      ? "First caption at " + delay.toFixed(1) + "s."
      : "No spoken captions in this cut.",
    delay > 1 ? "Check whether the opening needs a tighter trim." : "",
    card.text.trim() && Number(input("zone").value) < 40
      ? "Raise the caption height percentage to prevent overlap."
      : "",
    card.text.trim().split(/\s+/).length > card.seconds * 5
      ? "Try fewer words or more time."
      : "",
  ].join(" ");
}
$("hookEditor").onclick = () => {
  video.pause();
  video.currentTime = startAt();
  loadHeading();
  const options = sentences(kept()).filter((s) => s.text.length <= 100);
  const suggestions = [
    ...new Set(
      [
        options.find((s) => s.text.includes("?")),
        options.find((s) => /\d/.test(s.text)),
        options[0],
        options.at(-1),
        ...options,
      ].filter(Boolean),
    ),
  ].slice(0, 5);
  $("picks").replaceChildren();
  $("pickLabel").hidden = !suggestions.length;
  for (const s of suggestions) {
    const btn = document.createElement("button");
    btn.textContent = s!.text;
    btn.onclick = () => {
      opening().text = s!.text;
      loadHeading();
      saveDraft();
    };
    $("picks").append(btn);
  }
  hookLab.showModal();
};
for (const id of ["hookText", "hold", "theme"])
  $(id).oninput = () => {
    Object.assign(opening(), {
      text: input("hookText").value,
      seconds: Number(input("hold").value),
      theme: input("theme").value,
    });
    loadHeading();
    saveDraft();
  };
for (const [i, id] of ["hookA", "hookB"].entries())
  $(id).onclick = () => {
    current().version = i;
    loadHeading();
    saveDraft();
  };
hookLab.onclose = () => {
  updateTitle();
  saveDraft();
};
$("closeHook").onclick = () => hookLab.close();
function audition(seconds: number) {
  video.currentTime = cuts[0]?.start === startAt() ? cuts[0].end : startAt();
  previewLimit = seconds;
  if (video.paused) $("play").click();
}
$("testHook").onclick = () => audition(3);
$("audition").onclick = () => {
  hookLab.close();
  updateTitle();
  audition(opening().seconds);
};

$("both").onclick = async () => {
  hookLab.close();
  video.pause();
  if (elapsed(endAt(), startAt(), cuts) < 0.25) {
    message("Restore a section before exporting");
    return;
  }
  const results: { id: string; report?: Report }[] = [];
  try {
    for (const card of current().headlines!) {
      message(
        "Rendering version " + (results.length ? "B" : "A"),
        "Both exports will be saved in Projects.",
        true,
      );
      results.push(await renderOne({ ...editData(), opening: card }));
    }
    message(
      "Compare your openings",
      "Both MP4s are in Projects. Review each version before posting.",
    );
    const pair = document.createElement("div");
    pair.className = "duo";
    for (const [i, { id, report }] of results.entries()) {
      const box = document.createElement("div"),
        player = document.createElement("video");
      const letter = i ? "B" : "A";
      player.controls = true;
      player.playsInline = true;
      player.src =
        "/api/projects/" + project.id + "/export/" + id + "?preview=true";
      player.onplay = () =>
        pair.querySelectorAll("video").forEach((v) => {
          if (v !== player) v.pause();
        });
      box.append(player, link(project.id, id, "Download " + letter));
      for (const warning of report?.warnings ?? []) {
        const p = document.createElement("p");
        p.textContent = warning;
        box.append(p);
      }
      pair.append(box);
    }
    $("message").append(pair);
  } catch (e) {
    fail(e);
    if (results.length)
      $("message").append(link(project.id, results[0].id, "Download A"));
  }
};
