"""Локальный каталог и точный пересчёт ингредиентов. Сеть не используется."""

import json
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
from langchain_core.tools import tool
from nutrition import calculate_nutrition

ALIASES = {
    "яйцо": "яйца", "яиц": "яйца", "яйцами": "яйца", "сыром": "сыр",
    "помидор": "помидоры", "томаты": "помидоры", "томат": "помидоры", "помидорами": "помидоры",
    "огурец": "огурцы", "огурцами": "огурцы", "паста": "макароны", "спагетти": "макароны",
    "банан": "бананы", "яблоко": "яблоки", "яблок": "яблоки", "картошка": "картофель",
    "репчатый лук": "лук", "овсянка": "овсяные хлопья", "грибы": "шампиньоны",
    "зеленый горошек": "горошек", "масло": "растительное масло",
    "кабачки": "кабачок", "чечевица": "красная чечевица",
    "нут": "консервированный нут", "фасоль": "консервированная фасоль",
    "свекла вареная": "вареная свекла", "вареная свёкла": "вареная свекла",
}
PANTRY = {"вода", "соль", "растительное масло"}


def normalize(value):
    value = " ".join(value.lower().replace("ё", "е").strip().split())
    return ALIASES.get(value, value)


@lru_cache(maxsize=1)
def catalog():
    data = json.loads(Path(__file__).with_name("data").joinpath("recipes.json").read_text(encoding="utf-8"))
    ids = set()
    for r in data:
        if r["id"] in ids or r["servings"] <= 0 or r["minutes"] <= 0 or not r["steps"] or not r["ingredients"]:
            raise ValueError("Некорректный каталог рецептов.")
        ids.add(r["id"])
        if any(qty <= 0 for _, qty, _ in r["ingredients"]):
            raise ValueError("Количество ингредиента должно быть положительным.")
        r["nutrition"] = calculate_nutrition(r)
    return {r["id"]: r for r in data}


@tool
def search_recipes(ingredients: list[str] | None = None, max_minutes: int = 60, exclude: list[str] | None = None, query: str | None = None) -> list[dict]:
    """Ищет до трёх рецептов по имеющимся продуктам, времени и исключениям.
    Вода, соль и растительное масло считаются базовыми. Список missing честно
    показывает, что нужно докупить; пустой список — все продукты есть.

    Args:
        ingredients: Продукты пользователя, например ["яйца", "помидоры", "сыр"].
        max_minutes: Максимальное время приготовления в минутах, от 1 до 180.
        exclude: Продукты, которые нельзя включать в рецепт.
        query: Часть названия блюда ("оладьи", "суп") или приём пищи ("завтрак", "обед", "ужин", "перекус"). Не повторяйте здесь отдельные продукты: они передаются в ingredients.
    """
    if not 1 <= max_minutes <= 180:
        return [{"error": "Время должно быть от 1 до 180 минут."}]
    # Если модель поместила продукт в query, ищем по продукту, а не по названию.
    food_names = {normalize(name) for r in catalog().values() for name, _, _ in r["ingredients"]}
    if query and normalize(query) in food_names:
        ingredients = list(ingredients or []) + [query]
        query = None
    available = {normalize(v) for v in ingredients or []} | PANTRY
    excluded = {normalize(v) for v in exclude or []}
    found = []
    meal = normalize(query) if query else None
    meal = meal if meal in {"завтрак", "обед", "ужин", "перекус"} else None
    for r in catalog().values():
        if meal and meal not in r.get("meals", []):
            continue
        if query and not meal and normalize(query) not in normalize(r["name"]):
            continue
        names = {normalize(v[0]) for v in r["ingredients"]}
        if r["minutes"] > max_minutes or names & excluded:
            continue
        matched = sorted((names - PANTRY) & available)
        if ingredients and not matched:
            continue
        missing = sorted(names - available) if ingredients else []
        found.append({"id": r["id"], "name": r["name"], "minutes": r["minutes"], "servings": r["servings"], "matched": matched, "missing": missing, "nutrition_per_serving": r["nutrition"].get("per_serving"), "nutrition_estimated": True})
    return sorted(found, key=lambda r: (len(r["missing"]), -len(r["matched"]), r["minutes"], r["id"]))[:3]


@tool
def get_recipe(recipe_id: str) -> dict:
    """Открывает ингредиенты, шаги и примерное КБЖУ рецепта на порцию и всё блюдо.

    Args:
        recipe_id: Id из поиска, например tomato-omelet, или полное название блюда.
    """
    recipe = catalog().get(recipe_id) or next((r for r in catalog().values() if normalize(r["name"]) == normalize(recipe_id)), None)
    return recipe or {"error": "Такого рецепта в каталоге нет. Сначала найдите рецепт."}


@tool
def scale_recipe(recipe_id: str, servings: int) -> dict:
    """Точно пересчитывает количество продуктов на нужное число порций.

    Args:
        recipe_id: Идентификатор рецепта из каталога.
        servings: Желаемое число порций, от 1 до 12.
    """
    recipe = catalog().get(recipe_id)
    if recipe is None:
        return {"error": "Рецепт не найден."}
    if not 1 <= servings <= 12:
        return {"error": "Выберите от 1 до 12 порций."}
    factor = Decimal(servings) / Decimal(recipe["servings"])
    quantities = [[name, float((Decimal(str(qty)) * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), unit] for name, qty, unit in recipe["ingredients"]]
    scaled = {**recipe, "ingredients": quantities, "servings": servings, "note": "Время ориентировочное; для большой порции может потребоваться больше времени."}
    scaled["nutrition"] = calculate_nutrition(scaled)
    return scaled
