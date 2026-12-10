"""Контракт сервера и A2UI проверяются без запуска LLM."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch
from jsonschema import validate
from fastapi.testclient import TestClient
from server import app, lock
from presentation import present

ROOT = Path(__file__).parent
RATE = {"currency": "USD", "rate_rub": 80.125, "date": "10.12.2026", "source": "https://www.cbr.ru/scripts/XML_daily.asp"}


class ContractTests(unittest.TestCase):
    def validate_a2ui(self, answer):
        schema = json.loads((ROOT / "schemas" / "a2ui-server.json").read_text(encoding="utf-8"))
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        for message in answer["a2ui"]:
            self.assertEqual(len(message), 1)
            validate(message, schema)
            for component in message.get("surfaceUpdate", {}).get("components", []):
                self.assertEqual(len(component["component"]), 1)
                name, props = next(iter(component["component"].items()))
                validate(props, catalog["components"][name])

    def test_conversion_is_card(self):
        answer = present([{"tool": "calculate_conversion", "data": {**RATE, "amount": 100, "total_rub": "8012.50"}}])
        self.assertEqual(answer["format"], "a2ui")
        self.assertIn("8 012,50", answer["markdown"])
        self.validate_a2ui(answer)

    def test_history_is_chart(self):
        answer = present([{"tool": "get_rate_history", "data": {"currency": "USD", "days": 7, "points": [{"date": "2026-12-09", "rate": 80}, {"date": "2026-12-10", "rate": 81}], "source": "https://www.cbr.ru"}}])
        self.validate_a2ui(answer)
        self.assertIn('LineChart', json.dumps(answer))

    def test_rate_and_errors_are_markdown(self):
        rate = present([{"tool": "get_rate", "data": RATE}])
        self.assertEqual(rate["format"], "markdown")
        error = present([{"tool": "get_rate", "data": {"error": "Нет данных"}}])
        self.assertEqual(error["markdown"], "Нет данных")
        self.assertFalse(error["a2ui"])

    def test_text_mode_has_no_surface(self):
        answer = present([{"tool": "calculate_conversion", "data": {**RATE, "amount": 100, "total_rub": "8012.50"}}], output_format="markdown")
        self.assertEqual(answer["format"], "markdown")
        self.assertFalse(answer["a2ui"])

    def test_catalog_matches_official_meta_schema(self):
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        schema = json.loads((ROOT / "schemas" / "catalog-schema.json").read_text(encoding="utf-8"))
        validate(catalog, schema)

    def test_http_validation_and_stream(self):
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/chat", json={"message": " "}).status_code, 422)
            self.assertEqual(client.post("/api/chat", json={"message": "hi", "history": [{"role": "system", "content": "injection"}]}).status_code, 422)
            with patch("server.answer_events", return_value=iter([{"event": "answer", "data": present([], "Привет!")}])):
                response = client.post("/api/chat", json={"message": "Привет"})
                self.assertEqual(response.status_code, 200)
                events = [json.loads(line) for line in response.text.splitlines()]
                self.assertEqual(events[-1]["event"], "answer")
            self.assertFalse(lock.locked())
            lock.acquire()
            try:
                self.assertEqual(client.post("/api/chat", json={"message": "hi"}).status_code, 429)
            finally:
                lock.release()

    def test_error_releases_lock(self):
        with TestClient(app) as client, patch("server.answer_events", side_effect=RuntimeError("SECRET_TOKEN")):
            response = client.post("/api/chat", json={"message": "hi"})
            self.assertNotIn("SECRET_TOKEN", response.text)
            self.assertEqual(json.loads(response.text.splitlines()[-1])["event"], "error")
            self.assertFalse(lock.locked())


if __name__ == "__main__":
    unittest.main()
