"""The brief a person pastes into an image AI to get one picture for one learning objective (10 Dec 2026, rewritten).

No AI is used here and nothing is spent: it is a careful template. Its standard: do not illustrate the topic, illustrate
the thinking the student is meant to learn. So the image AI is made to (1) understand the objective and say what is
different from its neighbours, (2) ask one question if the picture's logic is unclear, (3) keep everything constant except
the one thing that changes the outcome, (4) let the scene do the teaching, (5) follow the brief literally, and
(6) check the result against the objective before showing it."""
from __future__ import annotations

ANGLES = [
    ("One change, two outcomes", "Two panels side by side. The people, the place, the event and the underlying meaning are IDENTICAL in both. Exactly one thing differs (the thing this objective is about), and the two outcomes show what that one change does."),
    ("Everyday life", "One normal moment from a 13-year-old's world (food, sport, shopping, phones, travel, games) in which this exact idea decides what happens. Everything else in the scene is ordinary and unchanged."),
    ("Spot the mistake", "A scene that contains the classic mistake or misunderstanding for this objective, drawn so a careful student can find the error by looking and thinking. Nobody points at it and no text says it is wrong. A small corrected version may sit beside it."),
    ("Unusual scale or view", "Show the idea from a surprising scale or viewpoint (very big, very small, from above, from inside) so that the structure of the idea becomes visible. The idea itself is the subject, not decoration around it."),
    ("The real world at work", "A place where people depend on this idea to do a real job well (builders, doctors, farmers, engineers, designers, chefs, journalists). The idea is visible in what they DO and in what happens as a result."),
    ("Three small steps", "Three panels in order: the set-up, the idea doing its work, the result. The same people and the same situation run through all three panels."),
]

SUBJECT_RULES = {
    "MATH": "This is maths. Anything that can be counted, measured or compared must be drawn exactly right: equal parts really equal, angles and proportions true, totals that add up. Count everything before you finish. Keep the quantities in the scene constant unless the objective is about changing them.",
    "SCI": "This is science. Show the real process or structure as it is: parts, directions, order, and cause and effect must be correct. Keep the setup constant and change one variable at a time, as in a fair test. Never get the science wrong to make it funnier.",
    "ENG": "This is English. The picture shows what a language choice DOES, not the language feature itself. Keep the same speaker, the same listener, the same event and the same underlying meaning in every panel, and change only the one language feature. Show its effect on the listener, the reader or the outcome (their reaction, what they decide, how they read it). Use real, natural wording. Words appear only as the short quote or sentence being compared, in a speech bubble, message or sign, with the changed part clearly marked.",
}

NOT_THIS = "This objective is different from the ones next to it. A picture that would fit a neighbour equally well is the wrong picture."


def count() -> int:
    return len(ANGLES)


def build(objective: dict, chapter: str, subject: str, angle: int = 0) -> str:
    """The text to paste. `angle` picks a different way in each time, so several pictures of one objective are not copies."""
    name, how = ANGLES[angle % len(ANGLES)]
    plain = (objective.get("plain") or "").strip()
    rule = SUBJECT_RULES.get(objective.get("subject", ""), "Anything that can be counted, measured or compared must be drawn correctly. Keep everything constant except the one thing the objective is about.")
    near = [str(x) for x in (objective.get("before") or [])] + [str(x) for x in (objective.get("after") or [])]
    lines = [
        "Make ONE illustration for a school lesson. Do not illustrate the topic. Illustrate the THINKING the student is meant to learn.",
        "Read this whole brief first and follow it literally: if it asks for two panels, draw two panels; if it says the same people, they stay the same people.",
        "",
        "WHO IT IS FOR",
        f"Students aged 13 to 14 (Cambridge Lower Secondary, Stage 9), subject: {subject}. They see this picture at the top of a lesson, before any explanation. It should make them think \"oh, so THAT is what it is about\".",
        "",
        "THE LEARNING OBJECTIVE",
        f"Chapter: {chapter}",
        f"{objective['lo_code']}: {objective['lo_text']}",
    ]
    if plain:
        lines.append(f"In plain words: {plain}")
    if near:
        lines += ["", "NEIGHBOURING OBJECTIVES (this picture must NOT teach any of these instead)"] + [f"- {x}" for x in near] + [NOT_THIS]
    lines += [
        "",
        "STEP 1 - UNDERSTAND BEFORE YOU DRAW (write these first, in short lines)",
        "1. The ONE teaching idea in this objective, in a single sentence of your own words. Not the topic name: the thinking or skill the student must come away with.",
        "2. How this objective differs from the neighbouring ones above. Say what a student can do after this one that they could not do after those.",
        "3. The cause and effect: what changes, and what that change DOES (to the result, the meaning, the reader or the quantity). If the picture only shows the feature and not what it does, it has not taught anything.",
        "4. The one thing that must change between panels or parts, and everything that must stay the same (people, place, event, meaning, quantities).",
        "If any of this is unclear or could be read in two ways, ask me ONE short question and wait for my answer. Do not guess. If it is clear, carry on without asking.",
        "",
        "STEP 2 - THE PICTURE",
        f"- Way in for this picture ({name}): {how}",
        "- The scene must do the teaching. A student who has never met the term should understand the idea from looking, before reading anything. Any text only supports the picture; it never replaces it.",
        "- Hold everything constant except the one thing in point 4 above, so the student can SEE that this one thing caused the difference.",
        f"- {rule}",
        "- Witty, not decorative: one clever visual twist or small joke is welcome, but it must come out of the idea itself. If the joke would fit equally well on another topic, drop it and think again.",
        "- Not forced: do NOT put a cartoon character beside the topic word, and do NOT have a character holding a sign or card with the formula or number on it (for example a smiling character next to \"1/3\"). Use people only where the idea is about people, and then keep them the same people throughout.",
        "",
        "WHAT NOT TO DO",
        "- No paragraphs of explanation, no captions that explain, no title banner, no lists of formulas or rules. Words and numbers only where they are part of the scene or are the thing being compared, and kept very short.",
        "- No logos, brands, famous characters or real people.",
        "- Nothing scary, rude or unsuitable for 13-year-olds.",
        "- No watermark, no frame, no signature.",
        "",
        "LOOK",
        "Clean modern illustration, friendly warm colours, clear simple shapes, uncluttered, one focal point (or two matching panels). It must stay readable when small on a phone. Landscape, 3:2.",
        "",
        "STEP 3 - CHECK BEFORE YOU SHOW IT",
        "Ask yourself, and fix the picture if any answer is no:",
        "a. Does it teach exactly this objective, and not a neighbouring one or only the general topic?",
        "b. Does it show what the language or method choice actually DOES, not just that it exists?",
        "c. Are the people, event and meaning really the same in every panel, with only the one thing changed?",
        "d. Is everything countable or checkable correct, and does it follow every instruction in this brief?",
        "e. Is it right for Stage 9, and could it be mistaken for teaching something else?",
        "",
        "Reply with: the lines from Step 1, then the picture, then one line saying what the student should notice. If you could not meet any point above, say which one.",
    ]
    return "\n".join(lines)


def build_words(objective: dict, chapter: str, subject: str, auto: bool = False) -> str:
    """The brief for the few plain sentences beside the picture. It is about the WHOLE objective, never about one picture,
    because every picture of the objective shares these words."""
    near = [str(x) for x in (objective.get("before") or [])] + [str(x) for x in (objective.get("after") or [])]
    plain = (objective.get("plain") or "").strip()
    lines = [
        "Write a few plain sentences that tell a student what ONE learning objective is about. They are shown beside a picture at the top of the lesson, before the lesson starts.",
        "",
        "WHO IT IS FOR",
        f"Students aged 13 to 14 (Cambridge Lower Secondary, Stage 9), subject: {subject}.",
        "",
        "THE LEARNING OBJECTIVE",
        f"Chapter: {chapter}",
        f"{objective['lo_code']}: {objective['lo_text']}",
    ]
    if plain:
        lines.append(f"In plain words: {plain}")
    if near:
        lines += ["", "NEIGHBOURING OBJECTIVES (do not describe these)"] + [f"- {x}" for x in near]
    lines += [
        "",
        "STEP 1 - LIST EVERYTHING THE OBJECTIVE COVERS (write this list first)",
        "Every separate skill, idea, kind of example or case that this objective includes. Read the wording closely: words like \"and\", \"including\", \"such as\" and lists of examples usually mean several things.",
        "",
        "STEP 2 - THE WORDS",
        "- 2 or 3 short sentences, under 60 words, in simple everyday words a 13-year-old understands.",
        "- Cover the WHOLE objective, not just the easiest or most famous part. Do not use one example as if it were the whole objective.",
        "- Say what the student will be able to do, and why it is worth knowing.",
        "- No jargon, do not repeat the objective's wording, no bullet points.",
        "- Do not mention any picture, drawing or scene. The words must still make sense with any picture.",
        "",
        "Reply with the words from Step 2 only: no list, no heading." if auto else "Reply with the list from Step 1, then the words from Step 2.",
    ]
    return "\n".join(lines)
