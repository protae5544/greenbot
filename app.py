import os
import html
import hmac
import json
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

# --- Assets ---

ASSETS_DIR = BASE_DIR / "assets"


def _file_url(path: Path) -> str:
    """Serve the asset through Gradio's file endpoint (see allowed_paths in launch)."""
    if not path.exists():
        return ""
    return f"/gradio_api/file={path.resolve()}"


def _asset_path(*names: str):
    """Real on-disk path for widgets that take a filepath (not a URL)."""
    for name in names:
        p = ASSETS_DIR / name
        if p.exists():
            return str(p)
    return None


def _asset(name: str) -> str:
    return _file_url(ASSETS_DIR / name)


def _asset_first(*names: str) -> str:
    for name in names:
        p = ASSETS_DIR / name
        if p.exists():
            return _file_url(p)
    return ""


# Original Murdoc portraits (user avatar is Tung Tung, kept separate).
AVATAR_IDLE_IMG = _asset_first("avatar_idle.png", "frames/frame_idle.png")
AVATAR_TALKING_IMG = _asset_first("avatar_talking.png", "frames/frame_talking.png")
AVATAR_THINKING_IMG = _asset_first("avatar_thinking.png", "frames/frame_thinking_1.png", "frames/frame_thinking.png")

FRAME_IDLE = _asset_first("frames/frame_idle.png", "avatar_idle.png")
FRAME_TALKING = _asset_first("frames/frame_talking.png", "avatar_talking.png")
FRAME_THINKING = _asset_first("frames/frame_thinking_1.png", "frames/frame_thinking.png", "avatar_thinking.png")
FRAME_HAPPY = _asset_first("frames/frame_happy.png", "frames/frame_talking.png")
FRAME_ANGRY = _asset_first("frames/frame_angry.png", "frames/frame_talking.png")
FRAME_SAD = _asset_first("frames/frame_sad.png", "frames/frame_idle.png")
FRAME_SURPRISED = _asset_first("frames/frame_surprised.png", "frames/frame_talking.png")

ANIM_IDLE = _asset_first("frames_gif/frame_idle.gif")
ANIM_TALKING = _asset_first("frames_gif/frame_talking.gif")
ANIM_THINKING = _asset_first("frames_gif/frame_thinking.gif")
ANIM_HAPPY = _asset_first("frames_gif/frame_happy.gif")
ANIM_ANGRY = _asset_first("frames_gif/frame_angry.gif")
ANIM_SAD = _asset_first("frames_gif/frame_sad.gif")
ANIM_SURPRISED = _asset_first("frames_gif/frame_surprised.gif")

SMOKE = _asset_first("anim/smoke_sweep.gif")
GEAR_SPIN = _asset_first("anim/gear_spin.gif")
GEAR_SPARKS = _asset_first("anim/gear_sparks.gif")
GLITCH_OVERLAY = _asset_first("anim/glitch_cool.gif", "anim/glitch_overlay.gif")
WAVEFORM = _asset_first("anim/waveform_cool.gif", "anim/waveform.gif")
PROGRESS_GEAR = _asset_first("anim/progress_gear.gif")
LOADING_DOTS = _asset_first("anim/loading_dots.gif")

ICON_TRANSMIT = _asset("icons/btn_transmit.png")
ICON_REGEN = _asset("icons/btn_regen.png")
ICON_PURGE = _asset("icons/btn_purge.png")
ICON_SETTINGS = _asset_first("icons/btn_settings.png")
ICON_CAMERA = _asset_first("icons/btn_camera.png")
ICON_MIC = _asset_first("icons/btn_mic.png")
ICON_GEAR = _asset_first("icons/gear.png", "icons/gear_1.png")

USER_AVATAR = _asset_first("user_avatar_chat.png", "user_avatar.png", "user_avatar_1.png")
# Use the full 800x1000 originals for chat avatars so face position can be
# controlled precisely by object-position (user gave face-center coords).
USER_AVATAR_PATH = _asset_path("user_avatar.png", "user_avatar_1.png", "user_avatar_chat.png")
MURDOC_AVATAR_PATH = _asset_path("avatar_idle.png", "avatar_chat.png")
USER_NAME = "Tung Tung"


# --- Themes (admin switchable) ------------------------------------------------

DEFAULT_THEME = "factory"
THEME_STATE_PATH = BASE_DIR / "theme_state.json"

THEMES = {
    "factory": {
        "label": "Kong Factory (default)",
        "assets": {
            "bg-main": "bg_main.jpg",
            "bg-chat": "bg_chat.png",
            "bg-header": "bg_header.png",
            "bg-thought": "bg_thought.png",
        },
        "colors": {
            "--toxic": "#7bff6a",
            "--teal": "#9adf7a",
            "--teal2": "#6fb85a",
            "--dim": "#c8ffd0",
            "--bg": "#0b1008",
            "--panel": "rgba(12, 19, 11, 0.82)",
            "--line": "rgba(123,255,106,0.35)",
            "--line2": "rgba(120,160,90,0.25)",
            "--danger": "#ff6a5e",
        },
        "overlay": {
            "--bg-overlay-top": "rgba(5,9,6,0.14)",
            "--bg-overlay-mid": "rgba(5,9,6,0.30)",
            "--bg-overlay-bottom": "rgba(2,5,3,0.58)",
        },
    },
    "toxic": {
        "label": "Toxic Green (classic)",
        "assets": {
            "bg-main": "themes/toxic/bg_main.jpg",
            "bg-chat": "themes/toxic/bg_chat.png",
            "bg-header": "themes/toxic/bg_header.png",
            "bg-thought": "themes/toxic/bg_thought.png",
        },
        "colors": {
            "--toxic": "#00ff8a",
            "--teal": "#19c9a0",
            "--teal2": "#0f8f72",
            "--dim": "#bfffe0",
            "--bg": "#050b0a",
            "--panel": "rgba(6, 18, 15, 0.84)",
            "--line": "rgba(0,255,138,0.42)",
            "--line2": "rgba(25,201,160,0.28)",
            "--danger": "#ff6a5e",
        },
        "overlay": {
            "--bg-overlay-top": "rgba(2,8,6,0.10)",
            "--bg-overlay-mid": "rgba(2,8,6,0.24)",
            "--bg-overlay-bottom": "rgba(1,4,3,0.52)",
        },
    },
    "night": {
        "label": "Night Shift (low light)",
        "assets": {},
        "colors": {
            "--toxic": "#64e6a0",
            "--teal": "#3fbf95",
            "--teal2": "#2b8f6e",
            "--dim": "#b8e8d0",
            "--bg": "#030806",
            "--panel": "rgba(5, 14, 10, 0.88)",
            "--line": "rgba(100,230,160,0.28)",
            "--line2": "rgba(63,191,149,0.18)",
            "--danger": "#ff7a6e",
            "--bg-main": "linear-gradient(160deg, #07130d 0%, #030806 100%)",
            "--bg-chat": "linear-gradient(180deg, #04120b 0%, #020705 100%)",
            "--bg-header": "linear-gradient(90deg, #0a1f13 0%, #04100a 100%)",
            "--bg-thought": "linear-gradient(90deg, #0a1f13 0%, #04100a 100%)",
        },
        "overlay": {
            "--bg-overlay-top": "rgba(1,4,3,0.06)",
            "--bg-overlay-mid": "rgba(1,4,3,0.16)",
            "--bg-overlay-bottom": "rgba(0,2,1,0.42)",
        },
    },
}


def theme_css_vars(theme_key: str) -> dict:
    theme = THEMES.get(theme_key) or THEMES[DEFAULT_THEME]
    out = {}
    for var, rel in theme["assets"].items():
        url = _asset(rel)
        out[f"--{var}"] = f"url('{url}')" if url else "none"
    out.update(theme["colors"])
    out.update(theme["overlay"])
    return out


def build_theme_css(theme_key: str) -> str:
    declarations = "\n".join(
        f"    {name}: {value} !important;"
        for name, value in theme_css_vars(theme_key).items()
    )
    return f"<style id='theme-vars'>\n  :root {{\n{declarations}\n  }}\n</style>"


def load_saved_theme() -> str:
    try:
        data = json.loads(THEME_STATE_PATH.read_text(encoding="utf-8"))
        key = str(data.get("theme", "")).strip()
        return key if key in THEMES else DEFAULT_THEME
    except Exception:
        return DEFAULT_THEME


def save_theme(theme_key: str) -> None:
    if theme_key not in THEMES:
        return
    try:
        tmp = THEME_STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps({"theme": theme_key}), encoding="utf-8")
        tmp.replace(THEME_STATE_PATH)
    except Exception:
        pass


def refresh_theme_on_load():
    key = load_saved_theme()
    return build_theme_css(key), gr.update(value=key), f"Theme: **{THEMES[key]['label']}**"


def _admin_passcode() -> str:
    return (os.getenv("ADMIN_PASSCODE") or "").strip()


def _passcode_ok(passcode: str) -> bool:
    expected = _admin_passcode()
    if not expected:
        return False
    return hmac.compare_digest((passcode or "").strip(), expected)


def unlock_theme_panel(passcode: str):
    if not _admin_passcode():
        return gr.update(interactive=False), (
            "Admin passcode is not configured on the server. "
            "Set the `ADMIN_PASSCODE` secret in the Space settings."
        )
    if _passcode_ok(passcode):
        return gr.update(interactive=True), "Unlocked. Pick a theme."
    return gr.update(interactive=False), "Wrong passcode."


def apply_theme(theme_key: str, passcode: str):
    current = load_saved_theme()
    if not _admin_passcode():
        return (
            build_theme_css(current),
            "Admin passcode is not configured on the server. "
            "Set the `ADMIN_PASSCODE` secret in the Space settings.",
            gr.update(value=current),
        )
    if not _passcode_ok(passcode):
        return (
            build_theme_css(current),
            "Locked. Enter the admin passcode, then press UNLOCK.",
            gr.update(value=current),
        )
    key = theme_key if theme_key in THEMES else DEFAULT_THEME
    save_theme(key)
    return build_theme_css(key), f"Theme: **{THEMES[key]['label']}**", gr.update(value=key)


AVATAR_SVG_FALLBACK = r"""
<svg width="170" height="170" viewBox="0 0 170 170" xmlns="http://www.w3.org/2000/svg" aria-label="Murdoc portrait">
  <defs>
    <radialGradient id="faceg" cx="50%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#3aff8a" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#001a10" stop-opacity="0.9"/>
    </radialGradient>
    <filter id="glowg"><feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <clipPath id="hexclip"><polygon points="85,8 150,42 150,118 85,152 20,118 20,42"/></clipPath>
  </defs>
  <polygon points="85,4 154,40 154,120 85,156 16,120 16,40" fill="#06110d" stroke="#00ff8a" stroke-width="2" filter="url(#glowg)"/>
  <g clip-path="url(#hexclip)">
    <rect x="0" y="0" width="170" height="170" fill="url(#faceg)"/>
    <text x="85" y="96" text-anchor="middle" font-size="42" fill="#00ff8a" font-family="monospace">M</text>
  </g>
</svg>
"""


def esc(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def build_hud_header(state: str = "IDLE") -> str:
    state = state.upper()
    col = "#7bff6a" if state == "ONLINE" else "#ffd36a" if state == "THINKING" else "#c8ffd0"
    return f"""
<div class="hud-header state-{state.lower()}">
  <div class="hud-header-left">
    <div class="hud-brand">KONG FACTORY // GREEN ROOM</div>
    <div class="hud-title">MURDOC NICCALS <span class="hud-title-dim">x {esc(USER_NAME)}</span></div>
    <div class="hud-sub">GRIMEY STUDIO COMMS • KEEP IT LOUD • KEEP IT GREEN</div>
  </div>
  <div class="hud-header-right">
    <div class="hud-stat"><span class="k">SYS</span><span class="v online">ONLINE</span></div>
    <div class="hud-stat"><span class="k">STATE</span><span class="v" style="color:{col}">{state}</span></div>
    <div class="hud-stat"><span class="k">USER</span><span class="v">{esc(USER_NAME).upper()}</span></div>
  </div>
</div>
"""


def build_thought_html(thought: str, active: bool = False) -> str:
    status = "murdoc's brain // cookin'..." if active else "murdoc's brain // last thought"
    body = esc(thought) if thought else "waitin' for Tung Tung to say somethin'..."
    pulse = "pulse-on" if active else ""
    return f"""
<div class="panel hud-panel {pulse}">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">{status}</span>
    <span class="panel-code">brain</span>
  </div>
  <div class="thought-body">
    <span class="prompt-sign">&gt;_</span> {body}
  </div>
  <div class="panel-foot">signal: dirty green // ego: max // manners: none</div>
</div>
"""


def build_loading_html(active: bool = False) -> str:
    """Chat no longer shows a loading strip; the avatar's thinking state is the wait cue.
    The themed progress bar is the app boot screen, injected from HEAD_HTML."""
    return "<div class='loader-strip' aria-hidden='true'></div>"


def _pick_portrait(state: str, mood: str) -> tuple[str, str]:
    # returns (portrait, overlay_anim). Prefer original Murdoc avatar images.
    if state == "thinking":
        return (AVATAR_THINKING_IMG or FRAME_THINKING or FRAME_IDLE, GLITCH_OVERLAY if GLITCH_OVERLAY else "")
    if state != "talking":
        return (AVATAR_IDLE_IMG or FRAME_IDLE, "")
    mood = (mood or "smug").lower()
    mapping = {
        "cackle": (AVATAR_TALKING_IMG or FRAME_HAPPY or FRAME_TALKING, GLITCH_OVERLAY),
        "bass": (AVATAR_TALKING_IMG or FRAME_TALKING, ""),
        "rant": (AVATAR_TALKING_IMG or FRAME_ANGRY or FRAME_TALKING, GLITCH_OVERLAY),
        "chill": (AVATAR_IDLE_IMG or FRAME_SAD or FRAME_IDLE, ""),
        "smug": (AVATAR_TALKING_IMG or FRAME_TALKING, ""),
        "surprised": (AVATAR_TALKING_IMG or FRAME_SURPRISED, ""),
        "happy": (AVATAR_TALKING_IMG or FRAME_HAPPY, ""),
    }
    portrait, overlay = mapping.get(mood, (AVATAR_TALKING_IMG or FRAME_TALKING, ""))
    return portrait or AVATAR_IDLE_IMG or FRAME_IDLE, overlay


def _pick_emote(state: str, mood: str) -> str:
    """Animated frame overlay: state wins, then mood decides the talking face."""
    mood = (mood or "smug").lower()
    if state == "thinking":
        return ANIM_THINKING or ANIM_IDLE
    if state != "talking":
        return ANIM_IDLE
    return {
        "cackle": ANIM_HAPPY,
        "happy": ANIM_HAPPY,
        "rant": ANIM_ANGRY,
        "chill": ANIM_SAD,
        "surprised": ANIM_SURPRISED,
        "bass": ANIM_TALKING,
        "smug": ANIM_TALKING,
    }.get(mood) or ANIM_TALKING


def build_avatar_html(state: str = "idle", mood: str = "smug") -> str:
    mood = (mood or "smug").lower()
    mood_label = {
        "smug": "smug",
        "cackle": "chaotic",
        "bass": "bass mode",
        "rant": "rantin'",
        "chill": "chill",
        "happy": "hyped",
        "surprised": "shook",
    }.get(mood, "smug")

    portrait, mood_overlay = _pick_portrait(state, mood)

    if state == "thinking":
        status = "cookin' a genius answer..."
        eye = "◉_◉"
        tag = "THINKING"
    elif state == "talking":
        status = {
            "cackle": "laughin' like a menace",
            "bass": "strummin' filthy bass",
            "rant": "yellin' at the room",
            "chill": "talkin' (weirdly chill)",
            "smug": "talkin' big, obviously",
            "happy": "feelin' himself",
            "surprised": "wait, wut?!",
        }.get(mood, "talkin' big, obviously")
        eye = {"cackle":"^o^","bass":"ò_ó","rant":">_<","chill":"-_-","smug":"¬_¬","happy":"^_^","surprised":"O_O"}.get(mood, "ò_ó")
        tag = mood.upper()
    else:
        status = "waitin' for u to say somethin' cool"
        eye = "¬_¬"
        tag = "STANDBY"

    if portrait:
        emote_src = _pick_emote(state, mood)
        emote = f"<img class='avatar-emote' src='{emote_src}' alt=''/>" if emote_src else ""
        portrait_html = f"""
    <div class="avatar-portrait-wrap">
      <img class="avatar-portrait" src="{portrait}" alt="Murdoc"/>
      {emote}
    </div>"""
    else:
        portrait_html = f"""<div class="avatar-frame">{AVATAR_SVG_FALLBACK}</div>"""

    waveform = ""
    logo_class = "avatar-logo spin-slow" if state == "thinking" else "avatar-logo"
    gear = ""

    user_chip = ""
    if USER_AVATAR:
        user_chip = f"""
    <div class="user-chip">
      <img class="user-avatar" src="{USER_AVATAR}" alt="{esc(USER_NAME)}"/>
      <div class="user-meta">
        <div class="user-name">{esc(USER_NAME)}</div>
        <div class="user-role">you</div>
      </div>
    </div>"""

    return f"""
<div class="panel hud-panel avatar-card mood-{mood} state-{state}">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">murdoc // live</span>
    <span class="panel-code">{tag}</span>
  </div>
  <div class="avatar-body">
    {portrait_html}
    <div class="face-readout">
      <div class="face-name">MURDOC NICCALS {gear}</div>
      <div class="face-eyes">{eye}</div>
      <div class="face-role">bass goblin / self-made genius</div>
    </div>
    <div class="mood-line"><span class="mood-dot"></span>{status}</div>
    {waveform}
    <div class="avatar-meta">
      <div><span class="mk">mood</span> {mood_label}</div>
      <div><span class="mk">vibe</span> grimy green factory</div>
    </div>
    {user_chip}
  </div>
</div>
"""

CSS_TEMPLATE = r"""
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;700;800&family=Share+Tech+Mono&family=Rajdhani:wght@400;600;700&display=swap');

:root {
  --toxic: #7bff6a;
  --teal: #9adf7a;
  --teal2: #6fb85a;
  --dim: #c8ffd0;
  --bg: #0b1008;
  --panel: rgba(12, 19, 11, 0.82);
  --line: rgba(123,255,106,0.35);
  --line2: rgba(120,160,90,0.25);
  --danger: #ff6a5e;
  --bg-main: none;
  --bg-chat: none;
  --bg-header: none;
  --bg-thought: none;
  --bg-overlay-top: rgba(5,9,6,0.14);
  --bg-overlay-mid: rgba(5,9,6,0.30);
  --bg-overlay-bottom: rgba(2,5,3,0.58);
}

body, .gradio-container {
  background: #0b1008 !important;
  color: #e6ffd8 !important;
  font-family: 'Share Tech Mono', monospace !important;
  margin: 0;
}

/* gritty sci-fi backdrop */
.gradio-container::before {
  content: "";
  position: fixed; inset: -3%;
  background:
    radial-gradient(ellipse 68% 42% at 50% -6%, rgba(190,255,150,0.16), transparent 62%),
    radial-gradient(ellipse 42% 32% at 14% 22%, rgba(123,255,106,0.07), transparent 62%),
    radial-gradient(ellipse 48% 38% at 86% 78%, rgba(25,201,160,0.10), transparent 64%),
    linear-gradient(180deg, var(--bg-overlay-top) 0%, var(--bg-overlay-mid) 45%, var(--bg-overlay-bottom) 100%),
    var(--bg-main) center top/cover no-repeat;
  filter: saturate(1.06) contrast(1.05) brightness(1.04);
  box-shadow: inset 0 0 220px 40px rgba(0,0,0,0.55);
  transform: scale(1.02);
  animation: bgDrift 34s ease-in-out infinite alternate;
  pointer-events: none; z-index: 0;
}
@keyframes bgDrift {
  from { transform: scale(1.02) translate3d(0, 0, 0); }
  to { transform: scale(1.065) translate3d(0, -1.1%, 0); }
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
/* theme CSS is injected here so the admin switcher can swap it live */
#theme-style { display: none !important; }

/* HUD header */
.hud-header {
  display: flex; justify-content: space-between; align-items: stretch; gap: 16px;
  border: 1px solid var(--line);
  background:
    linear-gradient(180deg, rgba(0,255,138,0.10), rgba(2,10,8,0.9)),
    var(--bg-header) center/cover no-repeat;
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
  -webkit-backdrop-filter: blur(3px);
  backdrop-filter: blur(3px);
  box-shadow: 0 0 22px rgba(0,255,138,0.07), inset 0 0 0 1px rgba(25,201,160,0.10);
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
  box-shadow: 0 0 10px var(--toxic); opacity: 0.3;
}
.state-thinking .panel-led, .pulse-on .panel-led { opacity: 1; animation: blink 1s infinite; }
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
  background:
    linear-gradient(180deg, rgba(16,24,10,0.74), rgba(8,12,6,0.9)),
    var(--bg-thought) center/cover no-repeat;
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
.avatar-portrait-wrap { position: relative; width: min(100%, 320px); aspect-ratio: 4 / 5; margin: 6px auto 10px auto; }
.avatar-portrait { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; display:block; z-index: 2; filter: drop-shadow(0 0 12px rgba(123,255,106,0.35)); }
.user-chip { display:flex; align-items:center; gap:10px; margin-top:14px; padding:10px 10px; border:1px solid rgba(123,255,106,0.22); background: rgba(0,0,0,0.28); }
.user-avatar { width:44px; height:44px; border-radius:6px; object-fit:cover; border:1px solid rgba(123,255,106,0.45); box-shadow:0 0 10px rgba(123,255,106,0.2); }
.user-name { font-family:'Orbitron',sans-serif; font-size:13px; color:var(--toxic); letter-spacing:1px; }
.user-role { font-size:10px; color:#9bbd8a; letter-spacing:1px; margin-top:2px; text-transform:lowercase; }
.avatar-smoke { position:absolute; left:-4%; bottom:-4%; width:108%; height:48%; object-fit:cover; opacity:0.2; mix-blend-mode:screen; pointer-events:none; z-index:4;
  -webkit-mask-image: radial-gradient(75% 100% at 50% 100%, #000 0%, rgba(0,0,0,0.55) 55%, transparent 85%);
  mask-image: radial-gradient(75% 100% at 50% 100%, #000 0%, rgba(0,0,0,0.55) 55%, transparent 85%);
}
.avatar-emote { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; z-index:3; pointer-events:none; }
.avatar-spark { position:absolute; right:2%; bottom:6%; width:40%; height:40%; object-fit:contain; opacity:0.7; mix-blend-mode:screen; pointer-events:none; z-index:5; }
.thought-smoke { position:absolute; left:0; bottom:0; width:100%; height:70%; object-fit:cover; opacity:0.18; mix-blend-mode:screen; pointer-events:none; }
.thought-gear { position:absolute; right:10px; bottom:8px; width:54px; height:54px; object-fit:contain; opacity:0.45; pointer-events:none; animation: spin 6s linear infinite; }
.spin-slow { animation: spin 8s linear infinite; display:inline-block; }
@keyframes spin { from{ transform: rotate(0deg);} to{ transform: rotate(360deg);} }
.avatar-frame-img { position:absolute; inset: -4% -4% -4% -4%; width:108%; height:108%; object-fit: contain; z-index: 4; pointer-events:none; }
.avatar-scanlines { position:absolute; inset: 2% 6%; width:88%; height:96%; object-fit: cover; z-index: 5; opacity: 0.28; mix-blend-mode: screen; pointer-events:none; animation: scanMove 6s linear infinite; }
.avatar-overlay { position:absolute; inset: 0; width:100%; height:100%; object-fit: cover; z-index: 6; opacity: 0.35; mix-blend-mode: screen; pointer-events:none; }
@keyframes scanMove { 0% { transform: translateY(-2%);} 100% { transform: translateY(2%);} }
.waveform-bar { width: 100%; max-width: 320px; height: 38px; object-fit: cover; margin-top: 10px; opacity: 0.9; filter: drop-shadow(0 0 6px rgba(0,255,138,0.5)); border: 1px solid rgba(0,255,138,0.2); background:#020a08; }
.avatar-logo { width: 28px; height: 28px; vertical-align: middle; margin-left: 8px; filter: drop-shadow(0 0 6px rgba(0,255,138,0.7)); }
.status-led { width: 14px; height: 14px; vertical-align: middle; margin-right: 8px; filter: drop-shadow(0 0 6px rgba(0,255,138,0.9)); }
.thought-glitch-overlay { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; opacity:0.18; mix-blend-mode:screen; pointer-events:none; }
.thought-body { position: relative; overflow: hidden; }
.anim-float { animation: floaty 3.2s ease-in-out infinite; }
.anim-bob { animation: bob 0.7s ease-in-out infinite; }
.anim-shake { animation: shake 0.18s linear infinite; }
@keyframes floaty { 0%,100% { transform: translateY(0px); } 50% { transform: translateY(-7px); } }
@keyframes bob { 0%,100% { transform: translateY(0px) rotate(-1deg); } 50% { transform: translateY(-5px) rotate(1deg); } }
@keyframes shake { 0% { transform: translate(0,0);} 25%{transform: translate(-2px,1px) rotate(-1.5deg);} 50%{transform: translate(2px,-1px) rotate(1.5deg);} 75%{transform: translate(-1px,-1px) rotate(-1deg);} 100%{transform: translate(0,0);} }
.mood-cackle .avatar-portrait { filter: drop-shadow(0 0 16px rgba(0,255,138,0.7)) saturate(1.15); }
.mood-rant .avatar-portrait { filter: drop-shadow(0 0 16px rgba(255,90,120,0.35)) saturate(1.1) contrast(1.05); }
.mood-bass .avatar-portrait { filter: drop-shadow(0 0 18px rgba(25,201,160,0.8)); }
.mood-glitch { opacity: 0.45; }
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
  border: 1px solid rgba(0,255,138,0.38) !important;
  background:
    linear-gradient(180deg, rgba(2,10,7,0.56), rgba(2,10,7,0.74)),
    var(--bg-chat) center/cover no-repeat !important;
  min-height: 430px;
  border-radius: 0 !important;
  box-shadow: inset 0 0 70px rgba(0,0,0,0.5), 0 0 22px rgba(0,255,138,0.07);
}
#chatbot .bubble-wrap {
  font-family: 'Rajdhani', sans-serif; font-size: 18px; line-height: 1.55;
  background: transparent !important;
}
#chatbot .message-row .message,
#chatbot .message {
  color: #eafff0 !important;
  text-shadow: 0 1px 3px rgba(0,0,0,0.9);
}
#chatbot .bot-row .message,
#chatbot .message.bot {
  background: linear-gradient(180deg, rgba(4,26,17,0.94), rgba(2,14,10,0.95)) !important;
  border: 1px solid rgba(25,201,160,0.45) !important;
  box-shadow: 0 0 18px rgba(0,255,138,0.10), inset 0 0 26px rgba(0,255,138,0.04);
}
#chatbot .user-row .message,
#chatbot .message.user {
  background: linear-gradient(180deg, rgba(20,64,38,0.95), rgba(9,34,22,0.95)) !important;
  border: 1px solid rgba(123,255,106,0.55) !important;
  box-shadow: 0 0 16px rgba(123,255,106,0.10);
}
#chatbot .md, #chatbot .md *,
#chatbot .message-content, #chatbot .message-content * {
  color: #eafff0 !important;
}
#chatbot .md p { margin: 0.35em 0; }
#chatbot .md a { color: #7bff6a !important; text-decoration: underline; }
#chatbot .md strong { color: #c9ffb8 !important; }
#chatbot .md em { color: #9ef3d2 !important; }
#chatbot .md code, #chatbot .md pre {
  background: #03120c !important; color: #bfffe0 !important;
  border: 1px solid rgba(0,255,138,0.22); border-radius: 2px;
}
#chatbot .md blockquote { border-left: 3px solid rgba(123,255,106,0.5); color: #c9ffb8 !important; }
#chatbot .avatar-container {
  background: #04110d; border: 1px solid rgba(123,255,106,0.55);
  box-shadow: 0 0 10px rgba(0,255,138,0.25); overflow: hidden;
}
#chatbot .avatar-container { background: #04110d; overflow: hidden; }
#chatbot .avatar-image { background: #04110d; overflow: hidden; }
/* Gradio 5 renders avatars as <div class="avatar-image"><img ...> (structure varies by version). */
#chatbot .avatar-image,
#chatbot .avatar-image img,
#chatbot .avatar-container img,
#chatbot img.avatar-image {
  width: 100% !important; height: 100% !important;
  object-fit: cover !important; object-position: center 40% !important; display: block;
}
/* Face-center positions from real 800x1000 originals (user-provided coords):
   Tung Tung center (424,385.5) => 53% 39%.  Murdoc center (405,435) => 51% 44%. */
#chatbot .user-row .avatar-image,
#chatbot .user-row .avatar-image img,
#chatbot .user-row .avatar-container img,
#chatbot [class*="user"] .avatar-image img,
#chatbot [class*="user"] img.avatar-image { object-position: 53% 39% !important; }
#chatbot .bot-row .avatar-image,
#chatbot .bot-row .avatar-image img,
#chatbot .bot-row .avatar-container img,
#chatbot [class*="bot"] .avatar-image img,
#chatbot [class*="bot"] img.avatar-image { object-position: 51% 44% !important; }

/* loading / progress strip */
#loader-slot { background: transparent !important; border: none !important; padding: 0 !important; }
#loader-slot > div, #loader-slot .html-container, #loader-slot .prose {
  background: transparent !important; border: none !important; padding: 0 !important; margin: 0 !important;
}
.loader-strip { display: none; }
.loader-strip.on {
  display: flex; align-items: center; gap: 12px;
  margin: 0 0 8px 0; padding: 8px 14px;
  border: 1px solid rgba(123,255,106,0.42);
  background: linear-gradient(90deg, rgba(10,36,24,0.94), rgba(3,14,10,0.94));
  box-shadow: 0 0 20px rgba(0,255,138,0.13), inset 0 0 0 1px rgba(25,201,160,0.12);
  clip-path: polygon(0 0, calc(100% - 12px) 0, 100% 12px, 100% 100%, 12px 100%, 0 calc(100% - 12px));
}
.hud-progress {
  position: relative; flex: 1; min-width: 120px; height: 12px;
  border: 1px solid rgba(123,255,106,0.45);
  background: rgba(0,255,138,0.06);
  overflow: hidden;
}
.hud-progress span {
  position: absolute; top: 1px; bottom: 1px; left: 1px; width: 0%;
  background: repeating-linear-gradient(90deg, #7bff6a 0 8px, rgba(123,255,106,0.22) 8px 12px);
  box-shadow: 0 0 10px rgba(123,255,106,0.55);
  animation: hudFill 1.4s ease-in-out infinite;
}
.hud-progress::after {
  content: ""; position: absolute; top: 0; bottom: 0; left: 0; width: 40%;
  background: linear-gradient(90deg, transparent, rgba(198,255,180,0.5), transparent);
  animation: hudScan 1.2s linear infinite;
}
@keyframes hudFill {
  0% { width: 0%; }
  60% { width: 100%; }
  100% { width: 100%; opacity: 0; }
}
@keyframes hudScan {
  0% { transform: translateX(-120%); }
  100% { transform: translateX(320%); }
}
.loader-label {
  font-family: 'Orbitron', sans-serif; font-size: 12px; letter-spacing: 2px;
  color: var(--toxic); text-shadow: 0 0 8px rgba(0,255,138,0.65);
  animation: blink 1.2s infinite; white-space: nowrap;
}
.loader-sub { margin-left: auto; font-size: 11px; color: #9ef3d2; letter-spacing: 1px; white-space: nowrap; }
.thought-dots {
  position: absolute; right: 76px; bottom: 12px; height: 18px; width: auto;
  opacity: 0.85; mix-blend-mode: screen; pointer-events: none;
}
@media (max-width: 640px) {
  .loader-sub { display: none; }
  .loader-label { font-size: 10px; letter-spacing: 1px; }
  .loader-dots { max-width: 54px; }
}

/* gradio group/accordion tweaks */
.gr-group, .gr-box, .gr-panel { background: transparent !important; border: none !important; }
.accordion { border: 1px solid rgba(0,255,138,0.2) !important; background: rgba(3,12,10,0.7) !important; }
.small-note { color: rgba(127,255,212,0.6); font-size: 11px; padding: 8px 2px; font-family: 'Share Tech Mono', monospace; }
.status-box textarea { font-size: 12px !important; color: #9edfc6 !important; }

/* make buttons in row look like panel controls */
#send-btn { min-width: 180px; }
.btn-ghost {
  margin-top: 6px !important;
  border: 1px solid var(--line) !important;
  color: var(--dim) !important;
  font-family: 'Share Tech Mono', monospace !important;
  letter-spacing: 2px;
  max-width: 220px;
}
.ctrl-btn::before {
  content: ""; display: inline-block; width: 20px; height: 20px; margin-right: 8px;
  vertical-align: middle; background-size: contain; background-repeat: no-repeat; background-position: center;
  filter: drop-shadow(0 0 4px rgba(0,255,138,0.7));
}
#send-btn::before { background-image: url('__ICON_TX__'); }
#regen-btn::before { background-image: url('__ICON_REGEN__'); }
#purge-btn::before { background-image: url('__ICON_PURGE__'); }
"""

def _build_css() -> str:
    css = CSS_TEMPLATE
    css = css.replace("__ICON_TX__", ICON_TRANSMIT or "")
    css = css.replace("__ICON_REGEN__", ICON_REGEN or "")
    css = css.replace("__ICON_PURGE__", ICON_PURGE or "")
    return css

CSS = _build_css()



def load_status() -> str:
    persona = load_persona()
    knowledge = load_knowledge()
    klen = len(knowledge.strip())
    has_key = bool(os.getenv("GROQ_API_KEY") or os.getenv("TYPHOON_API_KEY") or os.getenv("OPENAI_API_KEY"))
    mode = "ready" if has_key else "demo (no key set)"
    return (
        f"mode: {mode}\n"
        f"character: {persona.name}\n"
        f"user: {USER_NAME}\n"
        f"knowledge: {klen} chars loaded"
    )


def _plain_history(chat_history):
    plain = []
    for m in chat_history or []:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
            plain.append({"role": m["role"], "content": str(m.get("content", ""))})
    return plain


import time as _time

# Typing reveal: keeps the model fast but makes the character "perform".
THINK_MIN_SECONDS = 1.2
TYPE_MIN_SECONDS = 2.8
TYPE_CHARS_PER_SEC = 34
TYPE_TICK_SECONDS = 0.06


def _sleep(seconds: float) -> None:
    if seconds > 0:
        _time.sleep(seconds)


def _typewriter_chunks(text: str):
    text = str(text or "")
    if not text:
        yield ""
        return
    total = max(TYPE_MIN_SECONDS, len(text) / max(TYPE_CHARS_PER_SEC, 1))
    steps = max(1, int(total / TYPE_TICK_SECONDS))
    step_chars = max(1, len(text) // steps)
    idx = 0
    while idx < len(text):
        idx = min(len(text), idx + step_chars)
        # prefer breaking on whitespace so words don't tear mid-way
        if idx < len(text):
            nl = text.find("\n", idx, idx + 12)
            sp = text.find(" ", idx, idx + 12)
            pick = -1
            for cand in (nl, sp):
                if cand != -1 and (pick == -1 or cand < pick):
                    pick = cand
            if pick != -1:
                idx = pick + 1
        yield text[:idx]
        if idx < len(text):
            _sleep(total / steps)


def respond(message, chat_history, api_key_input, temperature):
    chat_history = chat_history or []
    if not message or not str(message).strip():
        yield chat_history, build_thought_html("nothin' came thru... type somethin', mate", active=False), build_avatar_html("idle", "smug"), build_hud_header("IDLE"), load_status(), build_loading_html(False)
        return

    user_msg = str(message).strip()
    thinking_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": "..."},
    ]
    yield thinking_history, build_thought_html("tunin' my evil genius brain... hold up", active=True), build_avatar_html("thinking", "bass"), build_hud_header("THINKING"), load_status(), build_loading_html(True)

    started = _time.time()
    plain_history = _plain_history(chat_history)
    api_key = (api_key_input or "").strip() or None
    result = generate_reply(user_msg, plain_history, api_key=api_key, temperature=temperature)

    # Keep a minimum "thinking" beat so the character performs, even when the model is fast.
    elapsed = _time.time() - started
    if elapsed < THINK_MIN_SECONDS:
        _sleep(THINK_MIN_SECONDS - elapsed)

    thought = result.get("thought_process", "")
    final = result.get("final_response", "")
    mood = result.get("mood", "smug")

    # Reveal the reply like typing, with the mood-matched frame showing while he "talks".
    for partial in _typewriter_chunks(final):
        typing_history = chat_history + [
            {"role": "user", "content": user_msg},
            {"role": "assistant", "content": partial},
        ]
        yield typing_history, build_thought_html(thought, active=True), build_avatar_html("talking", mood), build_hud_header("TALKING"), load_status(), build_loading_html(False)

    final_history = chat_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": final},
    ]
    yield final_history, build_thought_html(thought, active=False), build_avatar_html("talking", mood), build_hud_header("ONLINE"), load_status(), build_loading_html(False)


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
        yield chat_history, build_thought_html("nothin' to redo, mate", active=False), build_avatar_html("idle", "smug"), build_hud_header("IDLE"), load_status(), build_loading_html(False)
        return

    # Reuse respond so we keep the same typing/mood performance.
    for out in respond(last_user, trimmed, api_key_input, temperature):
        yield out


def clear_chat():
    return [], build_thought_html("screen wiped. start yappin' again", active=False), build_avatar_html("idle", "smug"), build_hud_header("IDLE"), load_status(), build_loading_html(False), ""


HEAD_HTML = r"""
<style>
#gb-preloader{position:fixed;inset:0;z-index:99999;display:grid;place-items:center;background:radial-gradient(circle at 50% 40%, #0d1f13 0%, #050a07 72%);transition:opacity .55s ease;font-family:'Share Tech Mono',monospace}
#gb-preloader.done{opacity:0;pointer-events:none}
.gb-pre-card{width:min(78vw,420px);text-align:center;padding:26px 24px;border:1px solid rgba(123,255,106,.28);background:rgba(4,12,7,.72);box-shadow:0 0 40px rgba(0,255,138,.08)}
.gb-pre-title{font-family:'Orbitron',sans-serif;font-size:18px;letter-spacing:5px;color:#bfffe0;text-shadow:0 0 18px rgba(123,255,106,.6)}
.gb-pre-sub{margin-top:8px;font-size:12px;letter-spacing:1px;color:#7fcfab}
.gb-pre-bar{position:relative;margin-top:18px;height:12px;border:1px solid rgba(123,255,106,.45);background:rgba(0,255,138,.06);overflow:hidden}
.gb-pre-bar span{position:absolute;top:1px;bottom:1px;left:1px;width:0;background:repeating-linear-gradient(90deg,#7bff6a 0 8px,rgba(123,255,106,.22) 8px 12px);box-shadow:0 0 10px rgba(123,255,106,.55);animation:gbPreFill 1.4s ease-in-out infinite}
.gb-pre-bar::after{content:"";position:absolute;top:0;bottom:0;left:0;width:40%;background:linear-gradient(90deg,transparent,rgba(198,255,180,.5),transparent);animation:gbPreScan 1.2s linear infinite}
@keyframes gbPreFill{0%{width:0}60%{width:100%}100%{width:100%;opacity:0}}
@keyframes gbPreScan{0%{transform:translateX(-120%)}100%{transform:translateX(320%)}}
</style>
<script>
(function(){
  function mount(){
    if (document.getElementById('gb-preloader')) return;
    var d = document.createElement('div');
    d.id = 'gb-preloader';
    d.innerHTML = '<div class="gb-pre-card"><div class="gb-pre-title">KONG FACTORY</div><div class="gb-pre-sub">booting the green room&hellip;</div><div class="gb-pre-bar"><span></span></div></div>';
    document.body.appendChild(d);
    setTimeout(function(){
      d.classList.add('done');
      setTimeout(function(){ if (d.parentNode) d.parentNode.removeChild(d); }, 700);
    }, 30000);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }
})();
</script>
"""


with gr.Blocks(title="Murdoc x Tung Tung // Kong Factory", theme=gr.themes.Base(), css=CSS, head=HEAD_HTML) as demo:
    theme_style = gr.HTML(
        build_theme_css(load_saved_theme()),
        elem_id="theme-style",
        container=False,
        padding=False,
    )
    hud_header = gr.HTML(build_hud_header("IDLE"))

    with gr.Row(equal_height=True):
        with gr.Column(scale=4, min_width=320):
            avatar_html = gr.HTML(build_avatar_html("idle"))
        with gr.Column(scale=7, min_width=420):
            thought_html = gr.HTML(build_thought_html(""))
            loading_html = gr.HTML(build_loading_html(False), elem_id="loader-slot")

            gr.HTML("""
<div class="panel" style="margin-bottom:0;">
  <div class="panel-head">
    <span class="panel-led"></span>
    <span class="panel-title">the chat</span>
    <span class="panel-code">live</span>
  </div>
</div>""")
            chatbot = gr.Chatbot(
                label="Chat",
                height=420,
                elem_id="chatbot",
                type="messages",
                show_label=False,
                avatar_images=(USER_AVATAR_PATH, MURDOC_AVATAR_PATH),
                value=[{"role": "assistant", "content": load_persona().greeting}],
            )

            msg = gr.Textbox(
                label=f"Message Murdoc (as {USER_NAME})",
                placeholder="type somethin' to Murdoc... (music, drama, random nonsense, wutever)",
                lines=3,
            )

            gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">controls</span><span class="panel-code">go</span></div></div>""")
            with gr.Row():
                send = gr.Button("▶ SEND", variant="primary", elem_id="send-btn", elem_classes=["ctrl-btn", "primary-ctrl"])
                regen = gr.Button("⟳ RETRY", elem_id="regen-btn", elem_classes=["ctrl-btn"])
                clear = gr.Button("⏹ CLEAR", elem_id="purge-btn", elem_classes=["ctrl-btn", "danger-ctrl"])

    with gr.Row():
        with gr.Column(scale=5):
            with gr.Group():
                gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">settings</span><span class="panel-code">tune</span></div></div>""")
                temperature = gr.Slider(
                    minimum=0.0, maximum=1.2, value=0.87, step=0.05,
                    label="Temperature (chaos level)",
                )
                api_key_box = gr.Textbox(visible=False, value="")
                with gr.Accordion("ADMIN // THEME", open=False):
                    admin_pass = gr.Textbox(
                        label="Admin passcode",
                        type="password",
                        placeholder="enter admin passcode",
                    )
                    unlock_btn = gr.Button("UNLOCK", elem_classes=["btn-ghost"])
                    theme_dropdown = gr.Dropdown(
                        choices=[(t["label"], k) for k, t in THEMES.items()],
                        value=load_saved_theme(),
                        label="Page theme",
                        info="Locked until the admin passcode is entered.",
                        interactive=False,
                    )
                    theme_msg = gr.Markdown(
                        f"Theme: **{THEMES[load_saved_theme()]['label']}**",
                        elem_classes=["small-note"],
                    )
        with gr.Column(scale=5):
            with gr.Group():
                gr.HTML("""<div class="panel"><div class="panel-head"><span class="panel-led"></span><span class="panel-title">status</span><span class="panel-code">sys</span></div></div>""")
                status = gr.Textbox(label="Status", value=load_status(), lines=7, interactive=False, elem_classes=["status-box"])
                gr.HTML("<div class='small-note'>tip: edit persona.json / knowledge notes to change Murdoc. keep API keys in Space Secrets.</div>")

    demo.load(
        fn=refresh_theme_on_load,
        outputs=[theme_style, theme_dropdown, theme_msg],
        js="() => { setTimeout(() => { const el = document.getElementById('gb-preloader'); if (el) { el.classList.add('done'); setTimeout(() => el.remove(), 700); } }, 600); }",
    )

    unlock_btn.click(
        fn=unlock_theme_panel,
        inputs=[admin_pass],
        outputs=[theme_dropdown, theme_msg],
    )

    theme_dropdown.change(
        fn=apply_theme,
        inputs=[theme_dropdown, admin_pass],
        outputs=[theme_style, theme_msg, theme_dropdown],
    )

    # wiring
    send.click(
        fn=respond,
        inputs=[msg, chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status, loading_html],
    ).then(fn=lambda: "", outputs=[msg])

    msg.submit(
        fn=respond,
        inputs=[msg, chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status, loading_html],
    ).then(fn=lambda: "", outputs=[msg])

    regen.click(
        fn=regenerate_last,
        inputs=[chatbot, api_key_box, temperature],
        outputs=[chatbot, thought_html, avatar_html, hud_header, status, loading_html],
    )

    clear.click(
        fn=clear_chat,
        outputs=[chatbot, thought_html, avatar_html, hud_header, status, loading_html, msg],
    )

if __name__ == "__main__":
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("GRADIO_SERVER_PORT") or os.getenv("PORT") or 7860),
        ssr_mode=False,
        allowed_paths=[str(ASSETS_DIR.resolve())],
    )
