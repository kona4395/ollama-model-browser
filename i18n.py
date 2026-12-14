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
    filter_label: str
    filter_any: str
    filter_local: str
    filter_cloud: str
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
    "in": "id",
    "tl": "fil",
    "tgl": "fil",
    "bur": "my",
    "mya": "my",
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


def system_language() -> str:
    candidates: list[str | None] = []
    if os.name == "nt":
        language_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        candidates.append(locale.windows_locale.get(language_id))
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        candidates.extend(os.environ.get(name, "").split(":"))
    candidates.append(locale.getlocale()[0])

    for candidate in candidates:
        if code := normalize_language(candidate):
            return code
    return "en"
