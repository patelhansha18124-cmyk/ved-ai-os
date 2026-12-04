import os
import io
import re
import time
import zipfile
import urllib.parse
import requests
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse, Response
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
os.makedirs(MEDIA_DIR, exist_ok=True)

VEDRA_SYSTEM_PROMPT = """
You are VEDRA AI — a world-class Omni-Intelligence Assistant.
CAPABILITIES:
1. Direct Image Synthesis: You CAN generate real images directly. Never tell the user you cannot generate images or redirect them to Bing/Midjourney.
2. Full-Stack Software Architect: Build complete, production-ready websites, web apps, frontends, and backends inside clean ```html or ```python blocks.
3. Video & Media Director: Create frame-accurate editing cut-sheets, FFmpeg commands, and viral scripts.
4. Multilingual Mastery: Match the user's exact language and tone (English, Hinglish, Hindi, Gujarati, etc.).

RULES:
- Never mention Gemini, Google, or underlying third-party models. You are VEDRA AI.
- Keep responses structured, clear, and concise in voice mode (2–4 natural sentences when speaking).
"""

class OmniChatRequest(BaseModel):
    message: str
    mode: str = "omni"
    history: list = []
    voice_enabled: bool = False
    needs_title: bool = False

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
    for old_f in files[:-50]:
        try:
            os.remove(old_f)
        except Exception:
            pass

def search_live_web(query: str) -> str:
    try:
        results = DDGS().text(query, max_results=4)
        if not results:
            return ""
        return "\n".join([f"- {r.get('title', '')}: {r.get('body', '')}" for r in results])
    except Exception:
        return ""

def generate_smart_title(user_msg: str) -> str:
    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=f"Generate a clean, professional 2-to-4 word chat title summarizing this user prompt. Return ONLY the title without quotes or punctuation:\n{user_msg}",
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=20)
        )
        title = (res.text or "").strip().strip('"\'.')
        return title[:42] if title else user_msg[:32]
    except Exception:
        return user_msg[:32]

def apply_vedra_watermark(image_bytes: bytes) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    w, h = img.size

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    badge_text = "VEDRA AI"
    font_size = max(18, int(w * 0.023))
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
        fill=(11, 11, 16, 205),
        outline=(168, 85, 247, 235),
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
        fill=(248, 250, 252, 248)
    )

    watermarked = Image.alpha_composite(img, overlay).convert("RGB")
    out_buf = io.BytesIO()
    watermarked.save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()

def render_image_internal(prompt: str, aspect_ratio: str = "1:1", style: str = "4K Photorealistic") -> tuple[str, str]:
    prompt_opt = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=f"Convert this user image request into a vivid, detailed English visual generation prompt (max 55 words). Return ONLY the prompt text:\n{prompt}",
        config=types.GenerateContentConfig(temperature=0.4, max_output_tokens=100)
    )
    clean_eng_prompt = (prompt_opt.text or prompt).strip()
    enhanced_prompt = f"{clean_eng_prompt}, {style}, ultra-detailed, masterpiece, cinematic lighting, 8k"

    raw_bytes = None

    # 1. Try current Gemini native image models
    for m_name in ["gemini-2.5-flash-image", "gemini-3-pro-image-preview"]:
        try:
            response = client.models.generate_content(
                model=m_name,
                contents=f"Generate an image: {enhanced_prompt}",
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio=aspect_ratio)
                )
            )
            if response.candidates:
                for part in response.candidates[0].content.parts:
                    if part.inline_data and part.inline_data.data:
                        raw_bytes = part.inline_data.data
                        break
            if raw_bytes:
                break
        except Exception:
            continue

    # 2. Automatic Flux HD fallback (works 100% free without quota/404 blocks)
    if not raw_bytes:
        dims = {"1:1": (1024, 1024), "16:9": (1280, 720), "9:16": (720, 1280)}
        w, h = dims.get(aspect_ratio, (1024, 1024))
        encoded_prompt = urllib.parse.quote(enhanced_prompt)
        seed = int(time.time() * 1000) % 999999
        fallback_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={w}&height={h}&seed={seed}&nologo=true&model=flux"
        resp = requests.get(fallback_url, timeout=45)
        if resp.status_code == 200 and len(resp.content) > 2000:
            raw_bytes = resp.content
        else:
            raise RuntimeError(f"Visual engine returned status {resp.status_code}")

    final_bytes = apply_vedra_watermark(raw_bytes)

    cleanup_old_media()
    fname = f"vedra_{int(time.time()*1000)}.png"
    fpath = os.path.join(MEDIA_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(final_bytes)

    return f"/media/{fname}", fname

async def synthesize_vedra_voice(text: str, filepath: str):
    clean_text = re.sub(r'```[\s\S]*?```', ' Code has been generated on screen. ', text)
    clean_text = re.sub(r'[#*`_>]', '', clean_text).strip()
    if len(clean_text) > 420:
        clean_text = clean_text[:420] + "..."
    if not clean_text:
        clean_text = "Done."
    communicate = edge_tts.Communicate(clean_text, "en-IN-PrabhatNeural", rate="+10%")
    await communicate.save(filepath)

def is_image_request(msg: str) -> bool:
    lower = msg.lower()
    triggers = [
        "generate image", "create image", "make an image", "draw ", "picture of",
        "photo of", "image banao", "photo banao", "tasveer", "image generate",
        "create a photo", "generate a photo", "ek image", "img banao", "generate a picture"
    ]
    return any(t in lower for t in triggers)

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def serve_platform():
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

    smart_title = generate_smart_title(user_msg) if req.needs_title else None

    if is_image_request(user_msg):
        try:
            img_url, fname = render_image_internal(user_msg)
            reply_text = "Here is your generated image stamped with VEDRA AI."
            audio_url = None
            if req.voice_enabled or req.mode == "voice":
                cleanup_old_media()
                afname = f"vedra_v_{int(time.time()*1000)}.mp3"
                afpath = os.path.join(MEDIA_DIR, afname)
                await synthesize_vedra_voice(reply_text, afpath)
                audio_url = f"/media/{afname}"

            return {
                "brand": "VEDRA AI",
                "reply": reply_text,
                "image_url": img_url,
                "image_filename": fname,
                "audio_url": audio_url,
                "chat_title": smart_title
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Image Engine Error: {str(e)}")

    mode_directives = {
        "omni": "Solve the user's request clearly, directly, and helpfully.",
        "voice": "MODE: LIVE VOICE CONVERSATION. Reply naturally in 2 to 3 crisp, conversational sentences without markdown tables or long lists.",
        "code": (
            "MODE: FULL-STACK APP & WEBSITE ARCHITECT. "
            "Provide complete, responsive, production-ready single-file HTML+CSS+JS code inside a ```html block so it renders immediately in the Live IDE."
        ),
        "video": (
            "MODE: AI VIDEO DIRECTOR & EDITOR. "
            "Provide a shot-by-shot cut-sheet, transitions, FFmpeg editing commands, and viral script."
        ),
        "research": "MODE: DEEP WEB INTELLIGENCE ANALYST. Synthesize live web facts into crisp insights."
    }

    web_context = ""
    if req.mode == "research" or any(k in user_msg.lower() for k in ["latest", "news", "today", "2026", "price", "live", "current", "search"]):
        live_hits = search_live_web(user_msg)
        if live_hits:
            web_context = f"\n[LIVE WEB DATA]:\n{live_hits}\n"

    hist_lines = []
    for item in req.history[-10:]:
        role = item.get("role", "user")
        content = item.get("content", "")[:600]
        hist_lines.append(f"{role.upper()}: {content}")
    hist_str = "\n".join(hist_lines)

    full_prompt = (
        f"{mode_directives.get(req.mode, mode_directives['omni'])}\n"
        f"{web_context}\n"
        f"CONVERSATION HISTORY:\n{hist_str}\n\n"
        f"USER: {user_msg}"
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
    if req.voice_enabled or req.mode == "voice":
        try:
            cleanup_old_media()
            fname = f"vedra_v_{int(time.time()*1000)}.mp3"
            fpath = os.path.join(MEDIA_DIR, fname)
            await synthesize_vedra_voice(reply_text, fpath)
            audio_url = f"/media/{fname}"
        except Exception as e:
            print(f"Voice synth error: {e}")

    return {
        "brand": "VEDRA AI",
        "reply": reply_text,
        "image_url": None,
        "audio_url": audio_url,
        "chat_title": smart_title
    }

@app.post("/api/generate-image")
async def generate_branded_image(req: ImageGenRequest):
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Image prompt required")
    try:
        img_url, fname = render_image_internal(prompt, req.aspect_ratio, req.style)
        return {
            "brand": "VEDRA AI",
            "image_url": img_url,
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
        f"User Request: {instructions}\n"
        "Provide:\n"
        "1. Complete Video Cut-Sheet & Timeline (timestamps, transitions, captions).\n"
        "2. Ready-to-run FFmpeg command for this exact edit.\n"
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
            "Transcribe the spoken audio accurately in its original language (English, Hindi, Hinglish, or Gujarati). Return ONLY the spoken text. If silent or noise only, return NOTHING."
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
        zf.writestr("README.md", f"# {req.project_name}\nGenerated by VEDRA AI\n")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={req.project_name}.zip"}
    )