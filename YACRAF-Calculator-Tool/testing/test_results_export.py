"""
Tests for model warnings, results export, random seeds and the command-line calculation.

The model-warning and settings tests are headless. The command-line tests start
`main.py --calculate`, which opens a hidden Tk window, so they need a display.

    python3 -m unittest testing/test_results_export.py -v
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest


TOOL_DIRECTORY = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(TOOL_DIRECTORY, "src"))
sys.path.insert(0, os.path.join(TOOL_DIRECTORY, "config"))

import settings as settings_module  # noqa: E402

# results_export reads the settings from config, which would build the whole GUI configuration;
# a stand-in module with a Settings object is enough for the model checks.
config_stub = sys.modules.setdefault("config", types.ModuleType("config"))
if not hasattr(config_stub, "settings"):
    config_stub.settings = settings_module.Settings("example_single")

import results_export  # noqa: E402


class FakeSetupClass:
    def __init__(self, class_type, name, inputs=()):
        self.class_type, self.name, self.inputs = class_type, name, list(inputs)

    def get_configuration_name(self):
        return self.class_type

    def get_instance_name(self):
        return self.name

    def get_input_setup_classes(self):
        return self.inputs


class FakeSetupClassGUI:
    def __init__(self, setup_class):
        self.setup_class = setup_class

    def get_setup_class(self):
        return self.setup_class


class FakeView:
    def __init__(self, setup_classes, excluded=False):
        self.classes_gui = [FakeSetupClassGUI(setup_class) for setup_class in setup_classes]
        self.excluded = excluded

    def is_excluded(self):
        return self.excluded

    def get_setup_classes_gui(self):
        return self.classes_gui


class FakeModel:
    def __init__(self, views):
        self.views = views

    def get_setup_views(self):
        return self.views


class TestModelWarnings(unittest.TestCase):
    def test_connected_attacker_and_own_terminal_event_give_no_warning(self):
        attacker = FakeSetupClass("Attacker", "Hacktivist")
        abuse = FakeSetupClass("Abuse case", "Block streaming", [attacker])
        terminal = FakeSetupClass("Attack event AND", "Stop streaming", [abuse])
        self.assertEqual(results_export.calculation_warnings(FakeModel([FakeView([attacker, abuse, terminal])])), [])

    def test_abuse_case_without_attacker_is_reported(self):
        abuse = FakeSetupClass("Abuse case", "Lonely abuse case")
        warnings = results_export.calculation_warnings(FakeModel([FakeView([abuse])]))
        self.assertEqual(len(warnings), 1)
        self.assertIn("'Lonely abuse case' has no connected Attacker", warnings[0])

    def test_shared_terminal_event_is_reported_once(self):
        attacker = FakeSetupClass("Attacker", "A")
        first = FakeSetupClass("Abuse case", "First", [attacker])
        second = FakeSetupClass("Abuse case", "Second", [attacker])
        shared = FakeSetupClass("Attack event OR", "Shared step", [first, second])
        # Linked copies in two views share one setup class and must be counted once
        model = FakeModel([FakeView([attacker, first, second, shared]), FakeView([shared, first])])
        warnings = results_export.calculation_warnings(model)
        self.assertEqual(len(warnings), 1)
        self.assertIn("'Shared step' is the terminal attack event of several abuse cases ('First', 'Second')", warnings[0])

    def test_excluded_views_are_not_checked(self):
        abuse = FakeSetupClass("Abuse case", "Excluded abuse case")
        self.assertEqual(results_export.calculation_warnings(FakeModel([FakeView([abuse], excluded=True)])), [])


class TestRandomSeedSetting(unittest.TestCase):
    def test_seed_text_is_parsed(self):
        settings = settings_module.Settings("example_single")
        self.assertIsNone(settings.get_random_seed())
        settings.set_random_seed(" 42 ")
        self.assertEqual(settings.get_random_seed(), 42)
        settings.set_random_seed("")
        self.assertIsNone(settings.get_random_seed())
        with self.assertRaises(ValueError):
            settings.set_random_seed("not a number")


class TestCommandLineCalculation(unittest.TestCase):
    """Runs main.py --calculate on bundled saves, from a folder other than the tool's."""

    def run_calculation(self, *arguments):
        completed = subprocess.run([sys.executable, os.path.join(TOOL_DIRECTORY, "main.py"), *arguments],
                                   cwd=tempfile.gettempdir(), capture_output=True, text=True, timeout=600)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout

    def test_seed_makes_results_repeatable_and_files_are_written(self):
        settings_file = os.path.join(TOOL_DIRECTORY, "config", "settings.txt")
        settings_before = open(settings_file).read() if os.path.exists(settings_file) else None

        with tempfile.TemporaryDirectory() as directory:
            first, second = (os.path.join(directory, name) for name in ("first.csv", "second.csv"))
            json_path = os.path.join(directory, "results.json")
            self.run_calculation("Cloud", "--calculate", "--seed", "3", "--output", first)
            self.run_calculation("Cloud", "--calculate", "--seed", "3", "--output", second)
            self.run_calculation("Cloud", "--calculate", "--seed", "3", "--output", json_path)

            with open(first) as file_first, open(second) as file_second:
                self.assertEqual(file_first.read(), file_second.read())

            with open(first, newline="") as file_csv:
                rows = list(csv.DictReader(file_csv))
            self.assertEqual(tuple(rows[0].keys()), results_export.CSV_COLUMNS)
            risks = [row for row in rows if row["class"] == "Loss event" and row["attribute"] == "Risk"]
            self.assertTrue(risks and all(row["p50"] for row in risks))

            with open(json_path) as file_json:
                results = json.load(file_json)
            self.assertEqual((results["save"], results["random_seed"]), ("Cloud", 3))
            self.assertEqual(len(rows), sum(len(block["attributes"]) for view in results["views"] for block in view["blocks"]))

        settings_after = open(settings_file).read() if os.path.exists(settings_file) else None
        self.assertEqual(settings_before, settings_after, "--calculate must not change config/settings.txt")

    def test_summary_lists_results_and_warnings(self):
        output = self.run_calculation("example_distribution", "--calculate", "--seed", "1")
        self.assertIn("Save: example_distribution", output)
        self.assertIn("Abuse case 'Example abuse case'", output)
        self.assertIn("has no connected Attacker", output)


if __name__ == "__main__":
    unittest.main()
