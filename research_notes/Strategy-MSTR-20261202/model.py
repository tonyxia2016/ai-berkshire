"""MSTR as of 2026-12-01 close. Balance-sheet amounts and share counts are in millions.

Run from any directory with Python 3. Source links, original quotes and checks are
in the adjacent 核验记录.json. BTC quantities are whole-coin units, prices are USD.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from financial_rigor import exact as D


MILLION = D(1000000)
COINS, SPOT, CLOSE = map(D, ("852500", "60419.92", "85.39"))
BASIC, DILUTED, ASSUMED = map(D, ("429.904", "433.834", "459.445"))
RESERVE, FLEX, PREFERRED = map(D, ("3715", "811", "12251"))
# The three groups use the first holder-put date. The first includes the
# last reported outstanding principal of other secured debt.
PRINCIPALS = tuple(map(D, ("1049.894", "4903.659", "800")))
DEBT = sum(PRINCIPALS)
INITIAL_CARRY = D(1378)
RETIRED_COUPONS = (
    D(1010) * D("0.00625"),
    D(800) * D("0.00625") + D("603.659") * D("0.00875"),
    D(800) * D("0.02250"),
)
SOFTWARE_CASH = D("26.445") * 12 / 9 * D("0.75")
WEIGHTS = tuple(map(D, (".25", ".50", ".25")))


def coin_value(coins, spot):
    return coins * spot / MILLION


def nav(spot=SPOT, debt=DEBT):
    return (coin_value(COINS, spot) + RESERVE + FLEX - debt - PREFERRED) / DILUTED


def straight_path(terminal_spot, years):
    change = D(terminal_spot) - SPOT
    return [SPOT + change * year / years for year in range(1, years + 1)]


def simulate(prices, *, exit_multiple=1, software_cash=0, software_exit=0, issue_multiple=None):
    """Keep the dedicated reserve separate from flexible cash.

    All existing lenders are paid cash on the first put date. At year-end,
    restore twelve months of next year's carry and pay the principal from
    flexible funds. Sell coins or raise new equity to cover any shortfall.
    """
    coins, restricted, flexible, shares = COINS, RESERVE, FLEX, DILUTED
    debt, carry = DEBT, INITIAL_CARRY
    funding = D(0)
    history = []
    for year, spot in enumerate(map(D, prices)):
        principal = PRINCIPALS[year] if year < len(PRINCIPALS) else D(0)
        next_carry = carry - (RETIRED_COUPONS[year] if year < len(RETIRED_COUPONS) else 0)
        debt -= principal
        flexible += D(software_cash) - principal
        restricted -= carry
        top_up = min(max(flexible, 0), max(next_carry - restricted, 0))
        restricted += top_up
        flexible -= top_up
        gap = max(-flexible, 0) + max(next_carry - restricted, 0)
        funding += gap
        if gap:
            if issue_multiple is None:
                coins -= gap * MILLION / spot
                if coins < 0:
                    raise ValueError("This path exhausts BTC before obligations can be funded.")
            else:
                pre_issue_nav = (coin_value(coins, spot) + restricted + flexible - debt - PREFERRED) / shares
                if pre_issue_nav <= 0 or D(issue_multiple) <= 0:
                    raise ValueError("Equity funding requires positive pre-issue value and price.")
                shares += gap / (pre_issue_nav * D(issue_multiple))
            restricted = max(restricted, next_carry)
            flexible = max(flexible, 0)
        history.append(dict(spot=spot, principal=principal, carry=carry, funding=gap,
                            btc_left=coins, dedicated=restricted, flex=flexible, debt_left=debt))
        carry = next_carry
    terminal_assets = coin_value(coins, spot) + restricted + flexible - debt - PREFERRED
    terminal_price = max(D(0), (terminal_assets + D(software_exit)) / shares) * D(exit_multiple)
    total = terminal_price / CLOSE
    return dict(price=terminal_price, sold_btc=COINS - coins, funding=funding, shares=shares,
                total_pct=(total - 1) * 100, annual_pct=(total ** (D(1) / len(prices)) - 1) * 100,
                btc_total_pct=(spot / SPOT - 1) * 100, history=history)


def required_spot(hurdle, years=3):
    target = CLOSE * (1 + D(hurdle)) ** years
    low, high = D(30000), D(500000)
    for _ in range(100):
        trial = (low + high) / 2
        if simulate(straight_path(trial, years))["price"] < target:
            low = trial
        else:
            high = trial
    return (low + high) / 2


def calculate():
    assets = coin_value(COINS, SPOT)
    cap = BASIC * CLOSE
    aggregate_nav = nav() * DILUTED
    issuer_nav = nav(debt=D(6714))
    net_claims = DEBT + PREFERRED - RESERVE - FLEX
    prior = (coin_value(D(851305), SPOT) + 4818 - 6714 - 12486) / D("433.580")
    flat = simulate(straight_path(SPOT, 3))
    # At unchanged BTC prices principal payments merely exchange cash for retired claims.
    assert abs(flat["price"] - (aggregate_nav - sum(y["carry"] for y in flat["history"])) / DILUTED) < D("1e-18")
    three = {label: simulate(straight_path(spot, 3), exit_multiple=multiple)
             for label, spot, multiple in [("bear", 35000, ".80"), ("base", 65000, "1"), ("bull", 95000, "1.15")]}
    early_dip = simulate([45000, 35000, 65000])
    atm = {multiple: simulate(straight_path(65000, 3), issue_multiple=multiple)
           for multiple in (".8", "1", "1.2")}
    long_term = {}
    for rate in map(D, (".08", ".09", ".10", ".11", ".12")):
        # g=0. Only the software cash flow after year ten is capitalized.
        cases = [simulate(straight_path(spot, 10), software_cash=SOFTWARE_CASH,
                          software_exit=SOFTWARE_CASH / rate) for spot in (35000, 90000, 180000)]
        mean_price = sum(w * c["price"] for w, c in zip(WEIGHTS, cases))
        long_term[str(rate)] = dict(cases=cases,
                                    mean_irr=sum(w * c["annual_pct"] for w, c in zip(WEIGHTS, cases)),
                                    mean_wealth_cagr=((mean_price / CLOSE) ** D(".1") - 1) * 100)
    price_limit = three["base"]["price"] / D("1.10") ** 3
    derived = dict(
        intrinsic_reserve_m=aggregate_nav, btc_assets_m=assets, mcap_m=cap, nav=nav(),
        issuer_nav=issuer_nav, issuer_multiple=CLOSE / issuer_nav, multiple=CLOSE / nav(),
        premium_pct=(CLOSE / nav() - 1) * 100, basic_nav=aggregate_nav / BASIC,
        implied_spot=(CLOSE * DILUTED + net_claims) * MILLION / COINS,
        zero_spot=net_claims * MILLION / COINS, spot_slope=COINS / MILLION * 1000 / DILUTED,
        leverage=assets / aggregate_nav, nav_after_btc_fall_20=nav(SPOT * D(".8")),
        net_20_pct=(nav(SPOT * D(".8")) / nav() - 1) * 100,
        gross_market_multiple=cap / assets, ps=cap / D("495.083"), pb=CLOSE / D("131.384161"),
        ev_sales=(cap + net_claims) / D("495.083"), fcf_yield=-D("21.127") / cap * 100,
        old_shares_cap=D("422.354607") * CLOSE, nasdaq_deviation=(cap/D("36064.859892") - 1)*100,
        dedicated_coverage=RESERVE / INITIAL_CARRY, combined_coverage=(RESERVE+FLEX) / INITIAL_CARRY,
        shortfall_two_years=sum(PRINCIPALS[:2]) + INITIAL_CARRY * 2 - RETIRED_COUPONS[0] - RESERVE - FLEX,
        first_year_flex_gap=PRINCIPALS[0]-FLEX,
        cash_yield_illustration=(RESERVE+FLEX) * D(".0432"),
        software_carry_pct=SOFTWARE_CASH / INITIAL_CARRY * 100,
        prev_issuer_nav=prior, weekly_dollar_nav_change=issuer_nav-prior,
        underlying_ytd=(COINS / D(672500) - 1) * 100,
        sats_ytd=(COINS / ASSUMED / (D(672500) / D("344.897")) - 1) * 100,
        basic_btc_ytd=(COINS / BASIC / (D(672500) / D("312.062")) - 1) * 100,
        simple_sats=COINS / ASSUMED * 100, weekly_sats_change=(COINS / ASSUMED / (D(851305) / D("459.192")) - 1) * 100,
        strc_discount_m=D(2316243) * 100 / MILLION - D("227.1"),
        strc_price=D("227.1") * MILLION / D(2316243), strc_carry_saved=D(2316243) * D(12) / MILLION,
        strc_1pct_m=D("7315.2198") * D(".01"), atm_price=D("22.8") * MILLION / D(254144),
        base_pv=price_limit, add_limit=min(nav() * D(".75"), price_limit),
        discount_limit=nav() * D(".75"), trim_level=nav() * D("1.15"),
        software_eps=SOFTWARE_CASH / DILUTED, software_value_per_share=SOFTWARE_CASH / D(".10") / DILUTED,
        book_net_cash=D("2501.456") + D("3404.457") - D("6715.414"),
        pct_btc_limit=COINS / D(21000000) * 100, economic_b=D("19.616680") / D("421.978") * 100,
        reserve_change_btc_mark=(D("60419.92")-D("59847.10")) * D(851305) / MILLION / D("433.580"),
        percent_change_close=(CLOSE / D("81.62") - 1) * 100,
        etf_discount=(D("34.19") / D("34.23") - 1) * 100,
    )
    return dict(current=derived, three=three, flat=flat, early_dip=early_dip, atm=atm,
                break_even_spot=required_spot(0), hurdle_spot=required_spot(".10"),
                long_term=long_term)


if __name__ == "__main__":
    print(json.dumps(calculate(), ensure_ascii=False, indent=2, default=str))
