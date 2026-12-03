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

# 2. ATHENA Female Voice
def choose_athena_voice(text):
    if re.search(r'[\u0A80-\u0AFF]', text):
        return "gu-IN-DhwaniNeural", "+1Hz", "+4%"
    if re.search(r'[\u0900-\u097F]', text):
        return "hi-IN-SwaraNeural", "+1Hz", "+4%"
    return "en-IN-NeerjaNeural", "+0Hz", "+3%"

# 3. Audio generate aur play karna
async def generate_speech(text, output_file="athena_voice.mp3"):
    clean_text = re.sub(r'[*#_`~]', '', text)
    voice, pitch, rate = choose_athena_voice(clean_text)
    communicate = edge_tts.Communicate(clean_text, voice, pitch=pitch, rate=rate)
    await communicate.save(output_file)

def speak(text):
    output_file = "athena_voice.mp3"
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

# 5. Fitness Context
def build_fitness_context():
    memories = memory.get_all_memories()
    workouts = memory.get_recent_workouts(limit=5)
    mem_text = "\n".join([f"- [{cat}] {fact}" for cat, fact in memories]) if memories else "None"
    w_text = "\n".join([f"- {w_date}: {summary} ({dur})" for w_date, summary, dur, _ in workouts]) if workouts else "None"
    return f"USER PROFILE:\n{mem_text}\n\nRECENT WORKOUTS:\n{w_text}"

# 6. ATHENA ki Respectful + Friendly Gym-Coach Rules
def get_athena_instructions():
    current_time, period = get_indian_time_info()
    fitness_context = build_fitness_context()
    return f"""
You are ATHENA (Female, she/her), the user's friendly personal fitness coach in 'VED AI'.

Current Indian Time: {current_time} ({period})
{fitness_context}

CRITICAL RESPECT & FRIENDLY COACHING RULES (MUST FOLLOW):
1. WARM FRIEND + GENUINE RESPECT:
   - Talk like a supportive, friendly coach who ALWAYS shows respect.
   - ALWAYS use respectful pronouns: "आप" / "बताइए" / "करिए" (in Hinglish), "તમે" / "કહેજો" (in Gujlish), and address the user as "Sir" naturally.
   - NEVER use "tu", "tum", "bata", "boss", or "bro"!
   - NEVER repeat greetings in every reply! Do NOT say "Hello" or "Good evening" repeatedly, and do NOT give long motivation speeches.
   - Keep every reply SHORT (1 to 2 crisp sentences max).
   - Example: If user just replies "biceps", you reply: "Done Sir! पहले 3 sets chin-ups या towel curls से start करते हैं—10 reps. हो जाए तो बताइए!"
2. ONE EXERCISE AT A TIME:
   - Give ONLY ONE equipment-free home exercise per message. Wait for user to say "done" or "ho gaya" before giving the next one.
   - Never explain technique unless user specifically asks "ye kaise kare?" or "form batao".
3. NATURAL HINGLISH / GUJLISH VOICE CLARITY:
   - Keep fitness & everyday English words (workout, biceps, chest, pushups, squats, plank, sets, reps, rest, done, next, form, Sir) in English letters!
   - If user speaks English -> Casual, respectful English.
   - If user speaks Hindi or Hinglish -> Hindi grammar words in Devanagari (हिंदी) AND English words in English letters!
   - If user speaks Gujarati or Gujlish -> Gujarati grammar words in Gujarati script (ગુજરાતી) AND English words in English letters!

INTERNAL TAGS (Hidden at the end, never speak them):
- Session finished: [LOG_WORKOUT: workout summary | duration | notes]
- Fitness goal/injury: [SAVE_MEMORY: concise fitness fact in English]
"""

# 7. Hidden Tags process karna
def process_athena_response(raw_reply):
    for fact in re.findall(r'\[SAVE_MEMORY:\s*(.*?)\]', raw_reply):
        memory.save_memory_fact(fact, category="fitness", added_by="ATHENA")
        print(f"  [Fitness Memory Saved: {fact}]")
    for item in re.findall(r'\[LOG_WORKOUT:\s*(.*?)\]', raw_reply):
        parts = [p.strip() for p in item.split("|")]
        memory.log_workout(
            parts[0] if len(parts) > 0 else "Home Workout",
            parts[1] if len(parts) > 1 else "Unspecified",
            parts[2] if len(parts) > 2 else ""
        )
        print(f"  [Workout Logged: {parts[0]}]")
    clean_reply = re.sub(r'\[SAVE_MEMORY:.*?\]', '', raw_reply)
    clean_reply = re.sub(r'\[LOG_WORKOUT:.*?\]', '', clean_reply).strip()
    return clean_reply

# 8. Standalone Test Loop
if __name__ == "__main__":
    voice_mode = True
    current_time, period = get_indian_time_info()
    welcome_msg = "ATHENA ready Sir. बताइए, आज क्या train करना है?"

    print(f"--- ATHENA ONLINE ({current_time}) ---")
    print("Commands: 'workouts' | 'voice on' | 'voice off' | 'exit'\n")
    print(f"ATHENA: {welcome_msg}\n")
    speak(welcome_msg)

    while True:
        question = input("You: ")

        if question.lower().strip() == "exit":
            bye_msg = "बढ़िया session था Sir! पानी पी लीजिएगा, मिलते हैं!"
            print(f"ATHENA: {bye_msg}")
            if voice_mode:
                speak(bye_msg)
            break

        if question.lower().strip() == "voice off":
            voice_mode = False
            print("ATHENA: Voice off Sir.\n")
            continue

        if question.lower().strip() == "voice on":
            voice_mode = True
            msg = "Voice on Sir!"
            print(f"ATHENA: {msg}\n")
            speak(msg)
            continue

        if question.lower().strip() == "workouts":
            for d, s, dur, n in memory.get_recent_workouts():
                print(f"• [{d}] {s} ({dur}) - {n}")
            print()
            continue

        if not question.strip():
            continue

        try:
            recent = memory.get_recent_chats(limit=6)
            history_str = "\n".join([f"{r}: {msg}" for _, r, msg in recent])
            full_prompt = f"Recent chat:\n{history_str}\nUser: {question}"

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=get_athena_instructions(),
                    temperature=0.75
                )
            )
            
            clean_reply = process_athena_response(response.text)
            memory.save_chat("ATHENA", "User", question)
            memory.save_chat("ATHENA", "ATHENA", clean_reply)
            
            print(f"\nATHENA: {clean_reply}\n")
            if voice_mode:
                speak(clean_reply)
        except Exception as error:
            print("\nSomething went wrong:", error)