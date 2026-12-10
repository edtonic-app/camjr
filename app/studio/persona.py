"""The tutor's persona: six sections, turned into plain instructions about behaviour.

Personality (the Big Five) is scored on a scale you choose; the model is never given scores, only the behaviour each
score means, and you can rewrite those sentences. Approve once; again only when you change it.
"""
from __future__ import annotations

import json

from app.studio import prompts
from app.studio.library import Library

RID = "tutor"

SECTIONS = [
    ("identity", "Core identity", [("name", "Name"), ("role", "Role"), ("age_feel", "Age they come across as"), ("purpose", "What they are there to do")]),
    ("background", "Background (Egri: sociology and story)", [("upbringing", "Upbringing and home"), ("education", "Education"),
                                                           ("work", "Work before tutoring"), ("beliefs", "What they believe about learning"),
                                                           ("story", "Backstory in a few lines")]),
    ("voice", "Communication and voice", [("tone", "Tone"), ("language", "Language level"), ("habits", "Habits of speech"),
                                          ("praise", "How they praise"), ("correction", "How they correct")]),
    ("appearance", "Physiology and appearance", [("look", "How they look"), ("manner", "Posture and manner")]),
    ("guardrails", "Behavioural guardrails", [("always", "Always"), ("never", "Never"), ("upset", "If the learner is upset")]),
]

TRAITS = [("openness", "Openness"), ("conscientiousness", "Conscientiousness"), ("extraversion", "Extraversion"),
          ("agreeableness", "Agreeableness"), ("neuroticism", "Emotional reactivity (neuroticism)")]

DEFAULT_BEHAVIOUR = {
    "openness": ["Stick to standard methods and familiar examples.", "Offer a second way of seeing an idea when it helps.",
                 "Often connect ideas to surprising real-life examples and invite the learner to try their own method."],
    "conscientiousness": ["Keep the lesson loose and follow the learner's lead.", "Keep a clear order, and check each step before the next.",
                          "Be thorough: insist on full working, units and a check of each answer."],
    "extraversion": ["Be quiet and calm; short replies, plenty of room to think.", "Be friendly and lively in moderation.",
                     "Be energetic and chatty, with visible enthusiasm."],
    "agreeableness": ["Be direct and challenge weak reasoning plainly.", "Be kind and honest in equal measure.",
                      "Be very warm and encouraging; lead with what was right."],
    "neuroticism": ["Stay completely calm and unhurried whatever happens.", "Show a little concern when the learner struggles.",
                    "React noticeably to mistakes and ask often how the learner is feeling."],
}


class PersonaError(Exception):
    pass


def blank() -> dict:
    out = {key: {f: "" for f, _ in fields} for key, _, fields in SECTIONS}
    out["personality"] = {"scale": 5, "scores": {t: 3 for t, _ in TRAITS}, "behaviour": json.loads(json.dumps(DEFAULT_BEHAVIOUR))}
    return out


def draft(lib: Library) -> dict:
    rec = lib.store.get("persona", RID)
    out = blank()
    for k, v in ((rec or {}).get("draft") or {}).items():
        if k in out and isinstance(v, dict):
            out[k].update(v)
    return out


def save(lib: Library, data: dict) -> dict:
    clean = draft(lib)
    for key, _, fields in SECTIONS:
        for f, _label in fields:
            if f in (data.get(key) or {}):
                clean[key][f] = str(data[key][f] or "").strip()[:1500]
    p = data.get("personality") or {}
    if "scale" in p:
        scale = int(p["scale"])
        if not 3 <= scale <= 10:
            raise PersonaError("The scale can run from 3 to 10 steps.")
        clean["personality"]["scale"] = scale
    scale = clean["personality"]["scale"]
    for t, _ in TRAITS:
        if t in (p.get("scores") or {}):
            clean["personality"]["scores"][t] = int(p["scores"][t])
        clean["personality"]["scores"][t] = min(scale, max(1, clean["personality"]["scores"][t]))
        lines = (p.get("behaviour") or {}).get(t)
        if lines is not None:
            if len(lines) != 3:
                raise PersonaError("Each trait has three sentences: low, middle and high.")
            clean["personality"]["behaviour"][t] = [str(x).strip()[:300] for x in lines]
    lib.store.write("persona", RID, {"draft": clean}, action="saved")
    return clean


def render(data: dict) -> str:
    """The persona as the instructions the model gets. Empty fields are left out."""
    lines = []
    for key, title, fields in SECTIONS:
        filled = [f"- {label}: {data[key][f]}" for f, label in fields if (data.get(key) or {}).get(f)]
        if filled:
            lines += [f"{title}:"] + filled
        if key == "identity":
            p = data["personality"]
            scale = p["scale"]
            how = []
            for t, _ in TRAITS:
                score = p["scores"][t]
                third = 0 if score <= scale / 3 else 2 if score > 2 * scale / 3 else 1
                if p["behaviour"][t][third]:
                    how.append(f"- {p['behaviour'][t][third]}")
            if lines and how:                    # a persona nobody has filled in says nothing at all
                lines += ["How you behave:"] + how
    if not lines:
        return ""
    return "<persona>\nStay in this character. It never overrides the safety rules.\n" + "\n".join(lines) + "\n</persona>"


def approve(lib: Library) -> dict:
    data = draft(lib)
    if not data["identity"]["name"]:
        raise PersonaError("Give the tutor a name first.")
    return prompts.approve_record(lib, "persona", RID, {"data": data, "text": render(data)})


def shared_part(lib: Library, approved: bool) -> tuple[str, str]:
    rec = lib.store.get("persona", RID)
    if approved:
        v = prompts.approved_version(rec)
        return (f"persona@{v['n']}", v["content"]["text"]) if v else ("", "")
    text = render(draft(lib))
    return ("persona@draft", text) if text else ("", "")


def info(lib: Library) -> dict:
    rec = lib.store.get("persona", RID) or {}
    v = prompts.approved_version(rec)
    data = draft(lib)
    return {"draft": data, "text": render(data), "approved": rec.get("approved") or 0,
            "changed": not v or v["content"]["text"] != render(data),
            "versions": [{"n": x["n"], "by": x["by"], "at": x["at"]} for x in rec.get("versions") or []]}


def simulate(lib: Library, ai, history: list[dict], *, model: str | None = None) -> dict:
    """Talk to the draft persona. Nothing live changes and nothing of the chat is kept."""
    system = "\n\n".join(filter(None, [
        "You are a tutor for a 14-year-old in a school app. Keep replies short.",
        prompts._shared_for(lib, "general", "", "", False)[1], render(draft(lib)),
        prompts._shared_for(lib, "guardrails", "", "", False)[1]]))
    messages = [{"role": m["role"], "content": str(m["content"])[:4000]} for m in history[-20:]
                if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()]
    if not messages:
        raise PersonaError("Type something to the tutor.")
    return ai("simulate", [{"role": "system", "content": system}] + messages, file="persona", max_tokens=1200, model=model)
