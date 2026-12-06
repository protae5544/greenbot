import os
import html
from pathlib import Path

import gradio as gr

from middleware import generate_reply, load_knowledge, load_persona, PERSONA_PATH

# Free Hugging Face Spaces run on ZeroGPU hardware, which refuses to start unless
# the app declares at least one GPU function. This app only calls the Typhoon API
# over the network, so this hook is never invoked and uses no GPU quota.
try:
    import spaces

    @spaces.GPU(duration=1)
    def _zerogpu_startup_hook():
        return True
except Exception:  # running locally without the spaces package
    pass

BASE_DIR = Path(__file__).parent

# --- Assets (inline SVG so no external files needed) ---

BASS_SVG = r"""
<svg width="120" height="220" viewBox="0 0 120 220" xmlns="http://www.w3.org/2000/svg" aria-label="Murdoc bass">
  <defs>
    <filter id="glow">
      <feGaussianBlur stdDeviation="2.5" result="coloredBlur"/>
      <feMerge>
        <feMergeNode in="coloredBlur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>
  <g filter="url(#glow)" fill="none" stroke="#00FF41" stroke-width="2.2">
    <!-- headstock -->
    <path d="M52 8 L72 2 L82 18 L68 28 Z" fill="#111"/>
    <circle cx="60" cy="12" r="2" fill="#00FF41"/>
    <circle cx="68" cy="10" r="2" fill="#00FF41"/>
    <circle cx="74" cy="16" r="2" fill="#00FF41"/>
    <circle cx="66" cy="20" r="2" fill="#00FF41"/>
    <!-- neck -->
    <rect x="56" y="24" width="10" height="95" rx="2" fill="#1a1a1a"/>
    <line x1="58" y1="35" x2="64" y2="35"/>
    <line x1="58" y1="50" x2="64" y2="50"/>
    <line x1="58" y1="65" x2="64" y2="65"/>
    <line x1="58" y1="80" x2="64" y2="80"/>
    <line x1="58" y1="95" x2="64" y2="95"/>
    <!-- strings -->
    <line x1="58.5" y1="18" x2="55" y2="150" stroke-width="1"/>
    <line x1="63.5" y1="18" x2="67" y2="150" stroke-width="1"/>
    <!-- body -->
    <path d="M61 110 C30 115 18 145 25 175 C32 205 55 215 75 205 C100 193 108 160 95 135 C86 118 75 112 61 110 Z" fill="#0b0b0b"/>
    <path d="M58 130 C45 134 40 150 45 165 C50 178 65 180 75 170 C86 158 84 140 72 132 C67 129 62 128 58 130 Z" fill="#111"/>
    <!-- pickups -->
    <rect x="48" y="128" width="20" height="8" rx="2" fill="#00FF41" fill-opacity="0.15"/>
    <rect x="50" y="142" width="22" height="8" rx="2" fill="#00FF41" fill-opacity="0.15"/>
    <!-- knobs -->
    <circle cx="78" cy="160" r="3" fill="#00FF41"/>
    <circle cx="86" cy="150" r="3" fill="#00FF41"/>
    <circle cx="86" cy="170" r="3" fill="#00FF41"/>
    <!-- bridge -->
    <rect x="52" y="170" width="18" height="5" rx="1" fill="#1a1a1a"/>
  </g>
  <text x="60" y="214" text-anchor="middle" font-size="9" fill="#00FF41" font-family="monospace" filter="url(#glow)">MURDOC'S BASS</text>
</svg>
"""

LOGO_SVG = r"""
<svg width="90" height="90" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <filter id="g2"><feGaussianBlur stdDeviation="1.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <circle cx="50" cy="50" r="42" fill="none" stroke="#00FF41" stroke-width="2.5" filter="url(#g2)"/>
  <circle cx="50" cy="50" r="34" fill="none" stroke="#00FF41" stroke-width="1" opacity="0.5"/>
  <text x="50" y="44" text-anchor="middle" font-size="22" fill="#00FF41" font-family="monospace" font-weight="bold" filter="url(#g2)">GOR</text>
  <text x="50" y="66" text-anchor="middle" font-size="18" fill="#00FF41" font-family="monospace" font-weight="bold" filter="url(#g2)">ILLAZ</text>
</svg>
"""


def esc(s: str) -> str:
    return html.escape(s).replace("\n", "<br>")


def build_thought_html(thought: str, active: bool = False) -> str:
    status = "INCOMING TRANSMISSION..." if active else "MURDOC THOUGHT MONITOR"
    body = esc(thought) if thought else "รอคำถามจากลูกน้อง... กดส่งมาได้เลย"
    glitch_class = "glitch active-glitch" if active else "glitch"
    pulse = "pulse-on" if active else ""
    return f"""
<div class="thought-shell {pulse}">
  <div class="thought-header">
    <span class="dot"></span>
    <span class="thought-title">{status}</span>
    <span class="thought-tag">TOXIC CHANNEL</span>
  </div>
  <div class="thought-body {glitch_class}">
    <span class="prompt-sign">&gt;_</span> {body}
  </div>
  <div class="thought-footer">signal: green // studio: kong // ego: 110%</div>
</div>
"""


def build_avatar_html(state: str = "idle") -> str:
    # state: idle | thinking | talking
    if state == "thinking":
        mood = "กำลังคิด... อย่ารบกวน"
        anim = "anim-shake"
        extra = "<div class='eq'><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "◉_◉"
    elif state == "talking":
        mood = "Murdoc กำลังบ่น (ช่วยอยู่)"
        anim = "anim-bob"
        extra = "<div class='eq on'><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "ò_ó"
    else:
        mood = "พร้อมทำเพลง (มั้ง)"
        anim = "anim-float"
        extra = "<div class='eq dim'><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "¬_¬"

    return f"""
<div class="avatar-card">
  <div class="avatar-top">
    <div class="logo-wrap {anim}">{LOGO_SVG}</div>
    <div class="bass-wrap {anim}">{BASS_SVG}</div>
  </div>
  <div class="murdoc-face">
    <div class="face-screen">
      <div class="face-label">MURDOC NICCALS</div>
      <div class="face-eyes">{eye}</div>
      <div class="face-mouth">█▄▄▄▄█</div>
    </div>
  </div>
  <div class="mood-line"><span class="mood-dot"></span>{mood}</div>
  {extra}
  <div class="easter">EASTER EGG: เบสของ Murdoc กำลังสั่นตามสตูดิโอ</div>
</div>
"""


CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=VT323&family=Rock+Salt&family=Share+Tech+Mono&display=swap');

:root {
  --toxic: #00FF41;
  --toxic2: #32CD32;
  --bg: #050805;
  --panel: #0a120a;
  --line: rgba(0,255,65,0.25);
}

body, .gradio-container {
  background: #050805 !important;
  color: #caffd2 !important;
  font-family: 'Share Tech Mono', monospace !important;
}

/* animated neon background */
.gradio-container::before {
  content: "";
  position: fixed;
  inset: 0;
  background:
    repeating-linear-gradient(
      90deg,
      transparent 0px,
      transparent 78px,
      rgba(0,255,65,0.06) 79px,
      rgba(0,255,65,0.06) 80px
    ),
    repeating-linear-gradient(
      0deg,
      transparent 0px,
      transparent 78px,
      rgba(0,255,65,0.04) 79px,
      rgba(0,255,65,0.04) 80px
    );
  pointer-events: none;
  z-index: 0;
  animation: gridMove 12s linear infinite;
}
.gradio-container::after {
  content: "";
  position: fixed;
  left: -10%;
  top: 0;
  width: 120%;
  height: 100%;
  background:
    radial-gradient(ellipse at 20% 10%, rgba(0,255,65,0.12), transparent 35%),
    radial-gradient(ellipse at 80% 80%, rgba(0,255,65,0.10), transparent 35%),
    linear-gradient(115deg, transparent 0%, rgba(0,255,65,0.06) 45%, transparent 46%, transparent 54%, rgba(0,255,65,0.06) 55%, transparent 100%);
  background-size: 100% 100%, 100% 100%, 220% 220%;
  pointer-events: none;
  z-index: 0;
  animation: neonSweep 6s linear infinite;
}
@keyframes gridMove {
  0% { transform: translateY(0px); }
  100% { transform: translateY(80px); }
}
@keyframes neonSweep {
  0% { background-position: 0 0, 0 0, 0% 0%; }
  100% { background-position: 0 0, 0 0, 100% 100%; }
}

.gradio-container > * { position: relative; z-index: 1; }

#title-block {
  border: 1px solid var(--toxic);
  background: linear-gradient(180deg, rgba(0,255,65,0.10), rgba(0,0,0,0.6));
  padding: 18px 20px;
  border-radius: 6px;
  box-shadow: 0 0 18px rgba(0,255,65,0.18), inset 0 0 40px rgba(0,255,65,0.05);
  margin-bottom: 8px;
}
#title-main {
  font-family: 'Rock Salt', cursive;
  color: var(--toxic);
  font-size: 34px;
  line-height: 1.3;
  text-shadow: 0 0 8px rgba(0,255,65,0.8), 2px 2px 0 #003b10;
  margin: 0 0 6px 0;
}
#title-sub {
  font-family: 'VT323', monospace;
  color: #9dffb3;
  font-size: 24px;
  letter-spacing: 1px;
}

/* panels */
.panel {
  border: 1px solid var(--line);
  background: rgba(5, 12, 5, 0.88);
  border-radius: 6px;
  box-shadow: 0 0 12px rgba(0,255,65,0.08);
}

/* thought monitor */
.thought-shell {
  border: 1px solid var(--toxic);
  background: #020602;
  border-radius: 6px;
  overflow: hidden;
  box-shadow: 0 0 16px rgba(0,255,65,0.20);
  min-height: 170px;
}
.thought-shell.pulse-on {
  animation: boxPulse 0.25s linear 2;
}
@keyframes boxPulse {
  0% { box-shadow: 0 0 10px rgba(0,255,65,0.2); }
  50% { box-shadow: 0 0 30px rgba(0,255,65,0.7); }
  100% { box-shadow: 0 0 10px rgba(0,255,65,0.2); }
}
.thought-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: rgba(0,255,65,0.08);
  border-bottom: 1px solid rgba(0,255,65,0.35);
  font-family: 'VT323', monospace;
  font-size: 22px;
  color: var(--toxic);
}
.dot {
  width: 10px; height: 10px; border-radius: 50%;
  background: var(--toxic);
  box-shadow: 0 0 10px var(--toxic);
  animation: blink 1s infinite;
}
@keyframes blink { 50% { opacity: 0.2; } }
.thought-tag {
  margin-left: auto;
  font-size: 16px;
  color: #7dff98;
  border: 1px solid rgba(0,255,65,0.4);
  padding: 2px 8px;
}
.thought-body {
  padding: 16px;
  font-family: 'VT323', monospace;
  font-size: 24px;
  line-height: 1.35;
  color: #b6ffbf;
  min-height: 90px;
  text-shadow: 0 0 4px rgba(0,255,65,0.35);
}
.prompt-sign { color: var(--toxic); margin-right: 6px; }
.thought-footer {
  padding: 8px 14px;
  font-size: 12px;
  color: rgba(0,255,65,0.65);
  border-top: 1px dashed rgba(0,255,65,0.25);
  letter-spacing: 1px;
}

/* glitch */
.glitch { position: relative; }
.active-glitch {
  animation: glitchShift 0.22s steps(2) 4;
}
@keyframes glitchShift {
  0% { transform: translate(0,0) skew(0deg); filter: hue-rotate(0deg); }
  20% { transform: translate(-3px,1px) skew(-1deg); text-shadow: 2px 0 #ff0055, -2px 0 #00ffee; }
  40% { transform: translate(3px,-1px) skew(1deg); }
  60% { transform: translate(-2px,0) skew(0deg); filter: hue-rotate(20deg); }
  80% { transform: translate(2px,1px) skew(-0.5deg); text-shadow: -2px 0 #ff0055, 2px 0 #00ffee; }
  100% { transform: translate(0,0) skew(0deg); filter: hue-rotate(0deg); }
}

/* avatar */
.avatar-card {
  border: 1px solid var(--toxic);
  background: #050a05;
  border-radius: 6px;
  padding: 14px;
  text-align: center;
  box-shadow: 0 0 16px rgba(0,255,65,0.15);
  min-height: 420px;
}
.avatar-top { display: flex; justify-content: center; align-items: flex-end; gap: 8px; min-height: 230px; }
.logo-wrap svg, .bass-wrap svg { max-width: 100%; height: auto; }
.anim-float { animation: floaty 3s ease-in-out infinite; }
.anim-bob { animation: bob 0.6s ease-in-out infinite; }
.anim-shake { animation: shake 0.18s linear infinite; }
@keyframes floaty { 0%,100% { transform: translateY(0px); } 50% { transform: translateY(-8px); } }
@keyframes bob { 0%,100% { transform: translateY(0px) rotate(-1deg); } 50% { transform: translateY(-5px) rotate(1deg); } }
@keyframes shake { 0% { transform: translate(0,0) rotate(0deg);} 25%{transform: translate(-2px,1px) rotate(-2deg);} 50%{transform: translate(2px,-1px) rotate(2deg);} 75%{transform: translate(-1px,-1px) rotate(-1deg);} 100%{transform: translate(0,0) rotate(0deg);} }

.murdoc-face { margin: 10px auto 8px auto; }
.face-screen {
  display: inline-block;
  border: 1px solid rgba(0,255,65,0.5);
  background: #000;
  padding: 10px 18px;
  min-width: 220px;
  box-shadow: inset 0 0 20px rgba(0,255,65,0.12);
}
.face-label { font-family: 'VT323', monospace; font-size: 20px; color: #7dff98; margin-bottom: 4px; }
.face-eyes { font-family: 'VT323', monospace; font-size: 34px; color: var(--toxic); text-shadow: 0 0 8px var(--toxic); }
.face-mouth { font-family: 'VT323', monospace; font-size: 18px; color: #7dff98; margin-top: 4px; }

.mood-line { margin-top: 10px; font-family: 'VT323', monospace; font-size: 24px; color: #b6ffbf; }
.mood-dot { display:inline-block; width:10px; height:10px; background:var(--toxic); border-radius:50%; margin-right:10px; box-shadow:0 0 8px var(--toxic); vertical-align:middle; }
.easter { margin-top: 10px; font-size: 11px; color: rgba(0,255,65,0.55); }

.eq { display:flex; justify-content:center; gap:6px; margin-top: 14px; height: 34px; align-items:flex-end; }
.eq span { width: 10px; background: var(--toxic); box-shadow: 0 0 8px rgba(0,255,65,0.7); height: 8px; border-radius: 2px; animation: eq 0.7s ease-in-out infinite; }
.eq span:nth-child(2) { animation-delay: 0.1s; }
.eq span:nth-child(3) { animation-delay: 0.2s; }
.eq span:nth-child(4) { animation-delay: 0.3s; }
.eq span:nth-child(5) { animation-delay: 0.4s; }
.eq.dim span { opacity: 0.25; animation: none; height: 6px; }
.eq.on span { opacity: 1; }
@keyframes eq { 0%,100% { height: 6px; } 50% { height: 34px; } }

/* chatbot */
#chatbot {
  border: 1px solid var(--line) !important;
  background: rgba(0,0,0,0.75) !important;
  min-height: 420px;
}
#chatbot .message.user { background: rgba(0,255,65,0.10) !important; border: 1px solid rgba(0,255,65,0.25) !important; }
#chatbot .message.bot { background: rgba(10,18,10,0.95) !important; border: 1px solid rgba(0,255,65,0.18) !important; }

/* inputs/buttons */
textarea, input[type="text"] {
  background: #050a05 !important;
  color: #b6ffbf !important;
  border: 1px solid rgba(0,255,65,0.4) !important;
  font-family: 'Share Tech Mono', monospace !important;
}
button.primary {
  background: #00b32d !important;
  color: #001a06 !important;
  border: 1px solid #00FF41 !important;
  font-family: 'VT323', monospace !important;
  font-size: 22px !important;
  font-weight: bold !important;
  box-shadow: 0 0 10px rgba(0,255,65,0.25);
}
button.primary:hover { background: #00FF41 !important; }
button.secondary {
  background: #0a120a !important;
  color: #7dff98 !important;
  border: 1px solid rgba(0,255,65,0.35) !important;
  font-family: 'VT323', monospace !important;
  font-size: 20px !important;
}
label, .gr-input-label { color: #8dff9f !important; }
.small-note { color: rgba(0,255,65,0.65); font-size: 13px; margin-top: 4px; }
footer { display: none !important; }
"""


def load_status() -> str:
    persona = load_persona()
    knowledge = load_knowledge()
    klen = len(knowledge.strip())
    has_key = bool(os.getenv("TYPHOON_API_KEY") or os.getenv("OPENAI_API_KEY"))
    mode = "API MODE (พบ API key ใน env)" if has_key else "DEMO MODE (ยังไม่มี API key - ตอบแบบตัวอย่าง)"
    base_url = getattr(persona, "base_url", "")
    return (
        f"โหมด: {mode}\n"
        f"ตัวละคร: {persona.name}\n"
        f"โมเดล (เมื่อใช้ API): {persona.model}\n"
        f"Base URL: {base_url}\n"
        f"ไฟล์บุคลิก: {PERSONA_PATH.name} (แก้แล้วมีผลทันที)\n"
        f"ความรู้พิเศษโหลดได้: {klen} ตัวอักษร จากโฟลเดอร์ knowledge/"
    )


def respond(message, chat_history, api_key_input):
    if not message or not message.strip():
        yield chat_history, build_thought_html("ไม่มีข้อความ... พิมพ์อะไรมาสิ ลูกน้อง", active=False), build_avatar_html("idle"), load_status()
        return

    persona = load_persona()
    user_msg = message.strip()

    # show thinking state
    thinking_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": "⚡ Murdoc กำลังเสียบสายเบส... (กำลังคิด)"},
    ]
    yield thinking_history, build_thought_html("กำลังดึงสัญญาณจากสมองของ Murdoc... รอสักแป๊บ", active=True), build_avatar_html("thinking"), load_status()

    # build plain history for middleware (role/content only)
    plain_history = []
    for m in chat_history:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
            plain_history.append({"role": m["role"], "content": str(m.get("content", ""))})

    api_key = (api_key_input or "").strip() or None
    result = generate_reply(user_msg, plain_history, api_key=api_key)

    thought = result.get("thought_process", "")
    final = result.get("final_response", "")

    final_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": final},
    ]

    yield final_history, build_thought_html(thought, active=False), build_avatar_html("talking"), load_status()


def clear_chat():
    persona = load_persona()
    return [], build_thought_html("หน้าจอล้างแล้ว. เริ่มใหม่ได้เลย", active=False), build_avatar_html("idle"), load_status(), ""


with gr.Blocks(title="Murdoc AI (Gorillaz) - Green Room", theme=gr.themes.Base(), css=CSS) as demo:
    gr.HTML("""
<div id="title-block">
  <div id="title-main">MURDOC'S GREEN ROOM</div>
  <div id="title-sub">GORILLAZ BASSIST AI // ลูกน้องใหม่ มาคุยกับตำนานได้เลย</div>
</div>
""")

    with gr.Row():
        with gr.Column(scale=3):
            thought_html = gr.HTML(build_thought_html(""), elem_classes=["panel"])
            chatbot = gr.Chatbot(
                label="สตูดิโอคุยกับ Murdoc",
                height=430,
                elem_id="chatbot",
                type="messages",
                value=[{"role": "assistant", "content": load_persona().greeting}],
            )
            msg = gr.Textbox(
                label="พิมพ์คุยกับ Murdoc (ลูกน้องถามมาได้เลย)",
                placeholder="เช่น: สอนคอร์ดเบสง่ายๆ หน่อย / ช่วยแต่งท่อนเพลง / วง Gorillaz คืออะไร",
                lines=2,
            )
            with gr.Row():
                send = gr.Button("ส่งให้ Murdoc ⚡", variant="primary")
                clear = gr.Button("ล้างแชต", variant="secondary")

        with gr.Column(scale=2):
            avatar_html = gr.HTML(build_avatar_html("idle"))
            api_key_box = gr.Textbox(
                label="API Key (Typhoon/OpenAI) — เว้นว่างได้ = โหมดเดโม",
                placeholder="ใส่ API key ที่นี่",
                type="password",
            )
            status = gr.Textbox(label="สถานะ Middleware / ความรู้", value=load_status(), lines=6, interactive=False)
            gr.HTML("<div class='small-note'>ทิป: แก้ไฟล์ persona.json หรือ knowledge/notes.md แล้วส่งข้อความใหม่ ระบบจะโหลดใหม่ให้อัตโนมัติ (ไม่ต้องแก้โค้ด)</div>")

    send.click(
        fn=respond,
        inputs=[msg, chatbot, api_key_box],
        outputs=[chatbot, thought_html, avatar_html, status],
    ).then(fn=lambda: "", outputs=[msg])

    msg.submit(
        fn=respond,
        inputs=[msg, chatbot, api_key_box],
        outputs=[chatbot, thought_html, avatar_html, status],
    ).then(fn=lambda: "", outputs=[msg])

    clear.click(
        fn=clear_chat,
        outputs=[chatbot, thought_html, avatar_html, status, msg],
    )

if __name__ == "__main__":
    # Works locally and on Hugging Face Spaces (which sets GRADIO_SERVER_NAME/PORT).
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("GRADIO_SERVER_PORT") or os.getenv("PORT") or 7860),
        ssr_mode=False,
    )
