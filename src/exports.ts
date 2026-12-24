import type { Job } from "./queue";
type Task = { job: Job; body: string };
// Keep each snapshot until the server accepts it. Older servers accept only
// one render per project, so another tab may need to resume the handoff.
const key = "clipforge:render:";
function entries() {
  return Object.keys(localStorage)
    .filter((k) => k.startsWith(key))
    .sort()
    .map((k) => ({ k, task: JSON.parse(localStorage.getItem(k)!) as Task }));
}
export function waiting() {
  return entries().map(({ task }) => task.job);
}
export function discard(id: string) {
  localStorage.removeItem(key + id);
}
export function stage(
  project: string,
  name: string,
  edits: { exportLabel: string; pairId: string; variant: string }[],
) {
  const batch = Date.now() + "-" + crypto.randomUUID();
  const ids: string[] = [];
  try {
    edits.forEach((edit, i) => {
      const id = batch + "-" + i;
      const job: Job = {
        id,
        project,
        name,
        detail: edit.exportLabel,
        pair: edit.pairId,
        variant: edit.variant,
        kind: "Export",
        status: "Waiting to submit",
      };
      localStorage.setItem(
        key + id,
        JSON.stringify({ job, body: JSON.stringify(edit) }),
      );
      ids.push(id);
    });
  } catch {
    ids.forEach(discard);
    throw new Error("Browser storage is full. No exports were added.");
  }
}
export async function sendExports(
  accepted: (job: Job) => void,
  busy: string[],
) {
  if (!entries().some(({ task }) => task.body)) return;
  await navigator.locks.request(
    "clipforge-export",
    { ifAvailable: true },
    async (lock) => {
      if (!lock) return;
      const blocked = new Set(busy);
      for (const { k, task } of entries()) {
        const { job, body } = task;
        if (!body || blocked.has(job.project) || !localStorage.getItem(k))
          continue;
        try {
          const res = await fetch("/api/projects/" + job.project + "/export", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-ClipForge": "studio",
            },
            body,
          });
          if (res.status === 409) {
            blocked.add(job.project);
            continue;
          }
          const response = await res.json();
          if (!res.ok)
            throw new Error(
              typeof response.detail === "string"
                ? response.detail
                : "Check the clip settings.",
            );
          localStorage.removeItem(k);
          accepted({ ...job, id: response.id, status: "Queued" });
        } catch (e) {
          job.error =
            e instanceof Error
              ? e.message
              : "Check the server and submit again.";
          localStorage.setItem(k, JSON.stringify({ job, body: "" }));
        }
      }
    },
  );
}
