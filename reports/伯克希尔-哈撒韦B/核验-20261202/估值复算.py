"""Reproduce the 2026-12-02 BRK.B research. USD billions except for per-share data.

The price is the last regular-session close available at the cutoff. The asset
model pairs the September balance sheet with September shares. The three-year
earnings model starts with October shares. Run with Python 3, from any path.
"""
from dataclasses import asdict, dataclass
from decimal import Decimal as D, getcontext
from pathlib import Path
import json
import subprocess
import sys

getcontext().prec = 38
TOOLS = Path(__file__).resolve().parents[3] / "tools"
ONE, BN = D(1), D(10) ** 9
PRICE, A_PRICE = D("573.72"), D("859800")
SEP_SHARES = (D(481584) * 1500 + 1405974025) / BN
A_OCT, B_OCT = D(480476), D(1403805594)
OCT_SHARES = (A_OCT * 1500 + B_OCT) / BN
TWO_CLASS_CAP = (A_PRICE * A_OCT + PRICE * B_OCT) / BN
B_CAP = OCT_SHARES * PRICE
BOOK, OPERATING, GAAP_EPS = D("761.368"), D("47.234"), D("35.82")
OP_EPS = OPERATING / OCT_SHARES
FLOAT, FUNDING_SPREAD = D("178.5"), D(".03")
STOCKS, BASIS, TAX = D("335.515"), D("108.462"), D(".21")
RAIL, ENERGY, INDUSTRIALS = D("6.011"), D("4.308"), D("15.081")
OVERHEAD = D(".625")
COST_EQUITY, CORE_RETURN, TREASURY = D(".10"), D(".115"), D(".0506")
RISKS = "保险竞争与巨灾:情景,再投资与接班执行:情景,能源监管:情景,多地巨灾与野火终审同时恶化:未建模,加州Pilot案件赔付:未建模"
AUDIT_ARGS = ("audit", "--currency", "USD", "--r", COST_EQUITY, "--roic", CORE_RETURN,
              "--g", ".015,.025,.035", "--rf", TREASURY, "--beta", 1, "--discrete-risks", RISKS)


@dataclass(frozen=True)
class Case:
    equity_change: D
    underwriting: D
    underwriting_pe: D
    rail_pe: D
    energy_pe: D
    industrial_pe: D
    funding_years: D
    eps_growth: D
    exit_multiple_3y: D
    core_growth: D
    financial_return: D
    float_growth: D
    perpetual_growth: D
    probability: D


CASES = {
    "悲观": Case(*map(D, "-.15 4 10 17 14 14 8 .01 20 .01 .025 0 .015 .25".split())),
    "基准": Case(*map(D, "0 6 13 20 17 17 15 .07 24 .05 .05 .02 .025 .50".split())),
    "乐观": Case(*map(D, ".10 7.5 15 23 19 20 20 .11 27 .08 .08 .03 .035 .25".split())),
}


def tool(name, *args):
    command = [sys.executable, str(TOOLS / (name + ".py")), *map(str, args)]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def net_financial_assets(equity_change=0, equity_method=D("22.515")):
    marked = STOCKS * (ONE + equity_change)
    tax = max(marked - BASIS, 0) * TAX
    # Insurance and other cash plus bills net of settlement. The two listed
    # associates are marked to market, Berkadia stays at book value.
    return (D("352.280") + marked + D("17.082") + equity_method - tax
            - D("20.4") - FLOAT - D("15"))


def sum_of_parts(c):
    values = {
        "净金融资产": net_financial_assets(c.equity_change),
        "浮存金融资价值": FLOAT * FUNDING_SPREAD * c.funding_years,
        "正常化承保": c.underwriting * c.underwriting_pe,
        "BNSF": RAIL * c.rail_pe,
        "BHE": ENERGY * c.energy_pe,
        "制造服务零售": INDUSTRIALS * c.industrial_pe,
        "总部费用": -OVERHEAD * 15,
    }
    total = sum(values.values())
    return dict(values, 权益合计=total, 每股价值=total / SEP_SHARES)


def three_years(c):
    eps = OP_EPS * (ONE + c.eps_growth) ** 3
    target = eps * c.exit_multiple_3y
    return dict(期末经营EPS=eps, 期末价格=target, 年化回报=(target / PRICE) ** (ONE / 3) - ONE,
                要求回报折现价=target / (ONE + COST_EQUITY) ** 3)


def ten_years(c, discount=COST_EQUITY, portfolio_return=None):
    portfolio_return = c.financial_return if portfolio_return is None else portfolio_return
    pool, float_balance = net_financial_assets(), FLOAT
    profit = c.underwriting + RAIL + ENERGY + INDUSTRIALS - OVERHEAD
    payout_fraction = ONE - c.core_growth / CORE_RETURN
    for _ in range(10):
        profit *= ONE + c.core_growth
        pool = pool * (ONE + portfolio_return) + profit * payout_fraction + float_balance * FUNDING_SPREAD
        float_balance *= ONE + c.float_growth

    g = c.perpetual_growth
    next_profit = profit * (ONE + g)
    multiple = (ONE - g / CORE_RETURN) / (discount - g)
    business = next_profit * multiple
    # Post-year-10 financing benefit is held flat in all cases. With float
    # principal already deducted, the only addback is the value of the saving.
    funding = float_balance * FUNDING_SPREAD / discount
    total = pool + business + funding
    return dict(金融池=pool, 次年经营盈利=next_profit, 经营前瞻倍数=multiple, 经营终值=business,
                融资终值=funding, 权益合计=total, 每股终值=total / SEP_SHARES,
                年化回报=(total / (PRICE * SEP_SHARES)) ** (ONE / 10) - ONE)


def reverse_return():
    target = PRICE * SEP_SHARES * (ONE + COST_EQUITY) ** 10
    low, high = D("-.10"), D(".40")
    base = CASES["基准"]
    assert ten_years(base, portfolio_return=low)["权益合计"] < target < ten_years(base, portfolio_return=high)["权益合计"]
    for _ in range(110):
        mid = (high + low) / 2
        if ten_years(base, portfolio_return=mid)["权益合计"] < target:
            low = mid
        else:
            high = mid
    return (high + low) / 2


def main():
    calc, tv = "financial_rigor", "terminal_value"
    raw = {"估值输入审计": tool(tv, *AUDIT_ARGS)}
    sotp = {k: sum_of_parts(c) for k, c in CASES.items()}
    three = {k: three_years(c) for k, c in CASES.items()}
    ten = {k: ten_years(c) for k, c in CASES.items()}
    sens = {}
    for rate in map(D, (".08", ".09", ".10", ".11", ".12")):
        returns = {k: ten_years(c, rate)["年化回报"] for k, c in CASES.items()}
        sens[str(rate)] = dict(returns, 加权=sum(v * CASES[k].probability for k, v in returns.items()))

    raw["市值"] = tool(calc, "verify-market-cap", "--price", PRICE, "--shares", OCT_SHARES * BN,
                     "--reported", "1218505000000", "--currency", "USD")
    raw["估值"] = tool(calc, "verify-valuation", "--price", PRICE, "--eps", GAAP_EPS,
                     "--bvps", BOOK / SEP_SHARES, "--fcf-per-share", D("22.767") / OCT_SHARES,
                     "--dividend", "0", "--revenue-per-share", D("395.362") / OCT_SHARES)
    raw["三年情景"] = tool(calc, "three-scenario", "--price", PRICE, "--eps", OP_EPS, "--shares",
                        OCT_SHARES * 10, "--growth", ".11", ".07", ".01", "--pe", 27, 24, 20,
                        "--years", 3, "--currency", "USD")

    # The shared flip discounts earnings only. Apply it to the operating
    # terminal component, and rebuild the financial pool and float separately.
    core_price = PRICE * SEP_SHARES - net_financial_assets() - sotp["基准"]["浮存金融资价值"]
    core_irrs = []
    for name, result in ten.items():
        raw["经营终值倍数" + name] = tool(tv, "pe", "--roic", CORE_RETURN,
                                        "--g", CASES[name].perpetual_growth, "--r", COST_EQUITY)
        raw["经营终值年化" + name] = tool(tv, "irr", "--profit", result["次年经营盈利"], "--mcap",
                                        core_price, "--pe", result["经营前瞻倍数"], "--years", 10, "--payout", 0)
        core_irrs.append(str(((result["经营终值"] / core_price) ** (ONE / 10) - ONE) * 100))
        raw["整股年化" + name] = tool(tv, "irr", "--profit", result["权益合计"], "--mcap",
                                   PRICE * SEP_SHARES, "--pe", 1, "--years", 10, "--payout", 0)
    for delta in (".02", ".01"):
        raw["经营终值折现敏感性" + delta] = tool(tv, "flip", "--name", "伯克希尔经营终值",
                "--r", COST_EQUITY, "--delta", delta, "--currency", "USD", "--rf", TREASURY,
                "--roic", CORE_RETURN, "--g", ".015,.025,.035", "--p", ".25,.5,.25",
                "--irr10=" + ",".join(core_irrs), "--k", 0)

    post_conversion_cap = (A_PRICE * (A_OCT - 6150) + PRICE * (B_OCT + 9225000)) / BN
    data = {
        "9月等值B股_十亿": SEP_SHARES, "10月等值B股_十亿": OCT_SHARES,
        "两类市值": TWO_CLASS_CAP, "只修正11月已知转换的两类市值": post_conversion_cap,
        "B等值市值": B_CAP, "9月BVPS": BOOK / SEP_SHARES, "经营EPS": OP_EPS,
        "GAAP_PE": PRICE / GAAP_EPS, "经营PE": PRICE / OP_EPS,
        "PB": PRICE * SEP_SHARES / BOOK, "PS": B_CAP / D("395.362"),
        "FCF收益率": D("22.767") / B_CAP, "GAAP_ROE": D("77.084") * 2 / (BOOK + D("698.155")),
        "经营ROE": OPERATING * 2 / (BOOK + D("698.155")),
        "现价较分部基准": PRICE / sotp["基准"]["每股价值"] - ONE,
        "三年反推每股经营增长": (PRICE * (ONE + COST_EQUITY) ** 3 / (24 * OP_EPS)) ** (ONE / 3) - ONE,
        "十年所需金融池回报": reverse_return(), "十年所需终值": PRICE * SEP_SHARES * (ONE + COST_EQUITY) ** 10,
        "存量资本代理": BOOK - net_financial_assets(equity_method=D("20.650")),
        "存量回报代理": (CASES["基准"].underwriting + RAIL + ENERGY + INDUSTRIALS - OVERHEAD)
                      / (BOOK - net_financial_assets(equity_method=D("20.650"))),
        "BNSF反推增量回报": D(".025") / (ONE - D("4.4") / D("5.476")),
        "税后组合变动10%每股影响": STOCKS * D(".10") * (ONE - TAX) / SEP_SHARES,
        "浮存金价值变动面额10%每股影响": FLOAT * D(".1") / SEP_SHARES,
        "再投1000亿美元多赚4个百分点的每股增厚": D(100) * D(".04") / OCT_SHARES,
        "回购成交均价": (2465 * D("745578.23") + 3131323 * D("496.24")
                      + 88 * D("755245.63") + 1548314 * D("503.99")
                      + 1983 * D("758332.88") + 7705322 * D("506.64"))
                     / ((2465 + 88 + 1983) * 1500 + 3131323 + 1548314 + 7705322),
    }
    data["现价较回购均价"] = PRICE / data["回购成交均价"] - ONE
    raw["定稿参数复检"] = tool(tv, *AUDIT_ARGS)
    print(json.dumps(dict(报价日="2026-12-01", 报表日="2026-09-30", 美元折现率=COST_EQUITY, 美债十年收益率=TREASURY,
                         稳态经营增量回报=CORE_RETURN, 浮存金融资节省率=FUNDING_SPREAD, 假设={k: asdict(c) for k,c in CASES.items()},
                         资本与估值=data, 分部=sotp, 三年=three, 十年=ten, 折现敏感性=sens, 工具输出=raw),
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
