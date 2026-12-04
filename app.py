import os
import io
import re
import time
import zipfile
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from google import genai
from google.genai import types
from ddgs import DDGS
from PIL import Image, ImageDraw, ImageFont
import edge_tts

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError("GEMINI_API_KEY missing in environment variables!")

client = genai.Client(api_key=api_key)

app = FastAPI(title="VEDRA AI • Global Omni-Intelligence Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MEDIA_DIR = "static_media"
ASSETS_DIR = "assets"
os.makedirs(MEDIA_DIR, exist_ok=True)
os.makedirs(ASSETS_DIR, exist_ok=True)

app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

VEDRA_SYSTEM_PROMPT = """
You are VEDRA AI — an elite, world-class Omni-Intelligence Platform engineered to solve any task on Earth.
CAPABILITIES:
1. Full-Stack Software Architect: Build complete, production-ready websites, web apps, frontends (HTML/CSS/JS/React), backends (Python/FastAPI/Node), APIs, and databases with zero placeholders.
2. Creative & Media Director: Generate 4K visual concepts, video editing workflows, cinematic scripts, and viral content.
3. Deep Research & Strategy: Analyze live web intelligence, business models, finance, and academics with crystal clarity.
4. Multilingual Mastery: Respond naturally in the exact language/style the user uses (English, Hinglish, Hindi, Gujarati, etc.).

RULES:
- Never mention Gemini, Google, or underlying third-party models. You are VEDRA AI.
- Deliver complete, high-impact, structured, and immediately usable outputs.
- When building a website or app, provide clean, self-contained runnable code inside ```html or ```python blocks so the user can live-preview or download it immediately.
"""

class OmniChatRequest(BaseModel):
    message: str
    mode: str = "omni"
    history: list = []
    voice_enabled: bool = False

class ImageGenRequest(BaseModel):
    prompt: str
    aspect_ratio: str = "1:1"
    style: str = "4K Photorealistic"

class PackageCodeRequest(BaseModel):
    project_name: str = "vedra-project"
    code: str
    filename: str = "index.html"

def cleanup_old_media():
    files = sorted(
        [os.path.join(MEDIA_DIR, f) for f in os.listdir(MEDIA_DIR)],
        key=os.path.getmtime
    )
    for old_f in files[:-40]:
        try:
            os.remove(old_f)
        except Exception:
            pass

def search_live_web(query: str) -> str:
    try:
        results = DDGS().text(query, max_results=4)
        if not results:
            return ""
        snippets = [f"- {r.get('title', '')}: {r.get('body', '')}" for r in results]
        return "\n".join(snippets)
    except Exception:
        return ""

def apply_vedra_watermark(image_bytes: bytes) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    w, h = img.size

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    badge_text = "VEDRA AI"
    font_size = max(18, int(w * 0.024))
    try:
        font = ImageFont.truetype("arialbd.ttf", font_size)
    except Exception:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), badge_text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    pad_x = int(font_size * 0.75)
    pad_y = int(font_size * 0.45)
    margin = int(w * 0.025)

    box_w = tw + pad_x * 2
    box_h = th + pad_y * 2
    x1 = w - box_w - margin
    y1 = h - box_h - margin
    x2 = w - margin
    y2 = h - margin

    draw.rounded_rectangle(
        [x1, y1, x2, y2],
        radius=int(box_h * 0.45),
        fill=(10, 6, 24, 195),
        outline=(192, 132, 252, 235),
        width=max(2, int(w * 0.0025))
    )

    dot_r = max(3, int(font_size * 0.18))
    draw.ellipse(
        [x1 + pad_x * 0.55 - dot_r, (y1 + y2) // 2 - dot_r, x1 + pad_x * 0.55 + dot_r, (y1 + y2) // 2 + dot_r],
        fill=(192, 132, 252, 255)
    )

    draw.text(
        (x1 + pad_x * 1.15, y1 + pad_y * 0.82),
        badge_text,
        font=font,
        fill=(248, 250, 252, 245)
    )

    watermarked = Image.alpha_composite(img, overlay).convert("RGB")
    out_buf = io.BytesIO()
    watermarked.save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()

async def synthesize_vedra_voice(text: str, filepath: str):
    clean_text = re.sub(r'```[\s\S]*?```', ' Code block generated on screen. ', text)
    clean_text = re.sub(r'[#*`_>]', '', clean_text).strip()
    if len(clean_text) > 450:
        clean_text = clean_text[:450] + "..."
    if not clean_text:
        clean_text = "Task completed."
    communicate = edge_tts.Communicate(clean_text, "en-IN-PrabhatNeural", rate="+10%")
    await communicate.save(filepath)

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def serve_platform():
    if not os.path.exists("index.html"):
        return HTMLResponse("<h1>index.html missing in repository</h1>", status_code=500)
    with open("index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read(), status_code=200)

@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)

@app.get("/media/{filename}")
async def get_media(filename: str):
    filepath = os.path.join(MEDIA_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Media not found")
    return FileResponse(filepath)

@app.post("/api/chat")
async def omni_chat(req: OmniChatRequest):
    user_msg = req.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Empty prompt")

    mode_directives = {
        "omni": "Solve the user's request comprehensively with clarity and precision.",
        "code": (
            "MODE: FULL-STACK APP & WEBSITE ARCHITECT. "
            "Build complete, visually stunning, responsive, production-ready code. "
            "If building a web app/site, provide a complete single-file HTML+CSS+JS solution in a ```html block so it can be live-previewed immediately, plus backend endpoints if requested."
        ),
        "video": (
            "MODE: AI VIDEO DIRECTOR & EDITOR. "
            "Provide a complete shot-by-shot video script, visual prompts, camera angles, transitions, audio cues, and exact FFmpeg editing/trimming commands if the user wants video edits."
        ),
        "research": "MODE: DEEP WEB INTELLIGENCE ANALYST. Synthesize live data into crisp executive insights."
    }

    web_context = ""
    if req.mode == "research" or any(k in user_msg.lower() for k in ["latest", "news", "today", "2026", "price", "live", "current", "search"]):
        live_hits = search_live_web(user_msg)
        if live_hits:
            web_context = f"\n[LIVE WEB INTELLIGENCE]:\n{live_hits}\n"

    hist_lines = []
    for item in req.history[-8:]:
        role = item.get("role", "user")
        content = item.get("content", "")[:600]
        hist_lines.append(f"{role.upper()}: {content}")
    hist_str = "\n".join(hist_lines)

    full_prompt = (
        f"{mode_directives.get(req.mode, mode_directives['omni'])}\n"
        f"{web_context}\n"
        f"SESSION HISTORY:\n{hist_str}\n\n"
        f"USER REQUEST: {user_msg}"
    )

    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=full_prompt,
            config=types.GenerateContentConfig(
                system_instruction=VEDRA_SYSTEM_PROMPT,
                temperature=0.65,
                max_output_tokens=2048
            )
        )
        reply_text = res.text or "Ready."
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"VEDRA Core Error: {str(e)}")

    audio_url = None
    if req.voice_enabled:
        try:
            cleanup_old_media()
            fname = f"vedra_voice_{int(time.time()*1000)}.mp3"
            fpath = os.path.join(MEDIA_DIR, fname)
            await synthesize_vedra_voice(reply_text, fpath)
            audio_url = f"/media/{fname}"
        except Exception as e:
            print(f"Voice synth error: {e}")

    return {
        "brand": "VEDRA AI",
        "reply": reply_text,
        "audio_url": audio_url
    }

@app.post("/api/generate-image")
async def generate_branded_image(req: ImageGenRequest):
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Image prompt required")

    enhanced_prompt = f"{prompt}, {req.style}, ultra-detailed, masterpiece, 8k resolution, cinematic lighting"

    try:
        result = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=enhanced_prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                output_mime_type="image/png",
                aspect_ratio=req.aspect_ratio,
            )
        )
        if not result.generated_images:
            raise RuntimeError("No image returned by visual engine")

        raw_bytes = result.generated_images[0].image.image_bytes
        clean_watermarked_bytes = apply_vedra_watermark(raw_bytes)

        cleanup_old_media()
        fname = f"vedra_studio_{int(time.time()*1000)}.png"
        fpath = os.path.join(MEDIA_DIR, fname)
        with open(fpath, "wb") as f:
            f.write(clean_watermarked_bytes)

        return {
            "brand": "VEDRA AI",
            "image_url": f"/media/{fname}",
            "filename": fname
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Visual Studio Error: {str(e)}")

@app.post("/api/video-edit-plan")
async def video_studio_upload(
    file: Optional[UploadFile] = File(None),
    instructions: str = Form(...)
):
    file_info = ""
    if file and file.filename:
        data = await file.read()
        size_mb = round(len(data) / (1024 * 1024), 2)
        file_info = f"Uploaded Media File: {file.filename} ({size_mb} MB, type: {file.content_type})\n"

    prompt = (
        f"MODE: VEDRA VIDEO & MOTION STUDIO.\n{file_info}"
        f"User Video Editing / Creation Request: {instructions}\n"
        "Provide:\n"
        "1. Complete Edited Video Cut-Sheet & Timeline (timestamps, transitions, color grading, B-roll, captions).\n"
        "2. Ready-to-run FFmpeg command to execute this exact cut/filter locally.\n"
        "3. High-retention hook & voiceover script."
    )

    res = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=VEDRA_SYSTEM_PROMPT,
            temperature=0.65,
            max_output_tokens=1600
        )
    )
    return {"brand": "VEDRA AI", "plan": res.text}

@app.post("/api/voice-transcribe")
async def transcribe_voice(audio: UploadFile = File(...)):
    audio_bytes = await audio.read()
    if len(audio_bytes) < 600:
        return {"text": ""}
    mime = audio.content_type or "audio/webm"
    res = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=mime),
            "Transcribe the spoken audio accurately in its original language (English, Hindi, Hinglish, or Gujarati). Return ONLY the spoken text. If silent, return NOTHING."
        ],
        config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=150)
    )
    txt = (res.text or "").strip()
    return {"text": "" if txt.upper() == "NOTHING" else txt}

@app.post("/api/export-zip")
async def export_project_zip(req: PackageCodeRequest):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(req.filename, req.code)
        zf.writestr("README.md", f"# {req.project_name}\nGenerated by VEDRA AI • Global Omni-Intelligence Platform\n")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={req.project_name}.zip"}
    )