"""Focused verification for the Task 1 notebook cell."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]


class DataQualityTests(unittest.TestCase):
    def setUp(self):
        self.tables = {
            path.stem: pd.read_csv(path)
            for path in (PROJECT / "data" / "raw").glob("*.csv")
        }

    def run_cell(self):
        with TemporaryDirectory() as output, redirect_stdout(StringIO()):
            result = runpy.run_path(str(PROJECT / "task1_dq_cell.py"), init_globals={
                **self.tables, "datasets": self.tables, "pd": pd,
                "OUTPUT_DIR": Path(output), "display": lambda table: None,
            })
            self.assertTrue((Path(output) / "data_quality_report.csv").is_file())
        self.assertIs(result["policies"], self.tables["policies"])
        return result["dq_report"]

    def findings(self):
        return {
            (row.dataset, row.rule): row.affected_record_count
            for row in self.run_cell().itertuples()
        }

    def test_source_findings_repeatability_and_unchanged_inputs(self):
        before = {name: table.copy(deep=True) for name, table in self.tables.items()}
        expected = {
            ("quotes", "Missing customer_id"): 1,
            ("quotes", "Duplicate business key"): 2,
            ("sales", "Duplicate business key"): 2,
            ("policies", "Missing sale_id"): 1,
            ("sales", "Unknown quote_id"): 1,
            ("quotes", "Invalid channel"): 1,
            ("quotes", "Invalid quoted_premium"): 1,
            ("policies", "Policy ends before it starts"): 1,
            ("customer_history", "Multiple current records"): 2,
            ("customer_history", "Overlapping customer windows"): 5,
        }
        self.assertEqual(self.findings(), expected)
        pd.testing.assert_frame_equal(self.run_cell(), self.run_cell())
        for name, table in self.tables.items():
            pd.testing.assert_frame_equal(table, before[name])

    def test_missing_keys_and_malformed_dates(self):
        self.tables["quotes"].loc[0:1, "quote_id"] = None
        self.tables["quotes"].loc[2, "quote_id"] = "  "
        self.tables["quotes"].loc[3, "quote_date"] = "2025-02-30"
        self.tables["customer_history"].loc[0, "record_start_date"] = "invalid"
        issues = self.findings()
        self.assertEqual(issues["quotes", "Missing quote_id"], 3)
        self.assertEqual(issues["quotes", "Duplicate business key"], 2)
        self.assertEqual(issues["quotes", "Invalid quote_date"], 1)
        self.assertEqual(issues["customer_history", "Invalid record_start_date"], 1)
        self.assertNotIn(("customer_history", "Invalid record_end_date"), issues)

    def test_numbers_categories_and_references(self):
        self.tables["sales"]["discount_percent"] = self.tables["sales"]["discount_percent"].astype(object)
        self.tables["sales"].loc[0, "discount_percent"] = "invalid"
        self.tables["sales"].loc[1, "discount_percent"] = 101
        self.tables["sales"].loc[2, "commission_rate"] = -1
        self.tables["claims"].loc[0, "claim_amount"] = float("inf")
        self.tables["claims"].loc[1, "policy_id"] = "UNKNOWN"
        self.tables["quotes"].loc[0, "customer_id"] = "UNKNOWN"
        self.tables["policies"].loc[0, "sale_id"] = "UNKNOWN"
        self.tables["policies"].loc[1, "policy_status"] = "Unexpected"
        issues = self.findings()
        for key, count in {
            ("sales", "Invalid discount_percent"): 2,
            ("sales", "Invalid commission_rate"): 1,
            ("claims", "Invalid claim_amount"): 1,
            ("claims", "Unknown policy_id"): 1,
            ("quotes", "Unknown customer_id"): 1,
            ("policies", "Unknown sale_id"): 1,
            ("policies", "Invalid policy_status"): 1,
        }.items():
            self.assertEqual(issues[key], count)

    def test_adjacent_history_and_flag_consistency(self):
        self.tables["customer_history"] = self.tables["customer_history"].iloc[:60].copy()
        issues = self.findings()
        self.assertNotIn(("customer_history", "Overlapping customer windows"), issues)
        self.assertNotIn(("customer_history", "Multiple current records"), issues)
        self.tables["customer_history"].loc[0, "record_end_date"] = "2025-01-01"
        self.tables["customer_history"].loc[30, "current_flag"] = "N"
        issues = self.findings()
        self.assertEqual(issues["customer_history", "Invalid customer date window"], 1)
        self.assertEqual(issues["customer_history", "Current flag disagrees with end date"], 1)

    def test_nested_overlaps_count_all_affected_rows(self):
        row = self.tables["customer_history"].iloc[0].to_dict()
        self.tables["customer_history"] = pd.DataFrame([
            {**row, "record_start_date": start, "record_end_date": end}
            for start, end in [("2025-01-01", "2026-01-01"),
                               ("2025-02-01", "2025-03-01"),
                               ("2025-04-01", "2025-05-01")]
        ])
        self.assertEqual(self.findings()["customer_history", "Overlapping customer windows"], 3)

    def test_outlier_warnings(self):
        self.tables["claims"].loc[0, "claim_amount"] = 1_000_000
        report = self.run_cell()
        issue = report.loc[report["rule"].eq("Potential claim_amount outlier")].iloc[0]
        self.assertEqual(issue["affected_record_count"], 1)
        self.assertEqual(issue["severity"], "warning")

    def test_empty_tables(self):
        self.tables = {name: table.iloc[:0].copy() for name, table in self.tables.items()}
        report = self.run_cell()
        self.assertTrue(report.empty)
        self.assertEqual(len(report.columns), 5)


if __name__ == "__main__":
    unittest.main()
