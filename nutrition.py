"""Оценка КБЖУ по исходным продуктам, без вычислений языковой моделью."""

import json
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def nutrition_table():
    return json.loads(Path(__file__).with_name("data").joinpath("nutrition.json").read_text(encoding="utf-8"))


def calculate_nutrition(recipe):
    table = nutrition_table()
    totals = [Decimal(0) for _ in table["columns"]]
    missing, weights = [], []
    for name, quantity, unit in recipe["ingredients"]:
        food = table["foods"].get(name)
        grams = 1 if unit == "г" else (food or {}).get("units", {}).get(unit)
        if food is None or grams is None:
            missing.append(f"{name} ({unit})")
            continue
        mass = Decimal(str(quantity)) * Decimal(str(grams))
        for i, value in enumerate(food["per_100g"]):
            totals[i] += mass * Decimal(str(value)) / 100
        if unit != "г" and any(food["per_100g"]):
            weights.append(f"{name}: 1 {unit} ≈ {grams:g} г")
    if missing:
        return {"estimated": True, "complete": False, "missing": missing}

    def rounded(divisor):
        return {key: float((value / Decimal(str(divisor))).quantize(
            Decimal("1") if key == "kcal" else Decimal("0.1"), rounding=ROUND_HALF_UP
        )) for key, value in zip(table["columns"], totals)}

    return {"estimated": True, "complete": True, "total": rounded(1),
            "per_serving": rounded(recipe["servings"]), "assumptions": weights,
            "note": table["note"], "profiles": [f"{name}: {table['profiles'][name]}" for name, _, _ in recipe["ingredients"] if name in table["profiles"]]}
