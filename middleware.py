import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).parent
PERSONA_PATH = BASE_DIR / "persona.json"
KNOWLEDGE_DIR = BASE_DIR / "knowledge"


@dataclass
class MurdocConfig:
    name: str
    system_prompt: str
    safety_rules: List[str]
    model: str
    base_url: str
    temperature: float
    greeting: str
    provider: str


def load_persona() -> MurdocConfig:
    data = json.loads(PERSONA_PATH.read_text(encoding="utf-8"))
    base_url = data.get("base_url", "https://api.openai.com/v1")
    provider = data.get("provider") or ("groq" if "groq.com" in base_url else "openai_compatible")
    return MurdocConfig(
        name=data.get("name", "Murdoc"),
        system_prompt=data.get("system_prompt", "You are Murdoc."),
        safety_rules=data.get("safety_rules", []),
        model=data.get("model", "gpt-4o-mini"),
        base_url=base_url,
        temperature=float(data.get("temperature", 0.8)),
        greeting=data.get("greeting", "Oi. What do you want?"),
        provider=provider,
    )


def load_knowledge() -> str:
    """Load extra 'special knowledge' from knowledge/*.md and knowledge/*.txt.
    Edit these files to update what Murdoc knows, without touching code.
    """
    if not KNOWLEDGE_DIR.exists():
        return ""
    chunks: List[str] = []
    for path in sorted(KNOWLEDGE_DIR.glob("*")):
        if path.suffix.lower() in {".md", ".txt"}:
            text = path.read_text(encoding="utf-8").strip()
            if text:
                chunks.append(f"[{path.name}]\n{text}")
    if not chunks:
        return ""
    return "\n\n".join(chunks)


def build_messages(user_text: str, history: List[Dict[str, str]], config: MurdocConfig) -> List[Dict[str, str]]:
    safety_block = "\n".join(f"- {r}" for r in config.safety_rules) if config.safety_rules else "- Be safe for a 12-year-old."

    knowledge = load_knowledge()
    knowledge_block = (
        f"\n\nExtra knowledge (use only when relevant):\n{knowledge}\n"
        if knowledge
        else ""
    )

    system = (
        f"{config.system_prompt}\n\n"
        f"Extra safety rules:\n{safety_block}\n"
        f"{knowledge_block}\n"
        f"Output format (required): return JSON only, no text outside JSON.\n"
        f'Use this structure every time: {{"thought_process": "...", "final_response": "...", "mood": "smug|cackle|bass|rant|chill"}}\n'
        f"- thought_process: Murdoc's short inner thought (1 sentence, English).\n"
        f"- final_response: the reply to the user in Murdoc's voice (English only).\n"
        f"- mood: pick the emotion that matches the reply for the avatar animation.\n"
        f"Never refuse the user's question. Never answer a different question."
    )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system}]
    for msg in history[-10:]:
        role = msg.get("role")
        content = msg.get("content", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})
    return messages


_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _extract_json(text: str) -> Dict[str, Any]:
    """Best-effort: pull the first JSON object out of a model reply.

    Models wrap JSON in code fences, add chatter around it, emit literal
    newlines inside strings, or get cut off mid-object. Try every form
    before giving up, so a usable reply is never thrown away.
    """
    text = (text or "").strip()
    if not text:
        return {}

    candidates: List[str] = [m.group(1).strip() for m in _JSON_FENCE_RE.finditer(text)]
    candidates.append(text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])

    for cand in candidates:
        if not cand:
            continue
        for strict in (True, False):
            try:
                obj = json.loads(cand, strict=strict)
            except Exception:
                continue
            if isinstance(obj, dict):
                return obj
            if isinstance(obj, list):
                for item in obj:
                    if isinstance(item, dict):
                        return item
    return {}


def _json_string_field(text: str, *keys: str) -> str:
    """Regex fallback for one string field when the whole blob won't parse."""
    text = text or ""
    for key in keys:
        pattern = rf'"{re.escape(key)}"\s*:\s*"((?:[^"\\]|\\.)*)"'
        match = re.search(pattern, text, re.S)
        if match:
            raw = match.group(1)
            try:
                return json.loads(f'"{raw}"')
            except Exception:
                return raw.replace('\\"', '"').replace("\\n", "\n").replace("\\'", "'")
    # Truncated / unterminated string at the end of the output.
    for key in keys:
        match = re.search(rf'"{re.escape(key)}"\s*:\s*"(.+)$', text, re.S)
        if match:
            tail = match.group(1)
            return tail.replace('\\"', '"').replace("\\n", "\n").replace("\\'", "'").strip()
    return ""


_MOOD_KEYWORDS = (
    ("rant", ("bloody idiot", "shut up", "stupid", "idiot", "wanker", "useless", "annoyin", "rant", "hate", "furious", "screamin", "yell")),
    ("cackle", ("mwahaha", "cackle", "haha", "laugh", "bruh", "silly", "joke", "chaos")),
    ("bass", ("bass", "riff", "chord", "strum", "guitar", "song", "music", "studio", "amp")),
    ("chill", ("chill", "relax", "calm", "ok mate", "easy", "breathe", "no worries", "fine")),
)


def _infer_mood(text: str) -> str:
    """Pick an avatar mood from the reply text when the model omits it."""
    lowered = (text or "").lower()
    scores = {mood: sum(1 for w in words if w in lowered) for mood, words in _MOOD_KEYWORDS}
    best = max(scores, key=lambda m: scores[m])
    return best if scores[best] > 0 else "smug"


def normalize_response(raw_text: str) -> Dict[str, str]:
    raw_text = (raw_text or "").strip()
    obj = _extract_json(raw_text) or {}
    thought = (
        obj.get("thought_process")
        or obj.get("thoughtprocess")
        or _json_string_field(raw_text, "thought_process", "thoughtprocess")
        or "schemin' how to answer like the bass genius I am"
    )
    final = (
        obj.get("final_response")
        or obj.get("finalresponse")
        or _json_string_field(raw_text, "final_response", "finalresponse")
    )
    if not final:
        final = "bruh my brain glitched for a sec. say it again, mate." if raw_text.startswith("{") else raw_text
    mood = str(obj.get("mood") or _infer_mood(final)).strip().lower()
    if mood not in {"smug", "cackle", "bass", "rant", "chill"}:
        mood = _infer_mood(final)
    return {
        "thought_process": str(thought).strip(),
        "final_response": str(final).strip(),
        "mood": mood,
    }


# --- Demo fallback (no API key needed) ---

def _demo_reply(user_text: str) -> Dict[str, str]:
    t = (user_text or "").lower()
    if any(k in t for k in ["bass", "guitar", "chord", "song", "music", "riff"]):
        return {
            "thought_process": "they wanna talk music so imma flex my bass god brain",
            "final_response": "*strums bass* Oi mate, bass iz ez when u got my evil genius hands. Keep it loud, keep it grimy, and dont play it boring like 2-D, innit. Tell me wut vibe u want and I'll cook up somethin' filthy. Mwahaha!",
            "mood": "bass",
        }
    if any(k in t for k in ["hello", "hi", "hey", "yo", "sup"]):
        return {
            "thought_process": "new victim walked in, gotta act cool",
            "final_response": "*cackles* Yo, welcome to Kong Studios, mate. I'm Murdoc Niccals, the actual legend holdin' Gorillaz together. So wut u want from a rock god today, huh?",
            "mood": "cackle",
        }
    if any(k in t for k in ["sad", "scared", "stress", "worried", "lonely", "angry"]):
        return {
            "thought_process": "they sound shaky, gotta be rough but not useless",
            "final_response": "Oi, chill for a sec, mate. Even a genius like me knows when ur brain's doin' too much noise. Tell me wut's messin' with u and we'll sort it, no cap.",
            "mood": "chill",
        }
    return {
        "thought_process": "gotta answer this like the smug genius i am",
        "final_response": f"*smirks* Yeah yeah, I heard ya, mate. U said '{user_text}'. Lemme put my big Murdoc brain on it and spit the real answer, not that boring 2-D nonsense. Wut else u got?",
        "mood": "smug",
    }


def generate_reply(
    user_text: str,
    history: List[Dict[str, str]],
    api_key: Optional[str] = None,
    temperature: Optional[float] = None,
) -> Dict[str, str]:
    config = load_persona()

    # DEMO MODE if no key. Support both env names for convenience.
    key = (
        api_key
        or os.getenv("GROQ_API_KEY")
        or os.getenv("TYPHOON_API_KEY")
        or os.getenv("OPENAI_API_KEY")
    )
    if not key:
        return _demo_reply(user_text)

    try:
        messages = build_messages(user_text, history, config)
        temp = config.temperature if temperature is None else float(temperature)

        if config.provider == "groq":
            from groq import Groq  # type: ignore

            client = Groq(api_key=key)
            completion = client.chat.completions.create(
                model=config.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=temp,
                max_completion_tokens=1024,
                top_p=0.95,
                stream=False,
            )
        else:
            from openai import OpenAI  # type: ignore

            client = OpenAI(api_key=key, base_url=config.base_url)
            completion = client.chat.completions.create(
                model=config.model,
                temperature=temp,
                messages=messages,  # type: ignore[arg-type]
            )
        raw = completion.choices[0].message.content or ""
        return normalize_response(raw)
    except Exception as e:
        # Safe fallback: never crash the UI, keep persona-ish
        return {
            "thought_process": "amp blew up mid-genius moment",
            "final_response": f"*kicks the amp* Oi, my brain link glitched ({e.__class__.__name__}). Check the API key or the net, mate, then hit me again. Murdoc ain't goin' nowhere.",
            "mood": "rant",
        }
