"""Score contiguous, source-grounded stories. No generated quotes or dialog edits."""

from collections import Counter
import json, math, re, subprocess
from pathlib import Path
import numpy as np
from speech import END
from review import review

WEIGHTS = dict(
    hook=25,
    clarity=15,
    emotion=15,
    payoff=15,
    shareability=10,
    novelty=10,
    pacing=5,
    quality=5,
)
# Style, soft range, semantic exemplar and domain evidence.
PROFILES = {
    "Finance": (
        "Premium",
        25,
        60,
        "We lost money because our business raised prices and customers stopped buying.",
        r"price|profit|revenue|customers|sales|money|invest|company|pricing|dollars|cost",
    ),
    "Comedy": (
        "Dynamic",
        8,
        25,
        "We burst out laughing at the joke and I nearly fell off my chair.",
        r"laugh\w*|hilarious|joke|funny|ridiculous|punchline",
    ),
    "Debate": (
        "Viral",
        15,
        40,
        "I disagree with that argument and the evidence shows the opposite.",
        r"disagree|wrong|false|argument|debate|oppose|contrary",
    ),
    "Technology": (
        "Educational",
        25,
        60,
        "The artificial intelligence model uses a computer algorithm and software to process data.",
        r"computer|technology|software|ai|algorithm|neural|coding|code|model|database|python",
    ),
    "Story": (
        "Cinematic",
        35,
        90,
        "I remember when I lost my family and how that day changed my life.",
        r"remember|childhood|mother|father|family|heartbroken|afraid|cried|died|scared",
    ),
    "Motivation": (
        "Cinematic",
        25,
        55,
        "You can overcome failure by building confidence and trying again every day.",
        r"failure|fear|overcome|believe|courage|persist|confidence|dream",
    ),
    "Facts": (
        "Educational",
        20,
        45,
        "We discovered a surprising scientific fact from measurements in a new study.",
        r"study|research|discovered|scientists|percent|experiment|evidence",
    ),
    "Explanation": (
        "Educational",
        60,
        120,
        "Here is a detailed explanation of each step in the process.",
        r"step|firstly|secondly|finally|process|method",
    ),
    "Education": (
        "Educational",
        30,
        60,
        "Here is how you solve this problem and what you should try instead.",
        r"how|learn|because|explain|try|example|solution|teach|lesson",
    ),
}
INTRO = re.compile(
    r"^(?:(?:so basically|yeah i mean|that's a good question|as i was saying|before we get into that|um|uh|basically|you know)\b\s*)+"
)
DEPEND = re.compile(
    r"^(?:and|but|or|also|because|therefore|he|she|they|it|this|that|those|these|which|then|yes|yeah|right|anyway|exactly|instead|so)\b"
)
GENERIC = re.compile(
    r"welcome (?:back|to)|thanks for (?:joining|watching)|like and subscribe|sponsor|before we (?:start|begin)|as (?:we|i) said"
)
NUMBER = re.compile(r"\d|\b(?:million|billion|half|twice|percent|triple|double)\b")
IMPACT = re.compile(
    r"\b(?:never|impossible|failed|afraid|lost|lose|wrong|shock\w*|hate|love|scared|laugh\w*|surpris\w*|risk|mistake|died|pain|won|saved|finally|unexpected\w*)\b"
)
ANSWER = re.compile(
    r"\b(?:result|lesson|instead|because|means|why|learned|realized|saved|solved|changed|fixed|worked|finally|now|turns out|try|solution|should|test|avoid)\b"
)
STOP = set(
    "and that with what when where from there they how just your about then this were you can not but was for the have our get some into one did all are will had would them these really could like".split()
)


def terms(text):
    return set(re.findall(r"[a-z]{3,}|\d+%?", text.lower())) - STOP


def band(score):
    return next(
        label
        for floor, label in [
            (90, "Exceptional"),
            (80, "Strong"),
            (70, "Needs refinement"),
            (60, "Backup"),
            (0, "Reject"),
        ]
        if score >= floor
    )


def sentences(lines):
    parts = []
    group = []
    for cue in lines:
        for w in cue.get("words") or [cue]:
            if not w["text"].strip():
                continue
            if group and (
                w["start"] - group[-1]["end"] > 0.8
                or (
                    w["start"] - group[-1]["end"] > 0.28
                    and group[-1]["text"].endswith(",")
                    and re.match(
                        r"why|how|what|when|who|can|did|do|have|we|i\b", w["text"], re.I
                    )
                )
            ):
                parts.append(group)
                group = []
            group.append(w)
            if END.search(w["text"]) and not re.search(
                r"\b(?:Mr|Mrs|Dr|Prof|etc|Ms)\.$", w["text"]
            ):
                parts.append(group)
                group = []
    if group:
        parts.append(group)
    return parts


def embeddings(texts):
    helper = Path(".tools/analyze")
    if not helper.exists():
        return None
    try:
        p = subprocess.run(
            [helper, "--embed"],
            input="\n".join(" ".join(t.split()) for t in texts) + "\n",
            capture_output=True,
            text=True,
            timeout=100,
            check=True,
        )
        vectors = np.array(
            [json.loads(line) for line in p.stdout.splitlines()], dtype="f"
        )
        if len(vectors) == len(texts) and vectors.ndim == 2 and vectors.shape[1]:
            return vectors / np.maximum(
                1e-8, np.linalg.norm(vectors, axis=1, keepdims=True)
            )
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def clean(group):
    norm = [re.sub("[^a-z']", "", w["text"].lower().replace("’", "'")) for w in group]
    prefix = INTRO.match(" ".join(norm))
    n = len(prefix[0].split()) if prefix else 0
    return group[n:] if n < len(group) else group


def quote(words):
    return " ".join(w["text"] for w in words)


def clamp(v):
    return min(100, max(0, round(v)))


def fallback(lines, length, target):
    if not lines:
        return [
            dict(start=i, end=min(length, i + target))
            for i in range(0, math.ceil(length), target)
            if length - i >= 0.25
        ][:8]
    first = lines[0]["start"]
    ends = [
        c["end"]
        for c in lines
        if first < c["end"] <= first + min(119, target * 1.4) and END.search(c["text"])
    ]
    end = max(ends, default=min(length, first + target))
    return [
        dict(
            start=round(max(0, first - 0.1), 2),
            end=round(min(length, end + 0.15), 2),
            manual=True,
            title="Manual review",
            weaknesses=[
                "No candidate passed the editorial checks. Choose your own trim."
            ],
        )
    ]


def rank(lines, length, target=30, visual=None):
    parts = sentences(lines)
    if not parts:
        return fallback([], length, target)
    texts = [quote(p) for p in parts]
    unique = list(dict.fromkeys(texts))
    if len(unique) == 1 and len(parts) > 2:
        return fallback(lines, length, target)
    profiles = list(PROFILES)
    vectors = embeddings([p[3] for p in PROFILES.values()] + unique)
    indices = {s: i + len(profiles) for i, s in enumerate(unique)}
    vec = None if vectors is None else vectors[[indices[t] for t in texts]]
    counts = Counter(word for t in texts for word in terms(t))
    repeated = Counter(t.lower() for t in texts)
    candidates = []
    # Compare the surrounding topic and delivery against the whole conversation.
    baseline = [w.get("db", -25) for p in parts for w in p if w.get("db", -25) > -55]
    reference = float(np.median(baseline)) if baseline else -25
    for i, p in enumerate(parts):
        start = clean(p)
        first = quote(start)
        opening = first.lower()
        if GENERIC.search(opening) or DEPEND.match(opening) or len(terms(first)) < 2:
            continue
        if repeated[texts[i].lower()] > 2:
            continue
        if (
            i
            and texts[i - 1].endswith("?")
            and opening.startswith(("i did", "i do", "we did", "no ", "well "))
        ):
            continue
        a = start[0]["start"]
        question = "?" in first
        words = []
        for j in range(i, min(len(parts), i + 24)):
            words.extend(start if j == i else parts[j])
            b = words[-1]["end"]
            dur = b - a
            if dur > 119.5:
                break
            last = texts[j].lower()
            if (
                dur < min(7, length * 0.8)
                or not END.search(last)
                or last.endswith("?")
                or (i == j and question)
            ):
                continue
            if re.search(
                r"(?:more on that|let me explain|here is why|but then|the following|first of all)[.!]$",
                last,
            ):
                continue
            if j + 1 < len(parts) and re.match(
                r"^(but|however|except|actually|unless|in fact|which|instead|the lesson|the evidence|the answer|that is why|so the|and that)\b",
                texts[j + 1],
                re.I,
            ):
                continue
            text = quote(words).lower()
            vocab = terms(text)
            if len(vocab) < 6 or GENERIC.search(text) or text.count("?") > 3:
                continue
            if len(set(texts[i : j + 1])) != j + 1 - i:
                continue
            if any(terms(texts[k]) == terms(texts[k - 1]) for k in range(i + 1, j + 1)):
                continue
            if re.search(
                r"\b(?:subscribe|anyway|thanks for listening|moving on|next question)\b",
                last,
            ):
                continue
            sim = 0
            if vec is not None:
                segment = vec[i : j + 1]
                sims = vectors[: len(profiles)] @ segment.mean(axis=0)
                if j > i:
                    sim = float(segment[0] @ segment[1:].mean(axis=0))
            evidence = [
                min(4, len(re.findall(r"\b(?:" + v[4] + r")\b", text)))
                + (float(sims[k]) * 3 if vec is not None else 0)
                for k, v in enumerate(PROFILES.values())
            ]
            category = (
                profiles[int(np.argmax(evidence))]
                if max(evidence) > 0.9
                else "Education"
            )
            preset, lo, hi, *_ = PROFILES[category]
            # A question needs evidence of an answer. Penalize disjoint topic changes.
            overlap = terms(first) & terms(" ".join(texts[i + 1 : j + 1]))
            conclusion = " ".join(texts[max(i, j - 1) : j + 1]).lower()
            result = bool(ANSWER.search(conclusion))
            statistic = bool(NUMBER.search(conclusion))
            contrast = bool(
                re.search(
                    r"\b(but|instead|yet|despite|actually|turns out|disagree|opposite|however)\b",
                    text,
                )
            )
            callback = bool(terms(first) & terms(last)) and i != j
            if question and not (
                overlap
                or sim > 0.35
                or result
                and (
                    statistic
                    or sim > 0.14
                    or category in ("Technology", "Story", "Motivation")
                )
            ):
                continue
            if j > i and vec is not None and not overlap and sim < 0.15 and not result:
                continue
            if not (
                result
                or statistic
                or callback
                or contrast
                or category in ("Comedy", "Story", "Motivation")
            ):
                continue
            if (
                j > i
                and ANSWER.search(texts[j - 1].lower())
                and not (
                    ANSWER.search(last)
                    or callback
                    or NUMBER.search(last)
                    or contrast
                    and re.match("but|however", last)
                )
            ):
                continue
            count = len(text.split())
            if len(vocab) / count < 0.19:
                continue
            gaps = sum(
                max(0, y["start"] - x["end"] - 0.5) for x, y in zip(words, words[1:])
            )
            conf = sum(w.get("confidence", 0.85) for w in words) / len(words)
            if conf < 0.46:
                continue
            power = [w["db"] for w in words if w.get("db", -100) > -55]
            dynamics = min(16, (max(power) - reference) * 1.2) if power else 0
            if any("db" in w for w in words) and (not power or max(power) < -48):
                continue
            picture = visual(a, b) if visual else 72
            if picture < 18:
                continue
            hook = quote([w for w in start if w["start"] < a + 3])
            attention = bool(IMPACT.search(hook.lower()))
            benefit = bool(
                re.search(
                    r"\b(how|avoid|save|stop|build|learn|fix|why|never|secret)\b",
                    opening,
                )
            )
            features = dict(
                hook=clamp(
                    32
                    + 22 * question
                    + 15 * benefit
                    + 17 * bool(NUMBER.search(opening))
                    + 14 * attention
                    + 8 * (len(first.split()) <= 16)
                    - 15 * (len(first.split()) > 32)
                ),
                clarity=clamp(
                    60
                    + 10 * (i != j)
                    + 12 * bool(overlap)
                    + 7 * callback
                    + 8 * min(1, sim * 2)
                    - 14
                    * bool(
                        re.search("as i said|earlier|like i said|you mentioned", text)
                    )
                ),
                emotion=clamp(
                    24
                    + min(34, 12 * len(set(IMPACT.findall(text))))
                    + 10 * contrast
                    + 7 * ("!" in text)
                    + dynamics
                ),
                payoff=clamp(
                    34
                    + 9 * (category == "Comedy" and callback and "!" in last)
                    + 23 * result
                    + 17 * statistic
                    + 12 * callback
                    + 8 * contrast
                    + 6 * bool(ANSWER.search(last))
                ),
                shareability=clamp(
                    31
                    + 15 * result
                    + 13 * statistic
                    + 11 * benefit
                    + 10 * contrast
                    + 7 * ("you" in text)
                ),
                novelty=clamp(
                    23
                    + 34 * sum(1 / counts[t] for t in vocab) / len(vocab)
                    + 14 * contrast
                    + 12 * statistic
                ),
                pacing=clamp(
                    96
                    - 18 * abs(count / dur - 2.65)
                    - 110 * gaps / dur
                    - abs(dur - target) * 0.32
                    - max(0, lo - dur, dur - hi) * 0.8
                ),
                quality=clamp(0.55 * conf * 100 + 0.45 * picture),
            )
            score = round(sum(v * features[k] for k, v in WEIGHTS.items()) / 100)
            if score < 60 or features["payoff"] < 50:
                continue
            before = parts[i - 1][-1]["end"] if i else 0
            after = parts[j + 1][0]["start"] if j + 1 < len(parts) else length
            cut = max(0, a - 0.12, min(a, (before + a) / 2))
            end = min(length, b + 0.24, max(b, (b + after) / 2))
            issues = []
            if features["hook"] < 65:
                issues.append("The first sentence may need a clearer entry.")
            if gaps > 1:
                issues.append("Check pauses after tightening.")
            if conf < 0.82:
                issues.append("Verify names, numbers and uncertain speech.")
            if picture < 55:
                issues.append("Review lighting and framing.")
            if not overlap and i != j:
                issues.append("Check that the conclusion follows the opening.")
            reason = (
                "A question leads into an answer"
                if question
                else "A concrete claim introduces the topic"
            ) + (
                " with a numerical example."
                if statistic
                else " with a contrast." if contrast else " and a conclusion."
            )
            candidates.append(
                (
                    dict(
                        title=(
                            first
                            if len(first) <= 95
                            else " ".join(first.split()[:9]).rstrip(",") + "…"
                        ),
                        start=round(cut, 2),
                        end=round(end, 2),
                        duration=round(end - cut, 2),
                        score=score,
                        band=band(score),
                        category=category,
                        scores=features,
                        hook=first,
                        reason=reason,
                        takeaway=texts[j],
                        weaknesses=issues,
                        style=preset,
                        improvements=issues
                        or ["Check the source context and transcript before sharing."],
                        analysis=(
                            "Sentence embeddings"
                            if vec is not None
                            else "Lexical fallback"
                        ),
                    ),
                    vocab,
                    i,
                    j,
                )
            )
    chosen = []
    for item in sorted(candidates, key=lambda k: (-k[0]["score"], k[0]["duration"])):
        clip, tokens, i, j = item
        if chosen and (
            clip["score"] < 70 or clip["score"] < chosen[0][0]["score"] - 13
        ):
            break
        if any(
            min(j, y) >= max(i, x)
            or len(tokens & t) / len(tokens | t) > 0.68
            or (vec is not None and float(vec[i] @ vec[x]) > 0.9)
            for _, t, x, y in chosen
        ):
            continue
        chosen.append(item)
        if len(chosen) == 8:
            break
    chosen = review(chosen, texts)
    for clip, _, i, j in chosen:
        variants = [
            dict(
                label="Recommended",
                start=clip["start"],
                end=clip["end"],
                style=clip["style"],
                score=clip["score"],
            )
        ]
        for other, _, x, y in sorted(candidates, key=lambda k: -k[0]["score"]):
            if (
                i <= x <= y <= j
                and other["duration"] < clip["duration"] * 0.85
                and y == j
            ):
                variants.append(
                    dict(
                        label="Shorter opening",
                        **{k: other[k] for k in ("start", "end", "score", "style")}
                    )
                )
                break
        clip["variants"] = variants
    return [c for c, *_ in chosen] or fallback(lines, length, target)
