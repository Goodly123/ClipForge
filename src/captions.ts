const el = (id: string) => document.getElementById(id)!;
const panel = el("design");
const defaults = {
  count: 10,
  seconds: 5,
  rows: 3,
  size: 100,
  family: "Preset",
  case: "Preset",
  highlight: "Preset",
  motion: "Preset",
  align: "Center",
  keywords: "",
  color: null,
  accent: null,
  box: "#080a10",
  opacity: -1,
  stroke: -1,
  offset: 0,
};
type Design = Omit<typeof defaults, "color" | "accent"> & {
  color: string | null;
  accent: string | null;
};
let design: Record<string, string | number | null> = { ...defaults };
export const readDesign = () => design;
const ranges: Record<string, [string, number, number, string, number?]> = {
  count: ["Words per caption", 1, 20, ""],
  seconds: ["Time limit", 1, 10, " s", 0.5],
  rows: ["Max lines", 1, 4, ""],
  size: ["Type size", 55, 160, "%"],
  stroke: ["Outline", -1, 10, "%"],
  opacity: ["Background", -1, 100, "%"],
  offset: ["Timing", -1000, 1000, " ms", 50],
};
const menus: Record<string, string[]> = {
  family: ["Font", "Preset", "Anton", "Inter"],
  case: ["Letter case", "Preset", "Original", "Upper", "Lower"],
  highlight: ["Highlight", "Preset", "Active", "Keyword", "None"],
  motion: ["Animation", "Preset", "Pop", "Fade", "Still"],
  align: ["Alignment", "Center", "Left", "Right"],
};

const field = (key: string) => el("design-" + key) as HTMLInputElement;
function sync() {
  for (const [key, value] of Object.entries(design)) {
    const input = field(key);
    if (!input) continue;
    input.value = String(value ?? (key === "color" ? "#ffffff" : "#ffdb3d"));
    if (ranges[key])
      el("out-" + key).textContent =
        value === -1 ? "Preset" : value + ranges[key][3];
  }
  el("saveLook").textContent = "Save look";
  el("countSummary").textContent =
    design.count + " words · " + design.rows + " lines";
  el("keywordField").hidden = design.highlight !== "Keyword";
}
export function loadDesign(saved?: Partial<Design>) {
  design = { ...defaults, ...saved };
  sync();
}
export function initDesign(
  changed: () => void,
  getStyle: () => string,
  setStyle: (style: string) => void,
) {
  const slider = (key: string) => {
    const [label, min, max, , step] = ranges[key];
    return (
      "<label>" +
      label +
      '<output id="out-' +
      key +
      '"></output><input id="design-' +
      key +
      '" type="range" min="' +
      min +
      '" max="' +
      max +
      '" step="' +
      (step ?? 1) +
      '"></label>'
    );
  };
  const menu = (key: string) => {
    const [label, ...items] = menus[key];
    return (
      "<label>" +
      label +
      '<select id="design-' +
      key +
      '">' +
      items.map((i) => "<option>" + i + "</option>").join("") +
      "</select></label>"
    );
  };
  el("controls").innerHTML =
    ["count", "seconds", "rows", "size"].map(slider).join("") +
    '<div class="duo">' +
    ["family", "case", "highlight", "motion"].map(menu).join("") +
    '</div><label id="keywordField">Keywords<input id="design-keywords" maxlength="120" placeholder="Auto or type words"></label>' +
    menu("align") +
    '<div class="palette">' +
    ["color", "accent", "box"]
      .map(
        (k, i) =>
          "<label>" +
          ["Text", "Accent", "Box"][i] +
          '<input type="color" id="design-' +
          k +
          '"></label>',
      )
      .join("") +
    "</div>" +
    ["stroke", "opacity", "offset"].map(slider).join("");
  for (const key of Object.keys(defaults)) {
    const f = field(key);
    f.oninput = () => {
      design[key] = ranges[key] ? f.valueAsNumber : f.value;
      sync();
      changed();
    };
  }
  const looks: Record<string, Partial<Design>> = {
    Burst: {
      count: 3,
      rows: 2,
      highlight: "Active",
      motion: "Pop",
      family: "Anton",
      case: "Upper",
    },
    Story: {
      count: 16,
      seconds: 8,
      rows: 4,
      family: "Inter",
      case: "Original",
      highlight: "None",
      opacity: 72,
      motion: "Fade",
      stroke: 0,
    },
    Karaoke: {
      count: 12,
      highlight: "Active",
      motion: "Still",
      opacity: 70,
      stroke: 0,
      family: "Inter",
      case: "Original",
    },
    Reset: {},
  };
  for (const [name, look] of Object.entries(looks)) {
    const b = document.createElement("button");
    b.textContent = name;
    b.onclick = () => {
      loadDesign(look);
      changed();
    };
    el("looks").append(b);
  }
  el("saveLook").onclick = () => {
    localStorage.setItem(
      "cf-look",
      JSON.stringify({
        design,
        style: getStyle(),
        zone: (el("zone") as HTMLInputElement).value,
      }),
    );
    el("useLook").removeAttribute("disabled");
    el("saveLook").textContent = "Saved ✓";
  };
  el("useLook").toggleAttribute("disabled", !localStorage.getItem("cf-look"));
  el("useLook").onclick = () => {
    const saved = JSON.parse(localStorage.getItem("cf-look")!);
    (el("zone") as HTMLInputElement).value = saved.zone;
    if (saved.style) setStyle(saved.style);
    loadDesign(saved.design);
    changed();
  };
  sync();
}
type Cue = {
  start: number;
  end: number;
  size: number;
  times: number[];
  marks: number[];
  rows: {
    x: number;
    y: number;
    width: number;
    words: { i: number; x: number; text: string }[];
  }[];
};
type Plan = {
  width: number;
  height: number;
  offset: number;
  highlight: string;
  family: string;
  motion: string;
  color: string;
  accent: string;
  stroke: number;
  box: string;
  opacity: number;
  cues: Cue[];
};
let plan: Plan | undefined,
  timer = 0,
  revision = 0;
const canvas = el("art") as HTMLCanvasElement;
const ctx = canvas.getContext("2d")!;
export function requestLayout(style: string, fetchPlan: () => Promise<Plan>) {
  const rev = ++revision;
  clearTimeout(timer);
  panel.hidden = canvas.hidden = ["Meme", "Off"].includes(style);
  plan = undefined;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (panel.hidden) return;
  timer = window.setTimeout(async () => {
    try {
      const next = await fetchPlan();
      if (rev !== revision) return;
      for (const key of ["color", "accent"] as const) {
        if (!design[key])
          field(key).value = next[key] === "white" ? "#ffffff" : next[key];
      }
      plan = next;
      canvas.width = next.width;
      canvas.height = next.height;
      el("layoutNote").textContent = next.cues.some(
        (c) => c.size < next.width * 0.025,
      )
        ? "Small text detected. Reduce words or add lines."
        : "Phrases break at pauses, sentences and speaker changes.";
      draw((el("video") as HTMLVideoElement).currentTime);
    } catch {
      if (rev === revision)
        el("layoutNote").textContent =
          "Preview unavailable. Check your trim and local server.";
    }
  }, 80);
}
export function draw(time: number) {
  const p = plan;
  if (!p) return;
  const t = time - p.offset;
  const c = p.cues.find((c) => c.start <= t && t < c.end);
  ctx.clearRect(0, 0, p.width, p.height);
  if (!c) return;
  const index = c.times.filter((s) => s <= t).length - 1;
  const age = t - (p.highlight === "Active" ? c.times[index] : c.start);
  ctx.save();
  if (p.motion === "Pop") {
    const k = 1 / (1 - 0.045 * Math.max(0, 1 - age / 0.15));
    ctx.translate(p.width / 2, p.height / 2);
    ctx.scale(k, k);
    ctx.translate(-p.width / 2, -p.height / 2);
  }
  if (p.motion === "Fade")
    ctx.globalAlpha = Math.min(1, 0.3 + Math.min(t - c.start, c.end - t) * 7);
  ctx.font =
    p.family === "Anton"
      ? c.size + "px Anton"
      : "680 " + c.size + 'px "Inter Variable"';
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  ctx.lineWidth = c.size * p.stroke * 0.02;
  for (const row of c.rows) {
    if (p.opacity) {
      ctx.save();
      ctx.globalAlpha *= p.opacity / 100;
      ctx.fillStyle = p.box;
      ctx.beginPath();
      ctx.roundRect(
        row.x - 12,
        row.y - c.size * 0.7,
        row.width + 24,
        c.size * 1.4,
        10,
      );
      ctx.fill();
      ctx.restore();
    }
    for (const w of row.words) {
      ctx.fillStyle = (
        p.highlight === "Active"
          ? index === w.i
          : p.highlight === "Keyword" && c.marks.includes(w.i)
      )
        ? p.accent
        : p.color;
      if (p.stroke) ctx.strokeText(w.text, row.x + w.x, row.y);
      ctx.fillText(w.text, row.x + w.x, row.y);
    }
  }
  ctx.restore();
}
