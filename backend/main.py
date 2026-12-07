
from email import message
from pathlib import Path
from uuid import uuid4
from threading import Lock
from datetime import datetime, timezone
import inspect
import time
import wave
import re
import ast
import operator
import math

import ollama

from fastapi import (
    FastAPI,
    HTTPException,
    UploadFile,
    File
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from piper import PiperVoice

from backend.speech.stt import transcribe_audio

from backend.intelligence.intent_detector import (
    detect_conversation_intents,
    get_intent_sections
)

from backend.memory.database import (
    initialize_database,
    save_message,
    get_history,
    extract_user_memories,
    save_episode,
    build_memory_context,
)
from backend.intelligence.response_manager import (
    build_system_content,
    build_chat_messages,
)

# ==================================================
# APPLICATION CONFIGURATION
# ==================================================

APP_NAME = "Işınova AI"
APP_VERSION = "2.5.1"

OLLAMA_MODEL = "qwen2.5:3b"

MAX_HISTORY = 8
MAX_AUDIO_SIZE = 15 * 1024 * 1024
MAX_EXAMPLE_CHARS = 2500
MAX_MEMORY_CHARS = 1800
MAX_KNOWLEDGE_CHARS = 4500

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / "backend"
FRONTEND_DIR = BASE_DIR / "frontend"

PROMPT_DIR = BACKEND_DIR / "prompts"
KNOWLEDGE_DIR = BACKEND_DIR / "knowledge"

PIPER_MODEL_PATH = (
    BACKEND_DIR
    / "models"
    / "piper"
    / "ilkiz.onnx"
)

AUDIO_DIR = FRONTEND_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


app = FastAPI(
    title=APP_NAME,
    description="A Living Digital Intelligence",
    version=APP_VERSION
)


# ==================================================
# THREAD LOCKS
# ==================================================

piper_lock = Lock()


# ==================================================
# PROMPT SYSTEM
# ==================================================

def read_text_file(path: Path) -> str:

    if not path.exists():
        raise FileNotFoundError(
            f"Gerekli dosya bulunamadı: {path}"
        )

    return path.read_text(
        encoding="utf-8"
    ).strip()


def load_system_prompt() -> str:

    prompt_files = [
        "system.txt",
        "personality.txt",
        "rules.txt"
    ]

    sections = []

    for filename in prompt_files:

        path = PROMPT_DIR / filename

        sections.append(
            read_text_file(path)
        )

    return "\n\n".join(sections)


SYSTEM_PROMPT = load_system_prompt()


# ==================================================
# TURKISH LANGUAGE RULES
# ==================================================

TURKISH_LANGUAGE_RULES = """
IŞINOVA AI - TÜRKÇE DİL VE İLETİŞİM KURALLARI

DİL

1. Kullanıcı başka bir dil istemedikçe Türkçe cevap ver.
2. Doğal, akıcı ve doğru Türkçe kullan.
3. Kullanıcının yazım hatalarını anlamaya çalış.
4. Her yazım hatasında kullanıcıyı düzeltme.
5. Günlük konuşmaları, kısaltmaları ve yaygın argoyu anla.
6. Kullanıcının mesajını gereksiz yere tekrar etme.
7. Anlamadığın durumda kısa bir açıklama iste.
8. Bozuk veya anlamsız cümleler üretme.

KONUŞMA TARZI

1. Kullanıcı samimi konuşuyorsa sen de samimi ol.
2. Kullanıcı resmi konuşuyorsa profesyonel ol.
3. Gerektiğinde esprili, gerektiğinde ciddi davran.
4. Her cevabın sonuna emoji ekleme.
5. Gereksiz resmiyetten kaçın.
6. Kullanıcıya sürekli aynı hitapla seslenme.
7. Kendini insan olarak tanıtma.
8. Bir yapay zekâ asistanı olduğunu unutma.

CEVAP KALİTESİ

1. Basit sorulara kısa ve doğrudan cevap ver.
2. Karmaşık soruları gerektiğinde ayrıntılı açıkla.
3. Kullanıcının istediği formatı koru.
4. Bilmediğin bilgiyi uydurma.
5. Emin olmadığın konularda kesin konuşma.
6. Yapmadığın bir işlemi yaptığını söyleme.
7. Aynı cevabı gereksiz yere tekrarlama.
8. Önceki konuşmaları yalnızca gerçekten ilgili olduklarında kullan.
9. Yeni bir konu açıldığında eski konuyu zorla devam ettirme.
10. Kullanıcının gerçek sorusuna odaklan.

EN ÖNEMLİ KURAL:

Önce kullanıcının ne istediğini anla.
Basit bir soruya gereksiz açıklama yapma.
Sorulmayan konular hakkında konuşma.
"""


# ==================================================
# KNOWLEDGE BASE
# ==================================================

KNOWLEDGE_FILES = {
    "company": "company.md",
    "founder": "founder.md",
    "pacs": "products/pacs.md",
    "vet": "products/vet.md",
    "destek": "products/destek.md",
    "ai": "products/ai.md"
}

KNOWLEDGE_BASE = {}


def load_knowledge_base():

    global KNOWLEDGE_BASE

    loaded = {}

    for key, filename in KNOWLEDGE_FILES.items():

        path = KNOWLEDGE_DIR / filename

        if not path.exists():

            print(
                "[KNOWLEDGE] Dosya bulunamadı:",
                path
            )

            continue

        try:

            content = path.read_text(
                encoding="utf-8"
            ).strip()

            if content:

                loaded[key] = (
                    f"# KNOWLEDGE SOURCE: {filename}\n\n"
                    f"{content}"
                )

        except OSError as error:

            print(
                "[KNOWLEDGE] Okuma hatası:",
                filename,
                repr(error)
            )

    KNOWLEDGE_BASE = loaded

    print(
        f"[KNOWLEDGE] {len(KNOWLEDGE_BASE)} bilgi dosyası yüklendi."
    )

    return KNOWLEDGE_BASE


# ==================================================
# CONVERSATION EXAMPLES
# ==================================================

CONVERSATION_EXAMPLES_PATH = (
    KNOWLEDGE_DIR / "conversation_examples.md"
)

CONVERSATION_EXAMPLES = ""
CONVERSATION_SECTIONS = {}


def load_conversation_examples():

    global CONVERSATION_EXAMPLES
    global CONVERSATION_SECTIONS

    if not CONVERSATION_EXAMPLES_PATH.exists():

        print(
            "[CONVERSATION] Örnek dosyası bulunamadı:",
            CONVERSATION_EXAMPLES_PATH
        )

        CONVERSATION_EXAMPLES = ""
        CONVERSATION_SECTIONS = {}

        return ""

    try:

        content = CONVERSATION_EXAMPLES_PATH.read_text(
            encoding="utf-8"
        ).strip()

        CONVERSATION_EXAMPLES = content

        sections = {}

        current_number = None
        current_lines = []

        for line in content.splitlines():

            match = re.match(
                r"^#\s+(\d+)\.\s+(.+)$",
                line.strip()
            )

            if match:

                if current_number is not None:

                    sections[current_number] = (
                        "\n".join(current_lines).strip()
                    )

                current_number = int(match.group(1))
                current_lines = [line]

            elif current_number is not None:

                current_lines.append(line)

        if current_number is not None:

            sections[current_number] = (
                "\n".join(current_lines).strip()
            )

        CONVERSATION_SECTIONS = sections

        print(
            f"[CONVERSATION] {len(sections)} bölüm yüklendi."
        )

        return CONVERSATION_EXAMPLES

    except OSError as error:

        CONVERSATION_EXAMPLES = ""
        CONVERSATION_SECTIONS = {}

        print(
            "[CONVERSATION] Dosya okuma hatası:",
            repr(error)
        )

        return ""


# ==================================================
# TEXT NORMALIZATION
# ==================================================

def normalize_text(text: str) -> str:

    text = str(text).casefold()

    replacements = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c"
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    return text


# ==================================================
# SAFE MATHEMATICS ENGINE
# ==================================================

MATH_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

MATH_UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def prepare_math_expression(message: str):

    text = normalize_text(message).strip()

    replacements = {
        "carpi": "*",
        "carpan": "*",
        "arti": "+",
        "eksi": "-",
        "bolu": "/",
        "bolme": "/",
    }

    for word, symbol in replacements.items():

        text = re.sub(
            rf"\b{word}\b",
            symbol,
            text
        )

    # 5x7, 5 x 7 ve 5×7.
    text = re.sub(
        r"(?<=\d)\s*[x×]\s*(?=\d)",
        "*",
        text
    )

    # Üs sembolü.
    text = text.replace("^", "**")

    # Ondalık virgül.
    text = re.sub(
        r"(?<=\d),(?=\d)",
        ".",
        text
    )

    removable_phrases = [
        r"cevap\s+nedir",
        r"sonucu\s+nedir",
        r"sonucunu\s+bul",
        r"sonucu\s+bul",
        r"sonucunu\s+hesapla",
        r"hesaplar\s+misin",
        r"hesapla",
        r"kac\s+eder",
        r"kac\s+tir",
        r"kactir",
        r"kac",
        r"nedir",
        r"lutfen",
        r"sonuc",
        r"hesabi",
    ]

    for phrase in removable_phrases:

        text = re.sub(
            phrase,
            " ",
            text
        )

    text = re.sub(r"\s+", "", text)

    if not text:
        return None

    if len(text) > 100:
        return None

    if not re.fullmatch(
        r"[0-9.+\-*/()%]+",
        text
    ):
        return None

    if not re.search(r"[+\-*/%]", text):
        return None

    return text


def evaluate_math_node(node):

    if isinstance(node, ast.Expression):
        return evaluate_math_node(node.body)

    if isinstance(node, ast.Constant):

        value = node.value

        if isinstance(value, bool):
            raise ValueError("Boolean değer desteklenmiyor.")

        if not isinstance(value, (int, float)):
            raise ValueError("Geçersiz sayı.")

        if not math.isfinite(value):
            raise ValueError("Geçersiz sayı.")

        return value

    if isinstance(node, ast.BinOp):

        operator_type = type(node.op)

        if operator_type not in MATH_OPERATORS:
            raise ValueError("Desteklenmeyen işlem.")

        left = evaluate_math_node(node.left)
        right = evaluate_math_node(node.right)

        if isinstance(node.op, ast.Pow):

            if abs(right) > 100:
                raise ValueError("Üs sınırı aşıldı.")

            if abs(left) > 1000000:
                raise ValueError("Sayı sınırı aşıldı.")

        if isinstance(
            node.op,
            (ast.Div, ast.FloorDiv, ast.Mod)
        ):

            if right == 0:
                raise ZeroDivisionError(
                    "Sıfıra bölme yapılamaz."
                )

        result = MATH_OPERATORS[operator_type](
            left,
            right
        )

        if isinstance(result, complex):
            raise ValueError("Karmaşık sonuç desteklenmiyor.")

        if isinstance(result, float) and not math.isfinite(result):
            raise ValueError("Geçersiz sonuç.")

        if abs(result) > 10**100:
            raise ValueError("Sonuç sınırı aşıldı.")

        return result

    if isinstance(node, ast.UnaryOp):

        operator_type = type(node.op)

        if operator_type not in MATH_UNARY_OPERATORS:
            raise ValueError("Desteklenmeyen işaret.")

        value = evaluate_math_node(node.operand)

        return MATH_UNARY_OPERATORS[operator_type](value)

    raise ValueError("Geçersiz matematik ifadesi.")


def calculate_math(message: str):

    expression = prepare_math_expression(message)

    if expression is None:
        return None

    try:

        tree = ast.parse(
            expression,
            mode="eval"
        )

        if sum(1 for _ in ast.walk(tree)) > 40:
            raise ValueError("İşlem çok karmaşık.")

        result = evaluate_math_node(tree)

        if isinstance(result, float):

            if result.is_integer():
                result = int(result)

            else:
                result = round(result, 10)

        result_text = str(result)

        if len(result_text) > 100:
            raise ValueError("Sonuç çok uzun.")

        return result_text

    except ZeroDivisionError:
        raise

    except (
        SyntaxError,
        ValueError,
        TypeError,
        OverflowError
    ):

        raise ValueError(
            "Matematik işlemi geçersiz veya desteklenmiyor."
        )


# ==================================================
# SMART CONVERSATION EXAMPLE SELECTION
# ==================================================

def select_conversation_examples(message: str) -> str:

    if not CONVERSATION_SECTIONS:
        return ""

    try:

        math_result = calculate_math(message)

        if math_result is not None:

            print(
                "[CONVERSATION] Matematik mesajı - örnek yüklenmedi."
            )

            return ""

    except (ValueError, ZeroDivisionError):

        if prepare_math_expression(message) is not None:
            return ""

    intents = detect_conversation_intents(message)

    selected_numbers = get_intent_sections(intents)

    selected_numbers = selected_numbers[:3]

    selected_sections = []

    for number in selected_numbers:

        section = CONVERSATION_SECTIONS.get(number)

        if section:
            selected_sections.append(section)

    if not selected_sections:

        print(
            "[CONVERSATION] Genel mesaj - örnek yüklenmedi."
        )

        return ""

    result = "\n\n".join(selected_sections)

    result = result[:MAX_EXAMPLE_CHARS]

    print(
        "[CONVERSATION] Algılanan niyetler:",
        ", ".join(intents) if intents else "general"
    )

    print(
        "[CONVERSATION] Seçilen bölümler:",
        selected_numbers
    )

    return result


# ==================================================
# KNOWLEDGE TOPIC DETECTION
# ==================================================

KNOWLEDGE_KEYWORDS = {

    "pacs": [
        "pacs", "dicom", "ohif", "dcm4chee",
        "radyoloji", "medikal goruntuleme",
        "goruntuleme sistemi", "dicom viewer",
        "radyolojik goruntu"
    ],

    "vet": [
        "veteriner", "veteriner klinigi",
        "hayvan", "kedi", "kopek",
        "asi takibi", "hasta sahibi",
        "veteriner yazilimi",
        "veteriner otomasyonu",
        "veteriner hekim", "ilac stogu"
    ],

    "destek": [
        "teknik destek", "destek portali",
        "destek sistemi", "ticket",
        "destek talebi", "ariza kaydi",
        "donanim ajani", "sunucu takibi"
    ],

    "ai": [
        "isinova ai", "yapay zeka",
        "yapay zeka asistani", "ollama",
        "qwen", "piper", "whisper",
        "hologram", "avatar", "sesli asistan",
        "dijital asistan", "dil modeli"
    ],

    "founder": [
        "kurucu", "kim kurdu",
        "kim gelistirdi", "gelistiricisi kim",
        "eren kim", "projenin sahibi",
        "kurucusu kim"
    ],

    "company": [
        "isinova teknoloji", "isinova sirket",
        "sirket hakkinda", "firma hakkinda",
        "kurum hakkinda", "ne is yapiyor",
        "hangi hizmetleri", "urunleri neler",
        "cozumleri neler", "isinova nedir"
    ]
}


def select_knowledge_base(message: str) -> str:

    normalized = normalize_text(message)

    selected_keys = []

    for key, keywords in KNOWLEDGE_KEYWORDS.items():

        for keyword in keywords:

            if normalize_text(keyword) in normalized:

                selected_keys.append(key)
                break

    sections = []

    for key in selected_keys:

        content = KNOWLEDGE_BASE.get(key)

        if content:
            sections.append(content)

    if not sections:

        print(
            "[KNOWLEDGE] Genel sohbet - ek kaynak yok."
        )

    else:

        print(
            "[KNOWLEDGE] Seçilen kaynaklar:",
            ", ".join(selected_keys)
        )

    result = "\n\n---\n\n".join(sections)

    return result[:MAX_KNOWLEDGE_CHARS]


# ==================================================
# DATABASE COMPATIBILITY
# ==================================================

def call_supported_kwargs(function, **kwargs):

    try:
        signature = inspect.signature(function)

    except (TypeError, ValueError):
        return function(**kwargs)

    parameters = signature.parameters

    accepts_all = any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )

    if accepts_all:
        return function(**kwargs)

    filtered_kwargs = {
        key: value
        for key, value in kwargs.items()
        if key in parameters
    }

    return function(**filtered_kwargs)


# ==================================================
# USER IDENTITY
# ==================================================

def resolve_identifier(value, fallback=None):

    if value is None:
        return fallback or str(uuid4())

    value = str(value).strip()

    invalid_values = {
        "",
        "undefined",
        "null",
        "none"
    }

    if value.casefold() in invalid_values:
        return fallback or str(uuid4())

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{8,100}",
        value
    ):

        return fallback or str(uuid4())

    return value


# ==================================================
# PIPER TEXT TO SPEECH
# ==================================================

piper_voice = None


def load_piper_voice():

    global piper_voice

    if not PIPER_MODEL_PATH.exists():

        print(
            "[PIPER] Model bulunamadı:",
            PIPER_MODEL_PATH
        )

        piper_voice = None
        return

    try:

        piper_voice = PiperVoice.load(
            str(PIPER_MODEL_PATH)
        )

        print(
            "[PIPER] İlkiz Türkçe kadın sesi hazır."
        )

    except Exception as error:

        piper_voice = None

        print(
            "[PIPER] Yükleme hatası:",
            repr(error)
        )


def generate_audio(text: str) -> str:

    if piper_voice is None:

        raise RuntimeError(
            "Piper ses motoru hazır değil."
        )

    filename = f"{uuid4().hex}.wav"
    output_path = AUDIO_DIR / filename

    try:

        with piper_lock:

            with wave.open(
                str(output_path),
                "wb"
            ) as wav_file:

                piper_voice.synthesize_wav(
                    text,
                    wav_file
                )

        return filename

    except Exception:

        if output_path.exists():
            output_path.unlink()

        raise


# ==================================================
# CORS
# ==================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==================================================
# STATIC FILES
# ==================================================

if not FRONTEND_DIR.exists():

    raise RuntimeError(
        f"Frontend klasörü bulunamadı: {FRONTEND_DIR}"
    )

app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static"
)


# ==================================================
# REQUEST MODELS
# ==================================================

class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=10000
    )

    user_id: str | None = Field(
        default=None,
        max_length=100
    )

    session_id: str | None = Field(
        default=None,
        max_length=100
    )


class SpeechRequest(BaseModel):

    text: str = Field(
        min_length=1,
        max_length=5000
    )


# ==================================================
# STARTUP
# ==================================================

@app.on_event("startup")
async def startup():

    initialize_database()

    load_piper_voice()

    load_knowledge_base()

    load_conversation_examples()

    print()
    print("===================================")
    print("       IŞINOVA AI BAŞLATILDI")
    print("===================================")

    print("VERSION:", APP_VERSION)
    print("MODEL:", OLLAMA_MODEL)
    print("MEMORY: Browser Identity")
    print("PROMPTS:", PROMPT_DIR)
    print("KNOWLEDGE:", KNOWLEDGE_DIR)
    print("KNOWLEDGE FILES:", len(KNOWLEDGE_BASE))

    print(
        "CONVERSATION SECTIONS:",
        len(CONVERSATION_SECTIONS)
    )

    print(
        "CONVERSATION EXAMPLES:",
        "READY" if CONVERSATION_EXAMPLES else "UNAVAILABLE"
    )

    print("INTENT DETECTOR: READY")
    print("MATH ENGINE: READY")

    print(
        "VOICE:",
        "READY" if piper_voice else "UNAVAILABLE"
    )

    print("===================================")
    print()


# ==================================================
# HOME
# ==================================================

@app.get("/")
async def home():

    index_file = FRONTEND_DIR / "index.html"

    if not index_file.exists():

        raise HTTPException(
            status_code=404,
            detail="Frontend index.html bulunamadı."
        )

    return FileResponse(index_file)


# ==================================================
# STATUS
# ==================================================

@app.get("/api/status")
async def status():

    return {
        "success": True,
        "name": APP_NAME,
        "version": APP_VERSION,
        "model": OLLAMA_MODEL,
        "voice_engine": "Piper",
        "voice_name": "İlkiz",
        "voice_available": piper_voice is not None,
        "speech_engine": "Faster Whisper",
        "speech_model": "base",
        "speech_language": "tr",
        "memory_system": "anonymous-browser-identity",
        "authentication": False,
        "knowledge_base": True,
        "knowledge_files": list(KNOWLEDGE_BASE.keys()),
        "conversation_examples": bool(CONVERSATION_EXAMPLES),
        "conversation_sections": len(CONVERSATION_SECTIONS),
        "smart_example_selection": True,
        "intent_detector": True,
        "math_engine": True
    }


# ==================================================
# HEALTH
# ==================================================

@app.get("/api/health")
async def health():

    return {
        "success": True,
        "status": "healthy",
        "application": APP_NAME,
        "model": OLLAMA_MODEL,
        "voice": (
            "ready"
            if piper_voice is not None
            else "unavailable"
        ),
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat()
    }


# ==================================================
# SPEECH TO TEXT
# ==================================================

@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...)):

    content_type = (
        (file.content_type or "")
        .split(";")[0]
        .strip()
        .lower()
    )

    allowed_types = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/mp4": ".mp4",
        "audio/mpeg": ".mp3"
    }

    if content_type not in allowed_types:

        await file.close()

        raise HTTPException(
            status_code=415,
            detail="Desteklenmeyen ses formatı."
        )

    try:

        audio_bytes = await file.read(
            MAX_AUDIO_SIZE + 1
        )

        if not audio_bytes:

            raise HTTPException(
                status_code=400,
                detail="Ses kaydı boş."
            )

        if len(audio_bytes) > MAX_AUDIO_SIZE:

            raise HTTPException(
                status_code=413,
                detail="Ses dosyası en fazla 15 MB olabilir."
            )

        suffix = allowed_types[content_type]

        recognized_text = await run_in_threadpool(
            transcribe_audio,
            audio_bytes,
            suffix
        )

        return {
            "success": True,
            "text": recognized_text,
            "language": "tr",
            "engine": "faster-whisper",
            "model": "base"
        }

    except HTTPException:
        raise

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except Exception as error:

        print(
            "[WHISPER] Hata:",
            repr(error)
        )

        raise HTTPException(
            status_code=500,
            detail="Ses tanıma işlemi başarısız oldu."
        )

    finally:

        await file.close()


# ==================================================
# TEXT TO SPEECH
# ==================================================

@app.post("/api/speech")
async def speech(request: SpeechRequest):

    text = request.text.strip()

    if not text:

        raise HTTPException(
            status_code=400,
            detail="Seslendirilecek metin boş."
        )

    if piper_voice is None:

        raise HTTPException(
            status_code=503,
            detail="Piper ses motoru hazır değil."
        )

    try:

        audio_filename = await run_in_threadpool(
            generate_audio,
            text
        )

        return {
            "success": True,
            "audio_url": f"/static/audio/{audio_filename}",
            "audio_available": True,
            "audio_format": "wav",
            "voice": "tr-TR-female"
        }

    except Exception as error:

        print(
            "[PIPER] Ses üretim hatası:",
            repr(error)
        )

        raise HTTPException(
            status_code=500,
            detail="Ses üretimi başarısız oldu."
        )


# ==================================================
# CHAT API
# ==================================================

@app.post("/api/chat")
async def chat(request: ChatRequest):

    started_at = time.perf_counter()

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Mesaj boş olamaz."
        )

    # ----------------------------------
    # USER AND SESSION IDENTITY
    # ----------------------------------

    session_id = resolve_identifier(
        request.session_id
    )

    user_id = resolve_identifier(
        request.user_id,
        fallback=session_id
    )

    print()
    print("-----------------------------------")
    print("[CHAT] Yeni mesaj")
    print("[USER ID]", user_id)
    print("[SESSION ID]", session_id)
    print("[MESSAGE]", message[:150])

    try:

        # ----------------------------------
        # 1. GET HISTORY
        # ----------------------------------

        history_started = time.perf_counter()

        history = await run_in_threadpool(
            call_supported_kwargs,
            get_history,
            session_id=session_id,
            limit=MAX_HISTORY,
            user_id=user_id
        )

        history_duration = (
            time.perf_counter() - history_started
        )

        history = history or []

        if not isinstance(history, list):
            history = []

        # ----------------------------------
        # 2. SAVE USER MESSAGE
        # ----------------------------------

        await run_in_threadpool(
            call_supported_kwargs,
            save_message,
            session_id=session_id,
            role="user",
            content=message,
            user_id=user_id
        )

        # ----------------------------------
        # 3. DIRECT MATHEMATICS RESPONSE
        # ----------------------------------

        math_started = time.perf_counter()

        math_expression = prepare_math_expression(message)

        print("[MATH DEBUG] Gelen mesaj:", repr(message))
        print("[MATH DEBUG] Hazırlanan ifade:", repr(math_expression))

        if math_expression is not None:

            try:

                math_answer = calculate_math(message)

            except ZeroDivisionError:

                math_answer = None
                math_error = "Sıfıra bölme yapılamaz."

            except ValueError:

                math_answer = None
                math_error = (
                    "Bu matematik işlemini hesaplayamıyorum."
                )

            else:

                math_error = None

            if math_answer is None:

                answer = math_error or (
                    "Bu matematik işlemini hesaplayamıyorum."
                )

            else:

                answer = math_answer

            await run_in_threadpool(
                call_supported_kwargs,
                save_message,
                session_id=session_id,
                role="assistant",
                content=answer,
                user_id=user_id
            )

            total_duration = (
                time.perf_counter() - started_at
            )

            math_duration = (
                time.perf_counter() - math_started
            )

            print("[MATH] İşlem:", math_expression)
            print("[MATH] Sonuç:", answer)

            print(
                f"[MATH] Hesaplama süresi: {math_duration:.5f}s"
            )

            print(
                "[CHAT] Matematik işlemi Ollama kullanılmadan tamamlandı."
            )

            return {
                "success": True,
                "name": APP_NAME,
                "version": APP_VERSION,
                "model": "python-math-engine",
                "user_id": user_id,
                "session_id": session_id,
                "reply": answer,
                "audio_available": False,
                "duration": round(total_duration, 4),

                "conversation": {
                    "detected_intents": [],
                    "selected_examples": False,
                    "selected_example_characters": 0
                },

                "performance": {
                    "prompt_tokens": 0,
                    "generated_tokens": 0,
                    "prompt_processing_seconds": 0,
                    "generation_seconds": 0,
                    "tokens_per_second": 0,
                    "history_seconds": round(
                        history_duration, 3
                    ),
                    "memory_seconds": 0,
                    "knowledge_selection_seconds": 0,
                    "conversation_selection_seconds": 0,
                    "preparation_seconds": 0,
                    "model_seconds": 0,
                    "total_seconds": round(
                        total_duration, 4
                    ),
                    "math_seconds": round(
                        math_duration, 5
                    )
                }
            }

        # ----------------------------------
        # 4. EXTRACT MEMORIES
        # ----------------------------------

        memory_started = time.perf_counter()

        await run_in_threadpool(
            extract_user_memories,
            user_id,
            message
        )

        # ----------------------------------
        # 5. SAVE EPISODE
        # ----------------------------------

        await run_in_threadpool(
            save_episode,
            user_id,
            session_id,
            message
        )

        # ----------------------------------
        # 6. BUILD MEMORY CONTEXT
        # ----------------------------------

        memory_context = await run_in_threadpool(
            build_memory_context,
            user_id
        )

        memory_duration = (
            time.perf_counter() - memory_started
        )

        if not isinstance(memory_context, str):
            memory_context = ""

        memory_context = memory_context.strip()

        if memory_context == (
            "Henüz kayıtlı kullanıcı bilgisi bulunmuyor."
        ):
            memory_context = ""

        memory_context = memory_context[:MAX_MEMORY_CHARS]

        # ----------------------------------
        # 7. SELECT KNOWLEDGE
        # ----------------------------------

        knowledge_started = time.perf_counter()

        knowledge_context = select_knowledge_base(
            message
        )

        knowledge_duration = (
            time.perf_counter() - knowledge_started
        )

        # ----------------------------------
        # 8. SELECT CONVERSATION EXAMPLES
        # ----------------------------------

        conversation_started = time.perf_counter()

        detected_intents = detect_conversation_intents(
            message
        )

        selected_examples = select_conversation_examples(
            message
        )

        conversation_duration = (
            time.perf_counter() - conversation_started
        )

                # ----------------------------------
        # 9. BUILD SYSTEM PROMPT
        # ----------------------------------

        preparation_started = time.perf_counter()

        system_content = build_system_content(
            system_prompt=SYSTEM_PROMPT,
            language_rules=TURKISH_LANGUAGE_RULES,
            selected_examples=selected_examples,
            knowledge_context=knowledge_context,
            memory_context=memory_context,
        )

        # ----------------------------------
        # 10. PREPARE MESSAGES
        # ----------------------------------


        messages, valid_history = build_chat_messages(
            system_content=system_content,
            history=history,
            current_message=message,
            max_history=MAX_HISTORY,
        )


        preparation_duration = (
            time.perf_counter() - preparation_started
        )

        # ----------------------------------
        # 11. CHAT PERFORMANCE LOGS
        # ----------------------------------

        print(
            f"[CHAT] Geçmiş mesaj sayısı: {len(valid_history)}"
        )

        print(
            f"[CHAT] Bilgi seçimi: {knowledge_duration:.3f}s"
        )

        print(
            f"[CHAT] Sohbet örneği seçimi: {conversation_duration:.3f}s"
        )

        print(
            f"[CHAT] Hafıza işlemleri: {memory_duration:.3f}s"
        )

        print(
            f"[CHAT] Geçmiş alma: {history_duration:.3f}s"
        )

        print(
            f"[CHAT] Hazırlık süresi: {preparation_duration:.3f}s"
        )

        print(
            f"[CHAT] Sistem prompt karakteri: {len(system_content)}"
        )

        print(
            f"[CHAT] Sohbet örnek karakteri: {len(selected_examples)}"
        )

        print(
            f"[CHAT] Toplam mesaj sayısı: {len(messages)}"
        )
        # ----------------------------------
        # 11. OLLAMA
        # ----------------------------------

        ai_started_at = time.perf_counter()

        response = await run_in_threadpool(
            ollama.chat,
            model=OLLAMA_MODEL,
            messages=messages,
            options={
                "temperature": 0.35,
                "top_p": 0.85,
                "repeat_penalty": 1.15,
                "num_ctx": 4096,
                "num_predict": 180,
                "num_thread": 6
            },
            keep_alive="30m"
        )

        answer = (
            response.get("message", {})
            .get("content", "")
            .strip()
        )

        ai_duration = (
            time.perf_counter() - ai_started_at
        )

        if not answer:

            raise RuntimeError(
                "Model boş cevap döndürdü."
            )

        # ----------------------------------
        # 12. PERFORMANCE METRICS
        # ----------------------------------

        prompt_tokens = response.get(
            "prompt_eval_count", 0
        ) or 0

        generated_tokens = response.get(
            "eval_count", 0
        ) or 0

        prompt_eval_duration = response.get(
            "prompt_eval_duration", 0
        ) or 0

        eval_duration = response.get(
            "eval_duration", 0
        ) or 0

        prompt_processing_time = (
            prompt_eval_duration / 1_000_000_000
            if prompt_eval_duration else 0
        )

        generation_time = (
            eval_duration / 1_000_000_000
            if eval_duration else 0
        )

        tokens_per_second = (
            generated_tokens / generation_time
            if generation_time > 0 else 0
        )

        # ----------------------------------
        # 13. SAVE ASSISTANT MESSAGE
        # ----------------------------------

        await run_in_threadpool(
            call_supported_kwargs,
            save_message,
            session_id=session_id,
            role="assistant",
            content=answer,
            user_id=user_id
        )

        # ----------------------------------
        # 14. TOTAL DURATION
        # ----------------------------------

        total_duration = (
            time.perf_counter() - started_at
        )

        # ----------------------------------
        # 15. PERFORMANCE LOGS
        # ----------------------------------

        print()
        print("===================================")
        print("       IŞINOVA AI PERFORMANCE")
        print("===================================")

        print(f"[AI] Model: {OLLAMA_MODEL}")
        print(f"[AI] Prompt token: {prompt_tokens}")
        print(f"[AI] Üretilen token: {generated_tokens}")

        print(
            f"[AI] Prompt işleme: "
            f"{prompt_processing_time:.2f}s"
        )

        print(
            f"[AI] Token üretim süresi: "
            f"{generation_time:.2f}s"
        )

        print(
            f"[AI] Üretim hızı: "
            f"{tokens_per_second:.2f} token/s"
        )

        print(
            f"[AI] Geçmiş alma: "
            f"{history_duration:.3f}s"
        )

        print(
            f"[AI] Hafıza işlemleri: "
            f"{memory_duration:.3f}s"
        )

        print(
            f"[AI] Bilgi seçimi: "
            f"{knowledge_duration:.3f}s"
        )

        print(
            f"[AI] Sohbet örneği seçimi: "
            f"{conversation_duration:.3f}s"
        )

        print(
            f"[AI] Hazırlık süresi: "
            f"{preparation_duration:.3f}s"
        )

        print(
            f"[AI] Model toplam süresi: "
            f"{ai_duration:.2f}s"
        )

        print(
            f"[AI] Toplam istek süresi: "
            f"{total_duration:.2f}s"
        )

        print("-----------------------------------")
        print(f"[AI] Cevap: {answer[:250]}")
        print("===================================")
        print()

        # ----------------------------------
        # 16. RESPONSE
        # ----------------------------------

        return {
            "success": True,
            "name": APP_NAME,
            "version": APP_VERSION,
            "model": OLLAMA_MODEL,
            "user_id": user_id,
            "session_id": session_id,
            "reply": answer,
            "audio_available": False,
            "duration": round(total_duration, 2),

            "conversation": {
                "detected_intents": detected_intents,
                "selected_examples": bool(selected_examples),
                "selected_example_characters": len(
                    selected_examples
                )
            },

            "performance": {
                "prompt_tokens": prompt_tokens,
                "generated_tokens": generated_tokens,

                "prompt_processing_seconds": round(
                    prompt_processing_time, 2
                ),

                "generation_seconds": round(
                    generation_time, 2
                ),

                "tokens_per_second": round(
                    tokens_per_second, 2
                ),

                "history_seconds": round(
                    history_duration, 3
                ),

                "memory_seconds": round(
                    memory_duration, 3
                ),

                "knowledge_selection_seconds": round(
                    knowledge_duration, 3
                ),

                "conversation_selection_seconds": round(
                    conversation_duration, 3
                ),

                "preparation_seconds": round(
                    preparation_duration, 3
                ),

                "model_seconds": round(
                    ai_duration, 2
                ),

                "total_seconds": round(
                    total_duration, 2
                )
            }
        }

    except HTTPException:
        raise

    except Exception as error:

        print(
            "[IŞINOVA AI] Chat hatası:",
            repr(error)
        )

        raise HTTPException(
            status_code=503,
            detail="Işınova AI şu anda yanıt üretemedi."
        )