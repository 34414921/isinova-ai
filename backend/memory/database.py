
import sqlite3
import re
import hashlib
from pathlib import Path

# ==========================================
# IŞINOVA AI - MEMORY DATABASE
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "isinova_memory.db"


# ==========================================
# TURKISH TEXT HELPERS
# ==========================================

def turkish_lower(text):
    return str(text).replace("I", "ı").replace("İ", "i").lower()


def turkish_upper(text):
    return str(text).replace("i", "İ").replace("ı", "I").upper()


def turkish_capitalize(text):
    text = turkish_lower(text.strip())
    if not text:
        return text
    return turkish_upper(text[0]) + text[1:]


# ==========================================
# DATABASE
# ==========================================

def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversations_session
            ON conversations(session_id, id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                memory_key TEXT NOT NULL,
                memory_value TEXT NOT NULL,
                memory_type TEXT DEFAULT 'profile',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, memory_key)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_memories
            ON user_memories(user_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS memory_episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_episodes
            ON memory_episodes(user_id, id)
        """)

        connection.commit()


# ==========================================
# CONVERSATION HISTORY
# ==========================================

def save_message(session_id, role, content):
    if not session_id or not content:
        return

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO conversations (
                session_id, role, content
            )
            VALUES (?, ?, ?)
        """, (
            session_id,
            role,
            str(content).strip()
        ))



def get_history(session_id, limit=20, user_id=None):

    conn = get_connection()

    try:
        cursor = conn.cursor()

        if user_id is not None:
            cursor.execute(
                """
                SELECT role, content
                FROM conversations
                WHERE session_id = ?
                  AND user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, user_id, limit)
            )
        else:
            cursor.execute(
                """
                SELECT role, content
                FROM conversations
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit)
            )

        rows = cursor.fetchall()

        rows.reverse()

        return [
            {
                "role": row[0],
                "content": row[1]
            }
            for row in rows
        ]

    finally:
        conn.close()



# ==========================================
# USER MEMORY STORAGE
# ==========================================

def save_user_memory(
    user_id,
    key,
    value,
    memory_type="profile"
):
    if not user_id or not key or value is None:
        return

    key = str(key).strip()
    value = str(value).strip()

    if not key or not value:
        return

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO user_memories (
                user_id,
                memory_key,
                memory_value,
                memory_type
            )
            VALUES (?, ?, ?, ?)

            ON CONFLICT(user_id, memory_key)
            DO UPDATE SET
                memory_value = excluded.memory_value,
                memory_type = excluded.memory_type,
                updated_at = CURRENT_TIMESTAMP
        """, (
            user_id,
            key,
            value,
            memory_type
        ))


def get_user_memories(user_id):
    if not user_id:
        return []

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT memory_key, memory_value, memory_type
            FROM user_memories
            WHERE user_id = ?
            ORDER BY updated_at DESC
        """, (user_id,)).fetchall()

    return [
        {
            "key": row["memory_key"],
            "value": row["memory_value"],
            "type": row["memory_type"]
        }
        for row in rows
    ]


# ==========================================
# NAME EXTRACTION
# ==========================================

def extract_name(text):
    if not text:
        return None

    text = str(text).strip()

    patterns = [
        r"\bbenim\s+adım\s*[:,-]?\s*([A-Za-zÇĞİÖŞÜçğıöşü]+)",
        r"\badım\s*[:,-]?\s*([A-Za-zÇĞİÖŞÜçğıöşü]+)",
        r"\bben\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)"
    ]

    invalid_names = {
        "bugün", "şimdi", "buradayım", "iyiyim",
        "hazırım", "mutluyum", "yazılım", "web",
        "frontend", "backend", "developer",
        "geliştirici", "öğrenci", "doktor",
        "mühendis", "öğretmen", "de", "değil",
        "sadece", "aslında", "bunu", "şunu",
        "bir", "çok", "nasılsın", "sana"
    }

    for pattern in patterns:
        match = re.search(
            pattern,
            text,
            re.IGNORECASE
        )

        if not match:
            continue

        name = match.group(1).strip()
        normalized_name = turkish_lower(name)

        if len(name) < 2:
            continue

        if normalized_name in invalid_names:
            continue

        return turkish_capitalize(name)

    return None


# ==========================================
# PROFESSION EXTRACTION
# ==========================================

def extract_profession(text):
    if not text:
        return None

    normalized = turkish_lower(text)

    patterns = [
        (
            r"\b(?:yazılım\s+uzman\w*|yazılım\s+uzmanı)\b",
            "Yazılım uzmanı"
        ),
        (
            r"\b(?:yazılım\s+mühendis\w*)\b",
            "Yazılım mühendisi"
        ),
        (
            r"\b(?:yazılım\s+geliştir\w*|yazılımcı\w*)\b",
            "Yazılım geliştiricisi"
        ),
        (
            r"\b(?:web\s+geliştir\w*|web\s+developer)\b",
            "Web geliştiricisi"
        ),
        (
            r"\b(?:frontend\s+geliştir\w*|front[\s-]?end\s+developer)\b",
            "Frontend geliştiricisi"
        ),
        (
            r"\b(?:backend\s+geliştir\w*|back[\s-]?end\s+developer)\b",
            "Backend geliştiricisi"
        ),
        (
            r"\b(?:full[\s-]?stack\s+geliştir\w*|full[\s-]?stack\s+developer)\b",
            "Full Stack geliştiricisi"
        ),
        (
            r"\b(?:öğrenci\w*)\b",
            "Öğrenci"
        ),
        (
            r"\b(?:doktor\w*|hekim\w*)\b",
            "Doktor"
        ),
        (
            r"\b(?:mühendis\w*)\b",
            "Mühendis"
        ),
        (
            r"\b(?:öğretmen\w*)\b",
            "Öğretmen"
        )
    ]

    for pattern, profession in patterns:
        if re.search(pattern, normalized):
            return profession

    return None


# ==========================================
# MEMORY EXTRACTION
# ==========================================

def extract_user_memories(user_id, message):
    if not user_id or not message:
        return

    text = str(message).strip()

    if not text:
        return

    # İSİM
    name = extract_name(text)

    if name:
        save_user_memory(
            user_id,
            "name",
            name
        )

        print(f"[MEMORY] İsim kaydedildi: {name}")

    # MESLEK
    profession = extract_profession(text)

    if profession:
        save_user_memory(
            user_id,
            "profession",
            profession
        )

        print(
            f"[MEMORY] Meslek kaydedildi: {profession}"
        )

    # TERCİHLER
    preference_match = re.search(
        r"(?:tercih ediyorum|tercihim|seviyorum|"
        r"hoşlanıyorum|istemiyorum)\s+(.{3,120})",
        text,
        re.IGNORECASE
    )

    if preference_match:
        preference = preference_match.group(0).strip()

        preference_hash = hashlib.sha256(
            turkish_lower(preference).encode("utf-8")
        ).hexdigest()[:16]

        save_user_memory(
            user_id,
            "preference_" + preference_hash,
            preference,
            "preference"
        )

        print("[MEMORY] Tercih kaydedildi.")


# ==========================================
# EPISODIC MEMORY
# ==========================================

def save_episode(user_id, session_id, content):
    if not user_id or not session_id or not content:
        return

    keywords = [
        "proje",
        "çalışıyorum",
        "geliştiriyorum",
        "planlıyorum",
        "başladım",
        "tamamladım",
        "kuruyorum",
        "tasarlıyorum",
        "hedefim",
        "oluşturuyorum",
        "yazıyorum"
    ]

    normalized = turkish_lower(content)

    if not any(keyword in normalized for keyword in keywords):
        return

    with get_connection() as connection:
        existing = connection.execute("""
            SELECT id
            FROM memory_episodes
            WHERE user_id = ?
            AND content = ?
            LIMIT 1
        """, (
            user_id,
            content
        )).fetchone()

        if existing:
            return

        connection.execute("""
            INSERT INTO memory_episodes (
                user_id, session_id, content
            )
            VALUES (?, ?, ?)
        """, (
            user_id,
            session_id,
            content
        ))


def get_episodes(user_id, limit=5):
    if not user_id:
        return []

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT content, created_at
            FROM memory_episodes
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (
            user_id,
            limit
        )).fetchall()

    return [
        {
            "content": row["content"],
            "created_at": row["created_at"]
        }
        for row in reversed(rows)
    ]


# ==========================================
# MEMORY CONTEXT
# ==========================================

def build_memory_context(user_id):
    memories = get_user_memories(user_id)
    episodes = get_episodes(user_id)

    sections = []

    if memories:
        profile_lines = [
            f"- {item['key']}: {item['value']}"
            for item in memories
        ]

        sections.append(
            "KULLANICI PROFİLİ:\n"
            + "\n".join(profile_lines)
        )

    if episodes:
        episode_lines = [
            f"- {item['content']}"
            for item in episodes
        ]

        sections.append(
            "ÖNCEKİ PROJELER VE OLAYLAR:\n"
            + "\n".join(episode_lines)
        )

    if not sections:
        return (
            "Bu kullanıcı için henüz kayıtlı profil bilgisi yok. "
            "Kişisel bilgileri tahmin etme."
        )

    return (
        "AŞAĞIDAKİ BİLGİLER BU KULLANICININ KAYITLI HAFIZASIDIR.\n"
        "Bu bilgiler konuşma geçmişindeki çelişkili ifadelerden "
        "daha önceliklidir.\n"
        "Kullanıcı adını veya mesleğini sorarsa kayıtlı profil "
        "bilgilerini esas al.\n\n"
        + "\n\n".join(sections)
    )


# ==========================================
# DEBUG
# ==========================================

def debug_user_memories(user_id):
    memories = get_user_memories(user_id)

    print("\n========== IŞINOVA AI HAFIZA ==========")

    if not memories:
        print("Kayıtlı hafıza bulunamadı.")

    for memory in memories:
        print(
            f"{memory['key']} = {memory['value']} "
            f"({memory['type']})"
        )

    print("=======================================\n")
