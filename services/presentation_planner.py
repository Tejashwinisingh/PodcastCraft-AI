"""Choose a studio and projector scenes from an approved script.

Planning is local and source-grounded. It does not call a model
and it does not add numbers, species, or labels that the script
does not already contain.
"""
import re


STOP = {
    "about", "after", "again", "also", "and", "are", "because",
    "been", "but", "can", "for", "from", "have", "her", "his",
    "into", "its", "just", "let", "our", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "was",
    "were", "what", "when", "with", "you", "your", "will",
    "today", "let's", "lets",
    "hello", "hi", "everyone", "welcome", "morning", "afternoon",
    "episode", "diving", "today's", "todays", "world", "start",
    "quickly", "quick", "really", "interesting", "great", "right",
    "okay", "ok", "well", "got", "let", "look", "talk", "discuss",
    "share", "learned", "learn", "understand",
    "understanding", "think", "know", "sure", "thing", "things",
    "way", "ways", "kind", "sort", "basically", "actually", "simply",
    "today", "firstly", "next", "finally", "let's", "lets", "subset",
}

COMMON_VERBS = {
    "allows", "allow", "learns", "learn", "improves", "improve",
    "uses", "use", "used", "helps", "help", "provides", "provide",
    "discovers", "discover", "creates", "create", "shows", "show",
    "means", "mean", "becomes", "become", "called", "calls", "make",
    "makes", "made", "explains", "explain", "describes", "describe",
    "works", "work", "understand", "understands", "process",
    "processes", "classify", "classifies",
}

ANIMALS = (
    "dog", "cat", "lion", "tiger", "elephant", "bird", "fish",
    "horse", "cow", "sheep", "rabbit", "frog", "butterfly",
    "whale", "shark", "monkey", "bear", "deer", "duck", "hen",
    "goat", "camel", "zebra", "giraffe", "snake", "turtle",
    "penguin", "dolphin",
)

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

KIDS_GRADES = {
    "nursery", "lkg", "ukg",
    *(f"class {n}" for n in range(1, 6)),
}

ACADEMIC_GRADES = {f"class {n}" for n in range(6, 13)}

MODES = {"auto", "podcast", "classroom", "enterprise"}


def normalize_grade(grade):

    return re.sub(r"\s+", " ", str(grade or "").strip().lower())


def hints_from_prompt(prompt):

    text = prompt or ""
    grade = None
    mode = "auto"

    grade_match = re.search(r"(?im)^grade:\s*(.+)$", text)

    if grade_match:
        grade = grade_match.group(1).strip()
        mode = "classroom"

    if re.search(r"(?im)^studio:\s*enterprise\b", text):
        mode = "enterprise"

    elif re.search(r"(?im)^training type:", text):
        mode = "enterprise"

    elif re.search(r"(?im)^studio:\s*podcast\b", text):
        mode = "podcast"

    elif re.search(r"(?im)^studio:\s*classroom\b", text):
        mode = "classroom"

    return mode, grade


def _dialogue(script):

    if not isinstance(script, dict):
        raise ValueError("Invalid script")

    dialogue = script.get("dialogue") or []

    if not dialogue:
        raise ValueError("Script dialogue is empty")

    lines = []

    for item in dialogue:

        speaker = item.get("speaker") if isinstance(item, dict) else item.speaker
        text = item.get("text") if isinstance(item, dict) else item.text

        if speaker not in ("Alex", "Sarah"):
            raise ValueError("Invalid speaker")

        text = re.sub(r"\s+", " ", str(text or "")).strip()

        if not text:
            raise ValueError("Empty dialogue line")

        lines.append({"speaker": speaker, "text": text})

    return lines


def _labels(text, limit=4):
    words = re.findall(r"[A-Za-z][A-Za-z0-9+\-]{2,}", text)
    # Keep adjacent content words together, so labels remain useful phrases
    # such as "machine learning" or "natural language processing".
    phrases = []
    seen = set()
    for size in (3, 2):
        for index in range(len(words) - size + 1):
            phrase = words[index:index + size]
            if any(
                word.lower() in STOP
                or word.lower() in COMMON_VERBS
                for word in phrase
            ):
                continue
            key = " ".join(word.lower() for word in phrase)
            if key not in seen:
                seen.add(key)
                phrases.append((index, size, " ".join(phrase)[:60]))

    phrases.sort(key=lambda item: (-item[1], item[0]))
    selected = []
    for _index, _size, phrase in phrases:
        phrase_key = phrase.lower()
        if any(
            phrase_key in existing.lower()
            or existing.lower() in phrase_key
            for existing in selected
        ):
            continue
        selected.append(phrase)
        if len(selected) >= limit:
            break

    if selected:
        return selected

    meaningful = [
        word for word in words
        if word.lower() not in STOP
        and word.lower() not in COMMON_VERBS
    ]
    return list(dict.fromkeys(meaningful[:limit]))


def _is_introduction(text):
    return bool(re.match(
        r"(?i)^\s*(hello|hi|welcome|good morning|good afternoon)\b",
        text,
    )) or bool(re.search(
        r"(?i)\b(in today'?s episode|in this episode|today we(?:'| a)?re)\b",
        text,
    ))


def _title_from(text):

    clause = re.split(r"[.!?]", text.strip(), maxsplit=1)[0]
    clause = re.sub(r"\s+", " ", clause).strip()
    return (clause[:80] or "Topic")


def choose_visual(text, style):

    low = text.lower()

    if (
        "solar system" in low
        or "planet" in low
        or "orbit" in low
        or any(name in low for name in (
            "mercury", "venus", "mars", "jupiter", "saturn",
            "uranus", "neptune"
        ))
        or re.search(r"\b(sun|earth|moon)\b", low)
    ):
        return "solar_system"

    if any(word in low for word in (
        "triangle", "square", "circle", "sphere",
        "rectangle", "shapes", "shape"
    )):
        return "shapes"

    if any(re.search(rf"\b{name}\b", low) for name in ANIMALS):
        return "animals"

    if style == "cartoon_3d" and re.search(
        r"\b(count|counting|number|numbers|plus|minus|add|subtract|equals)\b",
        low
    ):
        return "counting"

    if re.search(r"\b(subset of|part of|contains|hierarchy|neural networks?|data processing)\b", low):
        return "network"

    if re.search(r"\b(first|then|next|finally|step|workflow)\b", low):
        return "flowchart"

    if "=" in text or re.search(
        r"\b(formula|equation|cell|atom|molecule|force|diagram)\b",
        low
    ):
        return "diagram"

    if (
        style != "cartoon_3d"
        and len(re.findall(r"\b\d+(?:\.\d+)?%?\b", text)) >= 2
    ):
        return "chart"

    return "concept_cards"


def scene_labels(text, visual):

    low = text.lower()

    if visual == "solar_system":

        found = [
            name for name in (
                "Sun", "Mercury", "Venus", "Earth", "Mars",
                "Jupiter", "Saturn", "Uranus", "Neptune", "Moon"
            )
            if re.search(rf"\b{name}\b", text, re.I)
        ]
        return found[:6] or ["Sun"]

    if visual == "animals":

        found = []
        known = set(ANIMALS)

        for word in re.findall(r"[a-z]+", low):
            if word in known and word.title() not in found:
                found.append(word.title())

        return found[:4]

    if visual == "counting":

        nums = re.findall(r"\b\d+\b", text)
        words = [
            word for word in NUMBER_WORDS
            if re.search(rf"\b{word}\b", low)
        ]
        return (nums + words)[:5] or _labels(text, 3)

    if visual == "chart":
        return re.findall(r"\b\d+(?:\.\d+)?%?\b", text)[:6]

    if visual == "flowchart":

        parts = re.split(r"\b(?:then|next|finally)\b", text, flags=re.I)
        cleaned = []

        for part in parts:
            part = re.sub(r"\s+", " ", part).strip(" ,.;")
            if part:
                cleaned.append(part[:60])

        return cleaned[:4] or _labels(text, 3)

    if visual == "shapes":

        names = [
            name for name in (
                "Sphere", "Circle", "Square", "Triangle", "Rectangle"
            )
            if name.lower() in low
        ]
        return names or ["Shape"]

    if visual == "diagram":

        formula = re.findall(r"[A-Za-z0-9+\-/*^=()]{3,40}", text)
        shown = [item for item in formula if "=" in item]
        return (shown or _labels(text, 4))[:4]

    labels = _labels(text, 4)
    if visual == "network":
        acronyms = re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", text)
        labels.extend(
            acronym for acronym in acronyms
            if acronym.lower() not in {item.lower() for item in labels}
        )
    return labels[:4]


def analyze(script, studio_mode="auto", grade=None):

    if studio_mode not in MODES:
        raise ValueError("Invalid studio mode")

    lines = _dialogue(script)
    blob = " ".join(line["text"] for line in lines).lower()
    title = re.sub(r"\s+", " ", str(script.get("title") or "Presentation")).strip()
    title = title[:150] or "Presentation"
    grade_key = normalize_grade(grade)
    mode = studio_mode

    if mode == "auto" and grade_key:
        mode = "classroom"

    if mode == "enterprise":

        environment = "corporate_studio"
        style = "corporate"
        audience = "employees"
        category = "business"

    elif mode == "classroom":

        category = "education"

        if grade_key in KIDS_GRADES:
            environment = "kids_classroom"
            style = "cartoon_3d"
            audience = "kids"

        elif grade_key in ACADEMIC_GRADES:
            environment = "academic_classroom"
            style = "academic"
            audience = "students"

        else:
            raise ValueError("Unsupported classroom grade")

    elif mode == "podcast":

        audience = "professionals"
        style = "professional"
        category = "professional"

        if any(word in blob for word in (
            "algorithm", "software", "neural", "machine learning",
            "code", "database"
        )):
            environment = "technology_studio"
        elif any(word in blob for word in (
            "hypothesis", "experiment", "citation", "method"
        )):
            environment = "research_studio"
        else:
            environment = "professional_studio"

    elif any(word in blob for word in (
        "employee", "onboarding", "compliance", "workforce", "policy"
    )):
        environment = "corporate_studio"
        style = "corporate"
        audience = "employees"
        category = "business"

    elif re.search(r"\bclass [1-5]\b", blob) or "nursery" in blob:
        environment = "kids_classroom"
        style = "cartoon_3d"
        audience = "kids"
        category = "education"

    elif re.search(r"\bclass (?:6|7|8|9|10|11|12)\b", blob):
        environment = "academic_classroom"
        style = "academic"
        audience = "students"
        category = "education"

    elif any(word in blob for word in ("algorithm", "software", "neural")):
        environment = "technology_studio"
        style = "professional"
        audience = "professionals"
        category = "technology"

    else:
        environment = "professional_studio"
        style = "professional"
        audience = "professionals"
        category = "professional"

    concepts = []

    for line in lines:
        if _is_introduction(line["text"]):
            continue
        for label in _labels(line["text"], 2):
            if label.lower() not in {item.lower() for item in concepts}:
                concepts.append(label)
            if len(concepts) >= 6:
                break

    if not concepts:
        concepts = [title[:40]]

    objects = []

    for line in lines:
        visual = choose_visual(line["text"], style)
        for label in scene_labels(line["text"], visual)[:2]:
            if str(label).lower() not in {str(item).lower() for item in objects}:
                objects.append(label)
            if len(objects) >= 6:
                break

    return {
        "topic": title,
        "category": category,
        "audience": audience,
        "environment": environment,
        "visual_style": style,
        "projector_title": title[:100],
        "key_concepts": concepts[:8],
        "visual_objects": objects[:8],
    }


def plan(script, analysis):

    lines = _dialogue(script)
    scenes = []

    for index, line in enumerate(lines):

        visual = choose_visual(line["text"], analysis["visual_style"])
        introduction = _is_introduction(line["text"])
        labels = (
            [analysis["topic"][:60]]
            if introduction
            else scene_labels(line["text"], visual)
        )

        scenes.append({
            "segment_id": index,
            "title": analysis["topic"] if introduction else _title_from(line["text"]),
            "visual_type": "concept_cards" if introduction else visual,
            "description": line["text"][:300],
            "labels": labels,
            "animation": "highlight",
            "camera": "projector" if visual != "concept_cards" else "wide",
            "speaker": line["speaker"],
            "subtitle": line["text"],
        })

    return {
        "topic": analysis["topic"],
        "environment": analysis["environment"],
        "visual_style": analysis["visual_style"],
        "total_scenes": len(scenes),
        "scenes": scenes,
    }
