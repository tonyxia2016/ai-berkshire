"""DIDIY at the US close on 2026-12-01. Money is CNY 100m, price USD/ADS."""

import json
from dataclasses import dataclass
from decimal import Decimal as D, getcontext

getcontext().prec = 38
PRICE = D("3.04")
FX = D("6.7069")
ADS = D(4 * (1050707618 + 76171441)) / 10**8
USD_TO_EQUITY = ADS * FX
MARKET_CAP = PRICE * USD_TO_EQUITY
TAX = D(".22")
RATE = D(".08")
ROIC = D(".10")
DOMESTIC_TTM = D("144.27")
INTL_TTM = D("-121.09")
NET_CASH = D("253.56") + D("191.70") - D("243.59") - D("6.69")
LEASES = D("11.95")
SUB_PREFERRED = D("100.47")
MINORITY = D("1.87")
PARENT_BOOK = D("866.91")
OPERATING_RESERVE = D("70")
EXCESS = NET_CASH - SUB_PREFERRED - MINORITY - OPERATING_RESERVE
EV = MARKET_CAP - NET_CASH + LEASES + SUB_PREFERRED + MINORITY


@dataclass(frozen=True)
class Case:
    domestic_growth: str
    international: tuple
    other: tuple
    stock_pay: int
    investment: int
    perpetual_growth: str
    late_domestic_growth: str
    international_year10: int
    other_year10: int
    stock_pay_year10: int
    financing_and_minority_year10: int
    weight: str


# Years 1–5 preserve the operating assumptions in the 27 November research.
# Years 6–10 and weights are independent research assumptions, not guidance.
CASES = {
    "悲观": Case(".02", (-115,-101,-85,-67,-48), (-38,-34,-30,-26,-22),
               20, 12, "0", "0", -45, -20, 19, 4, ".30"),
    "基准": Case(".06", (-105,-84,-62,-40,-20), (-35,-30,-25,-20,-15),
               20, 10, ".015", ".03", 0, -10, 22, 3, ".50"),
    "乐观": Case(".10", (-85,-56,-25,0,15), (-30,-23,-17,-11,-5),
               22, 12, ".02", ".05", 35, 0, 28, 5, ".20"),
}


def taxed(income):
    """No immediate cross-border tax credit on a loss."""
    return income - max(income, 0) * TAX


def discounted(cashflows, rate):
    return sum(cf / (1 + rate) ** t for t, cf in enumerate(cashflows, 1))


def five_year(case, rate=RATE, last_international=None, annual_extra_investment=0):
    domestic = [DOMESTIC_TTM * (1 + D(case.domestic_growth))**t for t in range(1, 6)]
    international = list(case.international)
    if last_international is not None:
        international[-1] = last_international
    cashflows = [taxed(china - case.stock_pay) + taxed(abroad) + taxed(other)
                 - case.investment - annual_extra_investment
                 for china, abroad, other in zip(domestic, international, case.other)]
    g = D(case.perpetual_growth)
    terminal = cashflows[-1] * (1 + g) / (rate - g)
    explicit_pv = discounted(cashflows, rate)
    terminal_pv = terminal / (1 + rate)**5
    equity_pv = explicit_pv + terminal_pv + EXCESS
    # Cash is retained, no cash interest earned. Any deficit rolls at 4%.
    cash_at_exit = EXCESS
    for cf in cashflows[:3]:
        cash_at_exit += min(cash_at_exit, 0) * D(".04") + cf
    equity_at_exit = cash_at_exit + discounted([cashflows[3], cashflows[4] + terminal], rate)
    exit_price = max(equity_at_exit / USD_TO_EQUITY, 0)
    return dict(domestic=domestic, cashflows=cashflows, pv=equity_pv/USD_TO_EQUITY,
                pv_explicit=explicit_pv, pv_terminal=terminal_pv,
                terminal_share=terminal_pv/(explicit_pv + terminal_pv),
                year3_price=exit_price, year3_cagr=(exit_price/PRICE)**(D(1)/3)-1)


def reverse_price(rate):
    case = CASES["基准"]
    model = five_year(case, rate)
    g = D(case.perpetual_growth)
    # The last explicit cash flow also determines all perpetual cash flows.
    required = ((MARKET_CAP - EXCESS - discounted(model["cashflows"][:4], rate))
                * (1 + rate)**5 / (1 + (1 + g)/(rate - g)))
    overseas_after_tax = (required - taxed(model["domestic"][-1] - case.stock_pay)
                          - taxed(case.other[-1]) + case.investment)
    overseas = overseas_after_tax if overseas_after_tax < 0 else overseas_after_tax/(1 - TAX)
    assert abs(five_year(case, rate, overseas)["pv"] - PRICE) < D("1e-27")
    return dict(fcf_year5=required, international_year5=overseas,
                fraction_loss_removed=1-overseas/INTL_TTM)


def ten_year(case, rate=RATE):
    g = D(case.perpetual_growth)
    domestic = (DOMESTIC_TTM * (1 + D(case.domestic_growth))**5
                * (1 + D(case.late_domestic_growth))**5)
    # Terminal profit attributable to ordinary shareholders. Interim net payouts = 0.
    net = (taxed(domestic - case.stock_pay_year10) + taxed(case.international_year10)
           + taxed(case.other_year10) - case.financing_and_minority_year10)
    pe = (1 - g/ROIC) / (rate - g)
    irr = (net*pe/MARKET_CAP)**(D(1)/10) - 1
    return dict(domestic=domestic, profit=net, pe=pe, irr=irr)


def main():
    cases = {name: five_year(case) for name, case in CASES.items()}
    base = cases["基准"]
    base9 = five_year(CASES["基准"], D(".09"))
    rates = [D(x) for x in (".06",".07",".08",".09",".10")]
    model = {
        "price": PRICE, "cny_per_usd": FX, "ads_100m": ADS, "market_cap_usd_100m": PRICE*ADS,
        "market_cap_rmb": MARKET_CAP, "strict_net_cash": NET_CASH, "ev": EV, "excess_cash": EXCESS,
        "ratios": {"ps": MARKET_CAP/D("2454.50"), "pb": MARKET_CAP/PARENT_BOOK,
                   "ev_sales": EV/D("2454.50"), "fy25_pe": MARKET_CAP/D("9.92647"),
                   "fy25_fcf_yield": D("64.60316")/MARKET_CAP,
                   "ttm_fcf_yield_upper": D("-65.98")/MARKET_CAP,
                   "ttm_eps_usd_at_current_ads": D("-14.84")/USD_TO_EQUITY,
                   "bv_per_ads_usd": PARENT_BOOK/USD_TO_EQUITY,
                   "sales_per_ads_usd": D("2454.50")/USD_TO_EQUITY,
                   "fy25_fcf_per_ads_usd": D("64.60316")/USD_TO_EQUITY},
        "domestic_normalized_eps": taxed(DOMESTIC_TTM - 20)/USD_TO_EQUITY,
        "five_year": cases, "base_at_9pct": base9,
        "reverse_by_rate": {str(r): reverse_price(r) for r in (RATE, D(".09"))},
        "domestic_3y_standalone": {
            n: taxed(DOMESTIC_TTM-20)/USD_TO_EQUITY * (1 + D(c.domestic_growth))**3
               * ten_year(c)["pe"] for n, c in CASES.items()},
        "base_if_additional_investment_10_per_year": five_year(CASES["基准"], annual_extra_investment=10)["pv"],
        "buy_ceiling_25pct_margin_at_8_and_9": [base["pv"]*D(".75"), base9["pv"]*D(".75")],
        "margin_from_price_at_8_and_9": [1-PRICE/base["pv"], 1-PRICE/base9["pv"]],
        "quote_change_since_last_pre_results_close": PRICE/D("2.81")-1,
        "invested_capital_proxy": PARENT_BOOK+MINORITY+LEASES+SUB_PREFERRED-NET_CASH,
        "trailing_roic_proxy": D("-30.94")/(PARENT_BOOK+MINORITY+LEASES+SUB_PREFERRED-NET_CASH),
        "year5_distribution_capacity": base["cashflows"][-1]/(base["cashflows"][-1]+10),
        "roic_implied_by_distribution_capacity": D(".015")*(base["cashflows"][-1]+10)/10,
        "ten_year": {name: ten_year(case) for name, case in CASES.items()},
        "ten_year_expected_by_rate": {
            str(r): sum(ten_year(case, r)["irr"]*D(case.weight) for case in CASES.values())
            for r in rates},
        "ten_year_calibration_at_10pct": {name: ten_year(case, D(".10")) for name, case in CASES.items()},
    }
    print(json.dumps(model, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
