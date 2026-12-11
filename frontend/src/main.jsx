import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import {
  ArrowUp,
  ChefHat,
  Plus,
  MessageSquare,
  ArrowUpRight,
  Clock3,
  Carrot,
  CookingPot,
  ChevronDown,
  LoaderCircle,
  Check,
  TriangleAlert,
} from "lucide-react";
import A2UI from "./A2UI";
import "./style.css";

const suggestions = [
  {
    icon: Carrot,
    title: "Из того, что есть",
    text: "Есть яйца, помидоры и сыр. Что приготовить за 15 минут?",
  },
  {
    icon: Clock3,
    title: "Быстрый ужин",
    text: "Предложи ужин за 20 минут",
  },
  {
    icon: CookingPot,
    title: "Открыть рецепт",
    text: "Покажи рецепт банановых оладий",
  },
];
const toolNames = {
  search_recipes: "Подобрать блюда",
  get_recipe: "Открыть рецепт",
  scale_recipe: "Пересчитать порции",
};

function App() {
  const [messages, setMessages] = useState([]),
    [input, setInput] = useState(""),
    [busy, setBusy] = useState(false),
    [status, setStatus] = useState(""),
    [format, setFormat] = useState("auto");
  const bottom = useRef(null),
    controller = useRef(null);
  useEffect(() => {
    if (messages.length) bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, status]);
  function update(id, patch) {
    setMessages((list) =>
      list.map((m) => (m.id === id ? { ...m, ...patch } : m)),
    );
  }
  async function send(question = input) {
    if (busy || !question.trim()) return;
    const text = question.trim(),
      id = crypto.randomUUID();
    const history = messages
      .filter((m) => !m.error)
      .map((m) => ({
        role: m.role,
        content: m.role === "user" ? m.text : m.answer?.markdown || "",
      }))
      .filter((m) => m.content)
      .slice(-12)
      .map((m) => ({ ...m, content: m.content.slice(0, 6000) }));
    setMessages((list) => [
      ...list,
      { id: crypto.randomUUID(), role: "user", text },
      { id, role: "assistant", trace: [] },
    ]);
    setInput("");
    setBusy(true);
    setStatus("Подключаемся к агенту…");
    controller.current = new AbortController();
    let trace = [],
      finished = false;
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history, output_format: format }),
        signal: controller.current.signal,
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(
          typeof error.detail === "string"
            ? error.detail
            : "Не удалось отправить вопрос.",
        );
      }
      const reader = response.body.getReader(),
        decoder = new TextDecoder();
      let buffer = "";
      function event(line) {
        if (!line.trim()) return;
        const item = JSON.parse(line);
        if (item.event === "status") setStatus(item.data);
        if (item.event === "tool") {
          trace = [...trace, item.data];
          update(id, { trace });
          setStatus(toolNames[item.data.tool] || "Выполняем инструмент…");
        }
        if (item.event === "answer") {
          finished = true;
          update(id, { answer: item.data, trace: item.data.trace });
        }
        if (item.event === "error") throw new Error(item.data);
      }
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
        const lines = buffer.split("\n");
        buffer = lines.pop();
        for (const line of lines) event(line);
        if (done) {
          event(buffer);
          break;
        }
      }
      if (!finished)
        throw new Error("Соединение прервалось. Попробуй ещё раз.");
    } catch (error) {
      update(id, {
        error:
          error.name === "AbortError" ? "Запрос остановлен." : error.message,
      });
    } finally {
      setBusy(false);
      setStatus("");
      controller.current = null;
    }
  }
  function reset() {
    if (!busy) setMessages([]);
  }
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a href="/" className="brand">
          <span className="brand-symbol">
            <ChefHat size={20} />
          </span>
          ложка<span className="brand-dot">.</span>
        </a>
        <button className="new-chat" onClick={reset} disabled={busy}>
          <Plus size={17} />
          Новый разговор
        </button>
        <div className="side-label">РАБОЧЕЕ ПРОСТРАНСТВО</div>
        <div className="side-active">
          <MessageSquare size={16} />
          Помощник по рецептам
        </div>
        <div className="side-note">
          <div className="orbit">🥄</div>
          <h3>Что есть в холодильнике?</h3>
          <p>
            Подберите блюдо, откройте шаги и пересчитайте продукты на нужные
            порции.
          </p>
        </div>
        <div className="model-info">
          <span className="model-dot" />
          <div>
            <strong>Qwen3 · 4B</strong>
            <small>На вашем компьютере</small>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <span>Помощник по рецептам</span>
          <div className="source-tag">
            <span />
            12 домашних рецептов
            <ArrowUpRight size={13} />
          </div>
        </header>
        <div
          className={`conversation ${messages.length ? "has-messages" : ""}`}
        >
          {!messages.length && (
            <section className="welcome">
              <div className="eyebrow">
                <span />
                ПРОСТЫЕ БЛЮДА ИЗ ВАШИХ ПРОДУКТОВ
              </div>
              <h1>
                Что приготовим
                <br />
                <span>сегодня?</span>
              </h1>
              <p className="intro">
                Расскажите, какие продукты есть дома. Подберём блюдо по времени
                и подскажем, как его приготовить.
              </p>
              <div className="suggestions">
                {suggestions.map(({ icon: Icon, title, text }) => (
                  <button key={title} onClick={() => send(text)}>
                    <span className="suggestion-icon">
                      <Icon size={20} />
                    </span>
                    <strong>{title}</strong>
                    <span>{text}</span>
                    <ArrowUpRight className="suggestion-arrow" size={17} />
                  </button>
                ))}
              </div>
              <div className="welcome-foot">
                <Check size={14} />
                Покажем, чего не хватает, и подскажем шаги
              </div>
            </section>
          )}
          {messages.map((m) => (
            <article key={m.id} className={`message ${m.role}`}>
              <div className="message-author">
                {m.role === "assistant" ? (
                  <>
                    <span className="mini-brand">
                      <ChefHat size={14} />
                    </span>
                    Ложка
                  </>
                ) : (
                  "Вы"
                )}
              </div>
              {m.role === "user" ? (
                <p>{m.text}</p>
              ) : (
                <>
                  {!!m.trace?.length && (
                    <details className="trace">
                      <summary>
                        <Check size={13} />
                        Действия агента · {m.trace.length}
                        <ChevronDown size={13} />
                      </summary>
                      {m.trace.map((t, i) => (
                        <div key={i}>
                          <span>{toolNames[t.tool] || t.tool}</span>
                          <code>{JSON.stringify(t.args)}</code>
                        </div>
                      ))}
                    </details>
                  )}
                  {m.answer?.format === "a2ui" ? (
                    <>
                      <div className="markdown">
                        <Markdown>{m.answer.intro || ""}</Markdown>
                      </div>
                      <A2UI
                        messages={m.answer.a2ui}
                        onAction={(message) => {
                          if (!busy) send(message);
                        }}
                      />
                      <details className="text-version">
                        <summary>Текст рецепта</summary>
                        <Markdown>{m.answer.markdown}</Markdown>
                      </details>
                    </>
                  ) : (
                    m.answer && (
                      <div className="markdown">
                        <Markdown>{m.answer.markdown}</Markdown>
                      </div>
                    )
                  )}
                  {m.error && (
                    <div role="alert" className="error">
                      <TriangleAlert size={16} />
                      {m.error}
                      <button
                        className="retry"
                        onClick={() =>
                          send(messages[messages.indexOf(m) - 1]?.text)
                        }
                        disabled={busy}
                      >
                        Повторить
                      </button>
                    </div>
                  )}
                  {!m.answer && !m.error && (
                    <div role="status" className="thinking">
                      <LoaderCircle size={16} />
                      {status || "Обрабатываем запрос…"}
                    </div>
                  )}
                </>
              )}
            </article>
          ))}
          <div ref={bottom} />
        </div>
        <div className="composer-wrap">
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <textarea
              aria-label="Вопрос агенту"
              placeholder="Например: есть яйца и помидоры, что приготовить?"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              maxLength={2000}
              rows={2}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <div className="composer-bottom">
              <label>
                <select
                  aria-label="Формат ответа"
                  value={format}
                  onChange={(e) => setFormat(e.target.value)}
                >
                  <option value="auto">Карточки и текст</option>
                  <option value="markdown">Только текст</option>
                </select>
              </label>
              {busy ? (
                <button
                  type="button"
                  className="stop"
                  onClick={() => controller.current?.abort()}
                >
                  Остановить
                </button>
              ) : (
                <button
                  aria-label="Отправить вопрос"
                  className="send"
                  disabled={!input.trim()}
                >
                  <ArrowUp size={19} />
                </button>
              )}
            </div>
          </form>
          <div className="disclaimer">
            Время примерное. Вода, соль и растительное масло считаются базовыми.
          </div>
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
