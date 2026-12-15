import re
from dataclasses import dataclass
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup, Tag


LIBRARY_URL = "https://ollama.com/library"
WHERE_OPTIONS = ("any", "local", "cloud")
CAPABILITIES = ("tools", "thinking", "vision", "embedding", "decision", "audio")
_CAPABILITY_SET = frozenset(CAPABILITIES)

_MODEL_PATH = re.compile(r"/library/([A-Za-z0-9._-]+)/?")
_MONTHS = {
    name: number
    for number, name in enumerate(
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1
    )
}
_UPDATE_TITLE = re.compile(
    rf"({'|'.join(_MONTHS)}) (\d{{1,2}}), (\d{{4}}) "
    r"(\d{1,2}):(\d{2})(?::(\d{2}))? (AM|PM) UTC",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Model:
    name: str
    updated_at: datetime | None
    supports_local: bool = True
    supports_cloud: bool = False
    capabilities: frozenset[str] = frozenset()


def parse_updated_at(value: str) -> datetime | None:
    match = _UPDATE_TITLE.fullmatch(" ".join(value.split()))
    if match is None:
        return None

    month, day, year, hour, minute, second, meridiem = match.groups()
    hour = int(hour) % 12 + (12 if meridiem.casefold() == "pm" else 0)
    try:
        return datetime(
            int(year),
            _MONTHS[month.capitalize()],
            int(day),
            hour,
            int(minute),
            int(second or 0),
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None


def card_updated_at(card: Tag) -> datetime | None:
    for element in card.select("span[title]"):
        labels = element.select("span")
        if any(label.get_text(strip=True) == "Updated" for label in labels):
            return parse_updated_at(str(element["title"]))
    return None


def parse_library(html: str) -> list[Model]:
    soup = BeautifulSoup(html, "html.parser")
    models: dict[str, Model] = {}
    for card in soup.select("li > a[href]"):
        match = _MODEL_PATH.fullmatch(str(card["href"]))
        if match is None:
            continue
        name = match[1]
        updated_at = card_updated_at(card)
        badges = card.select("div.flex.flex-wrap > span")
        badge_texts = {badge.get_text(strip=True) for badge in badges}
        supports_cloud = "cloud" in badge_texts
        # CloudバッジがないファミリーはLocal対応。Cloudバッジがある場合は、
        # Local用サイズバッジもあるファミリーだけをLocal対応とみなす。
        supports_local = not supports_cloud or any(
            "bg-[#ddf4ff]" in badge.get("class", []) for badge in badges
        )
        capabilities = frozenset(badge_texts & _CAPABILITY_SET)
        model = Model(
            name,
            updated_at,
            supports_local=supports_local,
            supports_cloud=supports_cloud,
            capabilities=capabilities,
        )
        previous = models.get(name)
        if previous is None:
            models[name] = model
        else:
            models[name] = Model(
                name,
                previous.updated_at or model.updated_at,
                supports_local=previous.supports_local or model.supports_local,
                supports_cloud=previous.supports_cloud or model.supports_cloud,
                capabilities=previous.capabilities | model.capabilities,
            )

    if not models:
        raise ValueError("No models found on the library page")
    return list(models.values())


def fetch_models() -> list[Model]:
    response = requests.get(
        LIBRARY_URL,
        # 更新日時・Cloudバッジ・Capabilitiesバッジを英語のラベルから判定できるようにする。
        headers={"User-Agent": "OllamaModelBrowser/1.0", "Accept-Language": "en"},
        timeout=(10, 30),
    )
    response.raise_for_status()
    return parse_library(response.text)


def _updated_key(model: Model) -> datetime:
    assert model.updated_at is not None
    return model.updated_at


def select_models(
    models: list[Model],
    query: str,
    column: str,
    descending: bool,
    where: str,
    capabilities: list[str],
) -> list[Model]:
    query = query.strip().casefold()
    required = frozenset(capabilities)
    matching = sorted(
        (
            model
            for model in models
            if query in model.name.casefold()
            and (
                where == "any"
                or (where == "local" and model.supports_local)
                or (where == "cloud" and model.supports_cloud)
            )
            and required <= model.capabilities
        ),
        key=lambda model: model.name.casefold(),
    )
    if column == "name":
        return matching[::-1] if descending else matching

    known = sorted(
        (model for model in matching if model.updated_at is not None),
        key=_updated_key,
        reverse=descending,
    )
    unknown = [model for model in matching if model.updated_at is None]
    return known + unknown
