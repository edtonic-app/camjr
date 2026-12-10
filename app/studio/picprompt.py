"""The brief a person pastes into an image AI to get one picture for one learning objective (10 Dec 2026).

No AI is used here and nothing is spent: it is a careful template. The thinking is handed to the image AI as step 1
(find the real idea, then draw it), because a picture that merely sits next to the topic word teaches nothing."""
from __future__ import annotations

ANGLES = [
    ("Everyday life", "A normal situation from a 13-year-old's world (food, sport, shopping, phones, travel, games) where this exact idea quietly decides what happens."),
    ("Before and after", "The same scene twice, side by side: once without the idea and once with it, so the difference between them IS the lesson."),
    ("Spot the mistake", "A scene that contains the classic mistake or misunderstanding for this objective, drawn so the error is visible to a careful eye. Nobody points at it and no text says it is wrong."),
    ("Unusual scale or view", "Show the idea at a surprising scale or from an unusual viewpoint (very big, very small, from above, from inside) so the structure of the idea becomes visible."),
    ("The real world at work", "A place where people depend on this idea to do a real job well (builders, doctors, farmers, engineers, game designers, chefs). The idea should be visible in what they do, not in what they say."),
    ("Three small steps", "A tiny story in three panels: set-up, the idea doing its work, the result. No words in the panels except numbers or labels that belong to the scene."),
]

SUBJECT_RULES = {
    "MATH": "This is maths: anything that can be counted, measured or compared must be drawn exactly right. Equal parts must really be equal, angles and proportions must be true, numbers must add up. Count everything before you finish.",
    "SCI": "This is science: show the real process or structure as it is. Parts, directions of movement and cause and effect must be correct. Do not draw a cartoon that gets the science wrong to make it funnier.",
    "ENG": "This is English: show how the language idea works in a real moment (a message, a sign, a conversation, a story scene), not a grammar chart. The meaning must be right and the example must be natural.",
}


def count() -> int:
    return len(ANGLES)


def build(objective: dict, chapter: str, subject: str, angle: int = 0) -> str:
    """The text to paste. `angle` picks a different way in each time, so several pictures of one objective are not copies."""
    name, how = ANGLES[angle % len(ANGLES)]
    plain = (objective.get("plain") or "").strip()
    rule = SUBJECT_RULES.get(objective.get("subject", ""), "")
    lines = [
        "Make ONE illustration for a school lesson. Read this whole brief before you draw anything.",
        "",
        "WHO IT IS FOR",
        f"Students aged 13 to 14 (Cambridge Lower Secondary, Stage 9), subject: {subject}. They see this picture at the top of a lesson, before any explanation. It should make them think \"oh, that is what it is about\".",
        "",
        "WHAT THE LESSON IS ABOUT",
        f"Chapter: {chapter}",
        f"Learning objective {objective['lo_code']}: {objective['lo_text']}",
    ]
    if plain:
        lines.append(f"In plain words: {plain}")
    lines += [
        "",
        "STEP 1 - THINK FIRST (write these 3 short lines, then draw)",
        "1. The ONE idea a student must really understand from this objective, in a single sentence.",
        "2. Where that idea truly shows up in a real situation, object or process. Not a symbol of it. The thing itself.",
        "3. The usual confusion or mistake about it that this picture can quietly clear up.",
        "Draw only from your answers to these three lines.",
        "",
        "STEP 2 - THE PICTURE",
        f"- Way in for this picture ({name}): {how}",
        "- The scene itself must carry the meaning. A student who has never heard the term should still sense the idea from what they see: the quantities, shapes, order or cause and effect have to be visibly right.",
        "- Witty: one clever visual twist or small joke is welcome, but it must grow out of the idea itself. If the joke would fit just as well on a different topic, throw it away and think again.",
        f"- Accurate: {rule or 'anything that can be counted, measured or compared must be drawn correctly.'} A wrong picture is worse than no picture.",
        "- Not forced: do NOT put a cartoon character next to the topic word, and do NOT have a character holding a sign or card with the formula or number on it (for example a smiling character beside \"1/3\"). Use a character only if the idea is about people.",
        "",
        "WHAT NOT TO DO",
        "- No paragraphs, no explanation, no captions, no title banner, no list of formulas. At most 3 very short labels or numbers, and only when they are a natural part of the scene (a price tag, the marks on a ruler, a road sign) and the picture would be unclear without them.",
        "- No logos, brands, famous characters or real people.",
        "- Nothing scary, rude or unsuitable for 13-year-olds.",
        "- No watermark, no frame, no signature.",
        "",
        "LOOK",
        "Clean modern illustration, friendly warm colours, clear simple shapes, uncluttered, one focal point. It must stay readable when small on a phone. Landscape, 3:2.",
        "",
        "Reply with your 3 thinking lines, then the picture, then one line saying what the student should notice.",
    ]
    return "\n".join(lines)
