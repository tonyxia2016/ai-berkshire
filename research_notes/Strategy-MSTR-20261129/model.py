"""Dated MSTR research worksheet (USD unless noted); offline, no dependencies.
Sources and limitations: reports/Strategy/Strategy研究报告-20261129.md.
Run from any directory. All money, BTC counts, and shares use Decimal.
"""
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from financial_rigor import exact as D  # repository's Decimal engine

M, B = D('1e6'), D('1e9')
SPOT, CLOSE, COINS = map(D, ('59847.10', '81.62', '851305'))
# Close of the last complete minute at 18:50 Shanghai on Sun, Nov 29 (Coinbase).
SUNDAY_SPOT = D('58343.59')
BASIC, FDSO = D('429.621') * M, D('433.580') * M
RESERVE, FLEX, PREF = D('3.732') * B, D('1.086') * B, D('12.486') * B
# 10-Q Note 6: all holder puts taken + other secured debt at principal.
PRINCIPAL = tuple(D(x) * B for x in ('1.049894', '4.903659', '0.800000'))
DEBT, CASH, BUDGET = sum(PRINCIPAL), RESERVE + FLEX, D('1.406') * B


def static(btc=SPOT, shares=FDSO):
    return (btc * COINS + CASH - DEBT - PREF) / shares


def run(years, end_btc, exit_ratio=1, custom_path=None, annual_software_cash=0):
    end_btc, exit_ratio = D(end_btc), D(exit_ratio)
    path = ([D(x) for x in custom_path] if custom_path is not None else
            [SPOT + (end_btc-SPOT) * t / years for t in range(1, years+1)])
    assert len(path) == years and path[-1] == end_btc and min(path)>0
    cash, coins, outstanding = CASH, COINS, DEBT
    for i, btc in enumerate(path):
        principal = PRINCIPAL[i] if i < len(PRINCIPAL) else D(0)
        cash += annual_software_cash - BUDGET - principal
        outstanding -= principal
        if cash < BUDGET:  # keep a twelve-month earmarked liquidity floor
            coins -= (BUDGET-cash)/btc
            cash = BUDGET
        if coins < 0:
            return {'sold_btc':COINS, 'end_cash':cash, 'end_nav':D(0), 'end_price':D(0), 'return_pct':D(-100),'annual_pct':D(-100)}
    nav = max(D(0), (coins*end_btc + cash - outstanding - PREF) / FDSO)
    price = nav*exit_ratio
    return {'sold_btc': COINS-coins, 'end_cash':cash, 'end_nav':nav, 'end_price':price,
            'return_pct':(price/CLOSE-1)*100, 'annual_pct':((price/CLOSE)**(D(1)/years)-1)*100,
            'spot_return_pct':(end_btc/SPOT-1)*100}


def required_spot(years, hurdle):
    target = CLOSE*(1+D(hurdle))**years
    lo, hi = D(1), D('1e6')
    for _ in range(110):
        mid = (lo+hi)/2
        if run(years, mid)['end_price'] >= target:
            hi = mid
        else:
            lo = mid
    return (hi+lo)/2


def fund_with_common(issue_ratio, end_btc='65000'):
    """Three-year alternative: restore the same liquidity floor by issuing equity."""
    ratio, end_btc = D(issue_ratio), D(end_btc)
    cash, debt, shares = CASH, DEBT, FDSO
    proceeds = D(0)
    for year, principal in enumerate(PRINCIPAL, start=1):
        btc_price = SPOT + (end_btc - SPOT) * year / 3
        cash -= BUDGET + principal
        debt -= principal
        shortfall = max(D(0), BUDGET - cash)
        if shortfall:
            # Price against pro-forma NAV after recognizing the year's cash charges.
            pre_money_nav = (COINS * btc_price + cash - debt - PREF) / shares
            if pre_money_nav <= 0:
                raise ValueError("Positive common NAV is required to price this issue")
            shares += shortfall / (pre_money_nav * ratio)
            cash += shortfall
            proceeds += shortfall
    nav = (COINS * end_btc + cash - debt - PREF) / shares
    return dict(proceeds=proceeds, new_shares=shares-FDSO, end_nav=nav)


def software_sensitivity():
    """Treat the operating business separately from BTC, which has no cash yield."""
    # Nine-month pretax software income; illustrative cash tax and cash conversion.
    annual_cash = D('26.445') * M * 12 / 9 * D('.75')
    paths = [run(10, spot, annual_software_cash=annual_cash)
             for spot in ('35000', '90000', '180000')]
    weights = tuple(map(D, ('.25', '.50', '.25')))
    rows = {}
    for r in map(D, ('.08', '.09', '.10', '.11', '.12')):
        # Zero nominal terminal growth, no reinvestment; capitalize only software.
        software_exit_per_share = annual_cash / r / FDSO
        prices = [path['end_nav'] + software_exit_per_share for path in paths]
        irrs = [(price / CLOSE) ** (D(1) / 10) - 1 for price in prices]
        mean_price = sum(w * price for w, price in zip(weights, prices))
        rows[str(r)] = dict(software_exit_per_share=software_exit_per_share,
                            end_prices=prices, irrs_pct=[irr * 100 for irr in irrs],
                            weighted_irr_pct=sum(w * irr for w, irr in zip(weights, irrs)) * 100,
                            mean_wealth_cagr_pct=((mean_price / CLOSE) ** (D(1) / 10) - 1) * 100)
    return dict(annual_cash=annual_cash, by_rate=rows)


def build():
    nav=static(); revenue=D('495.083')*M; cap=CLOSE*BASIC; fcf=D('-21.127')*M
    current = dict(gross_btc=SPOT*COINS, total_usd=CASH, gross_per_basic=COINS*SPOT/BASIC,
                   net_claim=DEBT+PREF-CASH, common_reserve=nav*FDSO, basic_nav=static(shares=BASIC), nav=nav,
                   company_basis_nav=(SPOT*COINS+CASH-D('6.714')*B-PREF)/FDSO, nav_multiple=CLOSE/nav,
                   weekend_nav=static(SUNDAY_SPOT), pct_discount=(1-CLOSE/nav)*100,
                   implied_btc=(CLOSE*FDSO+DEBT+PREF-CASH)/COINS, nav_zero=(DEBT+PREF-CASH)/COINS,
                   nav_delta_1000=COINS*1000/FDSO, amplification=SPOT*COINS/(nav*FDSO),
                   cap=cap, capdev_sa=(cap/(D('34.47')*B)-1)*100, sharesdev_sa=(BASIC/(D('422.35')*M)-1)*100,
                   ps=cap/revenue, evsales=(cap+DEBT+PREF-CASH)/revenue, pb=CLOSE/D('131.38'),
                   fcf_yield_pct=fcf/cap*100, book_net_cash=D('2501456000')+D('3404457000')-D('6715414000'),
                   reserve_years=RESERVE/BUDGET, total_usd_years=CASH/BUDGET,
                   btc_unrealized_cost_gap=SPOT*COINS-D('64.23')*B,
                   static_btc_down20=static(SPOT*D('.8')), static_btc_up20=static(SPOT*D('1.2')),
                   issue_usd_per_share=D('176.7')*M/D('1925676'), buy_strc_per_share=D('211.8')*M/D('2183747'),
                   share_of_atm_for_btc=D('29.6')/D('176.7')*100, two_years_cash_shortfall=BUDGET*2+sum(PRINCIPAL[:2])-CASH,
                   funding_minus_cash_3=BUDGET*3+DEBT-CASH, yearly_burn_per_share=BUDGET/FDSO,
                   software_1b_per_share=B/FDSO, 
                   ytd_coin_pct=(COINS/D('672500')-1)*100, ytd_basic_pct=(BASIC/(D('312.062')*M)-1)*100,
                   ytd_gross_adso_pct=((COINS/(D('459.192')*M))/(D('672500')/(D('344.897')*M))-1)*100,
                   gross_sats=COINS/(D('459.192')*M)*D('1e8'),
                   strc_notional_saving=D('2183747')*100-D('211.8')*M, strc_future_div_saving=D('2183747')*100*D('.12'),
                   one_billion_issue_at_120=(nav*FDSO+B)/(FDSO+B/(nav*D('1.2')))-nav,
                   one_billion_issue_at_080=(nav*FDSO+B)/(FDSO+B/(nav*D('.8')))-nav)
    price_bands = {str(k):k*nav for k in map(D, ('.70','.75','.80','1','1.15','1.20'))}
    three = {s:run(3,b,m) for s,b,m in [('bear','35000','.8'),('base','65000','1'),('bull','95000','1.15')]}
    ten = {s:run(10,b) for s,b in [('bear','35000'),('base','90000'),('bull','180000')]}
    weights=tuple(map(D, ('.25','.5','.25')))
    w_irr=sum(w*i['annual_pct'] for w,i in zip(weights,ten.values()))
    mean_wealth_irr=((sum(w*i['end_price'] for w,i in zip(weights,ten.values()))/CLOSE)**(D(1)/10)-1)*100
    rates=('.08','.09','.10','.11','.12')
    flat=run(3,SPOT); assert abs(flat['end_nav']-(nav-3*BUDGET/FDSO)) < D('1e-15')
    assert abs(run(10,required_spot(10,'.10'))['end_price']-CLOSE*D('1.1')**10)<D('1e-18')
    return dict(current=current,bands=price_bands,three=three,flat_three=flat,
                early_dip=run(3,'65000',custom_path=['45000','35000','65000']),ten=ten,
                weighted_irr_pct=w_irr,mean_wealth_cagr_pct=mean_wealth_irr,
                hurdle_btc={r:required_spot(10,r) for r in rates}, breakeven_three=required_spot(3,0),
                hurdle_three=required_spot(3,'.10'), software_sensitivity=software_sensitivity(),
                equity_funding={str(r):fund_with_common(r) for r in ('.8', '1', '1.2')})

if __name__=='__main__':
    print(json.dumps(build(), ensure_ascii=False, indent=2, default=str))
