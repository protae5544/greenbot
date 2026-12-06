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

AVATAR_SVG = r"""
<svg width="170" height="170" viewBox="0 0 170 170" xmlns="http://www.w3.org/2000/svg" aria-label="Murdoc portrait">
  <defs>
    <radialGradient id="faceg" cx="50%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#3aff8a" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#001a10" stop-opacity="0.9"/>
    </radialGradient>
    <filter id="glowg"><feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <clipPath id="hexclip"><polygon points="85,8 150,42 150,118 85,152 20,118 20,42"/></clipPath>
  </defs>
  <!-- outer frame -->
  <polygon points="85,4 154,40 154,120 85,156 16,120 16,40" fill="#06110d" stroke="#00ff8a" stroke-width="2" filter="url(#glowg)"/>
  <polygon points="85,12 146,45 146,115 85,148 24,115 24,45" fill="none" stroke="#19c9a0" stroke-width="1" opacity="0.7"/>
  <g clip-path="url(#hexclip)">
    <rect x="0" y="0" width="170" height="170" fill="url(#faceg)"/>
    <!-- scanlines -->
    <g stroke="#00ff8a" stroke-width="0.5" opacity="0.12">
      <line x1="0" y1="20" x2="170" y2="20"/><line x1="0" y1="35" x2="170" y2="35"/><line x1="0" y1="50" x2="170" y2="50"/>
      <line x1="0" y1="65" x2="170" y2="65"/><line x1="0" y1="80" x2="170" y2="80"/><line x1="0" y1="95" x2="170" y2="95"/>
      <line x1="0" y1="110" x2="170" y2="110"/><line x1="0" y1="125" x2="170" y2="125"/><line x1="0" y1="140" x2="170" y2="140"/>
    </g>
    <!-- stylized murdoc face (hologram) -->
    <g filter="url(#glowg)" stroke="#58ffb0" fill="none" stroke-width="1.8">
      <ellipse cx="85" cy="92" rx="34" ry="40" fill="#071a12" fill-opacity="0.8"/>
      <path d="M58 72 L72 66 L85 70 L98 66 L112 72" /> <!-- brow ridge -->
      <path d="M68 84 L78 82 L80 86 L70 88 Z" fill="#00ff8a" fill-opacity="0.7"/> <!-- left eye -->
      <path d="M102 84 L92 82 L90 86 L100 88 Z" fill="#00ff8a" fill-opacity="0.7"/> <!-- right eye -->
      <path d="M85 86 L80 104 L85 108 L90 104 Z" /> <!-- nose -->
      <path d="M72 118 Q85 126 98 118" /> <!-- mouth -->
      <path d="M72 118 L68 115 M98 118 L102 115" /> <!-- mouth corners -->
      <path d="M60 60 L55 45 M75 58 L72 40 M85 55 L85 36 M95 58 L98 40 M110 60 L115 45" stroke-width="1.4"/> <!-- hair spikes -->
      <path d="M58 102 L50 108 M112 102 L120 108" opacity="0.7"/> <!-- jaw -->
    </g>
    <!-- hologram bars -->
    <rect x="20" y="132" width="130" height="18" fill="#001a10" fill-opacity="0.8"/>
    <text x="85" y="145" text-anchor="middle" font-size="10" fill="#00ff8a" font-family="monospace" filter="url(#glowg)">MURDOC // BASSIST</text>
  </g>
  <!-- corner ticks -->
  <g stroke="#00ff8a" stroke-width="1.5" fill="none">
    <path d="M16 55 L8 55 L8 40 L16 40"/><path d="M154 55 L162 55 L162 40 L154 40"/>
    <path d="M16 105 L8 105 L8 120 L16 120"/><path d="M154 105 L162 105 L162 120 L154 120"/>
  </g>
</svg>
"""


def esc(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def build_hud_header(state: str = "IDLE") -> str:
    state = state.upper()
    col = "#00ff8a" if state == "ONLINE" else "#19c9a0" if state == "THINKING" else "#7fffd4"
    return f"""
<div class="hud-header">
  <div class="hud-header-left">
    <div class="hud-brand">KONG STUDIOS // TACTICAL COMMS TERMINAL</div>
    <div class="hud-title">MURDOC NICCALS <span class="hud-title-dim">AI CHARACTER INTERFACE</span></div>
    <div class="hud-sub">GORILLAZ OPS CHANNEL • TOXIC GREEN NODE • CHILD-SAFE MODE: ACTIVE</div>
  </div>
  <div class="hud-header-right">
    <div class="hud-stat"><span class="k">SYS</span><span class="v online">ONLINE</span></div>
    <div class="hud-stat"><span class="k">STATE</span><span class="v" style="color:{col}">{state}</span></div>
    <div class="hud-stat"><span class="k">LINK</span><span class="v">TYPHOON/API</span></div>
  </div>
</div>
"""


def build_thought_html(thought: str, active: bool = False) -> str:
    status = "INCOMING TRANSMISSION // DECODING..." if active else "THOUGHT MONITOR // LAST SIGNAL"
    body = esc(thought) if thought else "รอคำถามจากลูกน้อง... กดส่งมาได้เลย"
    glitch_class = "glitch active-glitch" if active else "glitch"
    pulse = "pulse-on" if active else ""
    return f"""
<div class="panel hud-panel {pulse}">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">{status}</span>
    <span class="panel-code">CH-02</span>
  </div>
  <div class="thought-body {glitch_class}">
    <span class="prompt-sign">&gt;_</span> {body}
  </div>
  <div class="panel-foot">signal: green // encrypt: off // ego: 110%</div>
</div>
"""


def build_avatar_html(state: str = "idle") -> str:
    if state == "thinking":
        mood = "กำลังคิด... อย่ารบกวน"
        anim = "anim-shake"
        extra = "<div class='eq on'><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "◉_◉"
        tag = "PROCESSING"
    elif state == "talking":
        mood = "Murdoc กำลังบ่น (ช่วยอยู่)"
        anim = "anim-bob"
        extra = "<div class='eq on'><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "ò_ó"
        tag = "TRANSMITTING"
    else:
        mood = "พร้อมทำเพลง (มั้ง)"
        anim = "anim-float"
        extra = "<div class='eq dim'><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>"
        eye = "¬_¬"
        tag = "STANDBY"

    return f"""
<div class="panel hud-panel avatar-card">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">AVATAR // LIVE PORTRAIT</span>
    <span class="panel-code">{tag}</span>
  </div>
  <div class="avatar-body">
    <div class="avatar-frame {anim}">{AVATAR_SVG}</div>
    <div class="face-readout">
      <div class="face-name">MURDOC NICCALS</div>
      <div class="face-eyes">{eye}</div>
      <div class="face-role">BASS / BAD ATTITUDE / REAL ADVICE</div>
    </div>
    <div class="mood-line"><span class="mood-dot"></span>{mood}</div>
    {extra}
    <div class="avatar-meta">
      <div><span class="mk">CLASS</span> BASSIST-AI</div>
      <div><span class="mk">MOOD</span> TOXIC GREEN</div>
      <div><span class="mk">VOICE</span> RUDE/HELPFUL</div>
    </div>
  </div>
</div>
"""

CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;700;800&family=Share+Tech+Mono&family=Rajdhani:wght@400;600;700&display=swap');

:root {
  --toxic: #00ff8a;
  --teal: #19c9a0;
  --teal2: #0ea57f;
  --dim: #7fffd4;
  --bg: #050b0a;
  --panel: rgba(5, 16, 14, 0.86);
  --line: rgba(0,255,138,0.35);
  --line2: rgba(25,201,160,0.25);
  --danger: #ff5e7a;
}

body, .gradio-container {
  background: #050b0a !important;
  color: #c9ffe8 !important;
  font-family: 'Share Tech Mono', monospace !important;
  margin: 0;
}

/* gritty sci-fi backdrop */
.gradio-container::before {
  content: "";
  position: fixed; inset: 0;
  background:
    radial-gradient(ellipse 60% 35% at 50% -5%, rgba(120,255,210,0.18), transparent 60%),
    radial-gradient(ellipse 40% 30% at 15% 20%, rgba(0,255,138,0.10), transparent 60%),
    radial-gradient(ellipse 40% 30% at 85% 75%, rgba(25,201,160,0.10), transparent 60%),
    linear-gradient(180deg, #0a1412 0%, #050b0a 45%, #020605 100%);
  pointer-events: none; z-index: 0;
}
.gradio-container::after {
  content: "";
  position: fixed; inset: 0;
  background:
    repeating-linear-gradient(90deg, transparent 0px, transparent 119px, rgba(0,255,138,0.035) 120px),
    repeating-linear-gradient(0deg, transparent 0px, transparent 119px, rgba(0,255,138,0.025) 120px),
    repeating-linear-gradient(0deg, rgba(0,0,0,0.0) 0px, rgba(0,0,0,0.0) 2px, rgba(0,0,0,0.12) 3px);
  pointer-events: none; z-index: 0;
  animation: gridDrift 18s linear infinite;
}
@keyframes gridDrift { 0% { background-position: 0 0, 0 0, 0 0; } 100% { background-position: 0 120px, 120px 0, 0 0; } }
.gradio-container > * { position: relative; z-index: 1; }

/* remove default gradio chrome spacing */
.gradio-container { max-width: 1500px !important; padding-top: 10px !important; }
footer { display: none !important; }

/* HUD header */
.hud-header {
  display: flex; justify-content: space-between; align-items: stretch; gap: 16px;
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(0,255,138,0.10), rgba(2,10,8,0.9));
  padding: 14px 18px; margin-bottom: 10px;
  box-shadow: 0 0 24px rgba(0,255,138,0.10), inset 0 0 0 1px rgba(25,201,160,0.15);
  clip-path: polygon(0 0, calc(100% - 22px) 0, 100% 22px, 100% 100%, 22px 100%, 0 calc(100% - 22px));
}
.hud-brand {
  font-family: 'Orbitron', sans-serif; font-size: 12px; letter-spacing: 3px;
  color: var(--teal); margin-bottom: 4px;
}
.hud-title {
  font-family: 'Orbitron', sans-serif; font-size: 30px; font-weight: 800; letter-spacing: 2px;
  color: var(--toxic); text-shadow: 0 0 12px rgba(0,255,138,0.55);
  line-height: 1.1;
}
.hud-title-dim { color: #9ef3d2; font-weight: 600; font-size: 20px; margin-left: 10px; }
.hud-sub { margin-top: 8px; font-size: 12px; color: #7fcfab; letter-spacing: 1.5px; }
.hud-header-right { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }
.hud-stat {
  border: 1px solid rgba(0,255,138,0.28); background: rgba(0,0,0,0.35);
  padding: 8px 12px; min-width: 110px;
}
.hud-stat .k { display:block; font-size: 10px; color: #7fcfab; letter-spacing: 2px; font-family:'Orbitron',sans-serif; }
.hud-stat .v { display:block; font-size: 18px; color: var(--dim); margin-top: 4px; font-family:'Orbitron',sans-serif; font-weight:600; }
.hud-stat .v.online { color: var(--toxic); text-shadow: 0 0 8px rgba(0,255,138,0.7); }

/* generic panel */
.panel {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 0 18px rgba(0,255,138,0.06), inset 0 0 0 1px rgba(25,201,160,0.10);
  position: relative;
}
.panel::before, .panel::after {
  content:""; position:absolute; width:14px; height:14px; border-color: var(--toxic); border-style: solid; opacity:0.9;
}
.panel::before { top:-1px; left:-1px; border-width:2px 0 0 2px; }
.panel::after { bottom:-1px; right:-1px; border-width:0 2px 2px 0; }
.panel-head {
  display:flex; align-items:center; gap:10px;
  padding: 10px 14px;
  background: linear-gradient(90deg, rgba(0,255,138,0.13), rgba(0,0,0,0.0));
  border-bottom: 1px solid rgba(0,255,138,0.25);
  font-family: 'Orbitron', sans-serif;
}
.panel-led {
  width: 9px; height: 9px; background: var(--toxic); border-radius: 50%;
  box-shadow: 0 0 10px var(--toxic); animation: blink 1s infinite;
}
@keyframes blink { 50% { opacity: 0.2; } }
.panel-title { font-size: 12px; letter-spacing: 2px; color: #bfffe0; }
.panel-code {
  margin-left:auto; font-size: 11px; color: var(--teal); border:1px solid rgba(25,201,160,0.45);
  padding: 2px 8px; letter-spacing: 1px;
}
.panel-foot {
  padding: 8px 14px; font-size: 11px; color: rgba(127,255,212,0.6);
  border-top: 1px dashed rgba(0,255,138,0.22); letter-spacing: 1px;
}

/* thought */
.thought-body {
  padding: 16px 16px 18px 16px;
  font-family: 'Share Tech Mono', monospace; font-size: 16px; line-height: 1.7;
  color: #d6fff0; min-height: 90px;
  text-shadow: 0 0 4px rgba(0,255,138,0.18);
}
.prompt-sign { color: var(--toxic); margin-right: 8px; }
.pulse-on { animation: boxPulse 0.25s linear 2; }
@keyframes boxPulse { 0%{ box-shadow: 0 0 10px rgba(0,255,138,0.2);} 50%{ box-shadow: 0 0 28px rgba(0,255,138,0.65);} 100%{ box-shadow: 0 0 10px rgba(0,255,138,0.2);} }
.glitch { position: relative; }
.active-glitch { animation: glitchShift 0.22s steps(2) 4; }
@keyframes glitchShift {
  0% { transform: translate(0,0) skew(0deg); }
  20% { transform: translate(-3px,1px) skew(-0.8deg); text-shadow: 2px 0 #ff2a6d, -2px 0 #05d9e8; }
  40% { transform: translate(3px,-1px) skew(0.8deg); }
  60% { transform: translate(-2px,0) skew(0deg); }
  80% { transform: translate(2px,1px) skew(-0.4deg); text-shadow: -2px 0 #ff2a6d, 2px 0 #05d9e8; }
  100% { transform: translate(0,0) skew(0deg); }
}

/* avatar */
.avatar-card { min-height: 100%; }
.avatar-body { padding: 16px; text-align: center; }
.avatar-frame { display:flex; justify-content:center; align-items:center; margin: 6px auto 10px auto; }
.avatar-frame svg { max-width: 100%; height: auto; filter: drop-shadow(0 0 10px rgba(0,255,138,0.25)); }
.anim-float { animation: floaty 3.2s ease-in-out infinite; }
.anim-bob { animation: bob 0.7s ease-in-out infinite; }
.anim-shake { animation: shake 0.18s linear infinite; }
@keyframes floaty { 0%,100% { transform: translateY(0px); } 50% { transform: translateY(-7px); } }
@keyframes bob { 0%,100% { transform: translateY(0px) rotate(-1deg); } 50% { transform: translateY(-5px) rotate(1deg); } }
@keyframes shake { 0% { transform: translate(0,0);} 25%{transform: translate(-2px,1px) rotate(-1.5deg);} 50%{transform: translate(2px,-1px) rotate(1.5deg);} 75%{transform: translate(-1px,-1px) rotate(-1deg);} 100%{transform: translate(0,0);} }
.face-readout { border:1px solid rgba(0,255,138,0.25); background: rgba(0,0,0,0.35); padding: 10px 10px 8px 10px; margin: 0 auto 10px auto; max-width: 320px; }
.face-name { font-family:'Orbitron',sans-serif; font-size: 14px; letter-spacing:2px; color:#bfffe0; }
.face-eyes { font-family:'Share Tech Mono',monospace; font-size: 30px; color: var(--toxic); text-shadow:0 0 10px rgba(0,255,138,0.8); margin: 4px 0; }
.face-role { font-size: 10px; color:#7fcfab; letter-spacing:1px; }
.mood-line { margin-top: 10px; font-family:'Rajdhani',sans-serif; font-size: 22px; font-weight: 600; color: #d6fff0; letter-spacing: 0.5px; }
.mood-dot { display:inline-block; width:9px; height:9px; background:var(--toxic); border-radius:50%; margin-right:10px; box-shadow:0 0 8px var(--toxic); vertical-align:middle; }
.avatar-meta { margin-top: 14px; text-align:left; border-top:1px dashed rgba(0,255,138,0.2); padding-top:10px; font-size:11px; color:#9edfc6; display:grid; gap:6px; }
.mk { color: var(--teal); font-family:'Orbitron',sans-serif; font-size:10px; letter-spacing:1px; margin-right:8px; }

/* eq */
.eq { display:flex; justify-content:center; gap:5px; margin-top: 14px; height: 34px; align-items:flex-end; }
.eq span { width: 8px; background: linear-gradient(180deg, #7fffd4, #00ff8a); box-shadow: 0 0 8px rgba(0,255,138,0.6); height: 8px; border-radius: 1px; animation: eq 0.7s ease-in-out infinite; }
.eq span:nth-child(2) { animation-delay: 0.1s; } .eq span:nth-child(3) { animation-delay: 0.2s; }
.eq span:nth-child(4) { animation-delay: 0.3s; } .eq span:nth-child(5) { animation-delay: 0.15s; }
.eq span:nth-child(6) { animation-delay: 0.25s; } .eq span:nth-child(7) { animation-delay: 0.05s; }
.eq.dim span { opacity: 0.25; animation: none; height: 6px; }
@keyframes eq { 0%,100% { height: 6px; } 50% { height: 34px; } }

/* playback / command controls */
.controls-strip { padding: 12px 14px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.ctrl-btn {
  background: linear-gradient(180deg, #0b2a22, #04110d) !important;
  color: #bfffe0 !important;
  border: 1px solid rgba(0,255,138,0.45) !important;
  font-family: 'Orbitron', sans-serif !important;
  font-size: 12px !important;
  letter-spacing: 1px !important;
  padding: 10px 14px !important;
  min-width: 54px !important;
  box-shadow: inset 0 0 0 1px rgba(25,201,160,0.15), 0 0 10px rgba(0,255,138,0.08) !important;
}
.ctrl-btn:hover { background: linear-gradient(180deg, #114236, #062019) !important; box-shadow: 0 0 14px rgba(0,255,138,0.25) !important; }
.ctrl-btn.primary-ctrl {
  background: linear-gradient(180deg, #00c96a, #008a49) !important;
  color: #001a0f !important; font-weight: 700 !important;
}
.ctrl-btn.danger-ctrl { border-color: rgba(255,94,122,0.5) !important; color:#ffb3c0 !important; }

/* sliders / inputs */
label, .gr-input-label, span.svelte-1gfkn6j { color: #9ef3d2 !important; font-family:'Orbitron',sans-serif !important; font-size: 11px !important; letter-spacing: 1px !important; }
input[type="range"] { accent-color: var(--toxic); }
input[type="number"], textarea, input[type="text"], .wrap.svelte-1cl284s {
  background: #040d0b !important; color: #d6fff0 !important;
  border: 1px solid rgba(0,255,138,0.35) !important;
  font-family: 'Share Tech Mono', monospace !important;
}
textarea:focus, input:focus { outline: none !important; box-shadow: 0 0 0 1px rgba(0,255,138,0.6), 0 0 12px rgba(0,255,138,0.12) !important; }

/* chat */
#chatbot {
  border: 1px solid rgba(0,255,138,0.25) !important;
  background: rgba(1, 8, 7, 0.85) !important;
  min-height: 430px;
  border-radius: 0 !important;
}
#chatbot .message.user { background: rgba(0,255,138,0.08) !important; border: 1px solid rgba(0,255,138,0.25) !important; }
#chatbot .message.bot { background: rgba(7, 24, 20, 0.95) !important; border: 1px solid rgba(25,201,160,0.25) !important; }
#chatbot .bubble-wrap { font-family: 'Rajdhani', sans-serif; font-size: 18px; line-height: 1.55; }

/* gradio group/accordion tweaks */
.gr-group, .gr-box, .gr-panel { background: transparent !important; border: none !important; }
.accordion { border: 1px solid rgba(0,255,138,0.2) !important; background: rgba(3,12,10,0.7) !important; }
.small-note { color: rgba(127,255,212,0.6); font-size: 11px; padding: 8px 2px; font-family: 'Share Tech Mono', monospace; }
.status-box textarea { font-size: 12px !important; color: #9edfc6 !important; }

/* make buttons in row look like panel controls */
#send-btn { min-width: 160px; }
"""


def load_status() -> str:
    persona = load_persona()
    knowledge = load_knowledge()
    klen = len(knowledge.strip())
    has_key = bool(os.getenv("TYPHOON_API_KEY") or os.getenv("OPENAI_API_KEY"))
    mode = "API MODE (env key found)" if has_key else "DEMO MODE (no env key)"
    base_url = getattr(persona, "base_url", "")
    return (
        f"MODE: {mode}\n"
        f"CHARACTER: {persona.name}\n"
        f"MODEL: {persona.model}\n"
        f"BASE_URL: {base_url}\n"
        f"PERSONA: {PERSONA_PATH.name} (hot-reload on send)\n"
        f"KNOWLEDGE: {klen} chars loaded from knowledge/"
    )


def _plain_history(chat_history):
    plain = []
    for m in chat_history or []:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
            plain.append({"role": m["role"], "content": str(m.get("content", ""))})
    return plain


def respond(message, chat_history, api_key_input, temperature):
    chat_history = chat_history or []
    if not message or not str(message).strip():
        yield chat_history, build_thought_html("ไม่มีข้อความ... พิมพ์อะไรมาสิ ลูกน้อง", active=False), build_avatar_html("idle"), build_hud_header("IDLE"), load_status()
        return

    user_msg = str(message).strip()
    thinking_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": "⚡ DECODING SIGNAL... Murdoc is thinking..."},
    ]
    yield thinking_history, build_thought_html("กำลังดึงสัญญาณจากสมองของ Murdoc... รอสักแป๊บ", active=True), build_avatar_html("thinking"), build_hud_header("THINKING"), load_status()

    plain_history = _plain_history(chat_history)
    api_key = (api_key_input or "").strip() or None
    result = generate_reply(user_msg, plain_history, api_key=api_key, temperature=temperature)

    thought = result.get("thought_process", "")
    final = result.get("final_response", "")
    final_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": final},
    ]
    yield final_history, build_thought_html(thought, active=False), build_avatar_html("talking"), build_hud_header("ONLINE"), load_status()


def regenerate_last(chat_history, api_key_input, temperature):
    """Regenerate the last assistant reply using the last user message."""
    chat_history = chat_history or []
    # find last user message
    last_user = None
    trimmed = list(chat_history)
    # remove trailing assistant message(s) after last user
    while trimmed and trimmed[-1].get("role") == "assistant":
        trimmed.pop()
    if trimmed and trimmed[-1].get("role") == "user":
        last_user = trimmed[-1].get("content", "")
        trimmed = trimmed[:-1]
    if not last_user:
        return chat_history, build_thought_html("ไม่มีข้อความล่าสุดให้ตอบใหม่", active=False), build_avatar_html("idle"), build_hud_header("IDLE"), load_status(), ""

    # reuse respond generator logic synchronously by consuming it
    final = None
    for out in respond(last_user, trimmed, api_key_input, temperature):
        final = out
    return final  # (chat_history, thought_html, avatar_html, hud, status)


def clear_chat():
    return [], build_thought_html("หน้าจอล้างแล้ว. เริ่มใหม่ได้เลย", active=False), build_avatar_html("idle"), build_hud_header("IDLE"), load_status(), ""


with gr.Blocks(title="MURDOC // KONG STUDIOS TERMINAL", theme=gr.themes.Base(), css=CSS) as demo:
    hud_header = gr.HTML(build_hud_header("IDLE"))

    with gr.Row(equal_height=True):
        with gr.Column(scale=4, min_width=320):
            avatar_html = gr.HTML(build_avatar_html("idle"))
        with gr.Column(scale=7, min_width=420):
            thought_html = gr.HTML(build_thought_html(""))

            gr.HTML("""
<div class="panel" style="margin-bottom:0;">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">HOLOGRAPHIC COMMS DISPLAY // CHAT LOG</span>
    <span class="panel-code">CH-01</span>
  </div>
</div>""")
            chatbot = gr.Chatbot(
                label="Comms",
                height=420,
                elem_id="chatbot",
                type="messages",
                show_label=False,
                value=[{"role": "assistant", "content": load_persona().greeting}],
            )

            msg = gr.Textbox(
                label="INPUT CONSOLE // MESSAGE TO MURDOC",
                placeholder="พิมพ์ข้อความถึง Murdoc... (เช่น ขอคำแนะนำ / เรื่องดนตรี / เรื่องที่กังวล)",
                lines=3,
            )

            gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">CONTROL PANEL // TRANSPORT</span><span class="panel-code">CTRL</span></div></div>""")
            with gr.Row():
                send = gr.Button("▶ TRANSMIT", variant="primary", elem_id="send-btn", elem_classes=["ctrl-btn", "primary-ctrl"])
                regen = gr.Button("⟳ REGEN", elem_classes=["ctrl-btn"])
                clear = gr.Button("⏹ PURGE", elem_classes=["ctrl-btn", "danger-ctrl"])

    with gr.Row():
        with gr.Column(scale=5):
            with gr.Group():
                gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">SYSTEM PARAMETERS // TUNING</span><span class="panel-code">CFG</span></div></div>""")
                temperature = gr.Slider(
                    minimum=0.0, maximum=1.2, value=0.6, step=0.05,
                    label="TEMPERATURE (ความสุ่มของคำตอบ)",
                )
                api_key_box = gr.Textbox(
                    label="API KEY (TYPHOON / OPENAI) — OPTIONAL",
                    placeholder="เว้นว่าง = โหมดเดโม / ใช้ env key",
                    type="password",
                )
        with gr.Column(scale=5):
            with gr.Group():
                gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">SYSTEM STATUS // DIAGNOSTICS</span><span class="panel-code">SYS</span></div></div>""")
                status = gr.Textbox(label="STATUS", value=load_status(), lines=7, interactive=False, elem_classes=["status-box"])
                gr.HTML("<div class='small-note'>ทิป: แก้ persona.json หรือ knowledge/notes.md แล้วส่งข้อความใหม่ ระบบโหลดใหม่อัตโนมัติ • คีย์เก็บเป็น Secret บน Space ไม่ฝังในโค้ด</div>")

    # wiring
    send.click(
        fn=respond,
        inputs=[msg, chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status],
    ).then(fn=lambda: "", outputs=[msg])

    msg.submit(
        fn=respond,
        inputs=[msg, chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status],
    ).then(fn=lambda: "", outputs=[msg])

    regen.click(
        fn=regenerate_last,
        inputs=[chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status],
    )

    clear.click(
        fn=clear_chat,
        outputs=[chatbot, thought_html, avatar_html, hud_header, status, msg],
    )

if __name__ == "__main__":
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("GRADIO_SERVER_PORT") or os.getenv("PORT") or 7860),
        ssr_mode=False,
    )
