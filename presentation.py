"""Ограниченный каталог A2UI 0.8: Card, Column, Text, LineChart."""

from uuid import uuid4

CATALOG = "/api/catalog"


def rub(value):
    return f"{float(value):,.2f}".replace(",", " ").replace(".", ",")


def surface(data, kind):
    sid = str(uuid4())
    components = [
        {"id": "root", "component": {"Card": {"child": "body"}}},
        {"id": "body", "component": {"Column": {"children": {"explicitList": ["title", "value", "detail", "source"] + (["chart"] if kind == "chart" else [])}}}},
    ]
    if kind == "chart":
        title = f"{data['currency']} · последние {data['days']} дней"
        value = f"{rub(data['points'][-1]['rate'])} ₽"
        detail = "Рубли за единицу валюты · даты публикаций ЦБ"
        components.append({"id": "chart", "component": {"LineChart": {"points": data["points"], "currency": data["currency"]}}})
    else:
        title = f"{data['amount']:g} {data['currency']} в рублях"
        value = f"{rub(data['total_rub'])} ₽"
        detail = f"1 {data['currency']} = {data['rate_rub']} ₽ · {data['date']}"
    for key, content, hint in [("title", title, "h3"), ("value", value, "h1"), ("detail", detail, "body"), ("source", "Банк России · официальный курс", "caption")]:
        components.append({"id": key, "component": {"Text": {"text": {"literalString": content}, "usageHint": hint}}})
    return [
        {"surfaceUpdate": {"surfaceId": sid, "components": components}},
        {"beginRendering": {"surfaceId": sid, "root": "root", "catalogId": CATALOG}},
    ]


def present(results, text="", output_format="auto"):
    summaries, surfaces = [], []
    for item in results:
        data, name = item["data"], item["tool"]
        if "error" in data:
            summaries.append(data["error"])
            continue
        if name == "calculate_conversion":
            summaries.append(f"**{data['amount']:g} {data['currency']} = {rub(data['total_rub'])} ₽**. Курс: {data['rate_rub']} ₽ за единицу на {data['date']}.")
            if output_format != "markdown":
                surfaces.extend(surface(data, "card"))
        elif name == "get_rate_history":
            summaries.append(f"**{data['currency']} за {data['days']} дней:**\n\n" + "\n".join(f"- {p['date']}: {p['rate']} ₽" for p in data["points"]))
            if output_format != "markdown":
                surfaces.extend(surface(data, "chart"))
        elif name == "get_rate":
            summaries.append(f"**1 {data['currency']} = {data['rate_rub']} ₽** по официальному курсу Банка России на {data['date']}.")
        if data.get("source"):
            summaries[-1] += f"\n\n[Источник: Банк России]({data['source']})"
    return {"format": "a2ui" if surfaces else "markdown", "a2ui_version": "0.8", "markdown": "\n\n".join(summaries) if results else (text or "Уточни, какую валюту и сумму нужно посчитать."), "a2ui": surfaces}
