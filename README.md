---
title: Greenbot - Murdoc AI
emoji: 🎸
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 5.49.1
app_file: app.py
pinned: false
license: mit
short_description: Murdoc (Gorillaz) chat character, editable persona
---

# Murdoc AI (Gradio) - ต้นแบบตัวละครคุยได้ + Middleware ปรับแต่งได้

ต้นแบบนี้ทำตามที่ขอ:
- คุยกับตัวละคร **Murdoc Niccals (Gorillaz)** บน Gradio
- **Middleware แยกชัด**: แก้บุคลิก/กฎ/ความรู้ได้โดยไม่แตะโค้ดหลัก
- ธีม **Toxic Green + ดำ** สไตล์ Gorillaz
- มี **Thought Bubble (หน้าจอความคิด)** แบบ glitch + อวาตาร์/เบสขยับตามสถานะ

## โครงสร้าง

```text
murdoc_gradio/
  app.py            # UI Gradio + ธีม + แอนิเมชัน
  middleware.py     # โหลด persona/knowledge, สร้าง prompt, เรียกโมเดล, แปลงเป็น JSON
  persona.json      # ปรับบุคลิก/พรอมต์/โมเดล/ข้อความทักทาย (แก้ได้)
  knowledge/notes.md# เติม "ความรู้พิเศษ" ที่อยากให้ตัวละครรู้ (แก้แล้วอัปเดตทันที)
  requirements.txt
  README.md
```

## เล่นเลย (Live demo)

- แชตจริงบน Hugging Face Spaces: https://doeqoth-greenbot.hf.space
- หน้าโปรเจกต์ (GitHub Pages): https://protae5544.github.io/greenbot/

## วิธีรัน

```bash
cd /home/protae/OpenBot/Agents/agent-214cc481-9766-4f55-94ad-30daa7ec049c/murdoc_gradio
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

จากนั้นเปิดลิงก์ที่ Gradio แสดง (ปกติคือ http://127.0.0.1:7860)

## โหมดการทำงาน

- **โหมดเดโม (ไม่ต้องมี key):** ถ้าไม่ใส่คีย์ ระบบจะตอบแบบตัวอย่างในคาแรกเตอร์ Murdoc (เอาไว้เทสต์ UI/แอนิเมชันกับลูกสาวก่อนได้)
- **โหมด API จริง:** ใส่ `GROQ_API_KEY` เป็น environment variable หรือ Space Secret (โมเดลตั้งไว้ที่ `persona.json` ค่าเริ่มต้นคือ Groq `qwen/qwen3.8-27b`)

```bash
export GROQ_API_KEY="ใส่คีย์ที่นี่"
python app.py
```

## เปลี่ยนธีม (admin)

ธีมถูกล็อกด้วยรหัสผ่าน ตั้งรหัสใน Space Secret ชื่อ **`ADMIN_PASSCODE`** (Settings → Variables and secrets → New secret) แล้วรีสตาร์ท Space ถ้าไม่ได้ตั้งรหัส ช่องธีมจะล็อกและขึ้นข้อความบอก

วิธีใช้: เปิดแผง **ADMIN // THEME** ใต้ช่อง Temperature → พิมพ์รหัส → กด **UNLOCK** → เลือกธีม

- **Kong Factory (default)** — ธีมโรงงานกรีนแบบปัจจุบัน
- **Toxic Green (classic)** — ธีมเขียวพิษชุดแรก (ใช้รูปชุดเดิมจาก git)
- **Night Shift (low light)** — ธีมมืดสำหรับเล่นกลางคืน

พิมพ์รหัสผิดช่องจะยังล็อกอยู่ ธีมที่เลือกมีผลทันทีกับทุกคนที่เปิดหน้านี้ และจำค่าไว้ใน `theme_state.json` (บน Space ค่าอาจรีเซ็ตเมื่อ rebuild)

เพิ่มธีมใหม่ได้ในตัวแปร `THEMES` ใน `app.py` โดยใส่ `assets` (ไฟล์พื้นหลัง), `colors` และ `overlay`

## วิธี "อัปเดตความพิเศษ" (Middleware)

- แก้บุคลิก/น้ำเสียง/กฎความปลอดภัย: `persona.json`
  - `system_prompt` คือหัวใจของคาแรกเตอร์ (ตอนนี้บังคับให้ตอบเป็น JSON `{thought_process, final_response}`)
  - `safety_rules` คือกฎที่อยากย้ำเพิ่ม
- เติมความรู้/ข้อเท็จจริง/คำแนะนำที่อยากให้รู้: `knowledge/notes.md` (เพิ่มบรรทัดได้เรื่อยๆ)
- ระบบโหลด `persona.json` และ `knowledge/` **ใหม่ทุกครั้งที่ส่งข้อความ** ดังนั้นแก้ไฟล์แล้วคุยต่อได้เลย

## หมายเหตุเรื่องความเหมาะกับเด็ก

พรอมต์ใน `persona.json` ตั้งไว้ให้ Murdoc "กวน/หยิ่ง" ได้ แต่ห้ามคำหยาบและเนื้อหาไม่เหมาะสม และให้เบี่ยงเมื่อเจอคำถามอันตราย คุณสามารถปรับความเข้มของความกวน/ความดุดันได้ในไฟล์เดียวกัน
