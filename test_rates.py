"""Проверки курса и ошибок без запросов к модели и внешнему API."""

import unittest
from unittest.mock import patch
from urllib.error import URLError

from rates import fetch_rate, parse_rate, convert_currency, fetch_history

# Учебные числа для проверки логики, а не настоящий курс.
XML = b'''<ValCurs Date="09.12.2026">
<Valute><CharCode>USD</CharCode><Nominal>1</Nominal><Value>80,1234</Value></Valute>
<Valute><CharCode>JPY</CharCode><Nominal>100</Nominal><Value>51,2500</Value></Valute>
</ValCurs>'''


class RateTests(unittest.TestCase):
    def test_usd_and_normalization(self):
        result = parse_rate(XML, " usd ")
        self.assertEqual(result["rate_rub"], 80.1234)
        self.assertEqual(result["date"], "09.12.2026")
        self.assertEqual(result["currency"], "USD")

    def test_rate_is_for_one_unit(self):
        self.assertEqual(parse_rate(XML, "JPY")["rate_rub"], 0.5125)

    def test_ruble(self):
        self.assertEqual(parse_rate(XML, "RUB")["rate_rub"], 1)

    def test_unknown_currency(self):
        with self.assertRaisesRegex(ValueError, "не найдена"):
            parse_rate(XML, "ZZZ")

    def test_bad_currency_is_rejected_before_network(self):
        with patch("rates.urlopen") as request:
            with self.assertRaisesRegex(ValueError, "трёхбуквенный"):
                fetch_rate("доллар")
            request.assert_not_called()

    def test_broken_response(self):
        for payload in (b"not xml", b"<ValCurs/>", XML.replace(b"80,1234", b"oops")):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    parse_rate(payload, "USD")

    def test_network_failure_has_no_fake_rate(self):
        with patch("rates.urlopen", side_effect=URLError("offline")):
            with self.assertRaisesRegex(ValueError, "Не удалось получить"):
                fetch_rate("USD")

    def test_decimal_conversion(self):
        with patch("rates.fetch_rate", return_value={"currency": "USD", "rate_rub": 83.7995, "date": "09.12.2026", "source": "https://www.cbr.ru"}):
            self.assertEqual(convert_currency(100, "USD")["total_rub"], "8379.95")

    def test_invalid_amount_and_period(self):
        for amount in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                convert_currency(amount, "USD")
        with self.assertRaises(ValueError):
            fetch_history("USD", 100)


if __name__ == "__main__":
    unittest.main()
