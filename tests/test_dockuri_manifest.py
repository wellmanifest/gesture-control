# SPDX-License-Identifier: Apache-2.0
"""Conformance and live read-only invocation tests for standard/dockuri.json."""

from __future__ import annotations

import importlib
import inspect
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STD_DIR = ROOT / "standard"
MANIFEST_PATH = STD_DIR / "dockuri.json"
SECRET_PATTERN = re.compile(
    r"(?:"
    + "gh"
    + r"p_|"
    + "github_"
    + r"pat_|"
    + "sk"
    + r"-[A-Za-z0-9_-]{12,}|"
    + "AK"
    + r"IA[0-9A-Z]{16}|"
    + "PRIV"
    + r"ATE KEY|"
    + r"bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)


def _load_strict(path: Path) -> dict:
    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


class GestureControlDockuriManifestTests(unittest.TestCase):
    def test_manifest_is_closed_read_only_and_secret_free(self) -> None:
        raw_text = MANIFEST_PATH.read_text(encoding="utf-8")
        self.assertIsNone(SECRET_PATTERN.search(raw_text))

        manifest = _load_strict(MANIFEST_PATH)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "wellmanifest-gesture-control")
        self.assertEqual(
            manifest["repository"],
            "https://github.com/wellmanifest/gesture-control",
        )
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertEqual(len(ops), 4)
        self.assertEqual(len({op["id"] for op in ops}), 4)
        self.assertEqual(len({op["uri"] for op in ops}), 4)

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://wellmanifest-gesture-control/"))
            self.assertTrue(op["uri"].endswith("/v1"))
            self.assertTrue(op["effects"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}))
            self.assertEqual(op["inputSchema"]["type"], "object")
            self.assertIs(op["inputSchema"]["additionalProperties"], False)
            self._assert_closed_schema(op["outputSchema"], op["id"])

    def _assert_closed_schema(self, schema: dict, ctx: str) -> None:
        self.assertIsInstance(schema, dict, ctx)
        if "anyOf" in schema:
            self.assertTrue(schema["anyOf"], ctx)
            for branch in schema["anyOf"]:
                self._assert_closed_schema(branch, ctx)
            return
        stype = schema.get("type")
        if stype == "object":
            ap = schema.get("additionalProperties")
            if ap is False:
                props = schema.get("properties")
                self.assertIsInstance(props, dict, ctx)
                for key, sub in props.items():
                    self._assert_closed_schema(sub, f"{ctx}.{key}")
            else:
                self.assertIsInstance(ap, dict, ctx)
                self.assertIn("type", ap, ctx)
        elif stype == "array":
            items = schema.get("items")
            self.assertIsInstance(items, dict, ctx)
            self._assert_closed_schema(items, f"{ctx}[]")
        else:
            self.assertTrue("type" in schema or "const" in schema or "enum" in schema, ctx)

    def test_all_four_runtime_refs_resolve_match_signatures_and_invoke(self) -> None:
        if str(STD_DIR) not in sys.path:
            sys.path.insert(0, str(STD_DIR))
        manifest = _load_strict(MANIFEST_PATH)
        resolved: dict[str, object] = {}
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("standard/"), rel_path)
            mod_name = rel_path.removeprefix("standard/").removesuffix(".py")
            module = importlib.import_module(mod_name)
            target = getattr(module, symbol, None)
            self.assertTrue(callable(target), f"{op['runtimeRef']} is not callable")
            params = set(inspect.signature(target).parameters)
            self.assertTrue(set(op["inputSchema"]["required"]).issubset(params))
            self.assertTrue(set(op["inputSchema"]["properties"]).issubset(params))
            resolved[op["id"]] = target

        example = _load_strict(ROOT / "examples" / "loop.json")
        plan = example["plan"]
        done = example["results"]["confirmed"]
        valid_plan = resolved["gesture_control_validate_plan"](plan)
        self.assertEqual(
            set(valid_plan.keys()),
            {
                "schema",
                "id",
                "scope",
                "observation",
                "target",
                "action",
                "consent",
                "expires_at",
                "max_age_seconds",
                "expected",
            },
        )
        valid_done = resolved["gesture_control_validate_result"](done)
        self.assertEqual(
            set(valid_done.keys()),
            {
                "schema",
                "id",
                "plan",
                "executor",
                "started_at",
                "finished_at",
                "outcome",
                "reason",
                "before",
                "after",
                "verification",
            },
        )
        self.assertTrue(str(resolved["gesture_control_digest"](plan)).startswith("sha256:"))
        self.assertEqual(resolved["gesture_control_assess"](plan, done), "confirmed")


if __name__ == "__main__":
    unittest.main()
