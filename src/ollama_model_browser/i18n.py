import ctypes
import json
import locale
import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Strings:
    language: str
    refresh: str
    search: str
    where_label: str
    capabilities_label: str
    clear: str
    model: str
    updated: str
    loading: str
    shown: str
    unknown: str
    error: str


def _load_languages() -> dict[str, Strings]:
    path = Path(__file__).with_name("languages.json")
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    return {code: Strings(**strings) for code, strings in data.items()}


LANGUAGES: dict[str, Strings] = _load_languages()

_LANGUAGE_ALIASES = {
    # glibcのtl_PHなどのtlロケールを収録済みのフィリピン語（fil）へ対応付ける。
    "tl": "fil",
}


def normalize_language(value: str | None) -> str | None:
    if not value:
        return None
    base = re.split(r"[.@]", value, maxsplit=1)[0].lower()
    language, *subtags = re.split(r"[-_]", base)
    language = _LANGUAGE_ALIASES.get(language, language)

    if language == "zh":
        if {"hans", "chs"} & set(subtags):
            return "zh-Hans"
        if {"hant", "cht"} & set(subtags):
            return "zh-Hant"
        return "zh-Hant" if {"tw", "hk", "mo"} & set(subtags) else "zh-Hans"
    if language == "pt" and "br" in subtags:
        return "pt-BR"
    return language if language in LANGUAGES else None


def _is_c_locale(value: str) -> bool:
    return value in {"C", "POSIX"} or value.startswith("C.")


def system_language() -> str:
    if os.name == "nt":
        language_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        if code := normalize_language(locale.windows_locale.get(language_id)):
            return code

    messages_locale = next(
        (
            value
            for name in ("LC_ALL", "LC_MESSAGES", "LANG")
            if (value := os.environ.get(name))
        ),
        None,
    )
    if messages_locale is None:
        return normalize_language(locale.getlocale()[0]) or "en"
    if _is_c_locale(messages_locale):
        return "en"

    for candidate in os.environ.get("LANGUAGE", "").split(":"):
        if _is_c_locale(candidate):
            return "en"
        if code := normalize_language(candidate):
            return code
    return normalize_language(messages_locale) or "en"
