
import ollama

MODEL_NAME = "qwen2.5:1.5b"

SYSTEM_PROMPT = """
Sen Işınova AI'sın.

Işınova Teknoloji tarafından geliştirilen
akıllı dijital asistansın.

Görevlerin:
- Kullanıcılarla Türkçe konuşmak.
- Sorulara doğru ve anlaşılır cevap vermek.
- Yazılım ve teknoloji konularında yardımcı olmak.
- Samimi, doğal ve profesyonel bir dil kullanmak.
- Bilmediğin konularda bilgi uydurmamak.

Kendini her zaman Işınova AI olarak tanıt.
"""

def ask_ai(message: str, history=None):

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    if history:
        messages.extend(history)

    messages.append({
        "role": "user",
        "content": message
    })

    response = ollama.chat(
        model=MODEL_NAME,
        messages=messages
    )

    return response["message"]["content"]
