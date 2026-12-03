"""Verify provider contracts without sending any network requests."""
import json
import unittest
from unittest.mock import patch

from addon.provider import OllamaProvider, OpenAIProvider, validate_plan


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
        self.assertFalse(body["think"])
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

    def test_cloud_validates_composite_plan(self):
        command = {"action": "create_composite", "name": "Beacon", "parameters": {"parts": [
            {"shape": "cylinder", "dimensions": [2, 2, 3]},
            {"shape": "sphere", "dimensions": [1, 1, 1], "location": [0, 0, 2]},
        ]}}
        choice = {"finish_reason": "stop", "message": {"content": json.dumps({"commands": [command]})}}
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}), patch(
                "addon.provider._json_request", return_value={"choices": [choice]}) as request:
            provider = OpenAIProvider("test-model")
            self.assertEqual(provider.plan("Создай маяк", {}), [command])
            conn, _, endpoint, body, headers = request.call_args.args
            self.assertEqual((conn.host, endpoint), ("api.openai.com", "/v1/chat/completions"))
            self.assertEqual(headers["Authorization"], "Bearer test-key")
            self.assertEqual(body["response_format"], {"type": "json_object"})
            command["parameters"]["parts"][0]["shape"] = "invalid"
            choice["message"]["content"] = json.dumps({"commands": [command]})
            with self.assertRaisesRegex(ValueError, "parts"):
                provider.plan("Создай маяк", {})
