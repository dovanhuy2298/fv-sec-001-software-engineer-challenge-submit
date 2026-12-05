import unittest

from ad_aggregator.format import render_csv
from ad_aggregator.parse import Totals, spend_to_cents
from ad_aggregator.rank import top_by_cpa, top_by_ctr


class SpendToCentsTest(unittest.TestCase):
    def test_accepts_zero_one_and_two_decimal_places(self):
        self.assertEqual(spend_to_cents("64.29"), 6429)
        self.assertEqual(spend_to_cents("1394.6"), 139460)
        self.assertEqual(spend_to_cents("12"), 1200)
        self.assertEqual(spend_to_cents("0.05"), 5)


class RankTest(unittest.TestCase):
    def test_ranks_on_exact_ratio_when_rounded_values_tie(self):
        totals = {
            "A": Totals(100000, 2749, 100, 1),
            "B": Totals(100000, 2751, 100, 1),
            "C": Totals(100000, 2750, 100, 1),
        }
        rendered = [render_csv([row]).splitlines()[1].split(",")[5] for row in totals.items()]
        self.assertEqual(rendered, ["0.0275", "0.0275", "0.0275"])
        self.assertEqual([c for c, _ in top_by_ctr(totals)], ["B", "C", "A"])

    def test_ranks_cpa_on_exact_ratio_when_rounded_values_tie(self):
        totals = {
            "A": Totals(100, 10, 10004, 100),
            "B": Totals(100, 10, 10001, 100),
            "C": Totals(100, 10, 10002, 100),
        }
        rendered = [render_csv([row]).splitlines()[1].split(",")[6] for row in totals.items()]
        self.assertEqual(rendered, ["1.00", "1.00", "1.00"])
        self.assertEqual([c for c, _ in top_by_cpa(totals)], ["B", "C", "A"])

    def test_zero_impressions_is_not_ranked_for_ctr(self):
        totals = {"A": Totals(0, 0, 500, 5), "B": Totals(100, 1, 500, 5)}
        self.assertEqual([c for c, _ in top_by_ctr(totals)], ["B"])
        self.assertEqual([c for c, _ in top_by_cpa(totals)], ["A", "B"])

    def test_fewer_than_ten_campaigns_are_not_padded(self):
        totals = {f"C{i}": Totals(100, 10, 500, 5) for i in range(3)}
        self.assertEqual(len(top_by_ctr(totals)), 3)
        self.assertEqual(len(top_by_cpa(totals)), 3)

    def test_exact_ties_break_by_campaign_id_ascending(self):
        totals = {
            "B": Totals(100, 10, 500, 5),
            "A": Totals(100, 10, 500, 5),
        }
        self.assertEqual([c for c, _ in top_by_ctr(totals)], ["A", "B"])
        self.assertEqual([c for c, _ in top_by_cpa(totals)], ["A", "B"])

    def test_cpa_excludes_zero_conversions_but_ctr_keeps_them(self):
        totals = {"A": Totals(100, 10, 500, 0), "B": Totals(100, 5, 500, 5)}
        self.assertEqual([c for c, _ in top_by_cpa(totals)], ["B"])
        self.assertEqual([c for c, _ in top_by_ctr(totals)], ["A", "B"])

    def test_limits_to_ten(self):
        totals = {f"C{i:02d}": Totals(100, 10, 500, 5) for i in range(15)}
        self.assertEqual(len(top_by_ctr(totals)), 10)
        self.assertEqual(len(top_by_cpa(totals)), 10)

    def test_zero_campaigns(self):
        self.assertEqual(top_by_ctr({}), [])
        self.assertEqual(top_by_cpa({}), [])


class RenderCsvTest(unittest.TestCase):
    def test_header_only_when_no_rows(self):
        self.assertEqual(
            render_csv([]),
            "campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA\n",
        )

    def test_rounds_half_up_at_exact_half(self):
        rows = [("A", Totals(80000, 5, 1250, 100))]
        self.assertEqual(render_csv(rows).splitlines()[1], "A,80000,5,12.50,100,0.0001,0.13")

    def test_ctr_rounds_half_up_at_exact_half(self):
        rows = [("A", Totals(80000, 5, 100, 1)), ("B", Totals(80000, 3, 100, 1))]
        ctr = [line.split(",")[5] for line in render_csv(rows).splitlines()[1:]]
        self.assertEqual(ctr, ["0.0001", "0.0000"])

    def test_cpa_rounds_half_up_at_exact_half(self):
        rows = [("A", Totals(100, 10, 1250, 100)), ("B", Totals(100, 10, 1240, 100))]
        cpa = [line.split(",")[6] for line in render_csv(rows).splitlines()[1:]]
        self.assertEqual(cpa, ["0.13", "0.12"])

    def test_empty_ctr_cell_for_zero_impressions(self):
        rows = [("A", Totals(0, 0, 500, 5))]
        self.assertEqual(render_csv(rows).splitlines()[1], "A,0,0,5.00,5,,1.00")

    def test_empty_cpa_cell_for_zero_conversions(self):
        rows = [("A", Totals(100, 10, 500, 0))]
        self.assertEqual(render_csv(rows).splitlines()[1], "A,100,10,5.00,0,0.1000,")


if __name__ == "__main__":
    unittest.main()
