from faster_whisper import WhisperModel

from threading import Lock
from pathlib import Path
import tempfile
import os
import re


# ==========================================
# IŞINOVA AI - ADVANCED SPEECH TO TEXT
# ==========================================

MODEL_SIZE = "base"

DEVICE = "cpu"
COMPUTE_TYPE = "int8"

LANGUAGE = "tr"

BEAM_SIZE = 5
BEST_OF = 5

VAD_FILTER = True

NO_SPEECH_THRESHOLD = 0.6
LOG_PROB_THRESHOLD = -1.0
COMPRESSION_RATIO_THRESHOLD = 2.4

INITIAL_PROMPT = (
    "Türkçe konuşma. "
    "Işınova Teknoloji, yazılım, bilgisayar, "
    "veterinerlik, PACS, DICOM ve teknik terimler."
)

whisper_model = None

model_lock = Lock()
transcription_lock = Lock()


# ==========================================
# MODEL YÜKLEME
# ==========================================

def load_whisper():

    global whisper_model

    if whisper_model is not None:
        return whisper_model

    with model_lock:

        if whisper_model is not None:
            return whisper_model

        print("[STT] Whisper modeli yükleniyor...")

        whisper_model = WhisperModel(
            MODEL_SIZE,
            device=DEVICE,
            compute_type=COMPUTE_TYPE,
            cpu_threads=max(2, (os.cpu_count() or 4) - 1),
            num_workers=1
        )

        print(
            f"[STT] Model hazır | "
            f"Model: {MODEL_SIZE} | "
            f"Device: {DEVICE} | "
            f"Compute: {COMPUTE_TYPE}"
        )

    return whisper_model


# ==========================================
# METİN TEMİZLEME
# ==========================================

def clean_transcription(text: str) -> str:

    if not text:
        return ""

    text = text.strip()

    # Gereksiz boşlukları temizle
    text = re.sub(r"\s+", " ", text)

    # Tekrarlanan noktalama işaretlerini düzenle
    text = re.sub(r"([.!?,])\1+", r"\1", text)

    return text.strip()


# ==========================================
# SESİ YAZIYA ÇEVİRME
# ==========================================

def transcribe_audio(
    audio_bytes: bytes,
    suffix: str = ".webm"
) -> str:

    if not isinstance(audio_bytes, bytes) or not audio_bytes:
        raise ValueError("Ses dosyası boş veya geçersiz.")

    if len(audio_bytes) > 25 * 1024 * 1024:
        raise ValueError("Ses dosyası en fazla 25 MB olabilir.")

    temp_path = None

    try:

        # Geçici dosya oluştur
        with tempfile.NamedTemporaryFile(
            suffix=suffix,
            delete=False
        ) as temp_file:

            temp_file.write(audio_bytes)
            temp_path = temp_file.name

        # Modeli yükle
        model = load_whisper()

        # Model üzerinde eşzamanlı işlemleri sırala
        with transcription_lock:

            segments, info = model.transcribe(
                temp_path,

                language=LANGUAGE,

                task="transcribe",

                beam_size=BEAM_SIZE,
                best_of=BEST_OF,

                temperature=0.0,

                initial_prompt=INITIAL_PROMPT,

                condition_on_previous_text=False,

                vad_filter=VAD_FILTER,

                vad_parameters={
                    "min_silence_duration_ms": 500,
                    "speech_pad_ms": 250
                },

                no_speech_threshold=NO_SPEECH_THRESHOLD,

                log_prob_threshold=LOG_PROB_THRESHOLD,

                compression_ratio_threshold=COMPRESSION_RATIO_THRESHOLD,

                word_timestamps=False
            )

            text_parts = []

            for segment in segments:

                segment_text = segment.text.strip()

                if segment_text:
                    text_parts.append(segment_text)

            text = " ".join(text_parts)

        # Metin temizleme
        text = clean_transcription(text)

        if not text:
            raise ValueError("Konuşma algılanamadı.")

        print(
            f"[STT] Transkripsiyon tamamlandı | "
            f"Dil: {info.language} | "
            f"Süre: {info.duration:.2f}s | "
            f"Metin: {len(text)} karakter"
        )

        return text

    except ValueError:
        raise

    except Exception as error:

        print(
            "[STT ERROR]",
            repr(error)
        )

        raise RuntimeError(
            "Ses çözümlenirken bir hata oluştu."
        ) from error

    finally:

        # Geçici dosyayı temizle
        if temp_path and os.path.exists(temp_path):

            try:
                Path(temp_path).unlink()

            except OSError as error:

                print(
                    "[STT CLEANUP ERROR]",
                    repr(error)
                )