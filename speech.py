"""Retain word evidence, group short clauses and estimate anonymous speaker turns."""

import re
import numpy as np

END = re.compile(r'[.!?]["”\']?$')
JOIN = {
    "a",
    "an",
    "the",
    "to",
    "for",
    "of",
    "with",
    "and",
    "in",
    "at",
    "on",
    "from",
    "is",
    "was",
    "my",
    "your",
    "our",
    "their",
    "its",
}


def db(audio):
    return (
        round(10 * np.log10(1e-10 + float(np.mean(audio**2))), 1)
        if len(audio)
        else -100.0
    )


def fingerprint(audio):
    # Robust frame statistics, not a persistent voiceprint. Used only inside a project.
    if len(audio) < 6400:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(audio, 640)[::320][:150]
    energy = np.mean(frames**2, axis=1)
    frames = frames[energy > max(1e-7, np.percentile(energy, 30))]
    if len(frames) < 5:
        return None
    power = np.abs(np.fft.rfft(frames * np.hanning(640), n=1280)) ** 2
    ac = np.fft.irfft(power)
    pitch = np.argmax(ac[:, 48:213], axis=1) + 48
    valid = ac[np.arange(len(ac)), pitch] > 0.36 * ac[:, 0]
    if valid.sum() < 4:
        return None
    bands = np.log(1e-9 + power[valid, 8:328].reshape(-1, 10, 32).mean(axis=2)).mean(
        axis=0
    )
    return np.r_[
        np.log(16000 / np.median(pitch[valid])), (bands - bands.mean()) * 0.035
    ]


def turn(audio, centers):
    features = fingerprint(audio)
    if features is None:
        return None
    distances = [np.linalg.norm(features - v) for v in centers]
    if not distances or min(distances) > 0.32:
        if len(centers) >= 6:
            return None
        centers.append(features)
        return len(centers)
    idx = int(np.argmin(distances))
    centers[idx] = 0.88 * centers[idx] + 0.12 * features
    return idx + 1


def evidence(words, audio, offset, length, centers):
    records = []
    for w in words:
        a = max(0.0, float(w.start))
        b = min(float(w.end), length - offset, 300.0)
        text = w.word.strip()
        if not text or b < 0 or a >= length - offset:
            continue
        prev = records[-1]["end"] - offset if records else 0
        silence = audio[int(prev * 16000) : int(a * 16000)]
        frames = len(silence) // 800
        quiet = False
        if frames >= 12:
            levels = np.mean(silence[: frames * 800].reshape(-1, 800) ** 2, axis=1)
            edges = np.diff(np.r_[0, (levels < 0.00005).astype(int), 0])
            runs = list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))
            if runs:
                x, y = max(runs, key=lambda seg: seg[1] - seg[0])
                if y - x >= 16:
                    quiet = [
                        round(float(offset + prev + x * 0.05), 3),
                        round(float(offset + prev + y * 0.05), 3),
                    ]
        samples = audio[int(a * 16000) : int(b * 16000)]
        if records and text in ("%", ",", ".", "!", "?", ":", ";"):
            records[-1]["text"] += text
            records[-1]["end"] = round(offset + b, 3)
            continue
        records.append(
            dict(
                text=text,
                start=round(offset + a, 3),
                end=round(offset + max(a, b), 3),
                confidence=round(float(w.probability), 3),
                db=float(db(samples)),
                quiet=quiet,
            )
        )
    start = 0
    for i, w in enumerate(records):
        if (
            i == len(records) - 1
            or END.search(w["text"])
            or records[i + 1]["start"] - w["end"] > 0.83
            or w["end"] - records[start]["start"] >= 5
        ):
            seg = audio[
                round((records[start]["start"] - offset) * 16000) : round(
                    (w["end"] - offset) * 16000
                )
            ]
            speaker = turn(seg, centers)
            for item in records[start : i + 1]:
                item["speaker"] = speaker
            start = i + 1
    return records


def cues(words):
    result = []
    i = 0
    while i < len(words):
        j = i
        while j < len(words):
            w = words[j]
            if j > i and (
                w["start"] - words[j - 1]["end"] > 0.45
                or len(" ".join(t["text"] for t in words[i : j + 1])) > 29
                or w["end"] - words[i]["start"] > 2.9
                or j - i >= 6
            ):
                break
            j += 1
            if END.search(w["text"]) or (
                j - i >= 2 and w["text"].endswith((",", ":", ";"))
            ):
                break
        if (
            j - i >= 3
            and j < len(words)
            and words[j - 1]["text"].lower() in JOIN
            and words[j]["start"] - words[j - 1]["end"] < 0.45
        ):
            j -= 1
        group = words[i:j]
        a, b = group[0]["start"], group[-1]["end"]
        if b <= a and result:
            result[-1]["words"].extend(group)
            result[-1]["text"] += " " + " ".join(w["text"] for w in group)
        else:
            result.append(
                dict(
                    start=a,
                    end=max(a + 0.001, b),
                    text=" ".join(w["text"] for w in group),
                    words=group,
                    speaker=group[0].get("speaker"),
                )
            )
        i = j
    return result


def suggestions(lines):
    """Flag likely alternate spellings using only repeated high-confidence source terms."""
    from collections import Counter
    from difflib import get_close_matches

    words = [w for line in lines for w in line["words"]]
    spell = lambda w: w["text"].strip('.,!?;:"')
    confident = Counter(
        spell(w) for w in words if w["confidence"] >= 0.92 and len(spell(w)) >= 4
    )
    names = [w for w, n in confident.items() if n >= 2 and not w.islower()]
    lookup = {w.lower(): w for w in names}
    for word in words:
        if word["confidence"] >= 0.65:
            continue
        key = spell(word).lower()
        if len(key) < 4 or key in lookup:
            continue
        possible = get_close_matches(key, lookup, n=1, cutoff=0.8)
        if possible:
            word["suggestion"] = lookup[possible[0]]
    return lines
