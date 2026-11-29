import csv
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from src.hash_table import HashTable
from experiments.probe_experiment import (
    count_probes,
    item_count_for_alpha,
    run_experiment,
    write_comparison_svg,
    write_results_csv,
)


class ProbeExperimentTests(unittest.TestCase):
    def test_count_probes_counts_successful_search_to_matching_node(self):
        table = HashTable(capacity=101, max_load=None)
        table.put("Aa", "first")
        table.put("BB", "second")

        self.assertEqual(count_probes(table, "BB"), (1, True))
        self.assertEqual(count_probes(table, "Aa"), (2, True))

    def test_count_probes_returns_zero_for_missing_key_in_empty_bucket(self):
        table = HashTable(capacity=101, max_load=None)
        table.put("Aa", "first")
        table.put("BB", "second")
        occupied_index = table._index("Aa")
        missing_key = next(
            f"empty-{index}"
            for index in range(1000)
            if table._index(f"empty-{index}") != occupied_index
        )

        self.assertEqual(count_probes(table, missing_key), (0, False))

    def test_count_probes_visits_entire_chain_for_missing_key(self):
        table = HashTable(capacity=101, max_load=None)
        table.put("Aa", "first")
        table.put("BB", "second")
        collision_index = table._index("Aa")
        missing_key = next(
            f"missing-{index}"
            for index in range(1000)
            if table._index(f"missing-{index}") == collision_index
        )

        self.assertEqual(count_probes(table, missing_key), (2, False))

    def test_item_count_for_alpha_uses_nearest_integer_with_half_rounded_up(self):
        expected_counts = {
            0.25: 1023,
            0.5: 2047,
            1: 4093,
            2: 8186,
            4: 16372,
        }

        for target_alpha, expected_count in expected_counts.items():
            with self.subTest(target_alpha=target_alpha):
                self.assertEqual(
                    item_count_for_alpha(target_alpha, 4093), expected_count
                )

        self.assertEqual(item_count_for_alpha(0.5, 5), 3)

    def test_run_experiment_reports_item_counts_and_actual_load_factors(self):
        expected_counts = {
            0.25: 1023,
            0.5: 2047,
            1: 4093,
            2: 8186,
            4: 16372,
        }

        for target_alpha, expected_count in expected_counts.items():
            with self.subTest(target_alpha=target_alpha):
                result = run_experiment(
                    target_alpha,
                    capacity=4093,
                    seed=2026,
                    unsuccessful_trials=1,
                )

                self.assertEqual(result["target_alpha"], target_alpha)
                self.assertEqual(result["item_count"], expected_count)
                self.assertEqual(result["capacity"], 4093)
                self.assertAlmostEqual(
                    result["actual_alpha"], expected_count / 4093
                )
                self.assertAlmostEqual(
                    result["theoretical_success"],
                    1 + result["actual_alpha"] / 2,
                )
                self.assertAlmostEqual(
                    result["theoretical_unsuccessful"],
                    result["actual_alpha"],
                )

    def test_run_experiment_measures_probes_without_resizing(self):
        result = run_experiment(
            target_alpha=4,
            capacity=1,
            seed=2026,
            unsuccessful_trials=3,
        )

        expected_keys = {
            "target_alpha",
            "actual_alpha",
            "capacity",
            "item_count",
            "successful_queries",
            "unsuccessful_queries",
            "measured_success",
            "theoretical_success",
            "measured_unsuccessful",
            "theoretical_unsuccessful",
            "seed",
        }
        self.assertEqual(set(result), expected_keys)
        self.assertEqual(result["capacity"], 1)
        self.assertEqual(result["item_count"], 4)
        self.assertEqual(result["actual_alpha"], 4)
        self.assertEqual(result["successful_queries"], 4)
        self.assertEqual(result["unsuccessful_queries"], 3)
        self.assertEqual(result["measured_success"], 2.5)
        self.assertEqual(result["theoretical_success"], 3)
        self.assertEqual(result["measured_unsuccessful"], 4)
        self.assertEqual(result["theoretical_unsuccessful"], 4)
        self.assertEqual(result["seed"], 2026)

    def test_run_experiment_defaults_unsuccessful_trials_to_capacity(self):
        result = run_experiment(
            target_alpha=1,
            capacity=5,
            seed=2026,
        )

        self.assertEqual(result["unsuccessful_queries"], 5)

    def test_run_experiment_is_reproducible_for_a_fixed_seed(self):
        first = run_experiment(
            target_alpha=0.5,
            capacity=31,
            seed=2026,
            unsuccessful_trials=17,
        )
        second = run_experiment(
            target_alpha=0.5,
            capacity=31,
            seed=2026,
            unsuccessful_trials=17,
        )

        self.assertEqual(first, second)

    def test_write_results_csv_writes_result_fields_and_rows(self):
        results = [
            {
                "target_alpha": 0.5,
                "actual_alpha": 0.5,
                "capacity": 4,
                "item_count": 2,
                "successful_queries": 2,
                "unsuccessful_queries": 4,
                "measured_success": 1.5,
                "theoretical_success": 1.25,
                "measured_unsuccessful": 0.5,
                "theoretical_unsuccessful": 0.5,
                "seed": 2026,
            },
            {
                "target_alpha": 1,
                "actual_alpha": 1,
                "capacity": 4,
                "item_count": 4,
                "successful_queries": 4,
                "unsuccessful_queries": 4,
                "measured_success": 2.5,
                "theoretical_success": 1.5,
                "measured_unsuccessful": 1,
                "theoretical_unsuccessful": 1,
                "seed": 2026,
            },
        ]
        expected_fields = list(results[0])

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "results.csv"

            write_results_csv(results, output_path)

            self.assertTrue(output_path.is_file())
            with output_path.open(newline="", encoding="utf-8") as csv_file:
                reader = csv.DictReader(csv_file)
                self.assertEqual(reader.fieldnames, expected_fields)
                rows = list(reader)

        self.assertEqual(len(rows), len(results))
        for actual_row, expected_row in zip(rows, results):
            with self.subTest(target_alpha=expected_row["target_alpha"]):
                self.assertEqual(
                    actual_row,
                    {key: str(value) for key, value in expected_row.items()},
                )

    def test_write_comparison_svg_contains_all_four_series(self):
        results = [
            {
                "target_alpha": 0.5,
                "actual_alpha": 0.5,
                "capacity": 4,
                "item_count": 2,
                "successful_queries": 2,
                "unsuccessful_queries": 4,
                "measured_success": 1.5,
                "theoretical_success": 1.25,
                "measured_unsuccessful": 0.5,
                "theoretical_unsuccessful": 0.5,
                "seed": 2026,
            },
            {
                "target_alpha": 1,
                "actual_alpha": 1,
                "capacity": 4,
                "item_count": 4,
                "successful_queries": 4,
                "unsuccessful_queries": 4,
                "measured_success": 2.5,
                "theoretical_success": 1.5,
                "measured_unsuccessful": 1,
                "theoretical_unsuccessful": 1,
                "seed": 2026,
            },
        ]
        expected_series = (
            "Measured success",
            "Theoretical success",
            "Measured unsuccessful",
            "Theoretical unsuccessful",
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "comparison.svg"

            write_comparison_svg(results, output_path, seed=2026)

            self.assertTrue(output_path.is_file())
            root = ET.parse(output_path).getroot()

        self.assertTrue(root.tag.endswith("svg"))
        svg_text = " ".join(root.itertext())
        for series_name in expected_series:
            with self.subTest(series_name=series_name):
                self.assertIn(series_name, svg_text)


if __name__ == "__main__":
    unittest.main()
