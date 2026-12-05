import csv
import re
from datetime import date
from typing import NamedTuple

EXPECTED_HEADER = ["campaign_id", "date", "impressions", "clicks", "spend", "conversions"]

COUNT = re.compile(r"[0-9]+")
SPEND = re.compile(r"[0-9]+(\.[0-9]{1,2})?")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class Totals(NamedTuple):
    impressions: int
    clicks: int
    spend_cents: int
    conversions: int


class Accumulator:
    """Mutable running totals for one campaign; updated in place to avoid a new object per row."""

    __slots__ = ("impressions", "clicks", "spend_cents", "conversions")

    def __init__(self):
        self.impressions = self.clicks = self.spend_cents = self.conversions = 0

    def add(self, impressions, clicks, spend, conversions):
        self.impressions += int(impressions)
        self.clicks += int(clicks)
        self.spend_cents += spend_to_cents(spend)
        self.conversions += int(conversions)

    def freeze(self):
        return Totals(self.impressions, self.clicks, self.spend_cents, self.conversions)


class ParseResult(NamedTuple):
    totals: dict
    skipped: int


class InputError(ValueError):
    """The input cannot be processed at all; the run must stop."""


class HeaderError(InputError):
    pass


def spend_to_cents(text):
    whole, _, fraction = text.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def is_valid_date(text):
    if not DATE.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def row_problem(row):
    """Return the reason a data row is malformed, or None if it is valid."""
    if len(row) != len(EXPECTED_HEADER):
        return f"expected {len(EXPECTED_HEADER)} columns, got {len(row)}"
    campaign_id, day, impressions, clicks, spend, conversions = row
    if not campaign_id:
        return "empty campaign_id"
    if not is_valid_date(day):
        return f"invalid date {day!r}"
    for name, value in (("impressions", impressions), ("clicks", clicks), ("conversions", conversions)):
        if not COUNT.fullmatch(value):
            return f"invalid {name} {value!r}"
    if not SPEND.fullmatch(spend):
        return f"invalid spend {spend!r}"
    if int(clicks) > int(impressions):
        return "clicks exceed impressions"
    return None


def aggregate_file(path, on_skip):
    """Stream the CSV once; return the per-campaign totals and the skipped-row count.

    on_skip(line_number, reason) is called for every malformed data row.
    Raises HeaderError when the header is wrong, InputError when the content cannot be
    decoded or tokenized, and OSError when the file cannot be read.
    """
    accumulators = {}
    skipped = 0
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader, None)
            if header is not None and header != EXPECTED_HEADER:
                raise HeaderError(
                    f"invalid header {','.join(header)!r}, expected {','.join(EXPECTED_HEADER)!r}"
                )
            for row in reader:
                problem = row_problem(row)
                if problem:
                    skipped += 1
                    on_skip(reader.line_num, problem)
                    continue
                campaign_id, _date, impressions, clicks, spend, conversions = row
                accumulator = accumulators.get(campaign_id)
                if accumulator is None:
                    accumulator = accumulators[campaign_id] = Accumulator()
                accumulator.add(impressions, clicks, spend, conversions)
        except UnicodeDecodeError:
            raise InputError(f"near line {reader.line_num + 1}: input is not valid UTF-8") from None
        except csv.Error as error:
            raise InputError(f"line {reader.line_num}: unreadable CSV ({error})") from None
    totals = {campaign_id: accumulator.freeze() for campaign_id, accumulator in accumulators.items()}
    return ParseResult(totals, skipped)
