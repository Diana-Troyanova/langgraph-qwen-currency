"""План от LLM проверяется; данные и A2UI 1.0 собираются только сервером."""

from uuid import uuid4
import re
from pydantic import BaseModel, Field, ValidationError
from typing import Literal
from a2ui.builder.v1_0 import Action, ActionEvent, Button, Card, Column, ComponentTree, Text
from a2ui.core.basic_catalog import BasicCatalog
from a2ui.core.schema import ProtocolVersion
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage
from a2ui.utils import validate_payload
from recipes import catalog

BASIC_CATALOG = BasicCatalog(ProtocolVersion.V1_0)


class UiAction(BaseModel):
    label: str = Field(min_length=1, max_length=48)
    message: str = Field(min_length=1, max_length=250)


class UiPlan(BaseModel):
    view: Literal["text", "cards", "recipe"] = "text"
    recipe_ids: list[str] = Field(default_factory=list, max_length=3)
    actions: list[UiAction] = Field(default_factory=list, max_length=3)


def extract_plan(text):
    # Некоторые локальные модели возвращают служебный блок прямо в content.
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    text = re.sub(r"<think>.*", "", text, flags=re.S)
    start = text.find("<ui-plan>")
    if start < 0:
        return text.strip(), None
    end = text.find("</ui-plan>", start)
    reply = text[:start].strip()
    if end < 0:
        return reply, None
    try:
        payload = text[start + len("<ui-plan>"):end].strip()
        if payload.startswith("```json") and payload.endswith("```"):
            payload = payload[7:-3].strip()
        return reply, UiPlan.model_validate_json(payload)
    except ValidationError:
        return reply, None


def collect_results(results):
    allowed, missing = {}, {}
    for result in results:
        rows = result["data"] if isinstance(result["data"], list) else [result["data"]]
        for r in rows:
            if not isinstance(r, dict) or r.get("id") not in catalog():
                continue
            rid = r["id"]
            allowed[rid] = catalog()[rid]
            if "ingredients" in r:
                allowed[rid] = r
            if "missing" in r:
                missing[rid] = r["missing"]
    return allowed, missing


def nutrition_markdown(recipe, detailed=False):
    nutrition = recipe.get("nutrition", {})
    if not nutrition.get("complete"):
        return "КБЖУ не рассчитано: нет справочных данных для части ингредиентов."

    def line(values):
        return (f"≈ {values['kcal']:g} ккал · Б {values['protein_g']:g} г · "
                f"Ж {values['fat_g']:g} г · У {values['carbs_g']:g} г").replace(".", ",")

    text = "**На порцию:** " + line(nutrition["per_serving"])
    if detailed:
        text += "\n\n**На всё блюдо:** " + line(nutrition["total"])
        text += "\n\n*КБЖУ — оценка по среднему составу продуктов и весу штучных ингредиентов. Масло учтено полностью.*"
        assumptions = nutrition.get("assumptions", [])
        if assumptions:
            text += "\n\nПринятый вес: " + "; ".join(assumptions) + "."
        if nutrition.get("profiles"):
            text += "\n\nДля расчёта: " + "; ".join(nutrition["profiles"]) + "."
    return text


def recipe_markdown(recipe):
    ingredients = "\n".join(f"- {name}: {qty:g} {unit}" for name, qty, unit in recipe["ingredients"])
    steps = "\n".join(f"{i}. {step}" for i, step in enumerate(recipe["steps"], 1))
    return f"## {recipe['name']}\n\n~{recipe['minutes']} мин · {recipe['servings']} порц.\n\n{nutrition_markdown(recipe, detailed=True)}\n\n### Ингредиенты\n\n{ingredients}\n\n### Приготовление\n\n{steps}"


def build_surface(plan, allowed, missing):
    blocks = []
    default_labels = set()
    ids = list(dict.fromkeys(r for r in plan.recipe_ids if r in allowed))
    for i, rid in enumerate(ids):
        r = allowed[rid]
        body = recipe_markdown(r) if plan.view == "recipe" else f"### {r['name']}\n\n~{r['minutes']} мин · {r['servings']} порц.\n\nПродукты: {', '.join(v[0] for v in r['ingredients'])}."
        if plan.view != "recipe":
            body += "\n\n" + nutrition_markdown(r) + "\n\n*КБЖУ ориентировочное.*"
        if missing.get(rid):
            body += "\n\n**Не хватает:** " + ", ".join(missing[rid])
        button = Button(id=f"recipe_{i}_open", child=Text(text="Открыть рецепт" if plan.view != "recipe" else "На 4 порции"), action=Action(event=ActionEvent(name="chat_message", context={"message": f"Покажи рецепт {rid}" if plan.view != "recipe" else f"Пересчитай рецепт {rid} на 4 порции"})))
        default_labels.add("открыть рецепт" if plan.view != "recipe" else "на 4 порции")
        blocks.append(Card(id=f"recipe_{i}", child=Column(children=[Text(text=body), button])))
    for i, action in enumerate(plan.actions):
        if action.label.strip().lower() in default_labels:
            continue
        blocks.append(Button(id=f"action_{i}", child=Text(text=action.label), action=Action(event=ActionEvent(name="chat_message", context={"message": action.message}))))
    if not blocks:
        return []
    tree = ComponentTree(Column(id="root", children=blocks), surface_id="answer_" + uuid4().hex[:12])
    message = CreateSurfaceMessage(create_surface=CreateSurface(surface_id=tree.surface_id, catalog_id=BASIC_CATALOG.catalog_id, components=tree.flatten())).model_dump(by_alias=True, exclude_none=True)
    validate_payload([BASIC_CATALOG], [message])
    return [message]


def present(results, text="", output_format="auto"):
    reply, plan = extract_plan(text)
    allowed, missing = collect_results(results)
    if allowed and plan is None:
        plan = UiPlan(view="cards", recipe_ids=list(allowed)[:3])
    if results and not allowed:
        errors = [row["error"] for result in results for row in (result["data"] if isinstance(result["data"], list) else [result["data"]]) if isinstance(row, dict) and "error" in row]
        reply = " ".join(errors) or "Подходящих рецептов в каталоге не найдено. Попробуйте другие продукты или увеличьте время."
        plan = None
    summary = []
    for rid, r in allowed.items():
        line = f"- **{r['name']}** (~{r['minutes']} мин)\n\n{nutrition_markdown(r)}"
        if missing.get(rid):
            line += ". Не хватает: " + ", ".join(missing[rid])
        summary.append(line)
    if plan and plan.view == "recipe":
        summary = [recipe_markdown(allowed[rid]) for rid in dict.fromkeys(plan.recipe_ids) if rid in allowed]
    markdown = "\n\n".join(p for p in (reply, "\n\n".join(summary)) if p) or "Подходящих рецептов не найдено. Уточни продукты и время."
    messages = []
    if output_format != "markdown" and plan and plan.view != "text":
        try:
            messages = build_surface(plan, allowed, missing)
        except Exception:
            # Ошибка UI не лишает пользователя текстового ответа.
            messages = []
    return {"format": "a2ui" if messages else "markdown", "a2ui_version": "1.0", "intro": reply, "markdown": markdown, "a2ui": messages}
