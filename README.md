# Запуск

Установи [Ollama](https://ollama.com/download/windows), [uv](https://docs.astral.sh/uv/getting-started/installation/) и [Node.js LTS](https://nodejs.org/). Запусти Ollama.

В PowerShell из папки проекта:

```powershell
ollama pull qwen3:4b-instruct
uv sync --frozen
Copy-Item .env.example .env
cd frontend
npm ci
npm run build
cd ..
uv run uvicorn server:app --host 127.0.0.1 --port 8000
```

Открой http://127.0.0.1:8000.

Пример: «Есть яйца, помидоры и сыр. Что приготовить за 15 минут?»

Проверки без LLM: `uv run python -m unittest -v`.

48 рецептов в `data/recipes.json`. Три инструмента: поиск, полный рецепт, пересчёт порций. Qwen выбирает инструменты и план ответа; сервер проверяет данные и собирает A2UI 1.0. Вода, соль и растительное масло считаются базовыми. Время ориентировочное.

КБЖУ оценивается по `data/nutrition.json`: на порцию и всё блюдо, с учётом масла. Вес штучных продуктов и состав усреднены; конкретные продукты могут отличаться. Крупы указаны в сухом виде.
