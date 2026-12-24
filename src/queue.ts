import { waiting, discard, stage, sendExports } from "./exports";
type Settings = { target: string; ratio: string; style: string; voice: string };
export type Job = {
  detail?: string;
  pair?: string;
  variant?: string;
  id: string;
  project: string;
  name: string;
  kind: string;
  status?: string;
  position?: number;
  done?: boolean;
  error?: string;
};
type Upload = { file?: File; url?: string; settings: Settings; job: Job };
const el = (id: string) => document.getElementById(id)!;
const fileInput = el("file") as HTMLInputElement;
const done = (job: Job) => !!(job.done || job.error);
const label = (e: unknown) =>
  e instanceof Error ? e.message : "Please try again.";

export function initQueue(
  api: (path: string, method?: string, body?: BodyInit) => Promise<any>,
  settings: () => Settings,
  show: () => void,
  open: (id: string) => void,
  preview: (jobs: Job[]) => void,
) {
  let remote: Job[] = [];
  let filter = "All";
  const matches = (job: Job) =>
    filter === "All" || (job.kind === "Export") === (filter === "Exports");
  function switchFilter(value: string) {
    filter = value;
    last = "";
    render();
  }
  for (const btn of document.querySelectorAll<HTMLButtonElement>(
    "#jobTabs button",
  ))
    btn.onclick = () => switchFilter(btn.dataset.filter!);
  el("viewExports").onclick = () => {
    el("queueTab").click();
    switchFilter("Exports");
  };

  const uploads = new Map<string, Upload>();
  let transferring = false,
    serial = 0,
    revision = 0,
    last = "",
    timer = 0,
    autoOpen: Upload | undefined;
  let offline = false;
  // Already running servers keep their worker and expose only individual job status.
  // A local handoff file contains IDs only and is ignored by upgraded servers.
  let handoffKey = "";
  let legacy = false;
  let probeAt = 0;
  let inherited: string[] | undefined;
  const saved = "clipforge:pending";
  function persist() {
    if (legacy)
      localStorage.setItem(
        saved,
        JSON.stringify(
          remote.map(({ id, name, kind, project, detail, pair, variant }) => ({
            id,
            name,
            kind,
            project,
            detail,
            pair,
            variant,
          })),
        ),
      );
  }
  async function readQueue(): Promise<Job[]> {
    if (!legacy || Date.now() >= probeAt) {
      const response = await fetch("/api/queue", { cache: "no-store" });
      if (response.ok) {
        legacy = false;
        localStorage.removeItem(saved);
        return response.json();
      }
      if (response.status !== 404) throw new Error("Server unavailable");
      legacy = true;
      probeAt = Date.now() + 60000;
    }
    if (!inherited) {
      const handoff = await fetch("/pending.json", { cache: "no-store" });
      inherited = handoff.ok ? await handoff.json() : [];
    }
    const ids = inherited ?? [];
    const key = saved + ":" + ids[0];
    handoffKey = key;
    const entries = new Map<string, Job>();
    if (!localStorage.getItem(key)) {
      ids.forEach((id, i) =>
        entries.set(id, {
          id,
          project: id,
          name: "Existing video " + (i + 1),
          kind: "Import",
        }),
      );
    }
    for (const item of [
      ...JSON.parse(localStorage.getItem(saved) || "[]"),
      ...remote,
    ]) {
      if (/^[0-9a-f]{32}$/.test(item.id))
        entries.set(item.id, { ...item, project: item.project || item.id });
    }
    const list = await Promise.all(
      [...entries.values()].map(async (entry) => {
        if (done(entry)) return entry;
        const state = await api("jobs/" + entry.id);
        return { ...entry, position: undefined, status: undefined, ...state };
      }),
    );
    if (list.some((j) => j.done && j.name.startsWith("Existing video "))) {
      const projects: { id: string; name: string }[] = await api("projects");
      for (const j of list)
        if (j.done)
          j.name = projects.find((p) => p.id === j.project)?.name ?? j.name;
    }
    let n = 0;
    for (const j of list) if (j.status === "Queued") j.position = ++n;
    return list;
  }
  function jobs() {
    const list = [
      ...remote,
      ...waiting(),
      ...Array.from(uploads.values())
        .filter((u) => !u.job.project)
        .map((u) => u.job),
    ];
    return [...list.filter((j) => !done(j)), ...list.filter(done).reverse()];
  }
  function render() {
    const all = jobs();
    const list = all.filter(matches);
    const count = all.filter((j) => !done(j)).length;
    const pendingCount = list.filter((j) => !done(j)).length;
    for (const btn of document.querySelectorAll<HTMLButtonElement>(
      "#jobTabs button",
    )) {
      const type = btn.dataset.filter!;
      btn.setAttribute("aria-pressed", String(type === filter));
      btn.textContent =
        type +
        " · " +
        all.filter(
          (j) =>
            type === "All" || (j.kind === "Export") === (type === "Exports"),
        ).length;
    }
    el("queueDrop").hidden = el("addFiles").hidden = filter === "Exports";
    el("queueHint").textContent =
      filter === "Exports"
        ? "Each render uses the edits saved when you queued it. Clearing finished jobs keeps your MP4s in Projects."
        : "Keep this tab open until uploads finish. Completed videos stay in Projects.";

    const badge = el("queueCount");
    badge.textContent = String(count);
    badge.hidden = !count;
    const key = JSON.stringify(list);
    if (last === key) return;
    last = key;
    el("summaryQueue").textContent = list.length
      ? [
          pendingCount + " active or waiting",
          list.filter((j) => j.done).length + " ready",
          list.filter((j) => j.error).length + " failed",
        ].join("  ·  ")
      : filter === "Exports"
        ? "Choose Queue MP4 in the editor to add a clip."
        : "Your queue is empty";
    el("clearJobs").hidden = !list.some(done);
    const container = el("jobList");
    const focus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement.dataset.action
        : undefined;
    container.replaceChildren();
    for (const j of list) {
      const row = document.createElement("article");
      row.className =
        "job " +
        (j.error
          ? "failed"
          : j.done
            ? "ready"
            : j.position || j.status === "Waiting to upload"
              ? "waiting"
              : "working");
      const info = document.createElement("div"),
        name = document.createElement("strong"),
        status = document.createElement("small");
      name.textContent = j.name;
      name.title = j.name;
      status.textContent =
        (j.detail || j.kind) +
        " · " +
        (j.error
          ? "Failed · " + j.error
          : j.done
            ? "Ready"
            : j.position
              ? "Queued · #" + j.position
              : j.status);
      info.append(name, status);
      row.append(info);
      const action = (title: string, run: () => void) => {
        const b = document.createElement("button");
        b.textContent = title;
        b.dataset.action = j.id + title;
        b.onclick = run;
        row.append(b);
      };
      if (j.done) {
        if (j.kind === "Export") {
          const a = document.createElement("a");
          a.href = "/api/projects/" + j.project + "/export/" + j.id;
          a.textContent = "Download";
          row.append(a);
          action("Preview", () => preview([j]));
          const pair =
            j.pair &&
            remote.filter(
              (x) => x.pair === j.pair && x.project === j.project && x.done,
            );
          if (pair && pair.length === 2 && j.variant === "B")
            action("Compare", () =>
              preview(
                pair.sort((a, b) => a.variant!.localeCompare(b.variant!)),
              ),
            );
        }
        if (j.kind !== "Export")
          action("Open", () => {
            autoOpen = undefined;
            open(j.project);
          });
      }
      const upload = uploads.get(j.id);
      if (
        j.error &&
        upload &&
        (!upload.file || upload.file.size <= 4 * 1024 ** 3)
      ) {
        action("Retry", async () => {
          if (await remove(j)) add([upload], false);
        });
      }
      if (j.error) action("Dismiss", () => remove(j));
      if (
        (!legacy && j.position) ||
        j.status === "Waiting to submit" ||
        j.status === "Waiting to upload"
      )
        action("Cancel", () => remove(j));
      container.append(row);
    }
    if (focus)
      Array.from(container.querySelectorAll("button"))
        .find((b) => b.dataset.action === focus)
        ?.focus({ preventScroll: true });
  }
  async function remove(j: Job) {
    try {
      if (j.status === "Waiting to submit") {
        await navigator.locks.request("clipforge-export", () => discard(j.id));
      } else if (j.project && !legacy) await api("queue/" + j.id, "DELETE");
      revision++;
      uploads.delete(j.id);
      remote = remote.filter((x) => x.id !== j.id);
      persist();
      render();
      return true;
    } catch (e) {
      el("queueNotice").textContent = label(e);
      return false;
    }
  }
  async function refresh() {
    clearTimeout(timer);
    const token = ++revision;
    try {
      const result = await readQueue();
      if (token !== revision) return;
      remote = result;
      await sendExports(
        (job) => {
          if (!remote.some((item) => item.id === job.id)) remote.push(job);
          persist();
        },
        legacy
          ? remote
              .filter((j) => j.kind === "Export" && !done(j))
              .map((j) => j.project)
          : [],
      );
      if (token !== revision) return;

      if (legacy) {
        persist();
        localStorage.setItem(handoffKey, "1");
        el("queueNotice").textContent =
          "Existing server · Keep ClipForge open for waiting exports. Submitted jobs share the import queue and cannot be canceled.";
      } else if (offline || handoffKey) el("queueNotice").textContent = "";
      offline = false;
      for (const [id, u] of uploads) {
        if (!u.job.project) continue;
        const found = remote.find((j) => j.id === id);
        if (!found || found.done) {
          uploads.delete(id);
          if (found && autoOpen === u && !el("queueView").hidden) open(id);
          if (autoOpen === u) autoOpen = undefined;
        }
      }
      render();
    } catch {
      offline = true;
      el("queueNotice").textContent =
        "Waiting for the local server. Reconnecting…";
    } finally {
      clearTimeout(timer);
      timer = window.setTimeout(
        refresh,
        legacy
          ? 3000
          : !el("queueView").hidden ||
              remote.some((j) => !done(j)) ||
              uploads.size
            ? 1000
            : 6000,
      );
    }
  }
  function transfer(u: Upload): Promise<{ id: string }> {
    if (u.url)
      return api(
        "youtube",
        "POST",
        JSON.stringify({ url: u.url, target: u.settings.target }),
      );
    const path = "import?target=" + u.settings.target;
    if (!u.file) return api(path + "&demo=true&name=Short+video+tips", "POST");
    const file = u.file;
    return new Promise((resolve, reject) => {
      const req = new XMLHttpRequest();
      req.open(
        "POST",
        "/api/" + path + "&name=" + encodeURIComponent(file.name),
      );
      req.setRequestHeader("X-ClipForge", "studio");
      req.responseType = "json";
      req.upload.onprogress = (e) => {
        if (e.lengthComputable) {
          u.job.status =
            "Uploading " + Math.floor((100 * e.loaded) / e.total) + "%";
          render();
        }
      };
      req.onerror = () =>
        reject(new Error("Upload interrupted. Check the local server."));
      req.onload = () =>
        req.status === 200 && req.response?.id
          ? resolve(req.response)
          : reject(new Error(req.response?.detail || "Upload failed."));
      req.send(file);
    });
  }
  async function pump() {
    if (transferring) return;
    transferring = true;
    try {
      for (;;) {
        const next = Array.from(uploads.values()).find(
          (u) => u.job.status === "Waiting to upload" && !u.job.error,
        );
        if (!next) break;
        const job = next.job;
        job.status = next.file ? "Uploading 0%" : "Submitting";
        render();
        try {
          if (next.file && next.file.size > 4 * 1024 ** 3)
            throw new Error("Maximum file size is 4 GB.");
          if (next.file?.size === 0) throw new Error("This file is empty.");
          const { id } = await transfer(next);
          uploads.delete(job.id);
          job.id = id;
          job.project = id;
          job.status = "Queued";
          uploads.set(id, next);
          revision++;
          remote = remote.filter((j) => j.id !== id);
          remote.push(job);
          persist();
          try {
            localStorage.setItem("import:" + id, JSON.stringify(next.settings));
          } catch {}
          void refresh();
        } catch (e) {
          job.error = label(e);
        }
        render();
      }
    } finally {
      transferring = false;
    }
  }
  function add(items: Omit<Upload, "job">[], single = true) {
    if (!items.length) return;
    autoOpen = undefined;
    const canOpen =
      single &&
      items.length === 1 &&
      !jobs().some((j) => !done(j)) &&
      el("queueView").hidden;
    for (const item of items) {
      const id = "local-" + ++serial;
      const upload = {
        ...item,
        job: {
          id,
          project: "",
          name:
            item.file?.name ||
            (item.url ? "YouTube video" : "Short video tips"),
          kind: item.file ? "Import" : item.url ? "YouTube" : "Sample",
          status: "Waiting to upload",
        },
      };
      uploads.set(id, upload);
      if (canOpen) autoOpen = upload;
    }
    show();
    switchFilter("All");
    void pump();
  }
  function select(files?: FileList | null) {
    if (files)
      add(Array.from(files, (file) => ({ file, settings: { ...settings() } })));
  }
  el("queueTab").onclick = () => {
    autoOpen = undefined;
    show();
    render();
    void refresh();
  };
  el("clearJobs").onclick = async () => {
    for (const job of jobs().filter(matches).filter(done)) await remove(job);
    void refresh();
  };
  el("pick").onclick = el("addFiles").onclick = () => fileInput.click();
  fileInput.onchange = () => {
    select(fileInput.files);
    fileInput.value = "";
  };
  el("sample").onclick = () => add([{ settings: { ...settings() } }]);
  el("youtube").onsubmit = (e) => {
    e.preventDefault();
    const field = el("url") as HTMLInputElement;
    const url = field.value.trim();
    if (url) {
      add([{ url, settings: { ...settings() } }]);
      field.value = "";
    }
  };
  for (const id of ["drop", "queueDrop"]) {
    const target = el(id);
    target.ondragover = (e) => {
      e.preventDefault();
      target.classList.add("over");
    };
    target.ondragleave = () => target.classList.remove("over");
    target.ondrop = (e) => {
      e.preventDefault();
      target.classList.remove("over");
      select(e.dataTransfer?.files);
    };
  }
  window.addEventListener("beforeunload", (e) => {
    if (transferring) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  void refresh();
  return (
    project: string,
    name: string,
    edits: Parameters<typeof stage>[2],
  ) => {
    stage(project, name, edits);
    autoOpen = undefined;
    render();
    void refresh();
  };
}
