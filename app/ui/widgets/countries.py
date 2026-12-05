from functools import lru_cache
import json
import re
import unicodedata

from PySide6.QtCore import QLocale
from PySide6.QtGui import QIcon

from app.config import RESOURCES

FLAGS = RESOURCES / "flags"
ALIASES = {
    "america": "us", "usa": "us", "united states of america": "us",
    "uk": "gb", "great britain": "gb", "britain": "gb",
    "united kingdom of great britain and northern ireland": "gb",
    "south korea": "kr", "republic of korea": "kr", "north korea": "kp",
    "prc": "cn", "peoples republic of china": "cn", "hong kong sar china": "hk",
    "russian federation": "ru", "czech republic": "cz", "turkey": "tr",
    "viet nam": "vn", "united arab emirates": "ae", "uae": "ae", "ksa": "sa",
    "ivory coast": "ci", "cape verde": "cv", "burma": "mm", "swaziland": "sz",
    "lao peoples democratic republic": "la", "republic of ireland": "ie",
    "democratic republic of the congo": "cd", "republic of the congo": "cg",
    "the netherlands": "nl", "the philippines": "ph", "kosovo": "xk",
}


def normalized(value):
    letters = unicodedata.normalize("NFKD", value).casefold()
    return " ".join(re.findall(r"[^\W_]+", "".join(char for char in letters if not unicodedata.combining(char))))


@lru_cache(maxsize=1)
def countries():
    entries = json.loads((FLAGS / "countries.json").read_text(encoding="utf-8"))
    return {**entries, "gb-eng": "England", "gb-nir": "Northern Ireland", "gb-sct": "Scotland", "gb-wls": "Wales"}


@lru_cache(maxsize=1)
def lookup():
    entries = {normalized(name): code for code, name in countries().items()}
    for territory in QLocale.Country:
        code = QLocale.territoryToCode(territory).lower()
        if code in countries():
            entries.setdefault(normalized(QLocale.territoryToString(territory)), code)
    for locale in QLocale.matchingLocales(QLocale.Language.AnyLanguage, QLocale.Script.AnyScript, QLocale.Country.AnyCountry):
        code = QLocale.territoryToCode(locale.territory()).lower()
        name = normalized(locale.nativeTerritoryName())
        if name and code in countries():
            entries.setdefault(name, code)
    return {**entries, **ALIASES}


def country_code(name):
    value = normalized(name)
    compact = value.replace(" ", "")
    direct = name.strip().casefold()
    return lookup().get(value) or lookup().get(compact) or (direct if direct in countries() else "xx")


@lru_cache(maxsize=300)
def flag_icon(code):
    return QIcon(str(FLAGS / f"{code}.svg"))
