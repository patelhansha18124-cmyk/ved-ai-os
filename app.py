import os
import re
import time
import sqlite3
import sys
from unittest.mock import MagicMock

try:
    import pygame
    pygame.mixer.init()
except Exception:
    sys.modules["pygame"] = MagicMock()

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from google import genai
from google.genai import types

import memory
import jarvis
import athena
import oracle

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError("GEMINI_API_KEY missing in environment variables!")

client = genai.Client(api_key=api_key)
memory.init_db()

app = FastAPI(title="VED AI • Neural Audio OS")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

AUDIO_DIR = "static_audio"
os.makedirs(AUDIO_DIR, exist_ok=True)

last_active_agent = "JARVIS"
prepared_briefings = {
    "JARVIS": "",
    "ATHENA": "",
    "ORACLE": ""
}

class ChatRequest(BaseModel):
    message: str
    voice_enabled: bool = True

class NewTaskRequest(BaseModel):
    task: str
    due: str = "Today"

# Phonetic spelling fixer (agar voice-to-text mein naam thoda galat type ho jaye)
def fix_agent_phonetics(text: str) -> str:
    t = text
    t = re.sub(r'\b(jarvish|jarves|service|javed|jarvis)\b', 'Jarvis', t, flags=re.IGNORECASE)
    t = re.sub(r'\b(atheena|athina|ethena|hasina|athena)\b', 'Athena', t, flags=re.IGNORECASE)
    t = re.sub(r'\b(aurekal|orekal|oracal|are kal|oracle)\b', 'Oracle', t, flags=re.IGNORECASE)
    return t

def check_only_name_call(text: str):
    clean = re.sub(r'[^\w\s]', '', text).strip().lower()
    jarvis_calls = {"jarvis", "hey jarvis", "hi jarvis", "hello jarvis", "jarvis suno", "jarvis bhai", "ઓય જાર્વિસ", "જાર્વિસ"}
    athena_calls = {"athena", "hey athena", "hi athena", "hello athena", "athena suno", "એથેના"}
    oracle_calls = {"oracle", "hey oracle", "hi oracle", "hello oracle", "oracle suno", "ઓરેકલ"}

    if clean in jarvis_calls:
        return "JARVIS"
    if clean in athena_calls:
        return "ATHENA"
    if clean in oracle_calls:
        return "ORACLE"
    return None

def fast_human_router(user_msg: str, current_agent: str):
    msg = user_msg.strip().lower()

    if re.match(r'^(hey\s+|hi\s+|hello\s+|bro\s+|oy\s+)?jarvis\b', msg):
        return "JARVIS"
    if re.match(r'^(hey\s+|hi\s+|hello\s+|bro\s+|oy\s+)?athena\b', msg):
        return "ATHENA"
    if re.match(r'^(hey\s+|hi\s+|hello\s+|bro\s+|oy\s+)?oracle\b', msg):
        return "ORACLE"

    has_jarvis = bool(re.search(r'\bjarvis\b', msg))
    has_athena = bool(re.search(r'\bathena\b', msg))
    has_oracle = bool(re.search(r'\boracle\b', msg))

    if sum([has_jarvis, has_athena, has_oracle]) == 1:
        if has_jarvis: return "JARVIS"
        if has_athena: return "ATHENA"
        if has_oracle: return "ORACLE"

    if any(w in msg for w in ["workout", "exercise", "biceps", "triceps", "back", "chest", "legs", "abs", "pushup", "squat", "set", "reps", "gym"]):
        return "ATHENA"
    if any(w in msg for w in ["news", "khabar", "research", "politics", "bjp", "market", "economy", "headline"]):
        return "ORACLE"
    if any(w in msg for w in ["task", "schedule", "plan", "reminder", "meeting", "time"]):
        return "JARVIS"

    return current_agent

def detect_prep_request(speaker: str, user_msg: str):
    msg = user_msg.lower()
    prep_triggers = ["rakh", "ready", "taiyar", "find karke", "dhundh ke", "dhund ke", "banake", "prepare", "baad me", "baad mein", "tab tak"]
    return any(t in msg for t in prep_triggers)

def background_prepare_task(agent_name: str, user_msg: str):
    global prepared_briefings
    try:
        if agent_name == "ORACLE":
            live_data = oracle.search_live_web(user_msg)
            prepared_briefings["ORACLE"] = live_data
            memory.save_memory_fact(f"Oracle pre-fetched news for: {user_msg}", category="research", added_by="ORACLE")
        elif agent_name == "ATHENA":
            prepared_briefings["ATHENA"] = f"User requested workout preparation: {user_msg}"
            memory.save_memory_fact(f"Athena prepared workout: {user_msg}", category="fitness", added_by="ATHENA")
        elif agent_name == "JARVIS":
            prepared_briefings["JARVIS"] = f"User requested task/plan prep: {user_msg}"
    except Exception as e:
        print(f"Background prep error: {e}")

def ask_agent_fast(agent_name: str, user_msg: str, is_prep_only: bool = False):
    global prepared_briefings
    recent = memory.get_recent_chats(limit=6)
    history_str = "\n".join([f"{asst} ({r}): {msg}" for asst, r, msg in recent])

    if is_prep_only:
        if agent_name == "ORACLE":
            return "ठीक है Sir, मैं live news scan करके ready रखता हूँ। आप बात कर लीजिए।"
        elif agent_name == "ATHENA":
            return "जी Sir, मैं आपका workout plan ready रखती हूँ। आप आराम से बात कर लीजिए।"
        else:
            return "जी Sir, मैंने note कर लिया है और ready रखता हूँ।"

    saved_prep = prepared_briefings.get(agent_name, "")
    prep_context = ""
    if saved_prep:
        prep_context = f"\n[PREVIOUSLY PREPARED DATA IN BACKGROUND]:\n{saved_prep}\n(Use this prepared data immediately to answer Sir's request!)\n"
        prepared_briefings[agent_name] = ""

    if agent_name == "JARVIS":
        prompt = f"Recent chat:\n{history_str}{prep_context}\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=jarvis.get_jarvis_instructions(),
                temperature=0.65,
                max_output_tokens=140
            )
        )
        return jarvis.process_response_and_memory(res.text)

    elif agent_name == "ATHENA":
        prompt = f"Recent chat:\n{history_str}{prep_context}\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=athena.get_athena_instructions(),
                temperature=0.65,
                max_output_tokens=140
            )
        )
        return athena.process_athena_response(res.text)

    elif agent_name == "ORACLE":
        live_data = saved_prep if saved_prep else oracle.search_live_web(user_msg)
        prompt = f"Recent chat:\n{history_str}\n\nLIVE INTERNET DATA:\n{live_data}\n\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=oracle.get_oracle_instructions(),
                temperature=0.55,
                max_output_tokens=140
            )
        )
        return oracle.process_oracle_response(res.text)

async def create_agent_audio(agent_name: str, text: str) -> str:
    files = sorted(
        [os.path.join(AUDIO_DIR, f) for f in os.listdir(AUDIO_DIR)],
        key=os.path.getmtime
    )
    for old_f in files[:-20]:
        try:
            os.remove(old_f)
        except Exception:
            pass

    filename = f"{agent_name.lower()}_{int(time.time() * 1000)}.mp3"
    filepath = os.path.join(AUDIO_DIR, filename)

    if agent_name == "JARVIS":
        await jarvis.generate_speech(text, filepath)
    elif agent_name == "ATHENA":
        await athena.generate_speech(text, filepath)
    elif agent_name == "ORACLE":
        await oracle.generate_speech(text, filepath)

    return f"/audio/{filename}"

async def process_user_text(raw_msg: str, voice_enabled: bool, background_tasks: BackgroundTasks):
    global last_active_agent
    user_msg = fix_agent_phonetics(raw_msg.strip())

    called_agent = check_only_name_call(user_msg)
    if called_agent:
        last_active_agent = called_agent
        quick_reply = "Yes Sir, बोलिए?" if called_agent == "ORACLE" else "जी Sir, बोलिए?"
        memory.save_chat(called_agent, "User", user_msg)
        memory.save_chat(called_agent, called_agent, quick_reply)

        audio_url = None
        if voice_enabled:
            try:
                audio_url = await create_agent_audio(called_agent, quick_reply)
            except Exception as e:
                print(f"Audio error: {e}")

        return {
            "transcript": user_msg,
            "responses": [{"agent": called_agent, "text": quick_reply, "audio_url": audio_url}]
        }

    speaker = fast_human_router(user_msg, last_active_agent)
    is_prep_only = detect_prep_request(speaker, user_msg)

    if is_prep_only:
        background_tasks.add_task(background_prepare_task, speaker, user_msg)

    memory.save_chat("TEAM", "User", user_msg)
    reply = ask_agent_fast(speaker, user_msg, is_prep_only=is_prep_only)
    memory.save_chat(speaker, speaker, reply)

    audio_url = None
    if voice_enabled:
        try:
            audio_url = await create_agent_audio(speaker, reply)
        except Exception as e:
            print(f"Audio error: {e}")

    last_active_agent = speaker

    return {
        "transcript": user_msg,
        "responses": [{"agent": speaker, "text": reply, "audio_url": audio_url}]
    }

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/audio/{filename}")
async def get_audio(filename: str):
    filepath = os.path.join(AUDIO_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(filepath, media_type="audio/mpeg")

@app.get("/status")
async def get_status():
    current_time, period = jarvis.get_indian_time_info()
    return {
        "time": current_time,
        "period": period,
        "active_agent": last_active_agent,
        "memories": [{"category": c, "fact": f} for c, f in memory.get_all_memories()],
        "tasks": [{"id": tid, "task": t, "due": due} for tid, t, due in memory.get_pending_tasks()],
        "workouts": [{"date": d, "summary": s, "duration": dur, "notes": n} for d, s, dur, n in memory.get_recent_workouts()]
    }

@app.post("/tasks/add")
async def add_task_api(req: NewTaskRequest):
    if not req.task.strip():
        raise HTTPException(status_code=400, detail="Empty task")
    memory.add_task(req.task.strip(), req.due.strip() or "Today")
    return {"status": "ok"}

@app.post("/tasks/complete/{task_id}")
async def complete_task_api(task_id: int):
    conn = sqlite3.connect("ved_ai.db")
    c = conn.cursor()
    c.execute("UPDATE tasks SET status = 'completed' WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return {"status": "completed"}

@app.post("/chat")
async def chat_endpoint(req: ChatRequest, background_tasks: BackgroundTasks):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Empty message")
    return await process_user_text(req.message, req.voice_enabled, background_tasks)

# NEW: High-Accuracy Gemini Native Audio Transcription + Response Endpoint!
@app.post("/voice-chat")
async def voice_chat_endpoint(
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...),
    voice_enabled: str = Form("true")
):
    audio_bytes = await audio.read()
    if len(audio_bytes) < 800:
        return {"transcript": "", "responses": []}

    mime = audio.content_type or "audio/webm"
    transcribe_prompt = (
        "Transcribe the user's spoken audio accurately. "
        "The user speaks English, Hinglish (Hindi + English), or Gujlish (Gujarati + English) "
        "and may address AI agents named 'Jarvis', 'Athena', or 'Oracle'. "
        "Return ONLY the exact spoken words in clean text (no quotes, no labels). "
        "If the audio is silent or just background noise, return NOTHING."
    )

    try:
        stt_res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=audio_bytes, mime_type=mime),
                transcribe_prompt
            ],
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=100)
        )
        spoken_text = (stt_res.text or "").strip()
    except Exception as e:
        print(f"Audio STT error: {e}")
        return {"transcript": "", "responses": []}

    if not spoken_text or spoken_text.upper() == "NOTHING":
        return {"transcript": "", "responses": []}

    is_voice = voice_enabled.lower() == "true"
    return await process_user_text(spoken_text, is_voice, background_tasks)