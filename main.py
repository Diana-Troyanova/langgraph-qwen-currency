"""Консольный запуск того же агента, что используется в веб-приложении."""

import argparse
import json
from agent import answer_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default="Есть яйца, помидоры и сыр. Что приготовить за 15 минут?")
    question = parser.parse_args().question.strip()
    if not question:
        parser.error("Вопрос не должен быть пустым.")
    try:
        for event in answer_events(question, []):
            if event["event"] == "tool":
                print("[tool]", json.dumps(event["data"], ensure_ascii=False), flush=True)
            elif event["event"] == "answer":
                print(event["data"]["markdown"], flush=True)
    except Exception as exc:
        print(f"Не удалось получить ответ ({type(exc).__name__}). Проверь Ollama, модель и интернет.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
