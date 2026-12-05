import argparse
import sys
from pathlib import Path

from ad_aggregator.format import render_csv
from ad_aggregator.parse import InputError, aggregate_file
from ad_aggregator.rank import top_by_cpa, top_by_ctr


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Aggregate ad performance by campaign.")
    parser.add_argument("--input", required=True, help="path to the ad performance CSV")
    parser.add_argument("--output", required=True, help="directory for the result files")
    return parser.parse_args(argv)


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        handle.write(render_csv(rows))


def warn_skipped_row(line_number, reason):
    print(f"warning: line {line_number}: {reason}", file=sys.stderr)


def main(argv=None):
    args = parse_args(argv)
    output_dir = Path(args.output)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        print(f"error: cannot create output directory {args.output}: {error.strerror}", file=sys.stderr)
        return 1
    try:
        totals, skipped = aggregate_file(args.input, warn_skipped_row)
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"error: cannot read input file {args.input}: {error.strerror}", file=sys.stderr)
        return 1
    print(f"skipped {skipped} malformed rows", file=sys.stderr)
    try:
        write_csv(output_dir / "top10_ctr.csv", top_by_ctr(totals))
        write_csv(output_dir / "top10_cpa.csv", top_by_cpa(totals))
    except OSError as error:
        print(f"error: cannot write to output directory {args.output}: {error.strerror}", file=sys.stderr)
        return 1
    return 0
