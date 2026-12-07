
from typing import Any


def build_system_content(
    system_prompt: str = "",
    language_rules: str = "",
    selected_examples: str = "",
    knowledge_context: str = "",
    memory_context: str = "",
) -> str:
    """
    Sistem promptunu ve dinamik bağlamları tek bir içerikte birleştirir.
    """

    sections: list[str] = []

    if isinstance(system_prompt, str) and system_prompt.strip():
        sections.append(system_prompt.strip())

    if isinstance(language_rules, str) and language_rules.strip():
        sections.append(
            "DİL KURALLARI:\n" + language_rules.strip()
        )

    if isinstance(selected_examples, str) and selected_examples.strip():
        sections.append(
            "KONUŞMA ÖRNEKLERİ:\n" + selected_examples.strip()
        )

    if isinstance(knowledge_context, str) and knowledge_context.strip():
        sections.append(
            "BİLGİ TABANI BAĞLAMI:\n" + knowledge_context.strip()
        )

    if isinstance(memory_context, str) and memory_context.strip():
        sections.append(
            "KULLANICI HAFIZASI:\n" + memory_context.strip()
        )

    return "\n\n".join(sections)


def build_chat_messages(
    system_content: str,
    history: list[dict[str, Any]] | None,
    current_message: str,
    max_history: int = 8,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """
    Ollama için sistem mesajını, geçmiş konuşmaları
    ve güncel kullanıcı mesajını hazırlar.
    """

    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": system_content,
        }
    ]

    valid_history: list[dict[str, str]] = []

    if not isinstance(history, list):
        history = []

    if max_history > 0:
        history = history[-max_history:]
    else:
        history = []

    for item in history:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content")

        if role not in ("user", "assistant"):
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        valid_item = {
            "role": role,
            "content": content.strip(),
        }

        valid_history.append(valid_item)
        messages.append(valid_item)

    if isinstance(current_message, str) and current_message.strip():
        messages.append({
            "role": "user",
            "content": current_message.strip(),
        })

    return messages, valid_history
