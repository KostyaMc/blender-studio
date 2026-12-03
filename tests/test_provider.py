"""Verify the Ollama contract without sending any network requests."""
import json
import unittest
from unittest.mock import patch

from addon.provider import OllamaProvider, validate_plan


class ProviderTests(unittest.TestCase):
    def test_plan_request_and_validation(self):
        command = {"action": "create_object", "object_type": "tree"}
        response = {"message": {"content": json.dumps({"commands": [command]})}}
        tags = {"models": [{"name": "local:latest", "size": 5000}]}
        with patch("addon.provider._request", side_effect=[tags, response]) as request:
            self.assertEqual(OllamaProvider("local", 1234).plan("Создай дерево", {"counts": {}}),
                             [command])
        self.assertEqual(request.call_args_list[0].args, (1234, "/api/tags"))
        port, endpoint, body = request.call_args_list[1].args
        self.assertEqual((port, endpoint, body["model"]), (1234, "/api/chat", "local:latest"))
        self.assertFalse(body["stream"])
        self.assertIn("commands", body["format"]["properties"])

    def test_rejects_remote_or_uninstalled_model_before_chat(self):
        with patch("addon.provider._request", return_value={"models": []}) as request:
            with self.assertRaisesRegex(ValueError, "отсутствует"):
                OllamaProvider("missing").plan("Запрос", {})
            with self.assertRaisesRegex(ValueError, "локальной"):
                OllamaProvider("gemma:cloud").plan("Запрос", {})
        request.assert_called_once()

    def test_rejects_invalid_plans(self):
        for plan in [None, {"commands": []}, [{"action": "delete_object", "name": "Cube"}],
                     [{"action": "create_object", "object_type": "invalid"}],
                     [{"action": "create_camera"}] * 9]:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                validate_plan(plan)
