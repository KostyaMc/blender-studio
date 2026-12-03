"""Run with pytest or with the Python standard library."""
import json
import unittest

from addon.commands import parse, validate


class CommandTests(unittest.TestCase):
    def test_allowed_actions(self):
        examples = [
            {"action": "create_object", "object_type": "cube", "name": "Стол",
             "parameters": {"dimensions": [2, 1, .1], "material": "metal"}},
            {"action": "modify_object", "name": "Cube", "parameters": {"rotation": [0, 0, 90]}},
            {"action": "delete_object", "name": "Cube"},
            {"action": "assign_material", "name": "Cube", "parameters": {"material": "glass"}},
            {"action": "create_light", "parameters": {"preset": "night"}},
            {"action": "create_camera", "parameters": {"target": "Cube"}},
            {"action": "generate_scene", "parameters": {"template": "solar", "seed": -42}},
            {"action": "inspect_scene"},
        ]
        for command in examples:
            with self.subTest(command=command):
                self.assertEqual(parse(json.dumps(command).encode()), command)

    def test_rejects_malformed_and_unsupported_commands(self):
        commands = [
            [], None, {"action": []}, {"action": "run_python"},
            {"action": "delete_object"},
            {"action": "modify_object", "name": "Cube"},
            {"action": "inspect_scene", "code": "anything"},
            {"action": "inspect_scene", "parameters": []},
            {"action": "inspect_scene", "parameters": {"path": "output.json"}},
            {"action": "generate_scene", "parameters": {"seed": True}},
            {"action": "generate_scene", "parameters": {"seed": 2147483648}},
            {"action": "create_object", "object_type": "arbitrary"},
            {"action": "create_object", "object_type": "cube", "name": " "},
            {"action": "create_object", "object_type": "cube", "name": "Я" * 40},
        ]
        for command in commands:
            with self.subTest(command=command), self.assertRaises(ValueError):
                validate(command)

    def test_rejects_invalid_values(self):
        cases = [
            {"dimensions": [0, 1, 1]}, {"dimensions": [1, 1]},
            {"location": [1, 1, True]}, {"rotation": [1, 2, float("inf")]},
            {"roughness": float("nan")}, {"detail": 65}, {"color": [1, 0, 0, -1]},
            {"material": "arbitrary"}, {"location": ["0", 0, 0]},
            {"dimensions": [10**400, 1, 1]},
        ]
        for parameters in cases:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                validate({"action": "create_object", "object_type": "torus",
                          "parameters": parameters})

    def test_rejects_bad_json(self):
        for payload in [b"{}", b"{", b'{"action":"inspect_scene","action":"create_light"}',
                        b" " * 65537, b"\x80", b"[" * 2000]:
            with self.subTest(prefix=payload[:20]), self.assertRaises(ValueError):
                parse(payload)

    def test_environment_parameters(self):
        command = {"action": "generate_scene", "parameters": {
            "template": "coast", "size": 64, "relief": 0, "density": .75, "distribution": "clusters",
        }}
        self.assertEqual(validate(command), command)
        for invalid in [{"size": True}, {"relief": -1}, {"density": 2.1},
                        {"distribution": "random"}, {"template": "lab"}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate({**command, "parameters": command["parameters"] | invalid})
