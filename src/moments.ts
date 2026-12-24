export type Span = { start: number; end: number };
type Entry = Span & { text: string };
export function exclusions(
  rows: Entry[],
  removed: number[],
  a: number,
  b: number,
) {
  const cuts: Span[] = [];
  for (const line of rows) {
    if (!removed.includes(line.start)) continue;
    const start = Math.max(a, line.start),
      end = Math.min(b, line.end);
    if (end <= start) continue;
    const last = cuts.at(-1);
    if (last && last.end >= start) last.end = Math.max(last.end, end);
    else cuts.push({ start, end });
  }
  return cuts;
}
export const elapsed = (time: number, start: number, cuts: Span[]) =>
  time -
  start -
  cuts.reduce(
    (sum, c) => sum + Math.max(0, Math.min(time, c.end) - c.start),
    0,
  );
export function sentences(lines: Entry[]) {
  const out: Entry[] = [];
  let prev: Entry | undefined;
  for (const row of lines) {
    const text = row.text.trim();
    if (!text) continue;
    if (
      prev &&
      row.start - prev.end < 0.85 &&
      !/[?!.]["”]?$/.test(prev.text) &&
      prev.text.length + text.length < 190
    ) {
      prev.text += " " + text;
      prev.end = row.end;
    } else {
      prev = { start: row.start, end: row.end, text };
      out.push(prev);
    }
  }
  return out;
}
export function findMoments(lines: Entry[], query: string, kind: string) {
  const words = query.toLowerCase().trim().split(/\s+/);
  const patterns: Record<string, RegExp> = {
    Questions: /\?/,
    Numbers: /\d|\b(half|double|million|percent)\b/i,
    Contrast:
      /\b(but|instead|until|actually|wrong|mistake|never|except|however)\b/i,
  };
  return sentences(lines).filter(
    (s) =>
      words.every((w) => s.text.toLowerCase().includes(w)) &&
      (!patterns[kind] || patterns[kind].test(s.text)),
  );
}
