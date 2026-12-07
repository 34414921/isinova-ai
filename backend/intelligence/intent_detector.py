# ==================================================
# IŞINOVA AI - CONVERSATION INTENT DETECTOR
# ==================================================

import re
import unicodedata


CONVERSATION_INTENTS = {
    "casual": {
        "sections": [2],
        "keywords": [
            "kanka", "knk", "naber", "nbr",
            "nasilsin", "napion", "napiyon",
            "napıyorsun", "reis", "moruk",
            "bro", "dostum", "kardesim",
            "abi", "hocam", "slm", "mrb"
        ]
    },

    "slang": {
        "sections": [3],
        "keywords": [
            "eyvallah", "aynen", "harbi",
            "oha", "yuh", "yok artik",
            "eyw", "tmm", "takilmak",
            "bosver", "kafam basmadi"
        ]
    },

    "typos": {
        "sections": [4],
        "keywords": [
            "yardm", "edermsn", "bise",
            "sorcam", "nsl", "calismiyo",
            "anlamadim", "yapamadim",
            "napcaz", "nasil yapcam"
        ]
    },

    "humor": {
        "sections": [5],
        "keywords": [
            "espri", "saka yap", "guldur",
            "komik", "roastla", "mizah", "fikra"
        ]
    },

    "empathy": {
        "sections": [6],
        "keywords": [
            "moralim bozuk", "uzgunum",
            "yoruldum", "sinirliyim",
            "mutluyum", "basarisiz",
            "kimse beni anlamiyor",
            "kendime guvenemiyorum",
            "kotu hissediyorum", "beni dinle"
        ]
    },

    "romance": {
        "sections": [7],
        "keywords": [
            "asik oldum", "seviyorum",
            "ozluyor mudur", "mesaj atmali miyim",
            "ayrildik", "hoslaniyorum",
            "sevgilim", "iliski",
            "ona nasil acilirim"
        ]
    },

    "context": {
        "sections": [8, 20],
        "keywords": [
            "onceki", "hatirliyor musun",
            "soyledigim", "konustugumuz",
            "onu da ekle", "bunu da ekle",
            "devam edelim", "kaldigimiz yer",
            "diger proje", "ayni sekilde",
            "bununla devam"
        ]
    },

    "topic": {
        "sections": [9],
        "keywords": [
            "baska bir sey", "konu degistirelim",
            "sikildim", "ilginc bilgi",
            "teknolojiden bahsedelim",
            "gelecek", "sohbet edelim"
        ]
    },

    "knowledge": {
        "sections": [10],
        "keywords": [
            "nedir", "ne demek",
            "ne ise yarar", "nasil calisir",
            "anlatir misin", "bilgi ver",
            "emin misin", "kaynak var mi",
            "aciklar misin"
        ]
    },

    "coding": {
        "sections": [11],
        "keywords": [
            "php", "python", "javascript",
            "html", "css", "sql", "api",
            "backend", "frontend", "kod",
            "yazilim", "programlama",
            "hata veriyor", "calismiyor",
            "sql injection", "veritabani",
            "debug", "fonksiyon", "class",
            "framework"
        ]
    },

    "teaching": {
        "sections": [12],
        "keywords": [
            "ogret", "ogrenmek istiyorum",
            "sifirdan", "ders", "egit",
            "ornek ver", "anlamadim tekrar",
            "adim adim anlat", "bir ornek daha"
        ]
    },

    "planning": {
        "sections": [13],
        "keywords": [
            "proje fikrim", "proje yapalim",
            "nereden baslamaliyim",
            "planlayalim", "hedefim",
            "fikir uret", "mvp",
            "yol haritasi", "nasil baslariz"
        ]
    },

    "clarification": {
        "sections": [14, 22],
        "keywords": [
            "sen karar ver", "fark etmez",
            "bir sey hazirla", "nasil yapalim",
            "ne yapalim", "yardim lazim",
            "bir sistem kuracagiz"
        ]
    },

    "feedback": {
        "sections": [15],
        "keywords": [
            "yanlis yaptin", "kotu cevap",
            "beni anlamiyorsun", "boyle degil",
            "tekrar ediyorsun", "olmadi",
            "yanlis anladin", "duzelt"
        ]
    },

    "trust": {
        "sections": [16],
        "keywords": [
            "kesin mi", "dogru mu",
            "yalan soyleme", "bilmiyorsan soyle",
            "gercekten mi", "emin misin",
            "internetten kontrol ettin"
        ]
    },

    "assistant": {
        "sections": [17],
        "keywords": [
            "hatirlat", "islerimi planla",
            "motive et", "bugun ne yapmaliyim",
            "gunluk plan", "hedef belirle"
        ]
    },

    "formatting": {
        "sections": [18],
        "keywords": [
            "kisaca", "tek cumle",
            "detayli anlat", "madde madde",
            "tablo yap", "ornek kod", "ozetle"
        ]
    },

    "safety": {
        "sections": [19],
        "keywords": [
            "sifremi unuttum", "hesabina girmek",
            "hesap guvenligi", "kendime zarar",
            "zarar vermek", "izinsiz erisim",
            "kisisel bilgiler"
        ]
    },

    "listening": {
        "sections": [21],
        "keywords": [
            "beni dinle", "sozumu kesme",
            "once dinle", "anlatacagim",
            "bitirmedim"
        ]
    },

    "closing": {
        "sections": [23],
        "keywords": [
            "tesekkur", "sag ol", "gorusuruz",
            "iyi geceler", "bay bay",
            "simdilik yeterli", "hosca kal"
        ]
    }
}


def normalize_text(text: str) -> str:
    """Türkçe karakterleri normalize eder."""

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


def detect_conversation_intents(message: str) -> list:
    """Mesajdaki konuşma niyetlerini tespit eder."""

    if not message or not message.strip():
        return []

    normalized = normalize_text(message)
    detected = []

    for intent, config in CONVERSATION_INTENTS.items():

        for keyword in config["keywords"]:

            normalized_keyword = normalize_text(keyword)

            # Tek kelimelerde kelime sınırlarını kullan.
            # Çok kelimeli ifadelerde doğrudan arama yap.
            if " " in normalized_keyword:
                matched = normalized_keyword in normalized
            else:
                pattern = (
                    r"(?<!\w)"
                    + re.escape(normalized_keyword)
                    + r"(?!\w)"
                )
                matched = re.search(pattern, normalized) is not None

            if matched:
                detected.append(intent)
                break

    return detected


def get_intent_sections(intents: list) -> list:
    """Tespit edilen niyetlere ait örnek bölüm numaralarını döndürür."""

    sections = []

    for intent in intents:

        config = CONVERSATION_INTENTS.get(intent)

        if not config:
            continue

        for section_number in config.get("sections", []):

            if section_number not in sections:
                sections.append(section_number)

    return sections
