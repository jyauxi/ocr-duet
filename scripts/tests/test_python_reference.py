"""Exercise reference orchestration without importing MLX or loading packs."""
import importlib.util
import sys
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

REFERENCE = Path(__file__).resolve().parents[1] / "python-reference.py"
spec = importlib.util.spec_from_file_location("python_reference", REFERENCE)
reference = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {name: ModuleType(name) for name in ("mlx", "mlx.core", "numpy")}):
    spec.loader.exec_module(reference)


class FusedReference(unittest.TestCase):
    def test_unlimited2_uses_one_request_with_the_pack_cap(self):
        runner = reference.Runner()
        runner.one = Mock(return_value=("output", {}))
        kind = "unlimited-ocr-2"
        pages = [f"page-{i}.png" for i in range(30)]
        self.assertEqual(runner.run(kind, reference.PACKS[kind], pages, reference.FUSED_PROMPT,
                                    fused=True), ("output", [{}]))
        runner.one.assert_called_once_with(kind, reference.PACKS[kind], pages, "Multi page parsing.",
                                           16384, True)


class FollowUpReference(unittest.TestCase):
    def test_second_generation_replays_the_first_exchange_with_both_images(self):
        runner = reference.Runner()
        runner.one = Mock(side_effect=[("first answer", {}), ("second answer", {})])
        kind = "deepseek-ocr-2"
        pack = reference.PACKS[kind]
        text, runs = runner.run(kind, pack, ["first.png"], "Free OCR.", fused=False,
                                follow_up="second.png")
        self.assertEqual(text, "first answer\n\n----- follow-up -----\n\nsecond answer")
        self.assertEqual(len(runs), 2)
        first, second = runner.one.call_args_list
        self.assertEqual(first.args, (kind, pack, ["first.png"], "Free OCR.", 8192, False))
        self.assertEqual(second.args[:3], (kind, pack, ["first.png", "second.png"]))
        user = {"role": "user", "content": [
            {"type": "image"}, {"type": "text", "text": "Free OCR."}
        ]}
        self.assertEqual(second.args[3], [user, {"role": "assistant", "content": "first answer"}, user])
