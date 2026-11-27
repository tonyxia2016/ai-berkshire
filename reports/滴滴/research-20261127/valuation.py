"""DIDIY valuation as of 2026-11-27 21:39 Asia/Shanghai. Amounts in RMB 100m unless stated."""
from decimal import Decimal, getcontext
import json
from pathlib import Path

getcontext().prec = 38
D = Decimal
HERE = Path(__file__).resolve().parent
REPORT = json.loads((HERE / 'financials.json').read_text())['periods']
PRICE = D('2.81')
FX = D('6.7088')                      # 11/25 central parity, RMB per USD
ADS = (D(1050707618) + D(76171441)) * 4 / D(10**8)  # ADS equivalents, 100m
CONVERSION = ADS * FX                 # RMB 100m per one USD of ADS value
EQUITY = PRICE * CONVERSION

# Same-quarter issuer summary: the 9M totals avoid adding individually rounded quarters.
NINE_MONTHS = {'revenue': 187005, 'attributable_parent': -1146, 'net_profit': -1139,
               'operating_profit': -438, 'cfo': -8460, 'adj_ebita_china': 11809,
               'adj_ebita_intl': -8666, 'adj_ebita_other': -2416, 'adj_ebita_total': 727,
               'gtv_china': 270441, 'gtv_intl': 127611}
TTM = {key: (D(REPORT['2025Q4'][key]) + value) / 100 for key, value in NINE_MONTHS.items()}
B = {key: D(value) for key, value in {
    'cash': '253.56', 'short_treasury': '191.70', 'long_treasury': '33.11',
    'borrowings_short': '243.59', 'borrowings_long': '6.69', 'leases': '11.95',
    'preferred_subs': '100.47', 'minority': '1.87', 'buffer_assumption': '70',
    'equity_parent': '866.91', 'restricted_cash': '45.47'}.items()}
SHORT_NET = B['cash'] + B['short_treasury'] - B['borrowings_short'] - B['borrowings_long']
EXCESS = SHORT_NET - B['preferred_subs'] - B['minority'] - B['buffer_assumption']
EV = EQUITY - SHORT_NET + B['leases'] + B['preferred_subs'] + B['minority']
R = D('.09')
TAX = D('.22')
# Year 1 is the first full prospective twelve months. The cost rows are RMB 100m annually.
SCENARIOS = {
    '悲观': {'domestic_growth': '.02', 'int_ebita': [-115,-101,-85,-67,-48],
            'other_ebita': [-38,-34,-30,-26,-22], 'share_pay': 20, 'cash_reinvestment': 12, 'g': '0'},
    '基准': {'domestic_growth': '.06', 'int_ebita': [-105,-84,-62,-40,-20],
            'other_ebita': [-35,-30,-25,-20,-15], 'share_pay': 20, 'cash_reinvestment': 10, 'g': '.015'},
    '乐观': {'domestic_growth': '.10', 'int_ebita': [-85,-56,-25,0,15],
            'other_ebita': [-30,-23,-17,-11,-5], 'share_pay': 22, 'cash_reinvestment': 12, 'g': '.02'},
}

def after_tax(amount):
    return amount - max(amount, 0) * TAX

def value(case, rate=R, override_g=None):
    growth = D(case['domestic_growth'])
    g = D(case['g']) if override_g is None else override_g
    domestic = [TTM['adj_ebita_china'] * (1 + growth) ** year for year in range(1,6)]
    cashflows = [after_tax(dom - case['share_pay']) + after_tax(international) + after_tax(other)
                 - case['cash_reinvestment'] for dom, international, other in
                 zip(domestic, case['int_ebita'], case['other_ebita'])]
    terminal = cashflows[-1] * (1 + g) / (rate - g)
    pv_explicit = sum(cf / (1 + rate) ** year for year, cf in enumerate(cashflows, 1))
    pv_terminal = terminal / (1 + rate) ** 5
    equity = pv_explicit + pv_terminal + EXCESS
    # Three-year owner exit: all FCFF is retained. Opening funding deficits cost 4% yearly;
    # opening cash earns zero. Capital raising is assumed feasible at constant share count.
    cash_balance = EXCESS
    for cf in cashflows[:3]:
        cash_balance += min(cash_balance, 0) * D('.04') + cf
    value_year3 = (cashflows[3] / (1 + rate) + (cashflows[4] + terminal) / (1 + rate)**2 + cash_balance)
    year3_price = max(value_year3 / CONVERSION, 0)
    return {'domestic_ebita': domestic, 'fcff': cashflows, 'terminal_value': terminal,
            'pv_explicit': pv_explicit, 'pv_terminal': pv_terminal, 'equity': equity,
            'fair_price': max(equity / CONVERSION, 0), 'terminal_share_of_ev_pct': 100 * pv_terminal / (pv_terminal + pv_explicit),
            'upside_pct': (equity / EQUITY - 1) * 100, 'cash_after_y3': cash_balance,
            'year3_price': year3_price, 'year3_return_pct': (year3_price / PRICE - 1) * 100,
            'year3_annual_return_pct': ((year3_price / PRICE) ** (D(1)/3) - 1) * 100}

RESULTS = {name: value(case) for name, case in SCENARIOS.items()}
BASE = RESULTS['基准']
G = D(SCENARIOS['基准']['g'])
PV_FIRST_FOUR = sum(cf / (1+R)**year for year,cf in enumerate(BASE['fcff'][:4],1))
REQUIRED_F5 = (EQUITY - EXCESS - PV_FIRST_FOUR) * (1+R)**5 / (1 + (1+G)/(R-G))
REQ_INTL = REQUIRED_F5 - after_tax(BASE['domestic_ebita'][-1] - SCENARIOS['基准']['share_pay']) - SCENARIOS['基准']['other_ebita'][-1] + SCENARIOS['基准']['cash_reinvestment']
assert REQ_INTL < 0  # negative EBITA carries no immediate income tax credit in this model
REVERSED = dict(SCENARIOS['基准'], int_ebita=[-105,-84,-62,-40,REQ_INTL])
assert abs(value(REVERSED)['fair_price']-PRICE)< D('1e-28')
FY25 = REPORT['2025']
Q3 = REPORT['2026Q3']
REPORTED_RATIOS = {
    'ps': EQUITY / TTM['revenue'], 'ev_sales': EV / TTM['revenue'], 'pb': EQUITY / B['equity_parent'],
    'fy25_pe_current_shares': EQUITY / (D(FY25['attributable_parent']) / 100),
    'fy25_fcf_yield_pct': D(FY25['fcf']) / EQUITY, 'ttm_fcf_yield_upper_pct': TTM['cfo']/EQUITY*100,
    'intl_pct_domestic_q3': -D(Q3['adj_ebita_intl']) / D(Q3['adj_ebita_china']) * 100,
    'all_losses_pct_domestic_q3': -(D(Q3['adj_ebita_intl']) + D(Q3['adj_ebita_other'])) / D(Q3['adj_ebita_china']) * 100,
    'ebita_domestic_gtv_ttm_pct': TTM['adj_ebita_china']/TTM['gtv_china']*100,
    'q3_china_prior_ebita_gtv_pct': D(2983)/D(86020)*100,
    'q3_intl_prior_loss_per_order': D(1683)/1162,
    'q3_china_prior_ebita_per_order': D(2983)/3523,
    'q3_international_loss_yoy_pct': (D(2896)/1465/(D(1683)/1162)-1)*100,
    'cash_and_treasury': B['cash']+B['short_treasury']+B['long_treasury'],
    'domestic_ebita_per_order_q3': D('3674')/3761, 'q3_china_ticket': D(94322)/3761,
    'intl_loss_per_order_q3': D('2896')/1465,
    'buyback_average': D('1963.3')/D('448.6'), 'buyback_last_slice_average': D('51.9')/D('15.5'),
    'industry_aggregator_pct': D('3.37')/D('10.29')*100,
    'near_dilution_sensitivity_pct': (D('4494354668')/(ADS*10**8)-1)*100,
    'cash_9m_ex_settlement': (D(-8460)+5100)/100, 'cash_ttm_ex_settlement': TTM['cfo']+51,
    'fy25_fcf_after_lease': (D(FY25['fcf'])-D('556.774'))/100,
    'fy25_reserve_in_cash_reconcile': D('54841')/(D('23808.032')+D('28207.341'))*100-100,
    'historic_fy25_domestic_sales_over_gtv': D(74668)/D(333759)*100,
    'domestic_q3_growth_net': D('3674')/D('2983')*100-100,
    'gross_margin_vendor_pct': (D(FY25['gross'])-D(FY25['support']))/D(FY25['revenue'])*100,
}
OUTPUT = {'units': '人民币亿元，股数为亿份ADS；单价为美元/ADS；增长率输入为小数',
          'price': PRICE, 'fx': FX, 'shares_100m': ADS, 'market_cap_usd_100m': PRICE*ADS, 'market_cap_rmb_100m': EQUITY,
          'balance_sheet': B, 'short_net_cash': SHORT_NET, 'cash_bridge': EXCESS, 'adjusted_ev': EV,
          'ttm': TTM, 'ratios': REPORTED_RATIOS, 'assumptions': SCENARIOS, 'scenario_results': RESULTS,
          'reverse': {'implied_f5': REQUIRED_F5, 'implied_year5_intl_ebita': REQ_INTL,
                      'implied_intl_loss_reduction_pct': (1-REQ_INTL/TTM['adj_ebita_intl'])*100,
                      'immediate_perpetuity_fcf': (EQUITY-EXCESS)*(R-G)},
          'sensitivity_rate': {str(r):value(SCENARIOS['基准'], r)['fair_price'] for r in map(D,['.08','.09','.10'])},
          'sensitivity_terminal_growth': {str(g):value(SCENARIOS['基准'], override_g=g)['fair_price'] for g in map(D,['0','.015','.02'])},
          'intl_stress_each_year': value(dict(SCENARIOS['基准'], int_ebita=[-105]*5))['fair_price'],
          'max_entry_25pct_margin': BASE['fair_price']*D('.75'),
          'value_per_10rmb_100m': D(10)/CONVERSION,
          'scenario_seed_domestic_normalized_eps_usd': after_tax(TTM['adj_ebita_china']-20)/CONVERSION}
if __name__ == '__main__':
    print(json.dumps(OUTPUT, default=str, ensure_ascii=False, indent=2))
