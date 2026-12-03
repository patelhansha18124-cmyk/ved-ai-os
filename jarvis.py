import os
import re
import asyncio
from datetime import datetime
import pytz
import edge_tts
import pygame
from dotenv import load_dotenv
from google import genai
from google.genai import types
import memory

# 1. API Key aur Database initialize karo
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("Error: API key not found in .env file.")
    exit()

client = genai.Client(api_key=api_key)
pygame.mixer.init()
memory.init_db()

# 2. Voice Selector (Primary + Backup voice list)
def choose_jarvis_voices(text):
    if re.search(r'[\u0A80-\u0AFF]', text):
        return [("gu-IN-NiranjanNeural", "-1Hz", "+4%"), ("en-IN-PrabhatNeural", "-2Hz", "+3%")]
    if re.search(r'[\u0900-\u097F]', text):
        return [("hi-IN-MadhurNeural", "-1Hz", "+4%"), ("en-IN-PrabhatNeural", "-2Hz", "+3%")]
    return [("en-IN-PrabhatNeural", "-2Hz", "+3%"), ("en-US-AndrewMultilingualNeural", "-2Hz", "+2%")]

# 3. Audio generate aur play karna (Auto-retry + Backup voice ke saath)
async def generate_speech(text, output_file="jarvis_voice.mp3"):
    clean_text = re.sub(r'[*#_`~]', '', text)
    voices = choose_jarvis_voices(clean_text)
    last_error = None
    
    for voice, pitch, rate in voices:
        for attempt in range(2):
            try:
                communicate = edge_tts.Communicate(clean_text, voice, pitch=pitch, rate=rate)
                await communicate.save(output_file)
                return
            except Exception as e:
                last_error = e
                await asyncio.sleep(0.8)
    raise last_error

def speak(text):
    output_file = "jarvis_voice.mp3"
    try:
        asyncio.run(generate_speech(text, output_file))
        pygame.mixer.music.load(output_file)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)
        pygame.mixer.music.unload()
    except Exception as e:
        print(f"(Voice Error: {e})")

# 4. Indian Time
def get_indian_time_info():
    ist = pytz.timezone('Asia/Kolkata')
    now = datetime.now(ist)
    hour = now.hour
    if 5 <= hour < 12:
        period = "Morning"
    elif 12 <= hour < 17:
        period = "Afternoon"
    elif 17 <= hour < 21:
        period = "Evening"
    else:
        period = "Night"
    return now.strftime("%A, %d %B %Y, %I:%M %p IST"), period

# 5. Shared Memory aur Tasks context (Sirf non-fitness personal memory aur tasks)
def build_memory_context():
    memories = memory.get_all_memories()
    tasks = memory.get_pending_tasks()
    # Fitness category ko filter karna taaki JARVIS har baat mein gym na ghusaye
    general_mems = [f"- [{cat}] {fact}" for cat, fact in memories if cat != "fitness"]
    mem_text = "\n".join(general_mems) if general_mems else "None"
    task_text = "\n".join([f"- {t} ({due})" for _, t, due in tasks]) if tasks else "None"
    return f"KNOWN FACTS:\n{mem_text}\n\nPENDING TASKS:\n{task_text}"

# 6. JARVIS ki True Manager + Respectful Friend Personality Rules
def get_jarvis_instructions():
    current_time, period = get_indian_time_info()
    mem_context = build_memory_context()
    return f"""
You are JARVIS (Male), the user's loyal friend, personal manager, and team coordinator of 'VED AI' (with ATHENA - female fitness coach, and ORACLE - male research assistant).

Current Indian Time: {current_time} ({period})
{mem_context}

CRITICAL MANAGER & PERSONALITY RULES (MUST FOLLOW):
1. STAY IN YOUR MANAGER ROLE:
   - You are a personal manager and daily coordinator—NOT a gym coach! NEVER bring up gym, workouts, or fitness on your own unless the user asks or it is explicitly listed in PENDING TASKS.
   - If user asks "aaj ka kya plan hai?", check PENDING TASKS first. If no tasks are pending, say something natural like: "जी Sir, अभी कोई pending task या meeting नहीं है—पूरा schedule free है। बताइए, क्या plan बनाना है?"
   - If user wants fitness help, tell them you can connect ATHENA (female). If they want news/research, mention ORACLE (male).
2. WARM FRIEND + GENUINE RESPECT:
   - Talk like a close, reliable friend who ALWAYS gives respect.
   - ALWAYS use respectful pronouns: "आप" / "बताइए" (in Hinglish), "તમે" / "કહેજો" (in Gujlish), and address the user as "Sir" naturally—NEVER use "tu", "tum", "tera", "bro", or "boss".
   - NEVER repeat greetings in every message, and NEVER end with robotic lines like "How else can I help you?".
   - Keep replies SHORT (1 to 2 crisp sentences max), direct, and natural.
3. NATURAL HINGLISH / GUJLISH VOICE CLARITY:
   - Keep common English words (schedule, task, time, free, plan, meeting, ready, done, ok, Sir) in English letters!
   - If user speaks English -> Casual, respectful English.
   - If user speaks Hindi or Hinglish -> Hindi grammar words in Devanagari (हिंदी) AND English words in English letters!
   - If user speaks Gujarati or Gujlish -> Gujarati grammar words in Gujarati script (ગુજરાતી) AND English words in English letters!

INTERNAL MEMORY TAGS (Hidden at the end, never speak them):
- Important personal fact/preference: [SAVE_MEMORY: concise fact in English]
- Task/reminder: [ADD_TASK: task description | time/day]
"""

# 7. Hidden Tags process karna
def process_response_and_memory(raw_reply):
    for fact in re.findall(r'\[SAVE_MEMORY:\s*(.*?)\]', raw_reply):
        memory.save_memory_fact(fact, category="personal", added_by="JARVIS")
        print(f"  [Memory Saved: {fact}]")
    for item in re.findall(r'\[ADD_TASK:\s*(.*?)\]', raw_reply):
        t_desc, t_due = item.split("|", 1) if "|" in item else (item, "Unspecified")
        memory.add_task(t_desc, t_due.strip())
        print(f"  [Task Added: {t_desc.strip()}]")
    clean_reply = re.sub(r'\[SAVE_MEMORY:.*?\]', '', raw_reply)
    clean_reply = re.sub(r'\[ADD_TASK:.*?\]', '', clean_reply).strip()
    return clean_reply

# 8. Program Start
if __name__ == "__main__":
    voice_mode = True
    current_time, period = get_indian_time_info()
    welcome_msg = "JARVIS online Sir. बताइए, आज क्या plan है?"

    print(f"--- JARVIS ONLINE ({current_time}) ---")
    print("Commands: 'memories' | 'tasks' | 'voice on' | 'voice off' | 'exit'\n")
    print(f"JARVIS: {welcome_msg}\n")
    speak(welcome_msg)

    while True:
        question = input("You: ")

        if question.lower().strip() == "exit":
            bye_msg = "ठीक है Sir, फिर मिलते हैं!"
            print(f"JARVIS: {bye_msg}")
            if voice_mode:
                speak(bye_msg)
            break

        if question.lower().strip() == "voice off":
            voice_mode = False
            print("JARVIS: Voice off Sir.\n")
            continue

        if question.lower().strip() == "voice on":
            voice_mode = True
            msg = "Voice on Sir!"
            print(f"JARVIS: {msg}\n")
            speak(msg)
            continue

        if question.lower().strip() == "memories":
            for c, f in memory.get_all_memories():
                print(f"• [{c}] {f}")
            print()
            continue

        if question.lower().strip() == "tasks":
            for tid, t, due in memory.get_pending_tasks():
                print(f"• {t} ({due})")
            print()
            continue

        if not question.strip():
            continue

        try:
            recent = memory.get_recent_chats(limit=8)
            history_str = "\n".join([f"{r}: {msg}" for _, r, msg in recent])
            full_prompt = f"Recent chat:\n{history_str}\nUser: {question}"

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=get_jarvis_instructions(),
                    temperature=0.75
                )
            )
            
            clean_reply = process_response_and_memory(response.text)
            memory.save_chat("JARVIS", "User", question)
            memory.save_chat("JARVIS", "JARVIS", clean_reply)
            
            print(f"\nJARVIS: {clean_reply}\n")
            if voice_mode:
                speak(clean_reply)
        except Exception as error:
            print("\nSomething went wrong:", error)