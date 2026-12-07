# Işınova AI

**3B avatar arayüzüne sahip, yerel çalışan Türkçe yapay zekâ asistanı.**

Işınova AI, **Işınova Teknoloji** tarafından geliştirilen deneysel bir yapay zekâ asistanı projesidir. FastAPI tabanlı backend, Ollama üzerinden yerel dil modeli, konuşma bileşenleri, SQLite tabanlı konuşma hafızası ve tarayıcıda çalışan 3B avatar arayüzünü bir araya getirir.

> Bu dokümantasyon mevcut kod tabanını açıklar. Henüz geliştirilmemiş yol haritası maddeleri tamamlanmış özellik olarak sunulmaz.

## Mevcut özellikler

- FastAPI backend ve tarayıcı tabanlı arayüz
- Ollama üzerinden yerel dil modeli bağlantısı (varsayılan: `qwen2.5:3b`)
- Faster Whisper ile Türkçe konuşmayı yazıya çevirme (`base`, CPU, `int8`)
- Piper ile metinden sese dönüştürme
- SQLite tabanlı konuşma ve hafıza saklama
- Niyet algılama, yanıt hazırlama, prompt ve bilgi dosyaları
- Three.js tabanlı, VRM avatar kullanan frontend
- Sağlık ve durum kontrolü API uç noktaları

## Teknoloji altyapısı

| Alan | Teknoloji |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Yerel LLM çalışma ortamı | Ollama |
| Varsayılan dil modeli | `qwen2.5:3b` |
| Konuşmayı yazıya çevirme | Faster Whisper |
| Metni sese çevirme | Piper |
| Veri saklama | SQLite |
| Frontend | HTML, CSS, JavaScript, Three.js, VRM |

## Proje yapısı

```text
.
├── backend/
│   ├── intelligence/
│   ├── knowledge/
│   ├── memory/
│   ├── prompts/
│   ├── speech/
│   └── main.py
├── frontend/
│   ├── css/
│   ├── js/
│   └── index.html
├── requirements.txt
└── .gitignore
```

Yerel veritabanları, oluşturulan ses dosyaları ve model ikilileri Git deposuna eklenmez.

## Gereksinimler

- Windows, Linux veya macOS
- Python 3.11
- [Ollama](https://ollama.com/)
- Seçilen yerel modeli çalıştırmaya yetecek bellek ve işlem kaynağı

## Kurulum

### 1. Depoyu klonla

```bash
git clone https://github.com/34414921/isinova-ai.git
cd isinova-ai
```

### 2. Sanal ortam oluştur ve etkinleştir

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 3. Python bağımlılıklarını yükle

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Ollama'yı hazırla

Ollama'yı kurup çalıştır. Ardından varsayılan modeli indir:

```bash
ollama pull qwen2.5:3b
```

Uygulamayı başlatmadan önce Ollama servisinin çalıştığından emin ol.

### 5. İsteğe bağlı model dosyalarını ekle

Model dosyaları bu depoda bulunmaz. Dosyaları ayrı edin ve kullanacağın lisansın kullanım amacına izin verdiğini doğrula.

**Piper ses modeli**

Modeli ve ona ait yapılandırma dosyasını şu konumlara yerleştir:

```text
backend/models/piper/ilkiz.onnx
backend/models/piper/ilkiz.onnx.json
```

Piper modeli olmadan uygulama açılabilir; ancak metinden sese özelliği kullanılamaz.

**VRM avatar**

Avatar dosyasını şu konuma yerleştir:

```text
frontend/models/isinova.vrm
```

Avatar ayrı bir varlıktır ve depoya dahil değildir.

Faster Whisper `base` modeli CPU üzerinde `int8` yapılandırmasıyla çalışır. Model, konuşma bileşeni tarafından gerektiğinde yüklenir; dosyaları ilgili kütüphane tarafından yönetilir.

### 6. Uygulamayı çalıştır

Komutu depo kök dizinindeyken çalıştır:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Adresler:

- Web arayüzü: http://127.0.0.1:8000
- API dokümantasyonu: http://127.0.0.1:8000/docs
- Durum bilgisi: http://127.0.0.1:8000/api/status
- Sağlık kontrolü: http://127.0.0.1:8000/api/health

## API uç noktaları

| Metot | Uç nokta | Açıklama |
|---|---|---|
| GET | `/` | Web arayüzünü sunar |
| GET | `/api/status` | Uygulama ve bileşen durumunu verir |
| GET | `/api/health` | Sağlık kontrolü |
| POST | `/api/transcribe` | Ses kaydını yazıya çevirir |
| POST | `/api/speech` | Metni sese dönüştürür |
| POST | `/api/chat` | Sohbet yanıtı üretir |

İstek ve yanıt şemaları için `/docs` adresini kullan.

## Yapılandırma notu

Varsayılan model şu anda `backend/main.py` içinde tanımlıdır:

```python
OLLAMA_MODEL = "qwen2.5:3b"
```

Bu değeri yalnızca yerel Ollama kurulumunda bulunan bir modelle değiştir.

## Gizlilik ve yerel veriler

Konuşma ve hafıza verileri SQLite kullanılarak yerel ortamda saklanır. Veritabanı dizini ve oluşturulan ses dosyaları `.gitignore` ile sürüm kontrolünün dışında tutulur.

Aşağıdaki dosyaları GitHub'a gönderme:
- SQLite veritabanları ve kullanıcı konuşma kayıtları
- API anahtarları, kimlik bilgileri ve ortama özel gizli bilgiler
- Oluşturulmuş ses kayıtları
- Dağıtım koşulları doğrulanmamış model ve avatar dosyaları

## Proje durumu ve yol haritası

Işınova AI aktif geliştirme aşamasındadır. Daha kapsamlı web araştırması, PACS görüntülerinin yorumlanması ve otonom model eğitimi gibi konular, kaynak kodunda açıkça uygulanıp belgelenmedikçe gelecek çalışma olarak değerlendirilmelidir.

## Geliştirici

**Işınova Teknoloji** tarafından geliştirilmiştir.

Proje hakkında ek bilgi için `backend/knowledge/` altındaki bilgi dosyalarına bakabilirsin.
