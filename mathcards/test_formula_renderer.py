import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mathcards.formula_renderer import TypstFormulaRenderer


class FormulaCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cache = Path(self.directory.name)
        self.calls = []
        self.runner = patch("mathcards.formula_renderer.subprocess.run", side_effect=self.run_typst)
        self.runner.start()
        self.addCleanup(self.runner.stop)

    def run_typst(self, command, **kwargs):
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.calls.append(command)
        if command[1] == "compile":
            # Only the PNG envelope matters to the disk-cache reader.
            Path(command[3]).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x00IEND\xaeB\x60\x82")
            return subprocess.CompletedProcess(command, 0, "", "")
        return subprocess.CompletedProcess(command, 0, '[{"value": {"item": {"width": 42.0}}}]', "")

    def test_new_renderer_reuses_disk_without_compiling_or_rewriting(self):
        with TypstFormulaRenderer(self.cache) as renderer:
            first = renderer.queue_formula("$ x $", 360).result()
        timestamp = first.png_path.stat().st_mtime_ns
        with TypstFormulaRenderer(self.cache) as renderer:
            future = renderer.queue_formula("$ x $", 360)
            self.assertTrue(future.done())
            self.assertEqual(future.result().png_path, first.png_path)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(first.png_path.stat().st_mtime_ns, timestamp)

    def test_seed_cache_is_read_in_place_and_new_formulas_use_the_writable_cache(self):
        seed = self.cache / "seed"
        writable = self.cache / "player"
        executable = self.cache / "typst" / "typst.exe"
        with TypstFormulaRenderer(seed) as renderer:
            fixed = renderer.queue_formula("$ x $", 360).result()
        with TypstFormulaRenderer(writable, typst_executable=executable, seed_directory=seed) as renderer:
            reused = renderer.queue_formula("$ x $", 360).result()
            self.assertEqual(reused.png_path, fixed.png_path)
            self.assertFalse(writable.exists())
            dynamic = renderer.queue_formula("$ y $", 360).result()
            self.assertEqual(dynamic.png_path.parent, writable)
        self.assertEqual(len(self.calls), 2)
        command = self.calls[-1]
        self.assertEqual(command[0], str(executable))
        self.assertIn("--font-path", command)
        self.assertIn("--ignore-system-fonts", command)

    def test_render_options_have_distinct_cache_entries(self):
        with TypstFormulaRenderer(self.cache) as renderer:
            futures = [
                renderer.queue_formula("$ x $", 360),
                renderer.queue_formula("$ x $", 180),
                renderer.queue_formula("$ x $", 360, frac_inline=False),
                renderer.queue_formula("$ x $", 360, custom_header="#set text(size: 24pt)"),
                renderer.queue_formula("$ x $", 360, query_block="#metadata(()) <layout>"),
            ]
            self.assertIs(renderer.queue_formula("$ x $", 360), futures[0])
            names = {future.result().name for future in futures}
        with TypstFormulaRenderer(self.cache, padding_pt=2) as renderer:
            names.add(renderer.queue_formula("$ x $", 360).result().name)
        self.assertEqual(len(names), 6)

    def test_layout_metadata_survives_restart(self):
        query = "#metadata(()) <layout>"
        with TypstFormulaRenderer(self.cache) as renderer:
            first = renderer.queue_formula("$ x $", 360, query_block=query).result()
        self.assertEqual(first.layout_data, {"item": {"width": 42.0}})
        with TypstFormulaRenderer(self.cache) as renderer:
            second = renderer.queue_formula("$ x $", 360, query_block=query).result()
        self.assertEqual(second.layout_data, first.layout_data)
        self.assertEqual(len(self.calls), 2)

    def test_truncated_png_is_regenerated(self):
        with TypstFormulaRenderer(self.cache) as renderer:
            first = renderer.queue_formula("$ x $", 360).result()
        first.png_path.write_bytes(b"\x89PNG\r\n\x1a\n")
        with TypstFormulaRenderer(self.cache) as renderer:
            self.assertTrue(renderer.queue_formula("$ x $", 360).result().success)
        self.assertEqual(len(self.calls), 2)

    def test_failure_is_retried_and_partial_output_is_removed(self):
        def fail(command, **kwargs):
            Path(command[3]).write_bytes(b"partial")
            return subprocess.CompletedProcess(command, 1, "", "compile failed")

        with TypstFormulaRenderer(self.cache) as renderer:
            with patch("mathcards.formula_renderer.subprocess.run", side_effect=fail):
                result = renderer.queue_formula("$ x $", 360).result()
            self.assertFalse(result.success)
            self.assertEqual(list(self.cache.glob("*.png")), [])
            self.assertTrue(renderer.queue_formula("$ x $", 360).result().success)

    def test_typst_launch_error_is_reported_as_a_failed_formula(self):
        with TypstFormulaRenderer(self.cache) as renderer:
            with patch("mathcards.formula_renderer.subprocess.run", side_effect=OSError("invalid handle")):
                result = renderer.queue_formula("$ x $", 360).result()
        self.assertFalse(result.success)
        self.assertIn("invalid handle", result.stderr)


if __name__ == "__main__":
    unittest.main()
