import React from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";

export function decodeSurfaces(messages) {
  const surfaces = new Map();
  for (const message of messages || []) {
    const [action, payload] = Object.entries(message)[0] || [];
    if (!payload?.surfaceId) throw new Error("В ответе отсутствует surfaceId.");
    if (action === "deleteSurface") {
      surfaces.delete(payload.surfaceId);
      continue;
    }
    const current = surfaces.get(payload.surfaceId) || {
      components: new Map(),
      root: null,
    };
    if (action === "surfaceUpdate") {
      for (const c of payload.components)
        current.components.set(c.id, c.component);
    } else if (action === "beginRendering") {
      if (payload.catalogId !== "/api/catalog")
        throw new Error("Неизвестный каталог компонентов.");
      current.root = payload.root;
    } else throw new Error("Неподдерживаемое сообщение A2UI.");
    surfaces.set(payload.surfaceId, current);
  }
  return [...surfaces.values()].filter((s) => s.root);
}

function Chart({ points, currency }) {
  if (
    !Array.isArray(points) ||
    !points.length ||
    points.length > 90 ||
    points.some((p) => !Number.isFinite(p.rate) || p.rate <= 0)
  )
    throw new Error("Некорректные данные графика.");
  return (
    <div className="chart">
      <div role="img" aria-label={`График курса ${currency} в рублях`}>
        <ResponsiveContainer width="100%" height={230}>
          <LineChart
            data={points}
            margin={{ top: 20, right: 12, left: 0, bottom: 0 }}
          >
            <CartesianGrid vertical={false} stroke="#e8eeea" />
            <XAxis
              dataKey="date"
              tickFormatter={(v) => v.slice(5).split("-").reverse().join(".")}
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 11, fill: "#72817a" }}
              minTickGap={30}
            />
            <YAxis
              domain={["auto", "auto"]}
              tickFormatter={(v) => v.toFixed(2)}
              axisLine={false}
              tickLine={false}
              width={55}
              tick={{ fontSize: 11, fill: "#72817a" }}
            />
            <Tooltip
              formatter={(v) => [`${v} ₽`, "Курс"]}
              labelFormatter={(v) =>
                new Date(v + "T12:00:00").toLocaleDateString("ru-RU")
              }
            />
            <Line
              type="linear"
              dataKey="rate"
              stroke="#27775b"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "#27775b" }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <details>
        <summary>Посмотреть значения</summary>
        <table>
          <thead>
            <tr>
              <th>Дата</th>
              <th>Рубли за 1 {currency}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.date}>
                <td>{p.date}</td>
                <td>{p.rate}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function RenderNode({ id, surface, ancestors = [] }) {
  if (ancestors.includes(id) || ancestors.length > 12)
    throw new Error("Некорректное дерево A2UI.");
  const component = surface.components.get(id);
  if (!component || Object.keys(component).length !== 1)
    throw new Error("Компонент не найден.");
  const [type, props] = Object.entries(component)[0];
  const child = (key) => (
    <RenderNode
      key={key}
      id={key}
      surface={surface}
      ancestors={[...ancestors, id]}
    />
  );
  if (type === "Card")
    return <div className="result-card">{child(props.child)}</div>;
  if (type === "Column")
    return (
      <div className="result-column">
        {props.children.explicitList.map(child)}
      </div>
    );
  if (type === "Text") {
    const text = props.text?.literalString;
    if (typeof text !== "string") throw new Error("Ожидался текст.");
    return (
      <div className={`a2ui-text ${props.usageHint || "body"}`}>{text}</div>
    );
  }
  if (type === "LineChart") return <Chart {...props} />;
  throw new Error("Компонент не поддерживается приложением.");
}

class Boundary extends React.Component {
  state = { error: false };
  static getDerivedStateFromError() {
    return { error: true };
  }
  render() {
    return this.state.error ? (
      <p className="error">
        Не удалось показать карточку. Текст ответа доступен ниже.
      </p>
    ) : (
      this.props.children
    );
  }
}

export default function A2UI({ messages }) {
  let surfaces;
  try {
    surfaces = decodeSurfaces(messages);
  } catch {
    return (
      <p className="error">Неподдерживаемый ответ A2UI. Открой текст ответа.</p>
    );
  }
  return (
    <Boundary>
      {surfaces.map((surface, i) => (
        <RenderNode key={i} id={surface.root} surface={surface} />
      ))}
    </Boundary>
  );
}
