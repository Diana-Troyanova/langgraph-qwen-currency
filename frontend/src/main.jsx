import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import {
  ArrowUp,
  ArrowUpDown,
  Plus,
  MessageSquare,
  ArrowUpRight,
  ChartNoAxesCombined,
  Coins,
  Globe,
  ChevronDown,
  LoaderCircle,
  Check,
  TriangleAlert,
} from "lucide-react";
import A2UI from "./A2UI";
import "./style.css";

const suggestions = [
  {
    icon: Coins,
    title: "Пересчитать сумму",
    text: "Сколько рублей в 100 долларах?",
  },
  {
    icon: ChartNoAxesCombined,
    title: "Посмотреть динамику",
    text: "Покажи курс доллара за неделю",
  },
  { icon: Globe, title: "Узнать курс", text: "Какой официальный курс евро?" },
];
const toolNames = {
  get_rate: "Получить курс ЦБ",
  get_rate_history: "Получить историю курса",
  calculate_conversion: "Рассчитать сумму в рублях",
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
            <ArrowUpDown size={20} />
          </span>
          курс<span className="brand-dot">.</span>
        </a>
        <button className="new-chat" onClick={reset} disabled={busy}>
          <Plus size={17} />
          Новый разговор
        </button>
        <div className="side-label">РАБОЧЕЕ ПРОСТРАНСТВО</div>
        <div className="side-active">
          <MessageSquare size={16} />
          Валютный помощник
        </div>
        <div className="side-note">
          <div className="orbit">₽</div>
          <h3>Данные, а не догадки.</h3>
          <p>Официальные курсы Банка России. Расчёты с точностью до копейки.</p>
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
          <span>Валютный помощник</span>
          <div className="source-tag">
            <span />
            Данные Банка России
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
                ЛИЧНЫЙ ПОМОЩНИК ПО ВАЛЮТАМ
              </div>
              <h1>
                Разберёмся
                <br />в цифрах<span> вместе.</span>
              </h1>
              <p className="intro">
                Узнайте курс, пересчитайте сумму или посмотрите,
                <br className="desktop-break" /> как менялась валюта. Просто
                задайте вопрос.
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
                Курс с датой публикации и ссылкой на источник
              </div>
            </section>
          )}
          {messages.map((m) => (
            <article key={m.id} className={`message ${m.role}`}>
              <div className="message-author">
                {m.role === "assistant" ? (
                  <>
                    <span className="mini-brand">
                      <ArrowUpDown size={14} />
                    </span>
                    Курс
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
                      <A2UI messages={m.answer.a2ui} />
                      <details className="text-version">
                        <summary>Текст и источник</summary>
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
              placeholder="Например: сколько рублей в 100 долларах?"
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
                  <option value="auto">Текст и визуализации</option>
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
            Официальный курс ЦБ может отличаться от курса обмена в банках.
          </div>
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
