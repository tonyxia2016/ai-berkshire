"""BRK.B, 2026-11-29. All amounts in USD billions unless specified.

Run with Python 3 from any directory inside this checkout. The only output is
a JSON object on stdout, with inputs, unrounded results and the shared checks.
"""

from decimal import Decimal as D, getcontext
from pathlib import Path
import json
import subprocess
import sys


getcontext().prec = 38
TOOLS = Path(__file__).resolve().parents[3] / "tools"
ONE = D(1)
BILLION = D(10) ** 9
PRICE = D("580.79")
SHARES_SEP = (481584 * 1500 + D(1405974025)) / BILLION
SHARES_OCT = (480476 * 1500 + D(1403805594)) / BILLION
CAP_SEP_SHARES = PRICE * SHARES_SEP
CAP_OCT_SHARES = PRICE * SHARES_OCT
TWO_CLASS_CAP = (D(872790) * 480476 + PRICE * 1403805594) / BILLION
OPERATING = D("47.234")
OPS_PER_B = OPERATING / SHARES_OCT
R = D("0.10")
RF = D("0.0494")
CORE_RETURN = D("0.115")
FLOAT = D("178.5")
FLOAT_BENEFIT = D("0.03")
PORTFOLIO = D("335.515")
TAX_BASIS = D("108.462")
TAX = D("0.21")
LIQUID = D("36.034") + D("336.735") - D("20.489")
FIXED = D("17.082")
ASSOCIATES = D("7.398") + D("14.657") + D("0.460")
ASSOCIATES_BOOK = D("20.650")
PARENT_DEBT = D("20.4")
WORKING_BUFFER = D(15)
BNSF, BHE, MSR = map(D, ("6.011", "4.308", "15.081"))
OVERHEAD = D("0.625")
BALANCE_EQUITY = D("761.368")
RISK_PLACEMENT = "巨灾与竞争:情景,再投资低回报:情景,已知山火负担:情景,极端相关灾害与终审赔额:未建模"

cases = {}
case_fields = (
    "weight equity_shift uw uw_multiple rail_multiple power_multiple msr_multiple "
    "float_multiple three_growth three_pe core_growth financial_return float_growth perpetual"
).split()
for name, inputs in {
    "bear": ".25 -.15 4 10 17 14 14 8 .01 20 .01 .025 0 .015",
    "base": ".50 0 6 13 20 17 17 15 .07 24 .05 .05 .02 .025",
    "bull": ".25 .10 7.5 15 23 19 20 20 .11 27 .08 .08 .03 .035",
}.items():
    cases[name] = dict(zip(case_fields, map(D, inputs.split())))


def financial_nav(equity_shift=0, associates=ASSOCIATES):
    marked = PORTFOLIO * (ONE + equity_shift)
    tax_reserve = max(0, marked - TAX_BASIS) * TAX
    return (LIQUID + marked + FIXED + associates - tax_reserve
            - PARENT_DEBT - FLOAT - WORKING_BUFFER)


def sum_of_parts(s):
    parts = {
        "net_financial_assets": financial_nav(s["equity_shift"]),
        "float_funding_franchise": FLOAT * FLOAT_BENEFIT * s["float_multiple"],
        "underwriting": s["uw"] * s["uw_multiple"],
        "rail": BNSF * s["rail_multiple"],
        "energy": BHE * s["power_multiple"],
        "manufacturing_services_retail": MSR * s["msr_multiple"],
        "corporate": -OVERHEAD * 15,
    }
    total = sum(parts.values())
    return {**parts, "total": total, "per_b": total / SHARES_SEP}


def three_year(s):
    eps = OPS_PER_B * (ONE + s["three_growth"]) ** 3
    target = eps * s["three_pe"]
    return {"eps": eps, "target": target, "return": target / PRICE - ONE,
            "annualized": (target / PRICE) ** (ONE / 3) - ONE,
            "present_value": target / (ONE + R) ** 3}


def decade(s, discount=R, investment_return=None):
    # The financial portfolio earns on capital net of float at face. The
    # annual funding advantage of float is then credited exactly once.
    f = s["financial_return"] if investment_return is None else investment_return
    c, g = s["core_growth"], s["perpetual"]
    core = s["uw"] + BNSF + BHE + MSR - OVERHEAD
    pool, float_balance = financial_nav(), FLOAT
    distributable_fraction = ONE - c / CORE_RETURN
    for _ in range(10):
        core *= ONE + c
        pool = (pool * (ONE + f) + core * distributable_fraction
                + float_balance * FLOAT_BENEFIT)
        float_balance *= ONE + s["float_growth"]
    terminal_pe = (ONE - g / CORE_RETURN) / (discount - g)
    next_year_earnings = core * (ONE + g)
    terminal_core = terminal_pe * next_year_earnings
    terminal_float = float_balance * FLOAT_BENEFIT * s["float_multiple"]
    terminal = pool + terminal_core + terminal_float
    return {
        "retained_fraction": ONE - distributable_fraction, "pool": pool,
        "year10_core_earnings": core, "forward_earnings": next_year_earnings,
        "terminal_pe": terminal_pe, "terminal_core": terminal_core,
        "terminal_float": terminal_float, "terminal_total": terminal,
        "per_b": terminal / SHARES_SEP,
        "irr": (terminal / CAP_SEP_SHARES) ** (ONE / 10) - ONE,
    }


def implied_financial_return():
    lower, upper = D("-0.10"), D("0.40")
    target = CAP_SEP_SHARES * (ONE + R) ** 10
    assert decade(cases["base"], investment_return=lower)["terminal_total"] < target
    assert target < decade(cases["base"], investment_return=upper)["terminal_total"]
    for _ in range(110):
        mid = (lower + upper) / 2
        if decade(cases["base"], investment_return=mid)["terminal_total"] < target:
            lower = mid
        else:
            upper = mid
    return (lower + upper) / 2


def cli(tool, *args):
    cmd = [sys.executable, str(TOOLS / tool), *map(str, args)]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


def main():
    fin, tv = "financial_rigor.py", "terminal_value.py"
    audit_args = ("audit", "--currency", "USD", "--r", R, "--roic", CORE_RETURN,
                  "--g", ".015,.025,.035", "--rf", RF, "--beta", 1,
                  "--discrete-risks", RISK_PLACEMENT)
    checks = {"terminal_input_audit": cli(tv, *audit_args)}
    sotp = {k: sum_of_parts(s) for k, s in cases.items()}
    three = {k: three_year(s) for k, s in cases.items()}
    ten = {k: decade(s) for k, s in cases.items()}
    sensitivities = {}
    for discount in map(D, (".08", ".09", ".10", ".11", ".12")):
        returns = {k: decade(s, discount)["irr"] for k, s in cases.items()}
        sensitivities[str(discount)] = {
            **returns, "weighted": sum(cases[k]["weight"] * v for k, v in returns.items())
        }

    checks["market_cap"] = cli(fin, "verify-market-cap", "--price", PRICE, "--shares",
                               SHARES_OCT * BILLION, "--reported", 1234671000000, "--currency", "USD")
    checks["multiples"] = cli(fin, "verify-valuation", "--price", PRICE, "--eps", "35.82",
                              "--bvps", BALANCE_EQUITY / SHARES_SEP, "--fcf-per-share",
                              D("22.767") / SHARES_OCT, "--revenue-per-share",
                              D("395.362") / SHARES_OCT, "--dividend", "0")
    checks["three_year"] = cli(fin, "three-scenario", "--price", PRICE, "--eps", OPS_PER_B,
                              "--shares", SHARES_OCT * 10, "--growth", ".11", ".07", ".01",
                              "--pe", 27, 24, 20, "--years", 3, "--currency", "USD")
    checks["current_cap_arithmetic"] = cli(fin, "calc", "--expr",
                                          "872790*480476 + 580.79*1403805594")
    # A flip on the whole conglomerate would incorrectly re-rate its cash.
    # Use the shared flip on the core terminal payoff. Independently reassemble
    # the two other sleeves to get each whole-company sensitivity above.
    core_irrs = []
    for name, d in ten.items():
        s = cases[name]
        checks["terminal_pe_" + name] = cli(tv, "pe", "--roic", CORE_RETURN,
                                            "--g", s["perpetual"], "--r", R)
        core_reference = CAP_SEP_SHARES - financial_nav() - sotp["base"]["float_funding_franchise"]
        core_irr = (d["terminal_core"] / core_reference) ** (ONE / 10) - ONE
        core_irrs.append(str(core_irr * 100))
        checks["core_terminal_payoff_" + name] = cli(tv, "irr", "--profit", d["forward_earnings"],
                "--mcap", core_reference, "--pe", d["terminal_pe"], "--years", 10, "--payout", 0)
        # Identity multiple: the three components have already been valued.
        checks["consolidated_return_" + name] = cli(tv, "irr", "--profit", d["terminal_total"],
                "--mcap", CAP_SEP_SHARES, "--pe", 1, "--years", 10, "--payout", 0)
    for delta in (".02", ".01"):
        checks["core_flip_" + delta] = cli(tv, "flip", "--name", "伯克希尔经营资产期末价值",
                "--r", R, "--delta", delta, "--currency", "USD", "--rf", RF, "--roic", CORE_RETURN,
                "--g", ".015,.025,.035", "--p", ".25,.50,.25", "--irr10=" + ",".join(core_irrs), "--k", 0)
    cross_fields = {
        "regular_close_USD": {"StockAnalysis": 580.79, "Yahoo Finance": 580.79, "ChartExchange": 580.79},
        "B_equivalent_shares_million": {"10-Q cover": 2124.519594, "StockAnalysis rounded billions": 2130},
        "FY25_revenue_USDm": {"10-K": 371444, "StockAnalysis": 371444, "Macrotrends": 371444},
        "FY25_net_profit_USDm": {"10-K": 66968, "StockAnalysis": 66968, "Macrotrends": 66968},
        "TTM_revenue_USDm": {"company filings": 395362, "StockAnalysis": 395362},
        "TTM_net_profit_USDm": {"company filings": 77084, "StockAnalysis": 77084},
        "cash_and_bills_gross_USDm": {"10-Q": 377435, "StockAnalysis": 377435, "CNBC rounded": 377400},
        "insurance_other_liquidity_net_settlement_USDm": {"10-Q balance sheet": 352280, "CNBC rounded": 352300},
        "notes_and_borrowings_USDm": {"10-Q": 130783, "StockAnalysis": 130783},
        "net_cash_before_settlement_USDm": {"10-Q": 246652, "StockAnalysis": 246652},
        "net_cash_after_settlement_USDm": {"10-Q": 226163, "S&P net cash less 10-Q unsettled purchases": 226163},
        "TTM_FCF_USDm": {"10-K and 10-Q": 22767, "StockAnalysis": 22767},
        "Q3_operating_earnings_USDm": {"Berkshire release": 12705, "Reuters rounded": 12710},
        "Buffett_economic_interest_pct": {"November 13D/A": 12.9,
            "gift release holdings / October equivalent shares": float((182140 * 1500 + 1162) / (SHARES_OCT * BILLION) * 100)},
        "Buffett_voting_power_pct": {"November 13D/A": 29.6,
            "10-Q votes adjusted for November A-to-B gift conversion":
                float((D(182140) + D(1162) / 10000) / (D(480476 - 6150) + D(1403805594 + 9225000) / 10000) * 100)},
    }
    for field, observations in cross_fields.items():
        checks[field] = cli(fin, "cross-validate", "--field", field, "--values",
                            json.dumps(observations), "--tolerance", 1)
    checks["terminal_final_audit"] = cli(tv, *audit_args)
    base = sotp["base"]["per_b"]
    summary = {
        "oct_B_equiv_bn": SHARES_OCT, "sept_B_equiv_bn": SHARES_SEP,
        "oct_B_equiv_cap": CAP_OCT_SHARES, "two_class_cap": TWO_CLASS_CAP,
        "cap_reference_long": CAP_SEP_SHARES, "bvps": BALANCE_EQUITY / SHARES_SEP,
        "operating_eps_proforma": OPS_PER_B, "operating_multiple": PRICE / OPS_PER_B,
        "core_capital_proxy": BALANCE_EQUITY - financial_nav(associates=ASSOCIATES_BOOK),
        "core_stock_return_proxy": (D(6) + BNSF + BHE + MSR - OVERHEAD)
                                   / (BALANCE_EQUITY - financial_nav(associates=ASSOCIATES_BOOK)),
        "BNSF_implied_incremental": D(".025") / (ONE - D("4.4") / D("5.476")),
        "SOTP_premium": PRICE / base - ONE, "SOTP_90pct": base * D(".90"),
        "SOTP_85pct": base * D(".85"), "equity_10pct_after_tax_per_B": PORTFOLIO * D(".10") * (ONE - TAX) / SHARES_SEP,
        "ten_pp_float_credit_per_B": FLOAT * D(".10") / SHARES_SEP,
        "reverse_financial_return": implied_financial_return(),
        "three_implied_eps_growth_for_hurdle": (PRICE * (ONE + R) ** 3 / (24 * OPS_PER_B)) ** (ONE / 3) - ONE,
        "required_decade_terminal_cap": CAP_SEP_SHARES * (ONE + R) ** 10,
        "GAAP_ROE_TTM": D("77.084") / ((BALANCE_EQUITY + D("698.155")) / 2),
        "operating_ROE_TTM": OPERATING / ((BALANCE_EQUITY + D("698.155")) / 2),
    }
    print(json.dumps(dict(inputs=cases, summary=summary, sotp=sotp, three_year=three,
                         ten_year=ten, discount_sensitivity=sensitivities, source_checks=cross_fields,
                         tool_output=checks), default=str, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
