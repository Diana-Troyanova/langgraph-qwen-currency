"""Получение официального курса без API-ключа и сторонних библиотек."""

from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta
import math
from urllib.parse import urlencode
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def parse_rate(xml_data: bytes, currency: str) -> dict:
    """Разбирает XML ЦБ: Value относится к Nominal единицам, а не всегда к одной."""
    code = currency.strip().upper()
    if len(code) != 3 or not code.isascii() or not code.isalpha():
        raise ValueError("Укажи трёхбуквенный код валюты, например USD или EUR.")
    try:
        root = ElementTree.fromstring(xml_data)
        date = root.attrib["Date"]
        if code == "RUB":
            return {"currency": code, "rate_rub": 1.0, "date": date, "source": CBR_URL}
        for item in root.findall("Valute"):
            if item.findtext("CharCode") == code:
                nominal = Decimal(item.findtext("Nominal", "").replace(" ", ""))
                value = Decimal(item.findtext("Value", "").replace(" ", "").replace(",", "."))
                if not nominal.is_finite() or not value.is_finite() or nominal <= 0 or value <= 0:
                    raise ValueError("Некорректное значение курса Банка России.")
                return {
                    "currency": code,
                    "rate_rub": float(value / nominal),
                    "date": date,
                    "source": CBR_URL,
                }
    except (ElementTree.ParseError, KeyError, InvalidOperation) as exc:
        raise ValueError("Не удалось разобрать ответ Банка России.") from exc
    raise ValueError(f"Валюта {code} не найдена в опубликованном списке Банка России.")


def fetch_rate(currency: str) -> dict:
    """Запрашивает последний опубликованный курс; при сбое не подставляет константу."""
    code = currency.strip().upper()
    if len(code) != 3 or not code.isascii() or not code.isalpha():
        raise ValueError("Укажи трёхбуквенный код валюты, например USD или EUR.")
    request = Request(CBR_URL, headers={"User-Agent": "LangGraphHomework/1.0"})
    try:
        with urlopen(request, timeout=20) as response:
            xml_data = response.read()
    except (URLError, TimeoutError, OSError) as exc:
        raise ValueError("Не удалось получить курс Банка России. Проверь интернет и повтори запрос.") from exc
    return parse_rate(xml_data, code)


def fetch_history(currency: str, days: int = 7) -> dict:
    """История опубликованных курсов за последние календарные дни."""
    code = currency.strip().upper()
    if len(code) != 3 or not code.isascii() or not code.isalpha():
        raise ValueError("Укажи код валюты, например USD.")
    if not 2 <= days <= 90:
        raise ValueError("Период должен быть от 2 до 90 дней.")
    try:
        with urlopen(Request(CBR_URL, headers={"User-Agent": "LangGraphHomework/1.0"}), timeout=20) as response:
            root = ElementTree.fromstring(response.read())
        item = next((v for v in root.findall("Valute") if v.findtext("CharCode") == code), None)
        if item is None:
            raise ValueError(f"Валюта {code} не найдена в списке ЦБ.")
        end = date.today()
        start = end - timedelta(days=days - 1)
        query = urlencode({"date_req1": start.strftime("%d/%m/%Y"), "date_req2": end.strftime("%d/%m/%Y"), "VAL_NM_RQ": item.attrib["ID"]})
        source = "https://www.cbr.ru/scripts/XML_dynamic.asp?" + query
        with urlopen(Request(source, headers={"User-Agent": "LangGraphHomework/1.0"}), timeout=20) as response:
            history = ElementTree.fromstring(response.read())
        points = []
        for record in history.findall("Record"):
            value = Decimal(record.findtext("Value", "").replace(",", "."))
            nominal = Decimal(record.findtext("Nominal", "1"))
            if not value.is_finite() or not nominal.is_finite() or value <= 0 or nominal <= 0:
                raise ValueError("Некорректный курс в истории ЦБ.")
            stamp = datetime.strptime(record.attrib["Date"], "%d.%m.%Y").date()
            points.append({"date": stamp.isoformat(), "rate": float(value / nominal)})
        if not points:
            raise ValueError("За выбранный период опубликованных курсов нет. Увеличь период.")
        return {"currency": code, "days": days, "points": sorted(points, key=lambda p: p["date"]), "source": source}
    except (URLError, TimeoutError, OSError, ElementTree.ParseError, KeyError, InvalidOperation) as exc:
        raise ValueError("Не удалось получить историю курсов Банка России.") from exc


def convert_currency(amount: float, currency: str) -> dict:
    """Считает деньги через Decimal; курс поступает только из API ЦБ."""
    if not math.isfinite(amount) or not 0 <= amount <= 1_000_000_000:
        raise ValueError("Сумма должна быть от 0 до 1 000 000 000.")
    result = fetch_rate(currency)
    total = (Decimal(str(amount)) * Decimal(str(result["rate_rub"]))).quantize(Decimal("0.01"), rounding="ROUND_HALF_UP")
    return {**result, "amount": amount, "total_rub": str(total)}
