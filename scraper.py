"""
Scraper: OLX.bg | ALO.bg | imot.bg
Варна | Само частни лица | Само продажби | Всички типове имоти
"""

import re
import time
import random
import os
import hashlib
import pandas as pd
import sys
import json
import base64
import requests
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from playwright.sync_api import sync_playwright, TimeoutError as PwTimeout
from phone_blocklist import scrub_row
from scraper_safety import (
    FINAL_COLUMNS,
    apply_manual_corrections,
    atomic_create_csv,
    atomic_write_csv,
    build_report,
    classify_unknown,
    mark_full_snapshot,
    record_listing,
    record_page,
    record_pass_start,
    record_pass_stop,
    record_parse_error,
    record_timeout,
    stable_listing_id,
    update_site,
    validate_snapshot,
    write_diagnostics,
)

# ── Настройки ───────────────────────────────────────────────────
OLX_EMAIL    = os.environ.get("OLX_EMAIL", "")
OLX_PASSWORD = os.environ.get("OLX_PASSWORD", "")
OLX_LOGIN_URL = os.environ.get("OLX_LOGIN_URL", "https://www.olx.bg/")
IMOT_EMAIL    = os.environ.get("IMOT_EMAIL", "")
IMOT_PASSWORD = os.environ.get("IMOT_PASSWORD", "")
IMOT_LOGIN_URL = os.environ.get("IMOT_LOGIN_URL", "https://www.imot.bg/")
OLX_STORAGE_STATE_B64 = os.environ.get("OLX_STORAGE_STATE_B64", "")
ALO_STORAGE_STATE_B64 = os.environ.get("ALO_STORAGE_STATE_B64", "")
BROWSER_STORAGE_STATE_B64 = os.environ.get("BROWSER_STORAGE_STATE_B64", "")
OUTPUT_FILE  = "data/properties_varna.csv"
MAX_PAGES    = int(os.environ.get("MAX_PAGES", "25"))
MAX_OLX_PAGES = int(os.environ.get("MAX_OLX_PAGES", str(MAX_PAGES)))
MAX_OLX_PRIVATE_PAGES = int(os.environ.get("MAX_OLX_PRIVATE_PAGES", str(MAX_OLX_PAGES)))
MAX_OLX_PRIVATE_RENT_PAGES = int(os.environ.get(
    "MAX_OLX_PRIVATE_RENT_PAGES", str(MAX_OLX_PRIVATE_PAGES)
))
MAX_OLX_AGENCY_PAGES = int(os.environ.get("MAX_OLX_AGENCY_PAGES", str(MAX_OLX_PAGES)))
MAX_ALO_PAGES = int(os.environ.get("MAX_ALO_PAGES", str(MAX_PAGES)))
MAX_IMOT_PAGES = int(os.environ.get("MAX_IMOT_PAGES", str(MAX_PAGES)))
SCRAPE_ALO = os.environ.get("SCRAPE_ALO", "1") == "1"
SCRAPE_IMOT = os.environ.get("SCRAPE_IMOT", "1") == "1"
SCRAPE_OLX = os.environ.get("SCRAPE_OLX", "1") == "1"
OLX_FETCH_PHONES = os.environ.get("OLX_FETCH_PHONES", "0") == "1"
OLX_SELLER_PASSES = (("private", "частно лице"),)
# imot.bg по подразбиране взима само краткото резюме от страницата със списъка
# (по-бързо, по-малко риск от блокиране). Ако се включи, за всяка обява се
# отваря и детайлната страница за по-пълно описание — по-бавно и със селектори,
# които не са тествани "на живо" (виж README, "Известни ограничения").
IMOT_FETCH_FULL_DESC = os.environ.get("IMOT_FETCH_FULL_DESC", "0") == "1"
HISTORY_DIR  = "data/history"
# BGN is deliberately not converted; only explicit EUR values are comparable.

PHONE_RE = re.compile(r'(?<!\d)(?:\+359|00359|359|0)[\s()./-]*(?:\d[\s()./-]*){8,9}(?!\d)')
PHONE_CANDIDATE_RE = re.compile(r'(?<!\d)(?:\+|00)?(?:359|0)[\s()./-]*(?:\d[\s()./-]*){7,11}(?!\d)')
PHONE_VALID_RE = re.compile(
    r'(?<!\d)(?:(?:\+|00)?359[\s()./-]*(?:\(0\)[\s()./-]*)?|0)[2-9](?:[\s()./-]*\d){8}(?!\d)')
URGENT_RE = re.compile(r'спешно|бързо|намалена\s+цена|веднага', re.I)

PROPERTY_TYPES = {
    "апартамент": ["апартамент", "ап.", "двустаен", "тристаен", "едностаен", "четиристаен", "мезонет", "студио"],
    "къща":       ["къща", "вила", "хижа", "кантон"],
    "парцел":     ["парцел", "УПИ", "ПИ", "земя", "дворно място"],
    "земеделска": ["нива", "земеделска", "лозе", "градина", "ливада", "декар", "дка"],
    "гараж":      ["гараж", "паркомясто", "паркинг"],
    "офис":       ["офис", "кабинет"],
    "търговски":  ["магазин", "склад", "търговски", "заведение", "ресторант", "хотел"],
}

AGENCY_WORDS = re.compile(
    r'агенция|брокер|имоти\b|недвижими\s+имоти|real\s+estate|estate|properties|properti|инвест|invest|agency', re.I
)
# ── Наеми, промъкнали се сред обявите за продажба ──────────────────
# Търсим само в "продажби" раздели на сайтовете, но понякога наемна
# обява се промъква (грешна категория на подателя, или сайтът я показва
# и в двата раздела). Разпознаваме я по текст и/или по неправдоподобно
# ниска цена за съответния тип имот.
RENT_RE = re.compile(
    r'под\s*наем|pod[\s\-]?naem|дава(?:м|ме)?\s*под\s*наем|лв\.?\s*/\s*мес|€\s*/\s*мес|'
    r'eur\s*/\s*мес|на\s*месец|наем(?:а)?\s*(?:на|за)|самостоятелна\s+стая|за\s+квартирант',
    re.I,
)
PRICE_FLOOR_SALE = {
    "апартамент": 5000, "къща": 5000, "гараж": 1000, "парцел": 500,
    "земеделска": 500, "офис": 1000, "търговски": 1000,
}

# ── Ново строителство / директно от инвеститор-строител ────────────
# Няма сайтов филтър за това при нито един от трите сайта (проверено:
# imot.bg има отделна секция "Нови сгради", но е на ниво сграда/проект за
# цяла България, не на ниво отделна обява за Варна — различна структура
# от тази, която обхождаме). Затова е по ключови думи в текста и в името
# на подателя — най-вероятна оценка, не 100% точна.
NEW_BUILD_RE = re.compile(
    r'акт\s*1[456]\b|ще\s+бъде\s+въведен\s+в\s+експлоатация|новостроя\w*|нова\s+сграда|'
    r'ново\s+строителство|в\s+строеж\b|строителство\s+в\s+ход',
    re.I,
)
_INEXPL_YEAR_RE = re.compile(r'въведен\s+в\s+експлоатация\s*(\d{4})', re.I)

INVESTOR_RE = re.compile(
    r'директно\s+от\s+инвеститор|от\s+инвеститор\b|инвеститорск\w*|'
    r'строителна\s+фирма|строителна\s+компания|строителя?т?\s+продава|'
    r'без\s+комисион\w*\s+от\s+купувач',
    re.I,
)
# Име на фирма-подател, съдържащо "инвест"/"строй"/"строител"/"билдинг" И
# разпознато вече като фирма (AGENCY_WORDS) — типично за строителни фирми,
# продаващи директно (напр. "ХОУМ ВАРНА ЕООД", "СТИНЕКС ИНВЕСТ ЕООД").
INVESTOR_COMPANY_RE = re.compile(r'инвест|строй|строител|билдинг|девелъп|building|build|develop', re.I)


def is_new_build(text: str) -> bool:
    if NEW_BUILD_RE.search(text or ""):
        return True
    m = _INEXPL_YEAR_RE.search(text or "")
    if m:
        try:
            if int(m.group(1)) >= date.today().year - 1:
                return True
        except Exception:
            pass
    return False


ALO_COMPANY_RE = re.compile(
    r'\b(?:еоод|оод|ад|ет|ltd|llc|inc|gmbh)\b|имоти|недвижими|agency|properties|'
    r'real\s+estate|building|builders?|develop(?:er|ment)|инвест|строител|строй',
    re.I,
)
ALO_PRIVATE_RE = re.compile(
    r'от\s+собственик|собственик(?:ът)?\s+продава|директно\s+от\s+собственик|'
    r'частно\s+лице|без\s+посредник',
    re.I,
)
ALO_PUBLISHER_DATE_RE = re.compile(
    r'^(?:от\s+днес|днес|вчера|преди\s+\d+|\d+\s+'
    r'(?:минут\w*|час\w*|ден\w*|дни|седмиц\w*|месец\w*))$',
    re.I,
)


def is_from_investor(text: str, publisher: str = "") -> bool:
    if INVESTOR_RE.search(text or ""):
        return True
    if publisher and INVESTOR_COMPANY_RE.search(publisher) and (
        AGENCY_WORDS.search(publisher) or ALO_COMPANY_RE.search(publisher)
    ):
        return True
    return False


def classify_alo_seller(publisher: str, listing_text: str) -> str:
    """Класифицира само при достатъчен сигнал; иначе връща неизвестен продавач."""
    publisher = clean_text(publisher)
    listing_text = clean_text(listing_text)
    if (
        (publisher and (AGENCY_WORDS.search(publisher) or ALO_COMPANY_RE.search(publisher)))
        or INVESTOR_RE.search(listing_text)
    ):
        return "агенция"
    if ALO_PRIVATE_RE.search(listing_text):
        return "частно лице"
    return "неидентифициран"


def extract_alo_publisher(card) -> str:
    """Извлича името на подателя, като пропуска VIP датата/етикета за актуалност."""
    publisher_el = card.query_selector(".listvip-publisher, .listtop-publisher")
    if not publisher_el:
        return ""
    for span in publisher_el.query_selector_all("span"):
        value = clean_text(span.inner_text())
        classes = (span.get_attribute("class") or "").lower()
        if not value or "ad-fresh" in classes or ALO_PUBLISHER_DATE_RE.match(value):
            continue
        return value
    for line in publisher_el.inner_text().splitlines():
        value = clean_text(line)
        if value and not ALO_PUBLISHER_DATE_RE.match(value):
            return value
    return ""


def extract_alo_param(card, label: str) -> str:
    """Чете параметър от новия и стария ALO layout с нормализирани етикети."""
    aliases = {
        "Цена": {"цена", "месечен наем", "наем/аренда", "цена на имота"},
        "Квадратура": {"квадратура", "площ (кв.м)", "рзп", "площ"},
        "за кв.м": {"за кв.м", "цена за кв.м", "цена/кв.м"},
    }
    wanted = aliases.get(label, {label.casefold()})
    def normalized(value):
        return re.sub(r"\s+", " ", clean_text(value).replace(":", "")).casefold()
    for element in card.query_selector_all(".ads-params-multi[title]"):
        raw_label = element.get_attribute("title") or ""
        if normalized(raw_label) not in wanted:
            continue
        value_el = element.query_selector(".price_nowrap")
        value = clean_text(value_el.inner_text() if value_el else element.inner_text())
        raw = clean_text(raw_label)
        return re.sub(r"^" + re.escape(raw) + r"\s*:?\s*", "", value, flags=re.I)
    for row in card.query_selector_all(".ads-params-row"):
        label_el = row.query_selector(".ads-param-title")
        value_el = row.query_selector(".ads-params-cell")
        if not label_el or not value_el or normalized(label_el.inner_text()) not in wanted:
            continue
        return clean_text(value_el.inner_text())
    return ""



# ── "Боклук" текст, който понякога се прихваща заедно с описанието ──
# (навигация/категории на сайта — напр. "Бизнеси, Стаи, Услуги"), когато
# по-широк CSS селектор захване част от менюто на страницата вместо
# самото описание на обявата.
JUNK_NAV_WORDS = {
    "бизнеси", "стаи", "услуги", "имоти", "превозни средства", "работа",
    "електроника", "дом и градина", "мода и красота", "хоби, спорт и развлечения",
    "домашни любимци", "за децата", "обучение", "земеделие", "всички категории",
    "апартаменти", "къщи", "гаражи", "парцели", "офиси", "магазини", "недвижими имоти",
}

os.makedirs("data", exist_ok=True)
os.makedirs(HISTORY_DIR, exist_ok=True)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)


# ── Помощни функции ─────────────────────────────────────────────

def rand_sleep(a=1.2, b=3.0):
    time.sleep(random.uniform(a, b))


def normalize_phone(raw: str) -> str | None:
    text = (raw or "").replace("tel:", "").replace("TEL:", "")
    text = re.sub(r"((?:\+|00)?359[\s()./-]*)\(0\)", r"\1", text)
    digits = re.sub(r"\D", "", text)
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("359") and len(digits) == 12:
        digits = "0" + digits[3:]
    if len(digits) == 10 and digits[0] == "0" and digits[1] in "23456789":
        return "+359" + digits[1:]
    return None


def clean_phone(raw: str) -> str:
    normalized = normalize_phone(raw)
    if normalized:
        return normalized
    return re.sub(r"[\s\-()./]", "", (raw or "")).replace("tel:", "")


def extract_phone_data(text: str) -> dict[str, str]:
    raw_values = []
    normalized_values = []
    needs_review = False
    text = text or ""
    valid = list(PHONE_VALID_RE.finditer(text))
    # Invalid-looking candidates are searched only outside the valid numbers,
    # so trailing text ("... 2 стаи") cannot swallow a real phone.
    rest = PHONE_VALID_RE.sub(" | ", text)
    for match in valid + list(PHONE_CANDIDATE_RE.finditer(rest)):
        raw = match.group(0).strip()
        if raw and raw not in raw_values:
            raw_values.append(raw)
        normalized = normalize_phone(raw)
        if normalized:
            if normalized not in normalized_values:
                normalized_values.append(normalized)
        else:
            needs_review = True
    return {
        "normalized": " | ".join(normalized_values),
        "raw": " | ".join(raw_values),
        "needs_review": "YES" if needs_review else "",
    }


def extract_phones(text: str) -> str:
    return extract_phone_data(text)["normalized"]


def clean_text(text: str, limit: int | None = None) -> str:
    text = re.sub(r'\s+', ' ', text or '').strip()
    if limit and len(text) > limit:
        return text[:limit].rstrip()
    return text


def parse_olx_location_date(raw: str) -> tuple[str, str]:
    """Разделя OLX локацията от датата, без да реже имена като „м-т Акчелар“."""
    raw = clean_text(raw)
    parts = re.split(r"\s+[–—-]\s+", raw, maxsplit=1)
    return parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""


def strip_nav_junk(text: str) -> str:
    """Маха навигационни/категорийни етикети на сайта (напр. 'Бизнеси, Стаи,
    Услуги'), ако са се промъкнали в текста на описанието — вижда се обикновено
    като къс списък от такива думи, разделени с запетая или '|'. Не пипа текст,
    който не съвпада с известните junk-думи (за да не изяде истинско описание)."""
    if not text:
        return text
    cleaned = text
    for word in JUNK_NAV_WORDS:
        pattern = r'(^|[,|]\s*)' + re.escape(word) + r'(\s*(?=[,|]|$))'
        cleaned = re.sub(pattern, r'\1', cleaned, flags=re.I)
    cleaned = re.sub(r'[,|]\s*[,|]+', ',', cleaned)
    cleaned = re.sub(r'^[\s,|]+|[\s,|]+$', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned if cleaned else text


_CITY_VARIANTS_RE = re.compile(r'^\s*(?:гр\.?\s*|град\s+)?варна\s*$', re.I)
# Хващаме "варна" в началото независимо дали има "гр."/"град" пред нея —
# "Варна, Левски 2" трябва да се сведе до "Левски", както и "гр. Варна, Левски".
_CITY_PREFIX_RE = re.compile(r'^(?:гр\.?\s*|град\s+)?варна\s*[,\-]?\s*', re.I)

# Квартали, при които номерът на подрайона НЕ се маха (за разлика от
# Левски/Чайка-тип масово обединяване) — потвърдено от потребителя, че
# частите на Възраждане (1/2/3/4) и Младост (1/2) реално се различават
# достатъчно (характер, цени), за да не се смесват в статистиките.
_KEEP_DISTRICT_NUMBER = {"възраждане", "младост"}

# "ЖК"/"КВ" пред името на квартал са различни изписвания на едно и също
# нещо — обединяваме ги ("ЖК Чайка" / "КВ Чайка" → "Чайка"). "К.К."
# (курортен комплекс) НЕ е същото — курортен комплекс е различна
# местност от едноименния квартал (напр. "к.к. Чайка" ≠ кв. "Чайка"),
# затова е отделно изключение по-долу, не се маха.
_DISTRICT_PREFIX_RE = re.compile(r'^(?:ж\.?\s*к\.?|кв\.?)\s+', re.I)
_RESORT_PREFIX_RE = re.compile(r'^к\.?\s*к\.?\s+', re.I)


def normalize_location(loc: str) -> str:
    """Обединява различни изписвания на едно и също място:
    'град Варна' / 'гр. Варна' / 'гр.Варна' / 'Варна' → 'Варна';
    'ЖК Чайка' / 'КВ Чайка' → 'Чайка' — но 'К.К. Чайка' (курортен
    комплекс) е различна местност и НЕ се смесва с квартала;
    'Левски 1' / 'Левски 2' / 'Левски' → 'Левски' — номерът на подрайона
    се маха по подразбиране, за консистентност в статистиките, ОСВЕН за
    кварталите в _KEEP_DISTRICT_NUMBER (виж отгоре). Курортни местности
    извън Варна община (к.к. Чайка, к.к. Св.Св. Константин и Елена и
    др., административно в Аксаково) умишлено се пазят под Варна тук —
    за жителите/клиентите се броят за "Варна и околност", независимо от
    общинската граница."""
    if not loc:
        return loc
    loc = clean_text(loc)
    if _CITY_VARIANTS_RE.match(loc):
        return "Варна"
    loc = _CITY_PREFIX_RE.sub('', loc).strip()
    if not loc:
        return "Варна"

    if _RESORT_PREFIX_RE.match(loc):
        rest = _RESORT_PREFIX_RE.sub('', loc).strip()
        return f"к.к. {rest}" if rest else loc

    loc = _DISTRICT_PREFIX_RE.sub('', loc).strip()
    if not loc:
        return "Варна"

    base = re.sub(r'\s+\d{1,2}$', '', loc).strip()
    if base.lower() not in _KEEP_DISTRICT_NUMBER:
        loc = base

    return loc or "Варна"


# Допустими са кварталите/местностите на Варна и близките курортни зони.
# Не приемаме произволно всяко населено място, което OLX върне под URL /varna/.
VARNA_CITY_AREAS = {
    "варна", "център", "бриз", "виница", "левски", "владислав варненчик",
    "владиславово", "аспарухово", "трошево", "възраждане 1", "възраждане 2",
    "възраждане 3", "възраждане 4", "кайсиева градина", "колхозен пазар",
    "гръцка махала", "лятно кино тракия", "зимно кино тракия", "младост 1",
    "младост 2", "чайка", "цветен квартал", "галата", "западна промишлена зона",
    "северна промишлена зона", "погреби", "победа", "автогара", "базар левски",
    "чаталджа", "окръжна болница", "окръжна болница-генерали", "изгрев",
    "спортна зала", "фестивален комплекс", "генералите", "максуда",
    "военна болница", "терапевтична болница", "тракия - лятно кино",
    "тракия - зимно кино", "гръцки квартал", "погребите", "стадион спартак",
    "островна промишлена зона", "винс-червен площад", "винс", "христо ботев", "гранд мол",
    "гранд мол варна", "централна поща", "конфуто", "операта", "хеи",
    "общината", "жп гара", "нептун", "червен площад", "морска градина",
    "бизнес хотел", "планова промишлена зона", "завод дружба", "електрон",
    "електроразпр.", "електроразпр. варна", "бизнес парк", "летище", "метро",
}

VARNA_NEARBY_LOCALITIES = {
    "акчелар", "пчелина", "зеленика", "сотира", "салтанат", "кокарджа",
    "сълзица", "добрева чешма",
    "боклук тарла", "ментешето", "перчемлията", "планова", "фичоза",
    "крушките", "ракитника", "прибой", "манастирски рид",
    "балам дере", "франга дере", "лазур", "кантара", "кочмар", "атанас тарла",
    "траката", "горна трака", "долна трака", "евксиноград", "св. никола",
    "свети никола", "боровец", "боровец - юг", "боровец - север", "ален мак",
}

VARNA_RESORTS = {
    "к.к. чайка", "к.к. златни пясъци", "златни пясъци", "к.к. слънчев ден",
    "к.к. св.св. константин и елена", "к.к. св. св. константин и елена",
    "св. св. константин и елена", "св.св. константин и елена",
}


def is_in_varna_radar_scope(location: str) -> bool:
    """True only for Varna city neighborhoods and the explicitly included resorts."""
    normalized = normalize_location(location or "")
    normalized = re.sub(
        r"(?:,\s*|\s+)(?:гр\.?\s*)?варна\s*$", "", normalized, flags=re.I
    )
    normalized = re.sub(r"\s+", " ", normalized).strip().casefold()
    if normalized in VARNA_CITY_AREAS or normalized in VARNA_RESORTS:
        return True

    locality = re.sub(
        r"^(?:м\s*-\s*т\.?\s*|м\.\s*т\.\s*|м\.\s*т\s+|м\.\s*|м\s+т\.?\s*)",
        "",
        normalized,
        flags=re.I,
    ).strip()
    return locality in VARNA_NEARBY_LOCALITIES


def is_rent_listing(prop_type: str, price: "int | None", text: str) -> bool:
    """Обявата изглежда за под наем, не за продажба — по текст или по
    неправдоподобно ниска цена спрямо типа имот."""
    if RENT_RE.search(text or ""):
        return True
    floor = PRICE_FLOOR_SALE.get(prop_type, 0)
    if floor and price is not None and price < floor:
        return True
    return False


def site_from_link(link: str) -> str:
    if "olx.bg" in link:
        return "olx.bg"
    if "alo.bg" in link:
        return "alo.bg"
    if "imot.bg" in link:
        return "imot.bg"
    return "unknown"


def to_eur(price_str: str) -> int | None:
    """Връща само изрично посочена EUR стойност; никога не конвертира BGN."""
    if not price_str:
        return None
    raw = str(price_str).replace("\xa0", " ")
    eur_matches = list(re.finditer(
        r'(?<![\d])([\d][\d\s.,]*)(?=\s*(?:€|EUR|евро)(?=\s|$|[^\w]))|'
        r'(?:(?:€|EUR|евро)\s*)([\d][\d\s.,]*)',
        raw, re.I,
    ))
    if not eur_matches:
        return None
    token = next((m.group(1) or m.group(2) for m in eur_matches if m.group(1) or m.group(2)), "")
    token = re.sub(r"\s+", "", token).replace(",", ".")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        token = token.replace(".", "")
    try:
        value = float(token)
        return int(round(value)) if value > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def extract_sqm(text: str) -> int | None:
    """Взема чиста площ само при изричен етикет; не подменя с РЗП/ЗП/обща площ."""
    raw = str(text or "")
    clean_patterns = [
        r'(?:чиста\s+(?:застроена\s+)?площ|чзп|ч\.\s*з\.\s*п\.)\D{0,24}(\d{1,4}(?:[.,]\d{1,2})?)',
        r'(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:кв\.?\s*м\.?|квм|m2|m²|sq\.?\s*m)\s*(?:чиста\s+площ|чзп)',
    ]
    for pattern in clean_patterns:
        match = re.search(pattern, raw, re.I)
        if match:
            try:
                value = float(match.group(1).replace(",", "."))
                if 5 <= value <= 50000:
                    return int(round(value))
            except (TypeError, ValueError, OverflowError):
                pass
    return None


def detect_type(text: str) -> str:
    t = (text or "").lower()
    for ptype, keywords in PROPERTY_TYPES.items():
        if any(kw in t for kw in keywords):
            return ptype
    return "друго"


def is_urgent(text: str) -> str:
    return "YES" if URGENT_RE.search(text or "") else "NO"


def extract_id_from_url(url: str, source: str) -> str:
    if source == "olx":
        m = re.search(r'-(\d+)\.html', url) or re.search(r'/d/[^/]+-(\d+)', url)
    elif source == "imot":
        m = re.search(r'/obiava-([a-z0-9]+)-', url) or re.search(r'adv=(\d+)', url)
    elif source == "alo":
        m = re.search(r'/(\d+)/?$', url) or re.search(r'-(\d+)\.html', url)
    else:
        m = None
    if m:
        return m.group(1)
    return hashlib.md5(url.encode()).hexdigest()[:10]


def click_first(page, selectors: list[str], timeout=4000) -> bool:
    """Пробва списък от селектори за клик. Първо бърза (без чакане) проверка
    дали селекторът изобщо съществува в DOM-а — за да не се чака целия
    `timeout` за всеки от много "опитни" селектори, които не съществуват
    на конкретния сайт (иначе N селектора × timeout се сумират)."""
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                continue
            locator.wait_for(state="visible", timeout=timeout)
            locator.click(timeout=timeout)
            return True
        except Exception:
            pass
    return False


def fill_first(page, selectors: list[str], value: str, timeout=7000) -> bool:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                continue
            locator.wait_for(state="visible", timeout=timeout)
            locator.fill(value, timeout=timeout)
            return True
        except Exception:
            pass
    return False


def has_login_form(page) -> bool:
    selectors = [
        'input[name="username"]',
        'input[name="email"]',
        'input[type="email"]',
        'input[autocomplete="username"]',
        'input[name="password"]',
        'input[type="password"]',
    ]
    for selector in selectors:
        try:
            if page.locator(selector).count():
                return True
        except Exception:
            pass
    return False


def open_olx_login(page):
    entry_urls = [
        OLX_LOGIN_URL,
        "https://www.olx.bg/",
        "https://www.olx.bg/nedvizhimi-imoti/varna/",
    ]
    profile_selectors = [
        'a:has-text("Твоя профил")',
        'button:has-text("Твоя профил")',
        '[role="button"]:has-text("Твоя профил")',
        'a:has-text("Твоят профил")',
        'button:has-text("Твоят профил")',
        '[role="button"]:has-text("Твоят профил")',
        'a:has-text("Моят профил")',
        'button:has-text("Моят профил")',
        'a[href*="login.olx.bg"]',
        'a[href*="/myaccount"]',
        'a[href*="/account"]',
        '[data-testid*="login"]',
        '[data-testid*="account"]',
        '[data-cy*="login"]',
        '[data-cy*="account"]',
    ]

    last_error = None
    for entry_url in dict.fromkeys(entry_urls):
        try:
            page.goto(entry_url, wait_until="domcontentloaded", timeout=30000)
            rand_sleep(2, 4)
            click_first(page, [
                "#onetrust-accept-btn-handler",
                "button[id*='accept']",
                "button:has-text('Accept')",
                "button:has-text('Accept all')",
                "button:has-text('Приемам')",
                "button:has-text('Съгласен')",
                "button:has-text('Разбрах')",
            ], timeout=2500)
            if has_login_form(page):
                return
            if click_first(page, profile_selectors, timeout=6000):
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=15000)
                except Exception:
                    pass
                rand_sleep(2, 4)
                if has_login_form(page) or "login.olx.bg" in page.url:
                    return
        except Exception as e:
            last_error = e

    try:
        page.goto("https://login.olx.bg/", wait_until="domcontentloaded", timeout=30000)
        rand_sleep(2, 4)
    except Exception as e:
        last_error = e

    if last_error and not has_login_form(page):
        raise last_error


def open_imot_login(page):
    """Вход в imot.bg с имейл/парола (IMOT_EMAIL/IMOT_PASSWORD). Нужен е
    само за да ползваме fe_agkinds филтъра (частни лица/строителни фирми/
    инвеститори — виж IMOT_AGKIND_PASSES) — без логин скрейпърът пак
    работи нормално, просто без този филтър (fallback към евристиката по
    текст/маркер, както досега).

    Селекторите по-долу са потвърдени от debug артефакт на реален неуспешен
    run (imot_login_debug.html/png), не са само предположение:
    1. imot.bg използва CookieScript.com за бисквитки — банерът покрива
       цялата страница, докато не се кликне #cookiescript_accept (не е
       OneTrust, затова старите селектори не хващаха нищо).
    2. Формата за вход е вградена в началната страница (<login id=
       "NewLoginPop">), но полетата ѝ (usr/pwd) стоят disabled, докато не
       се избере радио бутон "logtype" — 1 = За агенции, 2 = За частни
       лица. Служебният акаунт на потребителя е регистриран "За агенции"
       (logtype=1) — потвърдено от него, не предположение.
    3. Реалните имена на полетата са name="usr" / name="pwd" (не generic
       "email"/"username"/"password"), а бутонът за вход е <button
       class="loginButton">.
    Ако въпреки това нещо се промени на сайта, вдига грешка и
    scrape_imot() просто продължава без филтъра.
    """
    page.goto(IMOT_LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
    rand_sleep(1, 2)

    click_first(page, [
        "#cookiescript_accept",
        "#cookiescript_reject",
        "#onetrust-accept-btn-handler",
        "button[id*='accept']",
        "button:has-text('Приемете всички')",
        "button:has-text('Приемам')",
        "button:has-text('Съгласен')",
        "button:has-text('Разбрах')",
    ], timeout=4000)
    rand_sleep(0.5, 1)

    if not has_login_form(page):
        click_first(page, [
            'a:has-text("Вход")',
            'button:has-text("Вход")',
            'a[href*="login"]',
            'a:has-text("Вход / Регистрация")',
            'a:has-text("Вход/Регистрация")',
        ], timeout=6000)
        rand_sleep(1, 2)

    # Отключва usr/pwd полетата (стоят в disabled wrapper, докато не се
    # избере тип акаунт). logtype=1 → "За агенции" (служебният акаунт).
    click_first(page, [
        'input[name="logtype"][value="1"]',
        'input[name="logtype"]',
    ], timeout=3000)
    rand_sleep(0.4, 0.8)

    email_filled = fill_first(page, [
        'input[name="usr"]',
        'input[name="username"]',
        'input[name="email"]',
        'input[type="email"]',
        'input[name="user"]',
        'input[id*="user"]',
        'input[id*="email"]',
        'input[autocomplete="username"]',
        'input[placeholder*="имейл"]',
        'input[placeholder*="потребител"]',
    ], IMOT_EMAIL)
    if not email_filled:
        save_debug_page(page, "imot_login_debug")
        raise RuntimeError(f"imot.bg: не намерих поле за имейл/потребител. URL: {page.url}")

    rand_sleep(0.5, 1)

    password_filled = fill_first(page, [
        'input[name="pwd"]',
        '#passwordfield',
        'input[name="password"]',
        'input[type="password"]',
        'input[id*="pass"]',
        'input[autocomplete="current-password"]',
    ], IMOT_PASSWORD)
    if not password_filled:
        save_debug_page(page, "imot_login_debug")
        raise RuntimeError("imot.bg: не намерих поле за парола")

    rand_sleep(0.5, 1)
    clicked_submit = click_first(page, [
        'button.loginButton',
        'button[type="submit"]',
        'input[type="submit"]',
        "button:has-text('Вход')",
        "button:has-text('Влез')",
        'input[value="Вход"]',
    ], timeout=7000)
    if not clicked_submit:
        save_debug_page(page, "imot_login_debug")
        raise RuntimeError("imot.bg: не намерих бутон за вход")

    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    rand_sleep(1, 2)

    body_text = page.inner_text("body")
    if re.search(r'грешна|невалидн|incorrect|invalid|captcha|robot', body_text, re.I):
        save_debug_page(page, "imot_login_debug")
        raise RuntimeError("imot.bg отказа входа или показа captcha/anti-bot проверка")

    # ЗАБЕЛЕЖКА: НЕ ползваме has_login_form() тук — формата за вход на
    # imot.bg е вградена в страницата постоянно (SPA-стил popup), полето
    # за парола си стои в DOM-а дори след успешен вход (само визуално
    # скрито), затова би давало фалшив "неуспех" почти винаги. Търсим
    # позитивен сигнал за успешен вход — линк "Изход" в горното меню —
    # чрез locator (по-точно от груб текст-search в цялата страница).
    logged_in = False
    try:
        logged_in = page.locator('a:has-text("Изход")').count() > 0
    except Exception:
        pass
    if not logged_in:
        save_debug_page(page, "imot_login_debug")
        raise RuntimeError("imot.bg: не виждам линк 'Изход' след опита за вход — вероятно неуспешен вход")


def save_debug_page(page, name: str):
    try:
        page.screenshot(path=f"data/{name}.png", full_page=True)
    except Exception:
        pass
    try:
        with open(f"data/{name}.html", "w", encoding="utf-8") as f:
            f.write(page.content())
    except Exception:
        pass


SELLER_PHONE_SELECTORS = (
    '[data-testid="seller-phone-number"]',
    'a[href^="tel:"], [class*="phone"]',
)


def seller_phone_data(page) -> dict[str, str] | None:
    """Phones from the seller's own element, most specific selector first."""
    for selector in SELLER_PHONE_SELECTORS:
        text = " | ".join(
            f"{el.get_attribute('href') or ''} | {el.inner_text() or ''}"
            for el in page.query_selector_all(selector)
        )
        data = extract_phone_data(text.replace("tel:", " "))
        if data["normalized"]:
            return data
    return None


def reveal_phone(page) -> dict[str, str]:
    data = seller_phone_data(page)
    if data:
        return data

    click_first(page, [
        'button:has-text("Виж номера")',
        'a:has-text("Виж номера")',
        '[role="button"]:has-text("Виж номера")',
        'button:has-text("Виж номер")',
        'a:has-text("Виж номер")',
        '[role="button"]:has-text("Виж номер")',
        'button:has-text("Покажи телефона")',
        'button:has-text("Покажи телефон")',
        'button:has-text("Покажи")',
        'a:has-text("Покажи телефона")',
        'a:has-text("Покажи телефон")',
        'a:has-text("Покажи")',
        '[role="button"]:has-text("Покажи")',
        'button:has-text("Обади се")',
        'a:has-text("Обади се")',
        '[role="button"]:has-text("Обади се")',
        'button:has-text("Виж")',
        'a:has-text("Виж")',
        '[role="button"]:has-text("Виж")',
        'input[value="Виж"]',
        '.phone:has-text("Виж")',
        '[class*="phone"]:has-text("Виж")',
        '[data-testid="show-phone"]',
        '[data-testid*="phone"]',
        '[class*="show-phone"]',
        '[class*="showPhone"]',
        '[data-action*="phone"]',
        'a[href^="tel:"]',
    ], timeout=2500)
    rand_sleep(1.5, 2.5)

    return seller_phone_data(page) or extract_phone_data(page.inner_text("body"))


def is_private(text: str) -> bool:
    if AGENCY_WORDS.search(text or ""):
        return False
    return True


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


# ══════════════════════════════════════════════════════════════════
# OLX.BG
# ══════════════════════════════════════════════════════════════════

OLX_DEAL_PASSES = [
    ("prodazhbi", "продажба"),
    ("naemi", "наем"),
]

OLX_MAX_PRICE_EUR = 100_000_000
OLX_SAFE_RESULT_COUNT_PER_PART = 960


def _iter_total_elements(obj):
    """Yield every totalElements value found anywhere in a JSON structure."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "totalElements":
                yield value
            else:
                yield from _iter_total_elements(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_total_elements(item)


def olx_total_count(page) -> int | None:
    """Read OLX's result total from window.__PRERENDERED_STATE__
    totalElements, falling back to the visible-text regex.

    When several totalElements values exist, prefer listing.listing.totalElements.
    """
    try:
        content = page.content(timeout=5000)
    except Exception:
        content = ""
    if content:
        m = re.search(r'window\.__PRERENDERED_STATE__\s*=\s*(".*?");', content, re.S)
        if m:
            try:
                decoded = json.loads(m.group(1))
            except ValueError:
                decoded = None
            if isinstance(decoded, str):
                try:
                    state = json.loads(decoded)
                except ValueError:
                    state = None
            else:
                state = decoded
            if isinstance(state, dict):
                listing_block = state.get("listing")
                inner = (
                    listing_block.get("listing")
                    if isinstance(listing_block, dict)
                    else None
                )
                candidates = []
                if isinstance(inner, dict) and "totalElements" in inner:
                    candidates.append(inner["totalElements"])
                candidates.extend(_iter_total_elements(state))
                for value in candidates:
                    try:
                        return int(value)
                    except (TypeError, ValueError):
                        continue
    try:
        lines = page.locator("body").inner_text(timeout=5000).splitlines()[:35]
    except Exception:
        return None
    number = r"([0-9][0-9\s\u00a0.,]*)"
    patterns = (
        re.compile(rf"(?:\d+\s*[-–]\s*\d+\s+)?(?:от|of)\s*{number}\s*(?:обяв\w*|резултат\w*|ads|results)?\s*$", re.I),
        re.compile(rf"{number}\s+(?:обяви|обяви общо|резултата|резултати|ads|results)\b", re.I),
    )
    for line in lines:
        for pattern in patterns:
            match = pattern.search(line.strip())
            if not match:
                continue
            digits = re.sub(r"\D", "", match.group(1))
            if digits:
                return int(digits)
    return None


def olx_dynamic_page_limit(total_count: int | None, configured_limit: int, page_size: int = 40) -> int:
    """Avoid truncating OLX results at an arbitrary page cap.

    If OLX exposes its total, calculate the pages needed from the observed
    first-page size. If it does not, keep paging to a high safety ceiling and
    let the first genuinely empty page terminate the pass.
    """
    configured = max(1, int(configured_limit))
    observed_page_size = max(1, int(page_size))
    if total_count is None:
        return max(configured, 2000)
    required = (max(0, int(total_count)) + observed_page_size - 1) // observed_page_size
    return max(configured, required + 1)


def olx_price_url(base_url: str, price_range: tuple[int, int] | None) -> str:
    if price_range is None:
        return base_url
    lower, upper = price_range
    query = urlencode({
        "search[filter_float_price:from]": lower,
        "search[filter_float_price:to]": upper,
    })
    return f"{base_url}&{query}"


def plan_olx_agency_price_ranges(page, base_url: str, page_limit: int):
    """Probe OLX totals and recursively split only oversized agency searches."""
    threshold = min(OLX_SAFE_RESULT_COUNT_PER_PART, max(1, int(page_limit * 40 * 0.8)))
    try:
        page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
        root_total = olx_total_count(page)
        rand_sleep(0.5, 1)
    except PwTimeout:
        return [None], {"verified": False, "reason": "Не успях да прочета общия брой от OLX."}
    if root_total is None:
        return [None], {"verified": False, "reason": "OLX не показа разпознаваем общ брой обяви."}
    if root_total <= threshold:
        return [None], {
            "verified": True,
            "root_total": root_total,
            "covered_total": root_total,
            "parts": 1,
            "reason": "Търсенето е под безопасния праг; ценово разделяне не е нужно.",
        }

    leaves = []
    probes = 0
    failed = []

    def visit(lower: int, upper: int):
        nonlocal probes
        query_url = olx_price_url(base_url, (lower, upper))
        try:
            page.goto(query_url, wait_until="domcontentloaded", timeout=30000)
            total = olx_total_count(page)
            rand_sleep(0.5, 1)
        except PwTimeout:
            total = None
        probes += 1
        if total is None:
            failed.append(f"OLX не показа брой за диапазона {lower}-{upper} EUR")
            return
        if total <= threshold:
            leaves.append(((lower, upper), total))
            return
        if lower >= upper:
            failed.append(f"Диапазонът {lower}-{upper} EUR остава над безопасния праг")
            return
        middle = (lower + upper) // 2
        visit(lower, middle)
        visit(middle + 1, upper)

    visit(0, OLX_MAX_PRICE_EUR)
    covered_total = sum(total for _, total in leaves)
    gap_percent = abs(covered_total - root_total) / root_total * 100 if root_total else 0
    verified = bool(leaves) and not failed and gap_percent <= 2
    reason = "; ".join(failed)
    if not reason and gap_percent > 2:
        reason = (
            f"Сборът на ценовите диапазони ({covered_total}) се различава от "
            f"общия брой на OLX ({root_total}) с {gap_percent:.1f}% — възможни са "
            "обяви без цена или припокриващи се/неподдържани филтри."
        )
    return [price_range for price_range, _ in leaves], {
        "verified": verified,
        "root_total": root_total,
        "covered_total": covered_total,
        "parts": len(leaves),
        "probes": probes,
        "gap_percent": round(gap_percent, 2),
        "reason": reason,
    }


def scrape_olx(context, report=None) -> list[dict]:
    rows = []
    page = context.new_page()
    olx_logged_in = False

    # Вход с акаунт - по подразбиране е изключен, защото OLX блокира automation login.
    if not OLX_FETCH_PHONES:
        print("  OLX: телефоните са изключени (OLX_FETCH_PHONES=0)")
    elif OLX_STORAGE_STATE_B64 or BROWSER_STORAGE_STATE_B64:
        olx_logged_in = True
        print("  OLX: използвам запазена login сесия")
    elif OLX_FETCH_PHONES and OLX_EMAIL and OLX_PASSWORD:
        print("  OLX: влизане в акаунт...")
        try:
            open_olx_login(page)
            rand_sleep(1, 2)

            click_first(page, [
                "#onetrust-accept-btn-handler",
                "button[id*='accept']",
                "button:has-text('Accept')",
                "button:has-text('Accept all')",
                "button:has-text('Приемам')",
                "button:has-text('Съгласен')",
                "button:has-text('Разбрах')",
            ], timeout=3000)

            email_filled = fill_first(page, [
                'input[name="username"]',
                'input[name="email"]',
                'input[type="email"]',
                'input[type="text"]',
                'input[placeholder*="mail"]',
                'input[placeholder*="имейл"]',
                'input[placeholder*="телефон"]',
                'input[autocomplete="username"]',
                'input[data-testid*="email"]',
                'input[data-testid*="username"]',
                '#username',
                '#email',
            ], OLX_EMAIL)
            if not email_filled:
                save_debug_page(page, "olx_login_debug")
                raise RuntimeError(f"Не намерих поле за email/username. URL: {page.url}")

            rand_sleep(0.5, 1)

            password_filled = fill_first(page, [
                'input[name="password"]',
                'input[type="password"]',
                'input[autocomplete="current-password"]',
                'input[data-testid*="password"]',
                '#password',
            ], OLX_PASSWORD)
            if not password_filled:
                save_debug_page(page, "olx_login_debug")
                raise RuntimeError("Не намерих поле за парола на OLX login страницата")

            rand_sleep(0.5, 1)
            clicked_submit = click_first(page, [
                'button[data-testid="login-submit-button"]',
                'button[type="submit"]',
                "button:has-text('Вход')",
                "button:has-text('Влез')",
                "button:has-text('Login')",
                "button:has-text('Log in')",
            ], timeout=7000)
            if not clicked_submit:
                save_debug_page(page, "olx_login_debug")
                raise RuntimeError("Не намерих бутон за вход на OLX login страницата")

            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass
            rand_sleep(2, 4)

            body_text = page.inner_text("body")
            if re.search(r'грешна|невалидн|incorrect|invalid|captcha|robot', body_text, re.I):
                save_debug_page(page, "olx_login_debug")
                raise RuntimeError("OLX отказа входа или показа captcha/anti-bot проверка")

            olx_logged_in = True
            print("  OLX: влязохме успешно")
        except Exception as e:
            print(f"  OLX login грешка: {e}")
            print(f"  OLX login debug: data/olx_login_debug.png и data/olx_login_debug.html")

    # OLX се обхожда единствено през private потока.
    for deal_path, deal_label in OLX_DEAL_PASSES:
        for private_business_qs, seller_label in OLX_SELLER_PASSES:
            pass_page_limit = (
                MAX_OLX_PRIVATE_RENT_PAGES if deal_label == "наем"
                else MAX_OLX_PRIVATE_PAGES
            )
            if pass_page_limit < 1:
                continue
            base_search_url = (
                f"https://www.olx.bg/nedvizhimi-imoti/{deal_path}/varna/"
                f"?currency=EUR&search%5Bprivate_business%5D={private_business_qs}"
                "&search%5Border%5D=created_at:desc"
            )
            price_plan = [None]
            coverage = {"verified": True}
            if seller_label == "агенция":
                price_plan, coverage = plan_olx_agency_price_ranges(
                    page, base_search_url, pass_page_limit
                )
                if not coverage.get("verified"):
                    print(f"  OLX/{deal_label}/агенция: диапазоните не са потвърдени: "
                          f"{coverage.get('reason', 'неизвестна причина')}")

            deal_rows_start = len(rows)
            for part_index, price_range in enumerate(price_plan, start=1):
                base_url = olx_price_url(base_search_url, price_range)
                pass_name = f"{deal_label}/{seller_label}"
                if price_range is not None:
                    lower, upper = price_range
                    pass_name += f"/цена-{lower}-{upper}"
                if report is not None:
                    record_pass_start(report, "olx.bg", pass_name)
                current_page = 1
                while current_page <= pass_page_limit:
                    url = base_url if current_page == 1 else f"{base_url}&page={current_page}"
                    print(f"  OLX/{deal_label}/{seller_label} стр.{current_page}")
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        # Скрол за lazy load
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight/2)")
                        rand_sleep(0.5, 1)
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        rand_sleep(1, 2)
                    except PwTimeout:
                        print("  OLX: timeout")
                        if report is not None:
                            record_timeout(report, "olx.bg", pass_name, "timeout при зареждане на страница")
                        break

                    cards = page.query_selector_all('[data-cy="l-card"]')
                    if current_page == 1:
                        advertised_total = olx_total_count(page)
                        observed_page_size = len(cards) or 40
                        calculated_limit = olx_dynamic_page_limit(
                            advertised_total, pass_page_limit, observed_page_size
                        )
                        if calculated_limit > pass_page_limit:
                            print(
                                f"  OLX/{deal_label}: разширявам обхода до "
                                f"{calculated_limit} страници "
                                f"(OLX обявява {advertised_total} резултата)."
                            )
                            pass_page_limit = calculated_limit
                    if report is not None:
                        record_page(report, "olx.bg", pass_name, current_page,
                                    pass_page_limit, bool(cards))
                        checkpoint_report(report, SCRAPE_REPORT_PATH)
                    if not cards:
                        if report is not None:
                            record_pass_stop(report, "olx.bg", pass_name,
                                             "празна първа страница" if current_page == 1 else "край на резултатите")
                        # Спираме само когато страницата реално няма карти — не
                        # разчитаме на бутона "напред" (виж бележката за imot.bg
                        # по-долу: понякога липсва в отговора към бота дори когато
                        # следваща страница има резултати; същият риск важи и тук).
                        break

                    for card in cards:
                        try:
                            link_el = card.query_selector('a[href*="/d/"]')
                            link = link_el.get_attribute("href") if link_el else ""
                            if not link:
                                if report is not None:
                                    record_parse_error(report, "olx.bg", pass_name)
                                continue
                            if not link.startswith("http"):
                                link = "https://www.olx.bg" + link

                            title_el = card.query_selector('[data-cy="ad-card-title"]')
                            title = title_el.inner_text().strip() if title_el else ""

                            price_el = card.query_selector('[data-testid="ad-price"]')
                            price_raw = price_el.inner_text().strip() if price_el else ""

                            loc_el = card.query_selector('[data-testid="location-date"]')
                            loc_raw = loc_el.inner_text().strip() if loc_el else ""
                            loc, date_raw = parse_olx_location_date(loc_raw)

                            img_el = card.query_selector("img[src]")
                            img = img_el.get_attribute("src") if img_el else ""

                            eur = to_eur(price_raw)

                            phone = ""
                            phone_original = ""
                            phone_needs_review = ""
                            sqm = None
                            desc_full = title
                            try:
                                detail = context.new_page()
                                detail.goto(link, wait_until="domcontentloaded", timeout=20000)
                                rand_sleep(1, 2)

                                detail_text = detail.inner_text("body")
                                sqm = extract_sqm(f"{title} {detail_text}")

                                # Детайлната страница съдържа изписаната от OLX локация.
                                # Предпочитаме я пред текста на картата, който често е съкратен.
                                detail_loc_el = detail.query_selector('[data-testid="location-date"]')
                                if detail_loc_el:
                                    detail_loc, detail_date = parse_olx_location_date(detail_loc_el.inner_text())
                                    if detail_loc:
                                        loc = detail_loc
                                    if detail_date:
                                        date_raw = detail_date

                                # Забележка: тук НЕ ползваме широк ':has-text("Описание")' селектор —
                                # той понякога захваща цялото меню/навигацията на страницата вместо
                                # само описанието на обявата (оттам "Бизнеси, Стаи, Услуги" боклук в текста).
                                desc_el = detail.query_selector('[data-cy="ad_description"], [data-testid="ad-description"]')
                                if desc_el:
                                    desc_full = clean_text(strip_nav_junk(f"{title} | {desc_el.inner_text()}"), 600)

                                # Телефон — само ако сме влезли в акаунт
                                if olx_logged_in:
                                    phone_data = reveal_phone(detail)
                                    phone = phone_data["normalized"]
                                    phone_original = phone_data["raw"]
                                    phone_needs_review = phone_data["needs_review"]

                                detail.close()
                            except Exception:
                                pass

                            ppm = round(eur / sqm, 2) if eur and sqm else None

                            row = {
                                "Цена":        eur,
                                "Площ_квм":   sqm,
                                "Цена_на_квм": ppm,
                                "Локация":    loc,
                                "Описание":   desc_full,
                                "Линк":       link,
                                "Снимка_URL": img,
                                "Дата_обява": date_raw,
                                "Източник":   link,
                                "ID_обява":   extract_id_from_url(link, "olx"),
                                "Спешност":   is_urgent(desc_full),
                                "Телефон":    phone,
            "Телефон_оригинал": phone_original,
            "Телефон_за_проверка": phone_needs_review,
                                "Тип_имот":   detect_type(desc_full),
                                "Тип_продавач": seller_label,
                                "Тип_сделка": deal_label,
                                "Ново_строителство": "YES" if is_new_build(desc_full) else "",
                                "От_инвеститор": "YES" if is_from_investor(desc_full) else "",
                            }
                            rows.append(row)
                            checkpoint_listing("olx.bg", pass_name, row)
                            if report is not None:
                                record_listing(report, "olx.bg", pass_name)
                        except Exception as e:
                            print(f"  OLX card грешка: {e}")
                            if report is not None:
                                record_parse_error(report, "olx.bg", pass_name)

                    if report is not None:
                        checkpoint_report(report, SCRAPE_REPORT_PATH)

                    # ЗАБЕЛЕЖКА: спираме само когато страницата няма карти (виж по-горе)
                    # — не разчитаме на пагинационния бутон "напред".
                    if current_page >= pass_page_limit:
                        if report is not None:
                            record_pass_stop(report, "olx.bg", pass_name, "page_limit_with_results")
                        break
                    current_page += 1
                    rand_sleep(2, 3)

            if seller_label == "агенция":
                identifiers = {
                    str(row.get("ID_обява") or row.get("Източник") or "")
                    for row in rows[deal_rows_start:]
                }
                identifiers.discard("")
                coverage["observed_unique"] = len(identifiers)
                root_total = coverage.get("root_total")
                if root_total:
                    observed_gap = abs(len(identifiers) - root_total) / root_total * 100
                    coverage["observed_gap_percent"] = round(observed_gap, 2)
                    coverage["verified"] = bool(coverage.get("verified")) and observed_gap <= 2
                    if observed_gap > 2 and not coverage.get("reason"):
                        coverage["reason"] = (
                            f"Събрани са {len(identifiers)} уникални обяви при "
                            f"обявени от OLX {root_total} ({observed_gap:.1f}% разлика)."
                        )
                if report is not None:
                    report["sites"]["olx.bg"].setdefault("agency_coverage", {})[
                        deal_label
                    ] = coverage

    page.close()
    print(f"  OLX: {len(rows)} обяви")
    return rows


# ══════════════════════════════════════════════════════════════════
# ALO.BG
# ══════════════════════════════════════════════════════════════════

# Категорийните адреси на ALO се различават между "продажби" и "наеми"
# раздела (проверено на живо, не е просто добавен суфикс) — напр. продажби
# "apartamenti-stai" срещу наеми "apartamenti", продажби "garaji-parkomesta"
# срещу наеми "garaji-parkingi-parkomesta".
ALO_DEAL_PASSES = [
    ("imoti-prodajbi", "продажба", [
        "apartamenti-stai",
        "kashti-vili",
        "parceli-za-zastroiavane-investicionni-proekti",
        "garaji-parkomesta",
        "magazini-ofisi",
        "zemedelska-zemia-gradini-lozia-gora",
        "promishleni-pomeshtenia-skladove",
        "zavedenia",
        "hoteli-pochivni-stancii",
    ]),
    ("imoti-naemi", "наем", [
        "apartamenti",
        "kashti-vili",
        "garaji-parkingi-parkomesta",
        "magazini-ofisi",
        "promishleni-pomeshtenia-skladove",
        "parceli-tereni",
        "zavedenia",
        "hoteli-pochivni-stancii",
    ]),
]
# ALO: използва се само порталният филтър user_type=user („Частни обяви“).
# Не се изпълнява отделен обход за агенции/фирми.
ALO_VARNA_QS = "user_type=user&location_ids=554&region_id=3"


def scrape_alo(context, report=None) -> list[dict]:
    """Сайтът смени изцяло структурата си (стар URL /obiavi/nedvizhimi-imoti/varna/
    вече връща 404). Ново: отделна категория на тип имот + филтър по регион/град
    чрез query параметри region_id/location_ids (Варна = 3/554) и филтър за
    частни обяви user_type=user. Запазената ALO сесия се зарежда от
    ALO_STORAGE_STATE_B64 или общия BROWSER_STORAGE_STATE_B64."""
    rows = []
    page = context.new_page()

    for deal_path, deal_label, categories in ALO_DEAL_PASSES:
        for category in categories:
            pass_name = f"{deal_label}/{category}"
            if report is not None:
                record_pass_start(report, "alo.bg", pass_name)
            base_url = f"https://www.alo.bg/obiavi/{deal_path}/{category}/?{ALO_VARNA_QS}"
            current_page = 1
            while current_page <= MAX_ALO_PAGES:
                url = base_url if current_page == 1 else f"{base_url}&page={current_page}"
                print(f"  ALO/{deal_label}/{category} стр.{current_page}")
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    rand_sleep(1, 2)
                except PwTimeout:
                    print("  ALO: timeout")
                    if report is not None:
                        record_timeout(report, "alo.bg", pass_name, "timeout при зареждане на страница")
                    break

                cards = page.query_selector_all(".listvip-item, .listtop-item")
                if report is not None:
                    record_page(report, "alo.bg", pass_name, current_page,
                                MAX_ALO_PAGES, bool(cards))
                if not cards:
                    if current_page == 1:
                        print(f"  ALO/{deal_label}/{category}: няма обяви за Варна")
                    if report is not None:
                        record_pass_stop(report, "alo.bg", pass_name,
                                         "празна категория" if current_page == 1 else "край на резултатите")
                    break

                for card in cards:
                    try:
                        link_el = card.query_selector("a[href]")
                        link = link_el.get_attribute("href") if link_el else ""
                        if not link:
                            if report is not None:
                                record_parse_error(report, "alo.bg", pass_name)
                            continue
                        if not link.startswith("http"):
                            link = "https://www.alo.bg" + link

                        title_el = card.query_selector(".listvip-item-title, .listtop-item-title")
                        title = title_el.inner_text().strip() if title_el else ""

                        publisher = extract_alo_publisher(card)

                        loc_el = card.query_selector(".listvip-item-address, .listtop-item-address")
                        loc = loc_el.inner_text().strip() if loc_el else "Варна"

                        price_raw = extract_alo_param(card, "Цена")
                        ppm_raw = extract_alo_param(card, "за кв.м")
                        type_raw = extract_alo_param(card, "Вид на имота")
                        sqm_raw = extract_alo_param(card, "Квадратура")

                        eur = to_eur(price_raw)
                        if price_raw and eur is None:
                            if not re.search(r"по\s+договаряне|при\s+запитване|не\s+е\s+посочена", price_raw, re.I):
                                if report is not None:
                                    record_parse_error(report, "alo.bg", pass_name)
                        elif not price_raw and report is not None:
                            site_report = report["sites"]["alo.bg"]
                            site_report["missing_price"] = site_report.get("missing_price", 0) + 1

                        sqm = extract_sqm(sqm_raw) or extract_sqm(title)
                        ppm_match = re.search(r'([\d.,]+)\s*€/кв\.?м', ppm_raw, re.I)
                        ppm = float(ppm_match.group(1).replace(",", ".")) if ppm_match else None

                        desc_el = card.query_selector(".listvip-desc, .listtop-desc")
                        desc_full = clean_text(strip_nav_junk(f"{title} | {desc_el.inner_text() if desc_el else ''}"), 600)
                        seller_label = classify_alo_seller(publisher, desc_full)
                        # Филтърът user_type=user ограничава резултатите до частни обяви;
                        # известните фирмени податели се изключват допълнително.
                        # Неизвестните не се преименуват на потвърдени частни лица.
                        if seller_label == "агенция":
                            continue
                        img_el = card.query_selector("img.listvip-image-img, img.listtop-image-img")
                        img = img_el.get_attribute("src") if img_el else ""
                        if img and not img.startswith("http"):
                            img = "https://www.alo.bg/" + img.lstrip("/")

                        # Отваряме детайл страница за телефон (и площ ако липсва)
                        phone = ""
                        phone_original = ""
                        phone_needs_review = ""
                        try:
                            detail = context.new_page()
                            detail.goto(link, wait_until="domcontentloaded", timeout=20000)
                            rand_sleep(1.5, 2.5)

                            detail_text = detail.inner_text("body")
                            if not sqm:
                                sqm = extract_sqm(detail_text)

                            phone_data = reveal_phone(detail)
                            phone = phone_data["normalized"]
                            phone_original = phone_data["raw"]
                            phone_needs_review = phone_data["needs_review"]
                            detail.close()
                        except Exception:
                            pass

                        ppm = ppm or (round(eur / sqm, 2) if eur and sqm else None)

                        row = {
                            "Цена":        eur,
                            "Площ_квм":   sqm,
                            "Цена_на_квм": ppm,
                            "Локация":    loc,
                            "Описание":   desc_full,
                            "Линк":       link,
                            "Снимка_URL": img,
                            "Дата_обява": "",
                            "Източник":   link,
                            "ID_обява":   extract_id_from_url(link, "alo"),
                            "Спешност":   is_urgent(desc_full),
                            "Телефон":    phone,
            "Телефон_оригинал": phone_original,
            "Телефон_за_проверка": phone_needs_review,
                            "Тип_имот":   detect_type(f"{type_raw} {desc_full}"),
                            "Тип_продавач": seller_label,
                            "Тип_сделка": deal_label,
                            "Ново_строителство": "YES" if is_new_build(desc_full) else "",
                            # Евристичен сигнал от текста/подателя; не е сайтов филтър.
                            "От_инвеститор": "YES" if is_from_investor(desc_full, publisher) else "",
                        }
                        rows.append(row)
                        checkpoint_listing("alo.bg", pass_name, row)
                        if report is not None:
                            record_listing(report, "alo.bg", pass_name)
                    except Exception as e:
                        print(f"  ALO card грешка: {e}")
                        if report is not None:
                            record_parse_error(report, "alo.bg", pass_name)

                if report is not None:
                    checkpoint_report(report, SCRAPE_REPORT_PATH)
                if current_page >= MAX_ALO_PAGES:
                    if report is not None:
                        record_pass_stop(report, "alo.bg", pass_name, "page_limit_with_results")
                    break
                current_page += 1
                rand_sleep(2, 3)

    page.close()
    print(f"  ALO: {len(rows)} обяви")
    return rows


# ══════════════════════════════════════════════════════════════════
# IMOT.BG
# ══════════════════════════════════════════════════════════════════

IMOT_DEAL_PASSES = [
    ("prodazhbi", "продажба"),
    ("naemi", "наем"),
]

# fe_agkinds — реален сайтов филтър на imot.bg за тип продавач. Потвърден на
# живо (докато сесията е логната, виж README): 0 = частни лица, 2 =
# строителни фирми, 4 = инвеститори. Работи само за продажби (prodazhbi) —
# не сме проверявали дали важи и за наеми, затова не го пробваме там.
IMOT_AGKIND_PASSES = [
    (0, "частно лице", False),
    # REMI seller_type поддържа private/agency/unknown; строителите и
    # инвеститорите са една група чрез От_инвеститор=YES.
    (2, "агенция", True),
    (4, "агенция", True),
]
IMOT_EXCLUDED_SELLER_RE = re.compile(
    r"\bбан(?:ка|ки|ката|ките)\b|\bбанков\w*\b|"
    r"(?<!\w)ч\.?\s*с\.?\s*и\.?(?!\w)|"
    r"частен\s+съдебен\s+изпълнител|съдебен\s+изпълнител",
    re.I,
)


def classify_imot_seller(seller_marker: bool, seller_override: str | None = None) -> str:
    """Без sites-филтър липсата на .seller не доказва, че подателят е частно лице."""
    if seller_override:
        return seller_override
    return "агенция" if seller_marker else "неидентифициран"


def _scrape_imot_pages(page, context, base_url: str, deal_label: str, pass_label: str,
                        seller_override: str | None = None, investor_override: bool | None = None,
                        report=None) -> list[dict]:
    """Обхожда страниците на едно търсене в imot.bg (един URL + пагинация) и
    връща списък от редове. Изведена е отделно, защото я викаме по няколко
    пъти с различни URL-и — веднъж без филтър (общо търсене) и, ако сме
    логнати, по веднъж на всеки fe_agkinds филтър (виж IMOT_AGKIND_PASSES).

    seller_override/investor_override: когато идват от логнат fe_agkinds
    филтър, знаем типа продавач и дали е инвеститор/строител СИГУРНО от
    самия сайт — пренебрегваме локалната евристика (".seller" маркер/
    ключови думи в текста) за тези редове.
    """
    rows = []
    current_page = 1
    if report is not None:
        record_pass_start(report, "imot.bg", pass_label)
    while current_page <= MAX_IMOT_PAGES:
        if current_page == 1:
            url = base_url
        elif "?" in base_url:
            path, query = base_url.split("?", 1)
            url = f"{path}/p-{current_page}?{query}"
        else:
            url = f"{base_url}/p-{current_page}?sort=2"
        print(f"  imot.bg/{pass_label} стр.{current_page}")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            rand_sleep(1, 2)
        except PwTimeout:
            # Единичен timeout (особено на стр.1) не бива да гърми цялото
            # минаване — пробваме веднъж пак, преди да се откажем от тази
            # категория/pass (виж run #61: продажбите пропаднаха изцяло
            # заради timeout точно на стр.1, без повторен опит).
            print("  imot.bg: timeout, повторен опит...")
            rand_sleep(2, 4)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                rand_sleep(1, 2)
            except PwTimeout:
                print("  imot.bg: timeout пак — прескачам")
                if report is not None:
                    record_timeout(report, "imot.bg", pass_label,
                                   "два последователни timeout-а при зареждане")
                break

        cards = page.query_selector_all(".ads2023 > div.item")
        if report is not None:
            record_page(report, "imot.bg", pass_label, current_page,
                        MAX_IMOT_PAGES, bool(cards))
        if not cards:
            print("  imot.bg: няма повече")
            if report is not None:
                record_pass_stop(report, "imot.bg", pass_label,
                                 "празна първа страница" if current_page == 1 else "край на резултатите")
            save_debug_page(page, f"imot_page_{current_page}_debug")
            break

        page_count = 0
        for card in cards:
            try:
                card_text = card.inner_text()
                if IMOT_EXCLUDED_SELLER_RE.search(card_text):
                    continue
                seller_marker = card.query_selector(".seller") is not None
                seller_label = classify_imot_seller(seller_marker, seller_override)

                title_el = card.query_selector(".zaglavie a.title")
                if not title_el:
                    if report is not None:
                        record_parse_error(report, "imot.bg", pass_label)
                    continue

                link = title_el.get_attribute("href") or ""
                if link.startswith("//"):
                    link = "https:" + link
                elif link.startswith("/"):
                    link = "https://www.imot.bg" + link

                type_title = title_el.evaluate(
                    "el => Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim()"
                )

                loc_el = card.query_selector(".zaglavie a.title location")
                loc = loc_el.inner_text().strip() if loc_el else "Варна"

                price_el = card.query_selector(".zaglavie .price div")
                price_raw = price_el.inner_text().strip() if price_el else ""
                eur = to_eur(price_raw)

                info_el = card.query_selector(".info")
                info_text = info_el.inner_text().strip() if info_el else ""

                phone_data = extract_phone_data(info_text)
                phone = phone_data["normalized"]
                phone_original = phone_data["raw"]
                phone_needs_review = phone_data["needs_review"]
                sqm = extract_sqm(f"{type_title} {info_text}")
                ppm = round(eur / sqm, 2) if eur and sqm else None

                # Описание без номера накрая (телефонът вече е отделна колона)
                desc_clean = PHONE_CANDIDATE_RE.sub("", info_text)
                desc_clean = re.sub(r',?\s*тел\.:\s*$', "", desc_clean).strip(" ,")
                full_desc = clean_text(strip_nav_junk(f"{type_title}, {loc} | {desc_clean}"), 800)

                # По подразбиране описанието на imot.bg е само краткото резюме
                # от страницата със списъка (сайтът не показва пълния текст там).
                # При IMOT_FETCH_FULL_DESC=1 пробваме да вземем и пълния текст
                # от детайлната страница — селекторите по-долу не са потвърдени
                # "на живо" (виж README), затова е best-effort с fallback към
                # горното резюме, ако нищо не съвпадне.
                if IMOT_FETCH_FULL_DESC and link:
                    try:
                        detail = context.new_page()
                        detail.goto(link, wait_until="domcontentloaded", timeout=15000)
                        rand_sleep(0.8, 1.5)
                        for sel in ['.description', '#description_div', '[itemprop="description"]',
                                    '.obiava-description', '.text-content']:
                            desc_el = detail.query_selector(sel)
                            if desc_el:
                                txt = clean_text(strip_nav_junk(desc_el.inner_text()))
                                if len(txt) > 40:
                                    full_desc = clean_text(f"{type_title}, {loc} | {txt}", 800)
                                    break
                        detail.close()
                    except Exception:
                        pass

                img_el = card.query_selector(".photo img.pic")
                img = img_el.get_attribute("src") or "" if img_el else ""
                if img.startswith("//"):
                    img = "https:" + img

                is_new = card.query_selector("new strong") is not None

                # Тип имот — първо по заглавието на imot.bg (по-точно),
                # после fallback към общата детекция по текст
                title_up = type_title.upper()
                if "ГАРАЖ" in title_up or "ПАРКОМЯСТО" in title_up:
                    prop_type = "гараж"
                elif "ПАРЦЕЛ" in title_up:
                    prop_type = "парцел"
                elif "КЪЩА" in title_up or "ВИЛА" in title_up:
                    prop_type = "къща"
                elif "ОФИС" in title_up:
                    prop_type = "офис"
                elif any(w in title_up for w in ("МАГАЗИН", "СКЛАД", "ЗАВЕДЕНИЕ", "ХОТЕЛ", "ПРОМ.")):
                    prop_type = "търговски"
                elif "СТАЕН" in title_up or "МЕЗОНЕТ" in title_up or "АТЕЛИЕ" in title_up:
                    prop_type = "апартамент"
                else:
                    prop_type = detect_type(f"{type_title} {info_text}")

                if investor_override is not None:
                    is_investor = investor_override
                else:
                    # Няма потвърден селектор за име на фирма/публикуващ на
                    # imot.bg извън логнатия fe_agkinds филтър — детекцията
                    # тук разчита само на текста на описанието.
                    is_investor = is_from_investor(full_desc)

                row = {
                    "Цена":        eur,
                    "Площ_квм":   sqm,
                    "Цена_на_квм": ppm,
                    "Локация":    loc,
                    "Описание":   full_desc,
                    "Линк":       link,
                    "Снимка_URL": img,
                    "Дата_обява": "Нова обява" if is_new else "",
                    "Източник":   link,
                    "ID_обява":   extract_id_from_url(link, "imot"),
                    "Спешност":   is_urgent(full_desc),
                    "Телефон":    phone,
            "Телефон_оригинал": phone_original,
            "Телефон_за_проверка": phone_needs_review,
                    "Тип_имот":   prop_type,
                    "Тип_продавач": seller_label,
                    "Тип_сделка": deal_label,
                    "Ново_строителство": "YES" if is_new_build(full_desc) else "",
                    "От_инвеститор": "YES" if is_investor else "",
                }
                rows.append(row)
                checkpoint_listing("imot.bg", pass_label, row)
                page_count += 1
                if report is not None:
                    record_listing(report, "imot.bg", pass_label)
            except Exception as e:
                print(f"  imot.bg card грешка: {e}")
                if report is not None:
                    record_parse_error(report, "imot.bg", pass_label)

        if report is not None:
            checkpoint_report(report, SCRAPE_REPORT_PATH)
        print(f"  imot.bg/{pass_label}: {page_count} обяви на стр.{current_page}")

        # ЗАБЕЛЕЖКА: спираме САМО когато страницата няма карти (виж по-горе).
        # Преди тук проверявахме и линка "Напред" (a.next) и спирахме ако липсва,
        # но той понякога не се появява в отговора към бота дори когато следващата
        # страница реално има резултати — затова вече не разчитаме на него.
        if current_page >= MAX_IMOT_PAGES:
            if report is not None:
                record_pass_stop(report, "imot.bg", pass_label, "page_limit_with_results")
            break
        current_page += 1
        rand_sleep(2, 4)

    return rows


def scrape_imot(context, report=None) -> list[dict]:
    """Обхожда списъка с обяви (без да отваря всяка обява поотделно)."""
    rows = []
    page = context.new_page()

    imot_logged_in = False
    if IMOT_EMAIL and IMOT_PASSWORD:
        print("  imot.bg: влизане в акаунт (за fe_agkinds филтъра)...")
        try:
            open_imot_login(page)
            imot_logged_in = True
            print("  imot.bg: вход успешен")
        except Exception as e:
            print(f"  imot.bg: неуспешен вход ({e}) — продължавам без fe_agkinds филтъра")

    for deal_path, deal_label in IMOT_DEAL_PASSES:
        base_url = f"https://www.imot.bg/obiavi/{deal_path}/grad-varna"

        # fe_agkinds филтърът е потвърден само за продажби (виж README) — не
        # го пробваме за наеми, за да не гадаем непроверено поведение там.
        # Тези минавания вървят ПРЕДИ общото търсене по-долу — при
        # дедупликация по линк в main() печели първото срещане на дадена
        # обява, затова по-надеждният таг (от сайта) трябва да е първи.
        if imot_logged_in and deal_path == "prodazhbi":
            for agkind_val, seller_label, is_investor in IMOT_AGKIND_PASSES:
                agkind_url = f"{base_url}?sort=2&fe_agkinds={agkind_val}~"
                pass_label = f"{deal_label}/fe_agkinds={agkind_val}"
                rows += _scrape_imot_pages(
                    page, context, agkind_url, deal_label, pass_label,
                    seller_override=seller_label, investor_override=is_investor,
                    report=report,
                )

        # Общо търсене без филтър — покрива и всичко извън fe_agkinds
        # категориите по-горе (обикновени агенции), и изцяло наемите.
        rows += _scrape_imot_pages(page, context, base_url, deal_label, deal_label,
                                   report=report)

    page.close()
    print(f"  imot.bg: {len(rows)} обяви общо")
    return rows


# ══════════════════════════════════════════════════════════════════
# ГЛАВНА ФУНКЦИЯ
# ══════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════
# СНИМКИ (само заглавна) — сваляне и локално съхранение в data/photos/
# ══════════════════════════════════════════════════════════════════
PHOTOS_DIR = "data/photos"
CHECKPOINT_DIR = os.environ.get("SCRAPE_CHECKPOINT_DIR", "data/staging/checkpoints")
SCRAPE_REPORT_PATH = os.environ.get("SCRAPE_REPORT_PATH", "data/scrape_report.json")
MAX_NEW_PHOTOS_PER_RUN = int(os.environ.get("MAX_NEW_PHOTOS_PER_RUN", "400"))
PHOTO_DOWNLOAD_TIMEOUT = 8
PHOTO_MAX_BYTES = 700_000  # предпазна мярка срещу подозрително големи файлове


def checkpoint_listing(site: str, pass_name: str, row: dict) -> None:
    """Durably append each parsed listing so an interrupted pass keeps its data."""
    scrub_row(row)  # in place: the same dict goes into the CSV
    site_dir = os.path.join(CHECKPOINT_DIR, site.replace(".", "_"))
    os.makedirs(site_dir, exist_ok=True)
    pass_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", pass_name).strip("_")[:48] or "pass"
    pass_hash = hashlib.sha1(pass_name.encode("utf-8")).hexdigest()[:10]
    path = os.path.join(site_dir, f"{pass_slug}-{pass_hash}.jsonl")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def checkpoint_report(report, path):
    """Refresh diagnostics after each completed result page while scrape runs."""
    report["checkpoint_directory"] = CHECKPOINT_DIR
    report["checkpoint_rows"] = sum(
        int(pass_data.get("listings", 0))
        for site_data in report.get("sites", {}).values()
        for pass_data in site_data.get("passes", {}).values()
    )
    report["state"] = "running"
    write_diagnostics(report, path=path, complete=False)


def _photo_local_name(key: str) -> str:
    h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return f"{h}.jpg"


def download_cover_photos(df: "pd.DataFrame"):
    """
    Сваля само ЗАГЛАВНАТА снимка на всяка обява (по колона "Снимка_URL")
    в data/photos/ — не цялата галерия. Правим това, защото директният
    хотлинк към CDN-овете на изходните сайтове не се показва в дашборда
    (блокиран от CSP там), а GitHub Actions runner-ите имат нормален
    интернет достъп, докато облачната среда на Claude няма достъп до
    тези CDN хостове.

    Предпазни мерки за да не удари GitHub Actions timeout-а (180 мин):
      - ако локалният файл вече съществува от предишен run, не сваля
        повторно — обявите, които стоят активни няколко дни, не бият
        мрежата всеки път;
      - лимит MAX_NEW_PHOTOS_PER_RUN нови сваляния на run — остатъкът
        се доверсва в следващите дни;
      - паралелно сваляне (ThreadPoolExecutor), кратък timeout по обява;
      - всяка грешка по отделна снимка се поглъща тихо — никога не
        трябва да събори целия scrape.

    Връща pd.Series (същия индекс като df) с релативен път
    ("data/photos/xxxx.jpg") или "" при липса/неуспех.
    """
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    result = pd.Series([""] * len(df), index=df.index, dtype="object")
    to_fetch = []

    for idx, row in df.iterrows():
        url = row.get("Снимка_URL")
        if not url or (isinstance(url, float) and pd.isna(url)):
            continue
        url = str(url).strip()
        if not url.startswith("http"):
            continue
        local_name = _photo_local_name(str(row.get("Линк") or url))
        local_path = f"{PHOTOS_DIR}/{local_name}"
        if os.path.exists(local_path):
            result.at[idx] = local_path
            continue
        to_fetch.append((idx, url, local_path))

    if not to_fetch:
        return result

    batch = to_fetch[:MAX_NEW_PHOTOS_PER_RUN]
    skipped = len(to_fetch) - len(batch)

    def _fetch_one(item):
        idx, url, local_path = item
        try:
            resp = requests.get(
                url, timeout=PHOTO_DOWNLOAD_TIMEOUT,
                headers={"User-Agent": random.choice(USER_AGENTS)},
            )
            if resp.status_code != 200:
                return idx, None
            content = resp.content
            if not content or len(content) > PHOTO_MAX_BYTES:
                return idx, None
            with open(local_path, "wb") as f:
                f.write(content)
            return idx, local_path
        except Exception:
            return idx, None

    ok = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        for idx, local_path in pool.map(_fetch_one, batch):
            if local_path:
                result.at[idx] = local_path
                ok += 1

    msg = f"\n🖼️  Заглавни снимки: {ok}/{len(batch)} нови свалени успешно"
    if skipped:
        msg += f" (пропуснати {skipped} — над лимита за този run, ще се доверсват следващия път)"
    print(msg)
    return result


def main():
    staging_only = os.environ.get("SCRAPE_STAGING_ONLY", "0") == "1"
    report_path = SCRAPE_REPORT_PATH
    all_rows = []
    scrape_report = build_report({
        "olx.bg": SCRAPE_OLX,
        "alo.bg": SCRAPE_ALO,
        "imot.bg": SCRAPE_IMOT,
    })
    if staging_only:
        scrape_report["scope"] = "partial"
    checkpoint_report(scrape_report, report_path)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )
        context_options = {
            "user_agent": random.choice(USER_AGENTS),
            "viewport": {"width": 1366, "height": 768},
            "locale": "bg-BG",
            "extra_http_headers": {"Accept-Language": "bg-BG,bg;q=0.9,en;q=0.8"},
        }
        storage_state_b64 = BROWSER_STORAGE_STATE_B64 or OLX_STORAGE_STATE_B64 or ALO_STORAGE_STATE_B64
        if storage_state_b64:
            context_options["storage_state"] = json.loads(base64.b64decode(storage_state_b64).decode("utf-8"))
        context = browser.new_context(**context_options)

        if SCRAPE_ALO:
            print("\n=== ALO.bg ===")
            try:
                rows = scrape_alo(context, scrape_report)
                all_rows += rows
                update_site(scrape_report, "alo.bg", "успешен",
                            listings=len(rows))
            except Exception as e:
                print(f"ALO ГРЕШКА: {type(e).__name__}")
                update_site(scrape_report, "alo.bg", "грешка",
                            reason=type(e).__name__)
        else:
            print("\n=== ALO.bg ===")
            print("  ALO: пропуснато чрез SCRAPE_ALO=0")
            update_site(scrape_report, "alo.bg", "изключен")

        if SCRAPE_IMOT:
            print("\n=== imot.bg ===")
            try:
                rows = scrape_imot(context, scrape_report)
                all_rows += rows
                update_site(scrape_report, "imot.bg", "успешен",
                            listings=len(rows))
            except Exception as e:
                print(f"imot.bg ГРЕШКА: {type(e).__name__}")
                update_site(scrape_report, "imot.bg", "грешка",
                            reason=type(e).__name__)
        else:
            print("\n=== imot.bg ===")
            print("  imot.bg: пропуснато чрез SCRAPE_IMOT=0")
            update_site(scrape_report, "imot.bg", "изключен")

        if SCRAPE_OLX:
            print("\n=== OLX.bg ===")
            try:
                rows = scrape_olx(context, scrape_report)
                all_rows += rows
                update_site(scrape_report, "olx.bg", "успешен",
                            listings=len(rows))
            except Exception as e:
                print(f"OLX ГРЕШКА: {type(e).__name__}")
                update_site(scrape_report, "olx.bg", "грешка",
                            reason=type(e).__name__)
        else:
            print("\n=== OLX.bg ===")
            print("  OLX: пропуснато чрез SCRAPE_OLX=0")
            update_site(scrape_report, "olx.bg", "изключен")

        browser.close()

    # ── Обединяване и почистване ──
    COLS = ["Цена","Площ_квм","Цена_на_квм","Локация","Описание",
            "Линк","Снимка_URL","Дата_обява","Източник","ID_обява",
            "Спешност","Телефон","Телефон_оригинал","Телефон_за_проверка",
            "Тип_имот","Тип_продавач",
            "Тип_сделка","Ново_строителство","От_инвеститор"]

    df = pd.DataFrame(all_rows, columns=COLS)

    if df.empty:
        df = pd.DataFrame(columns=COLS)

    in_scope_source_counts = {"olx.bg": 0, "alo.bg": 0, "imot.bg": 0}
    for row in all_rows:
        source = site_from_link(str(row.get("Източник") or row.get("Линк") or ""))
        location = normalize_location(str(row.get("Локация") or ""))
        if source in in_scope_source_counts and is_in_varna_radar_scope(location):
            in_scope_source_counts[source] += 1

    # Приоритетът определя кой запис остава при доказан дубликат; сам по себе си
    # не е основание за сливане на различни обяви.
    _SRC_PRIORITY = {"olx.bg": 0, "imot.bg": 1, "alo.bg": 2}
    df["_src_priority"] = df["Източник"].map(site_from_link).map(_SRC_PRIORITY).fillna(9)
    df = df.sort_values("_src_priority", kind="stable")

    # Един URL идентифицира същата обява. Различни URL-и се сливат само при
    # еднаква цена и пълно, непроменено описание.
    source_urls = df["Източник"].fillna("").astype(str).str.strip()
    has_url = source_urls.ne("")
    duplicate_url = pd.Series(False, index=df.index)
    duplicate_url.loc[has_url] = source_urls.loc[has_url].duplicated(keep="first")
    df = df.loc[~duplicate_url]

    df["_description_exact"] = df["Описание"].fillna("").astype(str).str.strip()
    valid_price = pd.to_numeric(df["Цена"], errors="coerce").gt(0)
    duplicate_content = pd.Series(False, index=df.index)
    duplicate_content.loc[valid_price] = df.loc[valid_price].duplicated(
        subset=["Цена", "_description_exact"], keep="first"
    )
    df = df.loc[~duplicate_content]
    df = df.drop(columns=["_description_exact", "_src_priority"])

    # Числови типове
    df["Цена"]        = pd.to_numeric(df["Цена"],        errors="coerce").astype("Int64")
    df["Площ_квм"]   = pd.to_numeric(df["Площ_квм"],    errors="coerce").astype("Int64")
    df["Цена_на_квм"] = pd.to_numeric(df["Цена_на_квм"], errors="coerce")

    # Изчисли Цена_на_квм където липсва
    mask = df["Цена_на_квм"].isna() & df["Цена"].notna() & df["Площ_квм"].notna()
    df.loc[mask, "Цена_на_квм"] = (df.loc[mask, "Цена"] / df.loc[mask, "Площ_квм"]).round(2)

    # Телефонът идентифицира продавача, не обявата; не участва в дедупликацията.

    # По-рано тук трийхме изцяло обявите под наем, промъкнали се сред
    # резултатите за продажба. Сега скрейпваме наеми директно (виж
    # SELLER/DEAL_PASSES по-горе) и ги пазим, затова вместо да махаме такива
    # редове, просто ги преетикетираме към "Тип_сделка"="наем" — при
    # дедупликацията по-горе ще се слеят с реалните наемни резултати, ако
    # съвпаднат по цена/описание.
    def _row_is_rent(row) -> bool:
        price = row["Цена"]
        price = None if pd.isna(price) else int(price)
        return is_rent_listing(row["Тип_имот"], price, str(row["Описание"]))

    sale_mask = df["Тип_сделка"] == "продажба"
    rent_leak_mask = sale_mask & df.apply(_row_is_rent, axis=1)
    n_rent = int(rent_leak_mask.sum())
    if n_rent:
        print(f"\n🏠 Преетикетирани {n_rent} обяви под наем, промъкнали се сред резултатите за продажба")
    df.loc[rent_leak_mask, "Тип_сделка"] = "наем"

    # Нормализация на локацията (град Варна / гр. Варна / Варна → Варна;
    # Левски 1 / Левски 2 / Левски → Левски)
    df["Локация"] = df["Локация"].map(normalize_location)

    # OLX /varna/ понякога връща и други населени места. Пазим само Варна-град,
    # избраните курортни зони и близките местности от явния allowlist по-горе.
    in_scope_mask = df["Локация"].fillna("").map(is_in_varna_radar_scope)
    out_of_scope = df.loc[~in_scope_mask, "Локация"].fillna("").astype(str)
    out_of_scope_counts = out_of_scope.value_counts()
    scrape_report["out_of_scope_listings_removed"] = int((~in_scope_mask).sum())
    scrape_report["out_of_scope_location_counts"] = {
        str(location): int(count) for location, count in out_of_scope_counts.head(50).items()
    }
    if scrape_report["out_of_scope_listings_removed"]:
        print(
            f"\n🚫 Премахнати {scrape_report['out_of_scope_listings_removed']} обяви "
            "извън Варна-град и включените курортни зони"
        )
        for location, count in out_of_scope_counts.head(10).items():
            print(f"  извън обхвата: {location or '(липсва локация)'} — {count}")
    df = df.loc[in_scope_mask].reset_index(drop=True)

    # Финален ред на колоните за CSV
    df["Локация-район"] = df["Локация"]
    df["Цена_кв.м"] = df["Цена_на_квм"]
    df["Описание"] = df["Описание"].fillna("").map(lambda x: clean_text(strip_nav_junk(str(x)), 800))
    # Use the same URL-derived key for current output, old history rows (which
    # have no ID_обява column), and photo retention. Site-local numeric IDs are
    # not globally unique and would break the retention join across snapshots.
    df["ID_обява"] = df.apply(stable_listing_id, axis=1)
    df["Неопределено"] = df["Тип_имот"].apply(
        lambda value: "YES" if classify_unknown({"Тип_имот": value}) else ""
    )
    df["Класификация_сигурна"] = df["Неопределено"].apply(
        lambda value: "" if value == "YES" else "YES"
    )
    df["Снимка_локална"] = ""

    corrections_path = os.environ.get(
        "MANUAL_CORRECTIONS_FILE",
        "data/manual_property_corrections.csv",
    )
    df = apply_manual_corrections(df, corrections_path)
    df["Неопределено"] = df.apply(
        lambda row: "" if str(row.get("Класификация_сигурна") or "") == "YES"
        and str(row.get("Тип_имот") or "").strip().lower() not in {"друго", "неопределено", ""}
        else "YES",
        axis=1,
    )

    enabled_sites = {
        "olx.bg": SCRAPE_OLX,
        "alo.bg": SCRAPE_ALO,
        "imot.bg": SCRAPE_IMOT,
    }
    for site, enabled in enabled_sites.items():
        if not enabled:
            continue
        entry = scrape_report["sites"][site]
        entry["in_scope_listings"] = in_scope_source_counts[site]
        if entry["status"] == "успешен" and entry["listings"] == 0:
            update_site(scrape_report, site, "потвърдено празен",
                        listings=0)

    print("\n=== Обобщение по сайт и търсене ===")
    for site, entry in scrape_report["sites"].items():
        print(f"{site}: {entry['status']}; {entry['listings']} обяви, "
              f"{entry['pages']} страници")
        for pass_name, pass_entry in entry.get("passes", {}).items():
            print(f"  {pass_name}: {pass_entry['listings']} обяви, "
                  f"{pass_entry['pages']} стр., "
                  f"спиране={pass_entry.get('stop_reason', 'неизвестно')}, "
                  f"време={pass_entry.get('duration_seconds', 0):.2f}s")

    validation_errors = validate_snapshot(
        df,
        scrape_report,
        enabled_sites,
        check_drop_threshold=not staging_only,
    )
    write_diagnostics(scrape_report, validation_errors, path=report_path,
                      complete=not bool(validation_errors))
    if staging_only:
        stage_output = os.environ.get("SCRAPE_STAGE_OUTPUT", "")
        if not stage_output:
            print("\n❌ Липсва SCRAPE_STAGE_OUTPUT за staging scrape.")
            sys.exit(2)
        df = df[[column for column in FINAL_COLUMNS if column in df.columns]]
        atomic_write_csv(df, stage_output)
        if validation_errors:
            print("\n⚠️ Частичният резултат е запазен за source-aware merge; ")
            print("пълният snapshot на този източник не е потвърден.")
        else:
            print(f"\n✅ Частичният обход е запазен временно: {len(df)} обяви → {stage_output}")
        print("Не са променени CSV, history, снимки или dashboard.")
        return

    if validation_errors:
        for error in validation_errors:
            print(f"\n❌ ВАЛИДАЦИЯ: {error}")
        print("\nПубликуването е отказано; предишните CSV, history и docs са запазени.")
        sys.exit(2)

    df["Снимка_локална"] = download_cover_photos(df)

    final_cols = FINAL_COLUMNS
    df = df[[column for column in final_cols if column in df.columns]]
    atomic_write_csv(df, OUTPUT_FILE)

    run_id = os.environ.get("GITHUB_RUN_ID") or time.strftime("%H%M%S")
    run_attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    history_file = (
        f"{HISTORY_DIR}/properties_varna_{date.today().isoformat()}"
        f"_run-{run_id}-{run_attempt}.csv"
    )
    atomic_create_csv(df, history_file)
    mark_full_snapshot("data/last_full_snapshot.json", df)
    print(
        f"\n🖼️ Снимки — запазени: {len(df[df['Снимка_локална'].fillna('').astype(str) != ''])}; "
        "автоматично изтриване е изключено."
    )

    print(
        f"\n✅ ГОТОВО — {len(df)} обяви → {OUTPUT_FILE} и {history_file}"
    )
    print(df["Източник"].map(site_from_link).value_counts().to_string())
    print(df["Тип_имот"].value_counts().to_string())
    print(df["Тип_продавач"].value_counts().to_string())
    print(df["Тип_сделка"].value_counts().to_string())
    print(f"Ново строителство: {int((df['Ново_строителство']=='YES').sum())}")
    print(f"От инвеститор/строител: {int((df['От_инвеститор']=='YES').sum())}")


if __name__ == "__main__":
    main()
