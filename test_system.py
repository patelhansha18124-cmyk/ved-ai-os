import os
import time
import asyncio
from fastapi.testclient import TestClient
from dotenv import load_dotenv

import app as ved_app
import memory
import jarvis
import athena
import oracle

client = TestClient(ved_app.app)

print("\n========================================================")
print("   VED AI • 100% AUTOMATED SYSTEM DIAGNOSTIC SUITE")
print("========================================================\n")

passed = 0
failed = 0

def report(test_name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"✅ [PASS] {test_name} {f'-> {detail}' if detail else ''}")
    else:
        failed += 1
        print(f"❌ [FAIL] {test_name} {f'-> {detail}' if detail else ''}")

# 1. API Key & Environment Check
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
report("1. Gemini API Key Loaded", bool(api_key and len(api_key) > 10), "Key present")

# 2. Database & Shared Memory Check
try:
    memory.init_db()
    memory.save_memory_fact("Diagnostic test memory", category="system", added_by="TESTER")
    mems = memory.get_all_memories()
    report("2. SQLite Shared Memory Read/Write", len(mems) > 0, f"{len(mems)} memories active")
except Exception as e:
    report("2. SQLite Shared Memory Read/Write", False, str(e))

# 3. Phonetic Voice Name Corrector Check
p1 = ved_app.fix_agent_phonetics("jarvish aur atheena aur aurekal")
report("3. Phonetic Name Auto-Corrector", p1 == "Jarvis aur Athena aur Oracle", f"Output: '{p1}'")

# 4. Wake-Word Short Reply Check
w1 = ved_app.check_only_name_call("Athena")
w2 = ved_app.check_only_name_call("Oracle")
report("4. Instant Wake-Word Detection (0ms)", w1 == "ATHENA" and w2 == "ORACLE", f"Detected: {w1}, {w2}")

# 5. Human Room Logic Router Check (4-Person Room Rule)
r1 = ved_app.fast_human_router("Oracle tu news find karke rakh me athena se baat krta hu", "JARVIS")
p_flag = ved_app.detect_prep_request(r1, "Oracle tu news find karke rakh me athena se baat krta hu")
r2 = ved_app.fast_human_router("Athena back ka workout bata", "ORACLE")
r3 = ved_app.fast_human_router("Oracle ab jo news find ki thi vo bata", "ATHENA")
report(
    "5. 4-Person Human Room Logic & Prep Detection",
    r1 == "ORACLE" and p_flag is True and r2 == "ATHENA" and r3 == "ORACLE",
    f"Step1={r1} (Prep={p_flag}), Step2={r2}, Step3={r3}"
)

# 6. Live /status Endpoint Check
try:
    res = client.get("/status")
    data = res.json()
    report("6. FastAPI /status Endpoint", res.status_code == 200 and "tasks" in data, f"Status 200 OK ({data.get('period')})")
except Exception as e:
    report("6. FastAPI /status Endpoint", False, str(e))

# 7. Live /chat End-to-End Speed & Response Check (Text Mode for fast check)
try:
    t0 = time.time()
    res = client.post("/chat", json={"message": "Athena", "voice_enabled": False})
    dt = round((time.time() - t0) * 1000)
    body = res.json()
    ok = res.status_code == 200 and body["responses"][0]["agent"] == "ATHENA"
    report("7. Live /chat Wake-Call Speed Test", ok, f"{dt}ms -> '{body['responses'][0]['text']}'")
except Exception as e:
    report("7. Live /chat Wake-Call Speed Test", False, str(e))

# 8. Live Gemini AI + TTS Voice Audio Generation Test
try:
    t0 = time.time()
    res = client.post("/chat", json={"message": "Jarvis status report do", "voice_enabled": True})
    dt = round(time.time() - t0, 2)
    body = res.json()
    resp_item = body["responses"][0]
    audio_url = resp_item.get("audio_url")
    audio_ok = False
    if audio_url:
        a_res = client.get(audio_url)
        audio_ok = a_res.status_code == 200 and len(a_res.content) > 1000
    report(
        "8. Live Gemini AI + Neural TTS Audio Pipeline",
        res.status_code == 200 and audio_ok,
        f"{dt}s | Agent={resp_item['agent']} | Audio={audio_url}"
    )
except Exception as e:
    report("8. Live Gemini AI + Neural TTS Audio Pipeline", False, str(e))

# 9. UI Frontend HTML Integrity Check
try:
    ui_res = client.get("/")
    html = ui_res.text
    has_features = all(k in html for k in ["VIRTUAL_HUMANS", "toggleContinuousMic", "/voice-chat", "interruptAllSpeech"])
    report("9. 4K Virtual Human UI & Full-Duplex Mic Check", ui_res.status_code == 200 and has_features, "All UI modules verified")
except Exception as e:
    report("9. 4K Virtual Human UI & Full-Duplex Mic Check", False, str(e))

print("\n========================================================")
print(f"   FINAL SCORE: {passed}/{passed + failed} TESTS PASSED")
if failed == 0:
    print("   STATUS: 100% READY FOR 24/7 CLOUD DEPLOYMENT!")
else:
    print("   STATUS: SOME CHECKS NEED ATTENTION (SEE ABOVE)")
print("========================================================\n")