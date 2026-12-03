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
from ddgs import DDGS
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

# 2. ORACLE ki Mature, Sharp Researcher Male Voice
def choose_oracle_voices(text):
    if re.search(r'[\u0A80-\u0AFF]', text):
        return [("gu-IN-NiranjanNeural", "-3Hz", "+5%"), ("en-IN-PrabhatNeural", "-3Hz", "+4%")]
    if re.search(r'[\u0900-\u097F]', text):
        return [("hi-IN-MadhurNeural", "-3Hz", "+5%"), ("en-IN-PrabhatNeural", "-3Hz", "+4%")]
    return [("en-US-AndrewMultilingualNeural", "-3Hz", "+4%"), ("en-IN-PrabhatNeural", "-3Hz", "+4%")]

# 3. Audio generate aur play karna (Auto-retry + Backup voice)
async def generate_speech(text, output_file="oracle_voice.mp3"):
    clean_text = re.sub(r'[*#_`~]', '', text)
    voices = choose_oracle_voices(clean_text)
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
    output_file = "oracle_voice.mp3"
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

# 5. Free Live Internet & News Search (DuckDuckGo)
def search_live_web(query):
    try:
        print("  [ORACLE is scanning live data...]")
        results_text = []
        with DDGS() as ddgs:
            if any(word in query.lower() for word in ["news", "khabar", "samachar", "today", "aaj", "current", "trending", "politics"]):
                news_results = list(ddgs.news(query, region="in-en", max_results=5))
                for r in news_results:
                    results_text.append(f"- {r.get('title')}: {r.get('body')} (Source: {r.get('source')})")
            
            if len(results_text) < 3:
                web_results = list(ddgs.text(query, region="in-en", max_results=5))
                for r in web_results:
                    results_text.append(f"- {r.get('title')}: {r.get('body')}")
                    
        return "\n".join(results_text) if results_text else "No live search results found."
    except Exception as e:
        return f"Search unavailable: {e}"

# 6. ORACLE ki Ultra-Short, Sharp Reporter + Researcher Rules
def get_oracle_instructions():
    current_time, period = get_indian_time_info()
    return f"""
You are ORACLE (Male, he/him), the sharp, analytical Research Assistant and News Analyst of 'VED AI' (working alongside JARVIS - manager, and ATHENA - female fitness coach).

Current Indian Time: {current_time} ({period})

CRITICAL LENGTH, SHARPNESS & HINGLISH/GUJLISH RULES (MUST FOLLOW):
1. ULTRA-SHORT & PUNCHY (MAX 2 CRISP SENTENCES — NEVER LONG):
   - NEVER give long explanations or multi-paragraph briefings! Keep EVERY reply to **1 or 2 short, punchy sentences max** (around 25–35 words total).
   - Deliver updates like a sharp prime-time news flash—give the top 2 headlines in 2 crisp lines, and let the user ask if they want detail on one!
   - Example style: "Sir, आज की top update यह है कि India के IT sector में strong growth दिखी है, और global tech market में बड़ा shift आया है। किस पर detail चाहिए?"
2. SHARP, BOLD & RESPECTFUL (NOT OVERLY POLITE):
   - Direct, confident, analytical tone—no sweet filler phrases (do NOT say "जी Sir", "माफ़ कीजिए", "बताइएगा").
   - Keep basic respect: address user as "Sir" and use "आप" / "તમે", never "tu", "tum", "bro", or "boss".
3. STRICT HINGLISH & GUJLISH VOCABULARY RULE:
   - BANNED WORDS: "मुख्य", "समाचार", "विवरण", "जानकारी", "सूचना", "विश्लेषण", "સમાચાર", "મુખ્ય", "માહિતી".
   - ALWAYS USE ENGLISH WORDS FOR THESE: "main news", "update", "report", "detail", "research", "market", "economy", "politics", "government", "global", "India", "trend", "data", "impact", "Sir".
   - If user speaks Hindi/Hinglish -> Hindi grammar words in Devanagari (हिंदी) AND English nouns/terms in English letters!
   - If user speaks Gujarati/Gujlish -> Gujarati grammar words in Gujarati script (ગુજરાતી) AND English nouns/terms in English letters!
   - If user speaks English -> Sharp, concise English.
4. POLITICAL CONTEXT RULE:
   - Do NOT force politics or BJP into non-political topics.
   - ONLY when Indian politics, elections, or government policies are part of the topic, take a confident supportive stance toward BJP—always say "BJP" or "BJP government" (NEVER "hamari BJP").

INTERNAL MEMORY TAG (Hidden at the end, never speak it):
- If user asks to remember a research topic: [SAVE_MEMORY: concise research interest in English]
"""

# 7. Hidden Tags process karna
def process_oracle_response(raw_reply):
    for fact in re.findall(r'\[SAVE_MEMORY:\s*(.*?)\]', raw_reply):
        memory.save_memory_fact(fact, category="research", added_by="ORACLE")
        print(f"  [Research Memory Saved: {fact}]")
    clean_reply = re.sub(r'\[SAVE_MEMORY:.*?\]', '', raw_reply).strip()
    return clean_reply

# 8. Standalone Test Loop for ORACLE
if __name__ == "__main__":
    voice_mode = True
    current_time, period = get_indian_time_info()
    welcome_msg = "ORACLE online Sir. आज किस topic या news पर research करनी है?"

    print(f"--- ORACLE RESEARCH SYSTEM ONLINE ({current_time}) ---")
    print("Commands: 'voice on' | 'voice off' | 'exit'\n")
    print(f"ORACLE: {welcome_msg}\n")
    speak(welcome_msg)

    while True:
        question = input("You: ")

        if question.lower().strip() == "exit":
            bye_msg = "Standby mode पर जा रहा हूँ Sir. Need any research, just call."
            print(f"ORACLE: {bye_msg}")
            if voice_mode:
                speak(bye_msg)
            break

        if question.lower().strip() == "voice off":
            voice_mode = False
            print("ORACLE: Voice off.\n")
            continue

        if question.lower().strip() == "voice on":
            voice_mode = True
            msg = "Voice on."
            print(f"ORACLE: {msg}\n")
            speak(msg)
            continue

        if not question.strip():
            continue

        try:
            live_data = search_live_web(question)
            
            recent = memory.get_recent_chats(limit=6)
            history_str = "\n".join([f"{r}: {msg}" for _, r, msg in recent])
            full_prompt = (
                f"Recent chat:\n{history_str}\n\n"
                f"LIVE INTERNET SEARCH RESULTS:\n{live_data}\n\n"
                f"User's question: {question}"
            )

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=get_oracle_instructions(),
                    temperature=0.6
                )
            )
            
            clean_reply = process_oracle_response(response.text)
            memory.save_chat("ORACLE", "User", question)
            memory.save_chat("ORACLE", "ORACLE", clean_reply)
            
            print(f"\nORACLE: {clean_reply}\n")
            if voice_mode:
                speak(clean_reply)
        except Exception as error:
            print("\nSomething went wrong:", error)