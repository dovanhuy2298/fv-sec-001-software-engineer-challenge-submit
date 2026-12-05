HEADER = "campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA"


def round_half_up(numerator, denominator, places):
    """Format numerator/denominator with `places` decimals, rounding half up exactly."""
    scale = 10 ** places
    scaled = (2 * numerator * scale + denominator) // (2 * denominator)
    whole, fraction = divmod(scaled, scale)
    return f"{whole}.{fraction:0{places}d}"


def render_row(campaign_id, totals):
    ctr = (
        round_half_up(totals.clicks, totals.impressions, 4)
        if totals.impressions
        else ""
    )
    cpa = (
        round_half_up(totals.spend_cents, 100 * totals.conversions, 2)
        if totals.conversions
        else ""
    )
    spend = round_half_up(totals.spend_cents, 100, 2)
    return (
        f"{campaign_id},{totals.impressions},{totals.clicks},{spend},"
        f"{totals.conversions},{ctr},{cpa}"
    )


def render_csv(rows):
    lines = [HEADER] + [render_row(campaign_id, totals) for campaign_id, totals in rows]
    return "\n".join(lines) + "\n"
