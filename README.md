# Запуск

Нужны [Ollama](https://ollama.com/download/windows), [uv](https://docs.astral.sh/uv/getting-started/installation/) и [Node.js LTS](https://nodejs.org/). Запусти Ollama.

В PowerShell из папки проекта:

```powershell
ollama pull qwen3:4b
uv sync --frozen
Copy-Item .env.example .env
cd frontend
npm ci
npm run build
cd ..
uv run uvicorn server:app --host 127.0.0.1 --port 8000
```

Открой http://127.0.0.1:8000. Для курсов нужен интернет.

Примеры: «Какой курс евро?», «Сколько рублей в 100 долларах?», «Покажи курс доллара за неделю».

Консольный запуск: `uv run python main.py`.

Проверки: `uv run python -m unittest -v`.

Поддерживается A2UI 0.8 с ограниченным каталогом `catalog.json`: Text, Column, Card и собственный LineChart. Контракт проверяется по официальным схемам из `schemas/` (источник: [A2UI](https://github.com/a2ui-project/a2ui/tree/main/specification/v0_8/json)). Простые ответы — Markdown.
