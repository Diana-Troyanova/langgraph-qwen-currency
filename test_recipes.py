"""Проверки каталога, инструментов, A2UI и HTTP без запросов к LLM."""

import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from a2ui.utils import validate_payload
from recipes import catalog, search_recipes, get_recipe, scale_recipe
from presentation import BASIC_CATALOG, present
from server import app, lock
from agent import answer_events, direct_action
from langchain_core.messages import AIMessage, ToolMessage
from nutrition import calculate_nutrition
from types import SimpleNamespace


class RecipeTests(unittest.TestCase):
    def test_quick_dinner_works_while_model_is_busy(self):
        with TestClient(app) as client:
            lock.acquire()
            try:
                response = client.post('/api/chat', json={'message': 'Предложи ужин за 20 минут'})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(json.loads(response.text.splitlines()[-1])['event'], 'answer')
                self.assertTrue(lock.locked())
                busy = client.post('/api/chat', json={'message': 'Подскажи что-нибудь вкусное'})
                self.assertEqual(busy.status_code, 429)
            finally:
                lock.release()

    def test_quick_dinner_does_not_invent_food_constraints(self):
        with patch("agent.build_graph", side_effect=AssertionError("LLM is not needed")):
            events = list(answer_events("Предложи ужин за 20 минут", []))
        self.assertEqual(events[0]["data"]["args"], {"query": "ужин", "max_minutes": 20})
        self.assertEqual(events[-1]["data"]["format"], "a2ui")
        self.assertNotIn("не найдено", events[-1]["data"]["markdown"])
        self.assertIsNone(direct_action("Предложи ужин за 20 минут без яиц"))

    def test_ingredient_in_query_is_not_a_title_filter(self):
        results = search_recipes.invoke({"query": "яиц"})
        self.assertTrue(results)
        self.assertTrue(all("яйца" in [i[0] for i in catalog()[r["id"]]["ingredients"]] for r in results))

    def test_empty_tool_list_is_not_a_parameter_error(self):
        graph = SimpleNamespace(stream=lambda *a, **kw: iter([
            {"tools": {"messages": [ToolMessage(content=[], name="search_recipes", tool_call_id="empty")]}}
        ]))
        with patch("agent.build_graph", return_value=graph):
            result = list(answer_events("Что приготовить?", []))[-1]["data"]
        self.assertIn("не найдено", result["markdown"])
        self.assertNotIn("обработать параметры", result["markdown"])

    def test_dinner_search_without_ingredients(self):
        results = search_recipes.invoke({"query": "ужин", "max_minutes": 20})
        self.assertTrue(results)
        self.assertTrue(all(r["minutes"] <= 20 and "ужин" in catalog()[r["id"]]["meals"] for r in results))
        self.assertTrue(all(r["missing"] == [] for r in results))

    def test_all_recipes_have_nutrition(self):
        self.assertTrue(all(r["nutrition"]["complete"] for r in catalog().values()))

    def test_nutrition_known_recipe_and_scaling(self):
        initial = catalog()["scrambled-eggs"]["nutrition"]
        self.assertEqual(initial["total"]["kcal"], 394)
        self.assertEqual(initial["per_serving"]["kcal"], 197)
        self.assertEqual(initial["total"]["protein_g"], 25.3)
        scaled = scale_recipe.invoke({"recipe_id": "scrambled-eggs", "servings": 4})["nutrition"]
        self.assertAlmostEqual(scaled["total"]["kcal"], initial["total"]["kcal"] * 2, delta=1)
        self.assertEqual(scaled["per_serving"], initial["per_serving"])

    def test_unknown_nutrition_is_not_reported_as_zero(self):
        result = calculate_nutrition({"servings": 1, "ingredients": [["неизвестный продукт", 100, "г"]]})
        self.assertFalse(result["complete"])
        self.assertNotIn("total", result)

    def test_recipe_without_model_ui_plan_still_has_cards_and_nutrition(self):
        recipe = get_recipe.invoke({"recipe_id": "scrambled-eggs"})
        response = present([{"tool": "get_recipe", "data": recipe}], "Вот рецепт.")
        self.assertEqual(response["format"], "a2ui")
        self.assertIn("На порцию", json.dumps(response["a2ui"], ensure_ascii=False))
        detailed = self.answer(view="recipe")
        self.assertIn("На всё блюдо", detailed["markdown"])

    def test_incomplete_model_response_is_not_displayed(self):
        graph = SimpleNamespace(stream=lambda *a, **kw: iter([
            {"model": {"messages": [AIMessage(content="Незавершённое рассуждение", response_metadata={"done_reason": "length"})]}}
        ]))
        with patch("agent.build_graph", return_value=graph):
            events = list(answer_events("Что приготовить?", []))
        self.assertEqual(events[-1]["event"], "error")
        self.assertNotIn("Незавершённое рассуждение", json.dumps(events, ensure_ascii=False))

    def test_card_action_does_not_wait_for_model(self):
        with patch("agent.build_graph", side_effect=AssertionError("LLM is not needed")):
            events = list(answer_events("Покажи рецепт broccoli-omelet", []))
        self.assertEqual(events[-1]["event"], "answer")
        self.assertIn("Омлет с брокколи", events[-1]["data"]["markdown"])

    def test_catalog(self):
        self.assertEqual(len(catalog()),48)

    def test_search_matching_and_aliases(self):
        found=search_recipes.invoke({"ingredients":["яйцо","помидор","сыр"],"max_minutes":15})
        self.assertEqual(found[0]["id"],"tomato-omelet")
        self.assertEqual(found[0]["missing"],[])

    def test_exclusion_and_time(self):
        found=search_recipes.invoke({"ingredients":["яйца","сыр","помидоры"],"exclude":["сыр"],"max_minutes":15})
        self.assertNotIn("tomato-omelet",[r["id"] for r in found])
        self.assertTrue(all(r["minutes"]<=15 for r in found))

    def test_missing_is_explicit(self):
        found=search_recipes.invoke({"ingredients":["яйца"],"max_minutes":15,"query":"омлет с помидорами"})
        self.assertIn("сыр",found[0]["missing"])

    def test_no_match(self):
        self.assertEqual(search_recipes.invoke({"ingredients":["ананас"]}),[])
        self.assertIn("error",get_recipe.invoke({"recipe_id":"unknown"}))
        response=present([{"tool":"search_recipes","data":[]}],"Придуманный рецепт")
        self.assertNotIn("Придуманный",response["markdown"])

    def test_scaling(self):
        scaled=scale_recipe.invoke({"recipe_id":"tomato-omelet","servings":4})
        self.assertEqual(scaled["ingredients"][0][1],8)
        self.assertEqual(scaled["servings"],4)
        self.assertEqual(catalog()["tomato-omelet"]["ingredients"][0][1],4)
        self.assertIn("error",scale_recipe.invoke({"recipe_id":"tomato-omelet","servings":0}))

    def answer(self,view="cards",ids=None,mode="auto"):
        results=[{"tool":"search_recipes","data":search_recipes.invoke({"ingredients":["яйца","сыр","помидоры"],"max_minutes":15})}]
        text='Нашла вариант. <ui-plan>'+json.dumps({"view":view,"recipe_ids":ids or ["tomato-omelet"]})+'</ui-plan>'
        return present(results,text,mode)

    def test_official_a2ui_and_buttons(self):
        response=self.answer()
        self.assertEqual(response["format"],"a2ui")
        self.assertEqual(response["a2ui"][0]["version"],"1.0")
        validate_payload([BASIC_CATALOG],response["a2ui"])
        components=response["a2ui"][0]["createSurface"]["components"]
        button=next(c for c in components if c["component"]=="Button")
        self.assertEqual(button["action"]["event"]["context"]["message"],"Покажи рецепт tomato-omelet")

    def test_text_mode(self):
        response=self.answer(mode="markdown")
        self.assertEqual(response["format"],"markdown")
        self.assertFalse(response["a2ui"])
        self.assertNotIn("ui-plan",response["markdown"])

    def test_unknown_plan_id_and_broken_plan(self):
        self.assertFalse(self.answer(ids=["unknown"])["a2ui"])
        response=present([],"Привет. <ui-plan>{broken</ui-plan>")
        self.assertEqual(response["markdown"],"Привет.")
        response=present([],"Служебный текст</think>Привет.")
        self.assertEqual(response["markdown"],"Привет.")

    def test_full_recipe_uses_scaled_data(self):
        result=scale_recipe.invoke({"recipe_id":"tomato-omelet","servings":4})
        response=present([{"tool":"scale_recipe","data":result}],'<ui-plan>{"view":"recipe","recipe_ids":["tomato-omelet"]}</ui-plan>')
        self.assertIn("яйца: 8",response["markdown"])
        self.assertIn("Приготовление",response["markdown"])

    def test_api_validation_and_stream(self):
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/chat",json={"message":" "}).status_code,422)
            with patch("server.answer_events",return_value=iter([{"event":"answer","data":self.answer()}])):
                response=client.post("/api/chat",json={"message":"Что приготовить?"})
                self.assertEqual(response.status_code,200)
                self.assertEqual(json.loads(response.text.splitlines()[-1])["event"],"answer")
            self.assertFalse(lock.locked())

    def test_ui_failure_keeps_text(self):
        with patch("presentation.build_surface",side_effect=RuntimeError("bad UI")):
            response=self.answer()
            self.assertEqual(response["format"],"markdown")
            self.assertTrue(response["markdown"])


if __name__=="__main__":
    unittest.main()
