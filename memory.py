import sqlite3
from datetime import datetime
import pytz

DB_FILE = "ved_ai_memory.db"

def get_ist_timestamp():
    ist = pytz.timezone('Asia/Kolkata')
    return datetime.now(ist).strftime("%Y-%m-%d %I:%M %p IST")

def get_ist_date():
    ist = pytz.timezone('Asia/Kolkata')
    return datetime.now(ist).strftime("%Y-%m-%d")

# 1. Database aur Tables banana
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Chat History table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assistant_name TEXT,
            role TEXT,
            message TEXT,
            timestamp TEXT
        )
    """)
    
    # Shared Personal Memory (Facts, Preferences, Health, Injuries)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shared_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT,
            fact TEXT UNIQUE,
            added_by TEXT,
            timestamp TEXT
        )
    """)
    
    # Tasks & Schedule table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_text TEXT,
            due_info TEXT,
            status TEXT DEFAULT 'pending',
            timestamp TEXT
        )
    """)

    # Workout History table (ATHENA ke liye)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workout_date TEXT,
            routine_summary TEXT,
            duration_mins TEXT,
            notes TEXT,
            timestamp TEXT
        )
    """)
    
    conn.commit()
    conn.close()

# 2. Chat message save karna
def save_chat(assistant_name, role, message):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO chat_history (assistant_name, role, message, timestamp) VALUES (?, ?, ?, ?)",
        (assistant_name, role, message, get_ist_timestamp())
    )
    conn.commit()
    conn.close()

# 3. Pichhli baatein nikalna
def get_recent_chats(limit=10):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT assistant_name, role, message FROM chat_history ORDER BY id DESC LIMIT ?",
        (limit,)
    )
    rows = cursor.fetchall()
    conn.close()
    return list(reversed(rows))

# 4. Important personal fact / memory save karna
def save_memory_fact(fact, category="general", added_by="JARVIS"):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT OR IGNORE INTO shared_memory (category, fact, added_by, timestamp) VALUES (?, ?, ?, ?)",
            (category, fact.strip(), added_by, get_ist_timestamp())
        )
        conn.commit()
    finally:
        conn.close()

# 5. Saari saved memories nikalna
def get_all_memories():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT category, fact FROM shared_memory ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return rows

# 6. Task add karna
def add_task(task_text, due_info="Today"):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO tasks (task_text, due_info, timestamp) VALUES (?, ?, ?)",
        (task_text.strip(), due_info, get_ist_timestamp())
    )
    conn.commit()
    conn.close()

# 7. Pending tasks dikhana
def get_pending_tasks():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, task_text, due_info FROM tasks WHERE status = 'pending'")
    rows = cursor.fetchall()
    conn.close()
    return rows

# 8. Workout log save karna (ATHENA)
def log_workout(routine_summary, duration_mins="Unspecified", notes=""):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO workouts (workout_date, routine_summary, duration_mins, notes, timestamp) VALUES (?, ?, ?, ?, ?)",
        (get_ist_date(), routine_summary.strip(), duration_mins.strip(), notes.strip(), get_ist_timestamp())
    )
    conn.commit()
    conn.close()

# 9. Pichhle workouts dekhna
def get_recent_workouts(limit=7):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT workout_date, routine_summary, duration_mins, notes FROM workouts ORDER BY id DESC LIMIT ?",
        (limit,)
    )
    rows = cursor.fetchall()
    conn.close()
    return rows