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


def load_persona() -> MurdocConfig:
    data = json.loads(PERSONA_PATH.read_text(encoding="utf-8"))
    return MurdocConfig(
        name=data.get("name", "Murdoc"),
        system_prompt=data.get("system_prompt", "You are Murdoc."),
        safety_rules=data.get("safety_rules", []),
        model=data.get("model", "gpt-4o-mini"),
        base_url=data.get("base_url", "https://api.openai.com/v1"),
        temperature=float(data.get("temperature", 0.8)),
        greeting=data.get("greeting", "Oi. What do you want?"),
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
    knowledge = load_knowledge()
    safety = "\n- ".join([""] + config.safety_rules) if config.safety_rules else ""
    system = config.system_prompt
    if safety:
        system += f"\n\nกฎความปลอดภัยเพิ่มเติม:{safety}"
    if knowledge:
        system += (
            "\n\nความรู้พิเศษที่มี (ใช้ประกอบการตอบได้ ถ้าเกี่ยวข้อง):\n"
            + knowledge
            + "\n\nถ้าความรู้พิเศษไม่เกี่ยวกับคำถาม ก็ไม่ต้องยัดใส่คำตอบ"
        )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system}]
    # Keep recent history small to stay cheap/stable.
    for turn in history[-8:]:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})
    return messages


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    # strip markdown code fences if the model added them
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    decoder = json.JSONDecoder()
    idx = text.find("{")
    while idx != -1:
        try:
            obj, _ = decoder.raw_decode(text[idx:])
            if isinstance(obj, dict) and (
                obj.get("final_response")
                or obj.get("finalresponse")
                or obj.get("thought_process")
                or obj.get("thoughtprocess")
            ):
                return obj
        except Exception:
            pass
        idx = text.find("{", idx + 1)
    return None


def _json_string_field(text: str, *names: str) -> Optional[str]:
    """Pull one string field out of slightly-broken JSON (e.g. a raw newline inside a string)."""
    for name in names:
        match = re.search(rf'"{name}"\s*:\s*"((?:[^"\\]|\\.)*)"', text, re.DOTALL)
        if not match:
            continue
        value = match.group(1)
        try:
            return json.loads(f'"{value}"')
        except Exception:
            return value.replace("\\n", "\n").replace('\\"', '"').strip()
    return None


def normalize_response(raw_text: str) -> Dict[str, str]:
    raw_text = (raw_text or "").strip()
    obj = _extract_json(raw_text) or {}
    thought = (
        obj.get("thought_process")
        or obj.get("thoughtprocess")
        or _json_string_field(raw_text, "thought_process", "thoughtprocess")
        or "กำลังคิด... จะช่วยลูกน้องยังไงดีให้ตรงเรื่อง"
    )
    final = (
        obj.get("final_response")
        or obj.get("finalresponse")
        or _json_string_field(raw_text, "final_response", "finalresponse")
    )
    if not final:
        # Never show raw JSON scaffolding to the kid.
        final = "พี่กำลังเรียบเรียงคำตอบใหม่ให้มันเข้าท่ากว่านี้ ลองถามอีกทีนะเบบี๋" if raw_text.startswith("{") else raw_text
    return {
        "thought_process": str(thought).strip(),
        "final_response": str(final).strip(),
    }


# --- Demo fallback (no API key needed) ---

def _demo_reply(user_text: str) -> Dict[str, str]:
    t = user_text.lower()
    if any(k in t for k in ["chord", "คอร์ด", "โน้ต"]):
        return {
            "thought_process": "ลูกน้องถามคอร์ด ฟังดูอยากเล่นจริง พี่ต้องช่วยให้ทำได้เลย",
            "final_response": "โถ่ เรื่องคอร์ดเนี่ยง่ายสำหรับพี่ Murdoc สุดหล่อ เอาไปเลย Em - C - G - D. เล่นให้จังหวะมันนิ่งก่อน ค่อยใส่ความกวนทีหลัง อย่าทำให้เบสพี่หน้าแตกนะ\n\nเลือกเอา: 1) เอาคอร์ดนี้ไปซ้อมช้าๆ จนครบเพลง 2) บอกพี่อีกว่าชอบเพลงแนวไหน เดี๋ยวพี่แนะนำคอร์ดที่เข้ามือกว่า",
        }
    if any(k in t for k in ["ลอยกระทง", "เพื่อนชวน", "กลับดึก", "ขออนุญาต", "ไม่ให้ไป"]):
        return {
            "thought_process": "เด็กอยากไปแต่กลัวขอพ่อแม่ ไม่ใช่เรื่องแปลก พี่ต้องช่วยให้พูดตรงๆ และปลอดภัย",
            "final_response": "โถ่วๆ เบบี๋ ฟังพี่ Murdoc ก่อนนะ พี่เข้าใจเลย — อยากไปสนุกกับเพื่อน แต่ไม่เคยออกไปเองแบบนี้ กลัวปะป๊าม่าม๊าไม่โอเค ความรู้สึกนี้มันปกติ ไม่ได้คิดผิดหรอก\n\nแนวทางของอาร์ทิสต์อย่างพี่:\n- เช็กใจตัวเองก่อน: อยากไปจริงไหม และรู้ไหมว่าจะกลับยังไง ปลอดภัยแค่ไหน\n- อย่าเก็บเงียบแล้วกลืนไปเฉยๆ พูดตรงๆ ให้ปะป๊าม่าม๊ารู้: เพื่อนคนไหนชวน (โชว์รูป/แชตได้) ไปไหน กลับกี่โมง มีใครดูแล\n- เสนอทางที่ทำให้เค้าสบายใจขึ้น เช่น ให้ไปส่ง/รับ โทรบอกระหว่างงาน หรือให้ผู้ใหญ่ไปด้วยช่วงแรก\n\nเหนื่อยว่ะคุยเรื่องวัยรุ่น แต่พี่สรุปให้ 2 ทาง: 1) ลองคุยตรงๆ ตามแผนนี้ 2) ถ้ายังไม่พร้อม ก็อยู่เฉยๆ แล้วคุยกันวันหลัง เลือกเอาเองเลย",
        }
    if any(k in t for k in ["สวัสดี", "hello", "hi", "หวัดดี"]):
        return {
            "thought_process": "ลูกน้องมาทัก ต้องรับหน่อยแต่คงคาแรกเตอร์",
            "final_response": "โถ่ หวัดดีเบบี๋! พี่ Murdoc สุดหล่อแห่ง Gorillaz อยู่ตรงนี้ มีเรื่องอะไรถามมาได้เลย จะเรื่องเพลง เรื่องเพื่อน หรือเรื่องที่มันงงๆ ในหัว พี่ฟังตรงๆ ไม่ต้องอ้อม",
        }
    if any(k in t for k in ["เบส", "bass"]):
        return {
            "thought_process": "พูดถึงเบส ตรงถนัดพี่เลย ตอบให้ทำตามได้",
            "final_response": "อยากเล่นเบสให้มันมีพลังงั้นเหรอ? ฟังทางนี้: จับจังหวะให้มั่น ลงนิ้วให้ชัด แล้วค่อยใส่ลูกเล่น ฟัง groove ของ Gorillaz แล้วตาม อย่ากลัวเสียงดัง\n\nเลือกเอา: 1) บอกพี่ว่าพึ่งเริ่มหรือพอเล่นได้แล้ว พี่จะจัดแบบฝึกให้ 2) เอาเพลงที่ชอบมา เดี๋ยวพี่ชี้จุดที่ควรซ้อม",
        }
    return {
        "thought_process": "ลูกน้องถามมาแล้ว พี่ต้องจับใจความแล้วตอบตรงๆ",
        "final_response": f"โถ่ ได้ยินแล้วนะเบบี๋ เรื่อง '{user_text}' เนี่ย พี่ Murdoc เข้าใจว่าเธอกำลังคิดเรื่องนี้อยู่ อยากได้คำตอบตรงๆ ใช่ไหม\n\nบอกพี่เพิ่มอีกนิดได้ไหมว่า ตอนนี้เธออยากได้อะไรจากเรื่องนี้ที่สุด? เดี๋ยวพี่ช่วยแตกทางให้แบบไม่อ้อมค้อม",
    }


def generate_reply(
    user_text: str,
    history: List[Dict[str, str]],
    api_key: Optional[str] = None,
    temperature: Optional[float] = None,
) -> Dict[str, str]:
    config = load_persona()

    # DEMO MODE if no key. Support both env names for convenience.
    key = api_key or os.getenv("TYPHOON_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not key:
        return _demo_reply(user_text)

    try:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=key, base_url=config.base_url)
        messages = build_messages(user_text, history, config)
        completion = client.chat.completions.create(
            model=config.model,
            temperature=config.temperature if temperature is None else float(temperature),
            messages=messages,  # type: ignore[arg-type]
        )
        raw = completion.choices[0].message.content or ""
        return normalize_response(raw)
    except Exception as e:
        # Safe fallback: never crash the UI, keep persona-ish
        return {
            "thought_process": "ระบบมันค้างเหมือนแอมป์เก่าๆ แต่พี่ยังตอบลูกน้องได้",
            "final_response": f"เชื่อมต่อสมองดนตรีไม่ได้ชั่วคราว ({e.__class__.__name__}). ลองเช็ก API key, base_url หรือเน็ต แล้วค่อยถามใหม่ พี่ Murdoc ยังอยู่ตรงนี้ ไม่หนีไปไหนหรอก",
        }
