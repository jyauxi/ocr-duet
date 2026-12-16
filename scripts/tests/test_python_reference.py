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
