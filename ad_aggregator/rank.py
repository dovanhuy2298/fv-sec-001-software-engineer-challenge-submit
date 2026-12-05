from fractions import Fraction

TOP_N = 10


def top_by_ctr(totals):
    rankable = [
        (campaign_id, t) for campaign_id, t in totals.items() if t.impressions > 0
    ]
    rankable.sort(key=lambda item: (-Fraction(item[1].clicks, item[1].impressions), item[0]))
    return rankable[:TOP_N]


def top_by_cpa(totals):
    rankable = [
        (campaign_id, t) for campaign_id, t in totals.items() if t.conversions > 0
    ]
    rankable.sort(key=lambda item: (Fraction(item[1].spend_cents, item[1].conversions), item[0]))
    return rankable[:TOP_N]
