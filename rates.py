"""Получение официального курса без API-ключа и сторонних библиотек."""

from decimal import Decimal, InvalidOperation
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
