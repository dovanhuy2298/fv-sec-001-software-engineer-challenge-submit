import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

HEADER = "campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA"

README_EXAMPLE = """campaign_id,date,impressions,clicks,spend,conversions
CMP001,2025-01-01,12000,300,45.50,12
CMP002,2025-01-01,8000,120,28.00,4
CMP001,2025-01-02,14000,340,48.20,15
CMP003,2025-01-01,5000,60,15.00,3
CMP002,2025-01-02,8500,150,31.00,5
"""


def run_cli(input_text, output_name="nested/results"):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "ad_data.csv"
        input_path.write_text(input_text, newline="")
        output_dir = tmp_path / output_name
        completed = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "aggregator.py"),
             "--input", str(input_path), "--output", str(output_dir)],
            capture_output=True, text=True,
        )
        files = {
            name: (output_dir / name).read_bytes().decode()
            for name in ("top10_ctr.csv", "top10_cpa.csv")
            if (output_dir / name).exists()
        }
        return completed, files


class ReadmeExampleTest(unittest.TestCase):
    def test_writes_both_files_in_readme_format_and_creates_output_dir(self):
        completed, files = run_cli(README_EXAMPLE)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(
            files["top10_ctr.csv"],
            HEADER + "\n"
            "CMP001,26000,640,93.70,27,0.0246,3.47\n"
            "CMP002,16500,270,59.00,9,0.0164,6.56\n"
            "CMP003,5000,60,15.00,3,0.0120,5.00\n",
        )
        self.assertEqual(
            files["top10_cpa.csv"],
            HEADER + "\n"
            "CMP001,26000,640,93.70,27,0.0246,3.47\n"
            "CMP003,5000,60,15.00,3,0.0120,5.00\n"
            "CMP002,16500,270,59.00,9,0.0164,6.56\n",
        )


class MalformedRowsTest(unittest.TestCase):
    def test_skips_each_kind_of_bad_row_and_reports_line_and_reason(self):
        completed, files = run_cli(
            "campaign_id,date,impressions,clicks,spend,conversions\n"
            "CMP001,2025-01-01,1000,100,10.00,5\n"
            "CMP002,2025-01-01,1000,100,10.00\n"
            ",2025-01-01,1000,100,10.00,5\n"
            "CMP003,2025-01-01,10.5,100,10.00,5\n"
            "CMP004,2025-01-01,1000,-1,10.00,5\n"
            "CMP005,2025-01-01,1000,100,10.00,x\n"
            "CMP006,2025-01-01,1000,100,1e3,5\n"
            "CMP007,2025-01-01,1000,100,-1.00,5\n"
            "CMP008,2025-13-01,1000,100,10.00,5\n"
            "CMP009,2025-01-01,100,200,10.00,5\n"
            "CMP001,2025-01-02,1000,100,10.00,5\n"
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        warnings = completed.stderr.splitlines()
        for line_number, reason in [
            (3, "column"), (4, "campaign_id"), (5, "impressions"), (6, "clicks"),
            (7, "conversions"), (8, "spend"), (9, "spend"), (10, "date"), (11, "clicks"),
        ]:
            self.assertTrue(
                any(w.startswith(f"warning: line {line_number}:") and reason in w for w in warnings),
                f"no warning for line {line_number} mentioning {reason!r}: {warnings}",
            )
        self.assertEqual(warnings[-1], "skipped 9 malformed rows")
        self.assertEqual(
            files["top10_ctr.csv"],
            HEADER + "\nCMP001,2000,200,20.00,10,0.1000,2.00\n",
        )

    def test_clean_input_reports_zero_skipped(self):
        completed, _ = run_cli(README_EXAMPLE)

        self.assertEqual(completed.stderr.splitlines()[-1], "skipped 0 malformed rows")


class FileErrorTest(unittest.TestCase):
    def test_missing_input_file_fails_with_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "aggregator.py"),
                 "--input", str(Path(tmp) / "absent.csv"), "--output", str(Path(tmp) / "out")],
                capture_output=True, text=True,
            )

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("absent.csv", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)

    def test_wrong_header_fails_with_clear_message(self):
        completed, files = run_cli("id,day,imps,clicks,spend,conversions\nCMP001,2025-01-01,10,1,1.00,1\n")

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("header", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertEqual(files, {})

    def test_missing_header_fails_with_clear_message(self):
        completed, files = run_cli("CMP001,2025-01-01,10,1,1.00,1\n")

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("header", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertEqual(files, {})


INPUT_HEADER = "campaign_id,date,impressions,clicks,spend,conversions\n"


def run_cli_bytes(input_bytes, output_path=None):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "ad_data.csv"
        input_path.write_bytes(input_bytes)
        output_dir = output_path or tmp_path / "out"
        completed = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "aggregator.py"),
             "--input", str(input_path), "--output", str(output_dir)],
            capture_output=True, text=True,
        )
        return completed, output_dir.exists() and any(output_dir.iterdir())


class UnreadableContentTest(unittest.TestCase):
    def assert_clear_failure(self, completed, written, expected_text):
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn(expected_text, completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertFalse(written)

    def test_invalid_utf8_mid_file_fails_with_clear_message_and_writes_nothing(self):
        data = INPUT_HEADER.encode() + b"A,2025-01-01,100,10,5.00,1\nB\xff,2025-01-01,100,10,5.00,1\n"
        completed, written = run_cli_bytes(data)
        self.assert_clear_failure(completed, written, "UTF-8")

    def test_oversized_field_fails_with_clear_message_and_line_number(self):
        data = (INPUT_HEADER + "A,2025-01-01,100,10,5.00,1\n" + "B" * 200000 + ",2025-01-01,1,1,1.00,1\n").encode()
        completed, written = run_cli_bytes(data)
        self.assert_clear_failure(completed, written, "line 3")

    def test_utf8_bom_before_header_is_tolerated(self):
        completed, _ = run_cli_bytes(b"\xef\xbb\xbf" + (INPUT_HEADER + "A,2025-01-01,100,10,5.00,1\n").encode())
        self.assertEqual(completed.returncode, 0, completed.stderr)


class OutputPathTest(unittest.TestCase):
    def test_output_path_that_is_a_file_fails_fast_with_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "blocker"
            blocker.write_text("x")
            completed, _ = run_cli_bytes((INPUT_HEADER + "A,2025-01-01,100,10,5.00,1\n").encode(), blocker / "out")

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("output", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertNotIn("skipped", completed.stderr)


class EdgeCaseTest(unittest.TestCase):
    def assert_header_only(self, input_text):
        completed, files = run_cli(input_text)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(files["top10_ctr.csv"], HEADER + "\n")
        self.assertEqual(files["top10_cpa.csv"], HEADER + "\n")

    def test_empty_file_produces_header_only_outputs(self):
        self.assert_header_only("")

    def test_header_only_file_produces_header_only_outputs(self):
        self.assert_header_only(INPUT_HEADER)

    def test_zero_conversion_campaign_has_empty_cpa_and_is_absent_from_cpa_file(self):
        completed, files = run_cli(INPUT_HEADER + "A,2025-01-01,100,10,5.00,0\n")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(files["top10_ctr.csv"], HEADER + "\nA,100,10,5.00,0,0.1000,\n")
        self.assertEqual(files["top10_cpa.csv"], HEADER + "\n")

    def test_zero_impressions_campaign_does_not_crash_and_is_not_ranked_for_ctr(self):
        completed, files = run_cli(INPUT_HEADER + "A,2025-01-01,0,0,5.00,5\n")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(files["top10_ctr.csv"], HEADER + "\n")
        self.assertEqual(files["top10_cpa.csv"], HEADER + "\nA,0,0,5.00,5,,1.00\n")

    def test_fewer_than_ten_campaigns_are_written_without_padding(self):
        rows = "".join(f"C{i},2025-01-01,100,{i},1.00,1\n" for i in range(1, 4))
        completed, files = run_cli(INPUT_HEADER + rows)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(len(files["top10_ctr.csv"].splitlines()), 4)
        self.assertEqual(len(files["top10_cpa.csv"].splitlines()), 4)

    def test_more_than_ten_campaigns_are_cut_to_ten(self):
        rows = "".join(f"C{i:02d},2025-01-01,100,{i},1.00,1\n" for i in range(1, 13))
        completed, files = run_cli(INPUT_HEADER + rows)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(len(files["top10_ctr.csv"].splitlines()), 11)

    def test_spend_formats_to_two_decimals_from_mixed_precision(self):
        rows = (
            "A,2025-01-01,100,1,64.29,1\n"
            "B,2025-01-01,100,1,1394.6,1\n"
            "C,2025-01-01,100,1,12,1\n"
            "D,2025-01-01,100,1,0.05,1\n"
        )
        completed, files = run_cli(INPUT_HEADER + rows)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        spends = [line.split(",")[3] for line in files["top10_ctr.csv"].splitlines()[1:]]
        self.assertEqual(spends, ["64.29", "1394.60", "12.00", "0.05"])


if __name__ == "__main__":
    unittest.main()
