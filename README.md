# Запуск

Установи [Ollama](https://ollama.com/download/windows) и [uv](https://docs.astral.sh/uv/getting-started/installation/). Запусти Ollama.

В PowerShell из папки проекта выполни:

```powershell
ollama pull qwen3:4b
uv sync --frozen
Copy-Item .env.example .env
uv run python main.py
```

По умолчанию агент отвечает на вопрос «Сколько рублей в 100 долларах?».

Другой вопрос:

```powershell
uv run python main.py "Сколько рублей в 50 евро?"
```
