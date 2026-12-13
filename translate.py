"""Автоматический перевод немецких слов на русский.

Используются бесплатные публичные endpoint'ы без API-ключа:
1. Google Translate (неофициальный gtx-endpoint) — обычно лучшее качество.
2. MyMemory — резервный вариант.

Качество машинного перевода не идеально: бот всегда показывает перевод
пользователю на подтверждение перед сохранением.
"""
from __future__ import annotations

import html
import re
from typing import Any

import httpx

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
USER_AGENT = "DeutschBot/1.0 (+local learning bot)"
MAX_TRANSLATION_LENGTH = 300


class TranslationError(Exception):
    """Не удалось получить перевод."""


def clean_translation(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = html.unescape(value)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.strip(" \t\r\n\"'«»“”")
    text = text.rstrip(".")
    if not text or len(text) > MAX_TRANSLATION_LENGTH:
        return None
    upper = text.upper()
    if upper.startswith("PLEASE SELECT") or "MYMEMORY WARNING" in upper:
        return None
    if "\n" in text:
        text = text.splitlines()[0].strip()
    return text or None


def parse_google_payload(payload: Any) -> str | None:
    try:
        chunks = payload[0]
        parts = [chunk[0] for chunk in chunks if chunk and chunk[0]]
        return clean_translation(" ".join(parts))
    except (TypeError, IndexError, KeyError):
        return None


def parse_mymemory_payload(payload: Any) -> str | None:
    try:
        status = int(payload.get("responseStatus", 200))
        if status != 200:
            return None
        return clean_translation(payload["responseData"]["translatedText"])
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


async def translate_german(text: str, timeout: float = 8.0) -> str:
    """Переводит немецкий текст на русский. Бросает TranslationError."""
    query = re.sub(r"\s+", " ", str(text)).strip()
    if not query:
        raise TranslationError("Пустой текст")

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    limits = httpx.Timeout(timeout)

    async with httpx.AsyncClient(
        headers=headers, timeout=limits, follow_redirects=True
    ) as client:
        try:
            response = await client.get(
                GOOGLE_URL,
                params={
                    "client": "gtx",
                    "sl": "de",
                    "tl": "ru",
                    "dt": "t",
                    "ie": "UTF-8",
                    "oe": "UTF-8",
                    "q": query,
                },
            )
            if response.status_code == 200:
                translated = parse_google_payload(response.json())
                if translated and translated.casefold() != query.casefold():
                    return translated
        except (httpx.HTTPError, ValueError):
            pass

        try:
            response = await client.get(
                MYMEMORY_URL,
                params={"q": query, "langpair": "de|ru"},
            )
            if response.status_code == 200:
                translated = parse_mymemory_payload(response.json())
                if translated and translated.casefold() != query.casefold():
                    return translated
        except (httpx.HTTPError, ValueError):
            pass

    raise TranslationError("Сервисы перевода недоступны")


def split_article(text: str) -> tuple[str | None, str]:
    """Отделяет артикль: 'Der Hund' -> ('der', 'Hund')."""
    value = re.sub(r"\s+", " ", text).strip()
    parts = value.split(" ", 1)
    if len(parts) == 2 and parts[0].casefold() in {"der", "die", "das"}:
        return parts[0].casefold(), parts[1].strip()
    return None, value


def normalize_word_input(text: str) -> str:
    """Чистит ввод пользователя, не трогая умлауты и внутренние пробелы."""
    value = str(text).strip()
    value = re.sub(r"\s+", " ", value)
    value = value.strip(" \t\r\n\"'«»“”")
    if value and value[-1] in ".,;:!?":
        value = value[:-1].rstrip()
    if not value:
        return ""
    article, rest = split_article(value)
    if article:
        return f"{article} {rest}"
    return value


def looks_like_german_word(text: str) -> bool:
    value = str(text).strip()
    if not value or len(value) > 80 or "\n" in value:
        return False
    if value.startswith("/"):
        return False
    if "http://" in value.lower() or "https://" in value.lower():
        return False
    if len(value.split()) > 6:
        return False
    return bool(re.search(r"[A-Za-zÄÖÜäöüß]", value))


def prepare_word(text: str) -> str | None:
    """Готовит слово к сохранению: 'der ozean.' -> 'der Ozean'.

    Возвращает None, если ввод не похож на немецкое слово.
    """
    raw = normalize_word_input(text)
    if not raw or not looks_like_german_word(raw):
        return None
    article, base = split_article(raw)
    if article:
        base = base[:1].upper() + base[1:] if base else base
        return f"{article} {base}"
    return raw


def guess_pos(word: str) -> str:
    article, rest = split_article(word)
    if article:
        return "noun"
    if rest.casefold().startswith("sich "):
        return "verb"
    return "other"
