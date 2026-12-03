import os
import re
import json
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Teeno assistants aur shared memory import karo
import memory
import jarvis
import athena
import oracle

# 1. API Key aur Database initialize karo
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("Error: API key not found in .env file.")
    exit()

client = genai.Client(api_key=api_key)
memory.init_db()

# 2. Check karna ki user ne sirf naam pukara hai kya (Wake-word / Name-call check)
def check_only_name_call(text):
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

# 3. Smart Team Router (Sirf wahi agent bolega jisse baat ki ja rahi hai!)
def route_to_agents(user_msg, last_active_agent="JARVIS"):
    lower_msg = user_msg.strip().lower()

    # RULE 1: Agar user ne sentence ke start mein kisi ek agent ka naam liya hai (e.g. "Jarvis, athena ko bolo...")
    # toh SIRF wahi agent bolega jisko directly address kiya gaya hai!
    if re.match(r'^(hey\s+|hi\s+|hello\s+)?jarvis\b', lower_msg):
        return ["JARVIS"]
    if re.match(r'^(hey\s+|hi\s+|hello\s+)?athena\b', lower_msg):
        return ["ATHENA"]
    if re.match(r'^(hey\s+|hi\s+|hello\s+)?oracle\b', lower_msg):
        return ["ORACLE"]

    # RULE 2: Smart AI Router jab start mein naam na liya gaya ho
    router_prompt = f"""
You are the strict speaker-router for 'VED AI' team:
- JARVIS: Personal manager, coordinator, schedule, tasks, reminders, general life chat.
- ATHENA: Fitness coach, home workouts, exercise form, recovery, nutrition.
- ORACLE: Researcher, live news analyst, current trends, facts, politics.

Last active agent talking to user: {last_active_agent}
User message: "{user_msg}"

CRITICAL ROUTING RULES:
1. Who is the user directly talking to right now?
   - If the user is asking JARVIS to pass a message to Athena/Oracle (e.g. "jarvis athena ko bolo..."), ONLY ["JARVIS"] should reply! Athena and Oracle MUST stay silent until spoken to directly.
   - If the user talks to ATHENA or asks about workout/exercises (e.g. "workout ready hai?", "biceps", "done") -> ["ATHENA"].
   - If the user talks to ORACLE or asks about news, research, or facts -> ["ORACLE"].
   - If the user says short follow-ups ("done", "ho gaya", "next", "detail batao") -> stick to Last active agent: ["{last_active_agent}"].
2. Default to ONLY ONE agent in the list. Only return 2 agents if the user explicitly says "sab milkar batao" or "team discuss karo".

Return ONLY a valid JSON list with the single speaker name, e.g. ["JARVIS"]. No extra text.
"""
    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=router_prompt,
            config=types.GenerateContentConfig(temperature=0.1)
        )
        raw = res.text.strip()
        match = re.search(r'\[.*?\]', raw)
        if match:
            agents = json.loads(match.group(0))
            valid = [a.upper() for a in agents if a.upper() in ["JARVIS", "ATHENA", "ORACLE"]]
            if valid:
                return valid
    except Exception:
        pass

    return [last_active_agent]

# 4. Individual Agent se Response generate karwana
def ask_agent(agent_name, user_msg, team_context=""):
    recent = memory.get_recent_chats(limit=8)
    history_str = "\n".join([f"{asst} ({r}): {msg}" for asst, r, msg in recent])
    
    extra_note = f"\nTEAMMATE ALREADY SAID:\n{team_context}\n(Build briefly on what your teammate said without repeating it!)" if team_context else ""

    if agent_name == "JARVIS":
        # JARVIS ko team delegation rule bhi dena taaki woh Athena/Oracle ke liye note save kar sake
        delegation_note = """
TEAM COORDINATION RULE:
- If the user tells you to inform ATHENA or ORACLE to prepare something for later (e.g., "Athena ko bolo back workout ready rakhe"), simply acknowledge politely in 1 short sentence (e.g., "जी Sir, मैंने Athena को आपका back workout ready रखने बोल दिया है।") AND include [SAVE_MEMORY: User wants back home workout prepared today] at the end so Athena sees it when called! Do NOT act like Athena or Oracle yourself.
"""
        prompt = f"Recent team chat:\n{history_str}{extra_note}\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=jarvis.get_jarvis_instructions() + delegation_note,
                temperature=0.7
            )
        )
        return jarvis.process_response_and_memory(res.text)

    elif agent_name == "ATHENA":
        prompt = f"Recent team chat:\n{history_str}{extra_note}\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=athena.get_athena_instructions(),
                temperature=0.7
            )
        )
        return athena.process_athena_response(res.text)

    elif agent_name == "ORACLE":
        live_data = oracle.search_live_web(user_msg)
        prompt = f"Recent team chat:\n{history_str}{extra_note}\n\nLIVE INTERNET DATA:\n{live_data}\n\nUser: {user_msg}"
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=oracle.get_oracle_instructions(),
                temperature=0.6
            )
        )
        return oracle.process_oracle_response(res.text)

# 5. Agent ke hisaab se uski apni Voice bajana
def agent_speak(agent_name, text):
    if agent_name == "JARVIS":
        jarvis.speak(text)
    elif agent_name == "ATHENA":
        athena.speak(text)
    elif agent_name == "ORACLE":
        oracle.speak(text)

# 6. Main Group Team Loop
if __name__ == "__main__":
    voice_mode = True
    last_active_agent = "JARVIS"
    current_time, period = jarvis.get_indian_time_info()

    print("==========================================================")
    print(f"   VED AI TEAM COMMAND CENTER ONLINE ({current_time})")
    print("   Active Agents: JARVIS | ATHENA | ORACLE")
    print("   Commands: 'memories' | 'tasks' | 'workouts' | 'voice on/off' | 'exit'")
    print("==========================================================\n")

    welcome = "VED AI team online Sir. बताइए, किससे बात करनी है?"
    print(f"JARVIS: {welcome}\n")
    jarvis.speak(welcome)

    while True:
        user_input = input("You: ")
        cmd = user_input.lower().strip()

        if not cmd:
            continue

        if cmd == "exit":
            bye = "ठीक है Sir, VED AI team standby पर जा रही है!"
            print(f"\nJARVIS: {bye}")
            if voice_mode:
                jarvis.speak(bye)
            break

        if cmd == "voice off":
            voice_mode = False
            print("SYSTEM: Voice mode disabled.\n")
            continue

        if cmd == "voice on":
            voice_mode = True
            print("SYSTEM: Voice mode enabled.\n")
            jarvis.speak("Voice mode on Sir.")
            continue

        if cmd == "memories":
            print("\n--- SHARED MEMORIES ---")
            for c, f in memory.get_all_memories():
                print(f"• [{c}] {f}")
            print("-----------------------\n")
            continue

        if cmd == "tasks":
            print("\n--- PENDING TASKS ---")
            for tid, t, due in memory.get_pending_tasks():
                print(f"• {t} ({due})")
            print("---------------------\n")
            continue

        if cmd == "workouts":
            print("\n--- RECENT WORKOUTS ---")
            for d, s, dur, n in memory.get_recent_workouts():
                print(f"• [{d}] {s} ({dur}) - {n}")
            print("-----------------------\n")
            continue

        # CHECK 1: Kya user ne sirf kisi agent ka naam pukara hai?
        called_agent = check_only_name_call(user_input)
        if called_agent:
            last_active_agent = called_agent
            if called_agent == "JARVIS":
                quick_reply = "जी Sir, बोलिए?"
            elif called_agent == "ATHENA":
                quick_reply = "जी Sir, बोलिए?"
            else:
                quick_reply = "Yes Sir, बोलिए?"

            memory.save_chat(called_agent, "User", user_input)
            memory.save_chat(called_agent, called_agent, quick_reply)
            print(f"\n{called_agent}: {quick_reply}\n")
            if voice_mode:
                agent_speak(called_agent, quick_reply)
            continue

        # CHECK 2: Normal conversation / delegation / direct agent question
        try:
            selected_agents = route_to_agents(user_input, last_active_agent)
            memory.save_chat("TEAM", "User", user_input)
            
            team_context = ""
            for agent in selected_agents:
                reply = ask_agent(agent, user_input, team_context)
                memory.save_chat(agent, agent, reply)
                print(f"\n{agent}: {reply}")
                if voice_mode:
                    agent_speak(agent, reply)
                team_context += f"{agent}: {reply}\n"
                last_active_agent = agent
            print()
        except Exception as e:
            print(f"\nSomething went wrong: {e}\n")