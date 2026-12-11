"""Проверки каталога, инструментов, A2UI и HTTP без запросов к LLM."""

import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from a2ui.utils import validate_payload
from recipes import catalog, search_recipes, get_recipe, scale_recipe
from presentation import BASIC_CATALOG, present
from server import app, lock
from agent import answer_events
from langchain_core.messages import AIMessage
from types import SimpleNamespace


class RecipeTests(unittest.TestCase):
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
