"""XBRL/계정명 추출, 누적→분기 역산, TTM·연간 시계열, Historical 밸류에이션 계산.

기존 app.py(2026-05-26 버전)의 핵심 계산 로직은 그대로 유지하고,
미공시 분기 안전 처리(트림)·피어 요약·밸류에이션 분포 통계를 추가했다.
"""

import re

import pandas as pd

from config import METRICS, QUARTER_ORDER, REPORT_CODES


# ---------------------------------------------------------------------------
# 9. 유틸리티 정제 함수 (원본 유지)
# ---------------------------------------------------------------------------

def clean_amount(val):
    if pd.isna(val) or val == '':
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).replace(',', '').strip()
    if val_str == '-' or val_str == '' or val_str == 'N/A' or val_str == 'None':
        return 0.0
    try:
        return float(val_str)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# 10. 단일 보고서 내 계정 추출 유틸리티 (원본 유지)
# ---------------------------------------------------------------------------

def extract_metric_value_flow(df, metric_cfg, report_code, force_cumulative=True):
    if df is None or df.empty:
        return 0.0

    df = df.copy()
    df['account_id_clean'] = df['account_id'].str.strip() if 'account_id' in df.columns else ''
    df['account_nm_clean'] = df['account_nm'].str.replace(' ', '').str.strip() if 'account_nm' in df.columns else ''
    df['sj_div_clean'] = df['sj_div'].str.strip() if 'sj_div' in df.columns else ''

    sj_df = df[df['sj_div_clean'].isin(metric_cfg.sj_divs)]
    if sj_df.empty:
        sj_df = df

    matched = pd.DataFrame()
    if metric_cfg.xbrl_ids:
        matched = sj_df[sj_df['account_id_clean'].isin(metric_cfg.xbrl_ids)]
    if matched.empty and metric_cfg.names:
        escaped_names = [re.escape(name) for name in metric_cfg.names]
        pattern = '|'.join(escaped_names)
        matched = sj_df[sj_df['account_nm_clean'].str.contains(pattern, na=False)]

    if not matched.empty:
        row = matched.iloc[0]
        if force_cumulative:
            if report_code == '11011':
                return clean_amount(row.get('thstrm_amount', 0.0))
            else:
                val = clean_amount(row.get('thstrm_add_amount', 0.0))
                if val == 0.0:
                    val = clean_amount(row.get('thstrm_amount', 0.0))
                return val
        else:
            return clean_amount(row.get('thstrm_amount', 0.0))

    return 0.0


def extract_metric_value_stock(df, metric_cfg):
    if df is None or df.empty:
        return 0.0

    df = df.copy()
    df['account_id_clean'] = df['account_id'].str.strip() if 'account_id' in df.columns else ''
    df['account_nm_clean'] = df['account_nm'].str.replace(' ', '').str.strip() if 'account_nm' in df.columns else ''
    df['sj_div_clean'] = df['sj_div'].str.strip() if 'sj_div' in df.columns else ''

    sj_df = df[df['sj_div_clean'].isin(metric_cfg.sj_divs)]
    if sj_df.empty:
        sj_df = df

    matched = pd.DataFrame()
    if metric_cfg.xbrl_ids:
        matched = sj_df[sj_df['account_id_clean'].isin(metric_cfg.xbrl_ids)]
    if matched.empty and metric_cfg.names:
        escaped_names = [re.escape(name) for name in metric_cfg.names]
        pattern = '|'.join(escaped_names)
        matched = sj_df[sj_df['account_nm_clean'].str.contains(pattern, na=False)]

    if not matched.empty:
        if metric_cfg.sum_all:
            total_val = 0.0
            for idx, row in matched.iterrows():
                total_val += clean_amount(row.get('thstrm_amount', 0.0))
            return total_val
        else:
            return clean_amount(matched.iloc[0].get('thstrm_amount', 0.0))

    return 0.0


# ---------------------------------------------------------------------------
# 분기 라벨 & 미공시 분기 처리 (신규)
# ---------------------------------------------------------------------------

def all_quarter_labels(start_year, end_year):
    labels = []
    for yr in range(int(start_year), int(end_year) + 1):
        for q in ['1Q', '2Q', '3Q', '4Q']:
            labels.append(f"{q}{str(yr)[2:]}")
    return labels


def is_disclosed_quarter(results, label):
    """해당 분기 보고서가 실제로 공시되어 DataFrame이 비어 있지 않은지."""
    df = results.get(label, {}).get('df')
    return df is not None and not df.empty


def find_latest_disclosed_label(results, labels):
    """공시 데이터가 있는 가장 최근 분기 라벨. 없으면 None."""
    for label in reversed(labels):
        if is_disclosed_quarter(results, label):
            return label
    return None


def trim_to_disclosed_labels(results, labels):
    """아직 미공시된 뒤쪽 분기(예: 2027년)를 잘라내 직전 확정 분기까지만 남긴다."""
    latest = find_latest_disclosed_label(results, labels)
    if latest is None:
        return []
    return list(labels[:labels.index(latest) + 1])


# ---------------------------------------------------------------------------
# 11. 누적 데이터 차감 및 시계열 처리 엔진 (원본 로직 유지 + 미공시 분기 트림)
# ---------------------------------------------------------------------------

def process_data_series(results, start_year, end_year):
    """분기별 개별 실적 시계열.

    원본 app.py의 추출·역산 로직을 그대로 유지하되, 끝부분의 미공시 분기는
    labels에서 제외해 2027년 등 아직 공시 전인 분기가 0으로 섞이지 않게 한다.
    """
    labels = trim_to_disclosed_labels(results, all_quarter_labels(start_year, end_year))
    if not labels:
        return {}, []

    extracted_raw = {}
    for label in labels:
        q_label = label[:2]
        yr_label = 2000 + int(label[2:])
        rcode = REPORT_CODES[q_label]

        df = results.get(label, {}).get('df', pd.DataFrame())
        extracted_raw[label] = {}

        for m in METRICS:
            if m.is_calculated:
                continue
            if m.group == 'profitability':
                cum = extract_metric_value_flow(df, m, rcode, force_cumulative=True)
                ind = extract_metric_value_flow(df, m, rcode, force_cumulative=False)
                extracted_raw[label][m.key] = {'cum': cum, 'ind': ind}
            else:
                val = extract_metric_value_stock(df, m)
                extracted_raw[label][m.key] = {'val': val}

    quarterly_series = {label: {} for label in labels}
    for label in labels:
        q_label = label[:2]
        yr_label = 2000 + int(label[2:])

        for m in METRICS:
            if not m.is_calculated and m.group == 'stability':
                quarterly_series[label][m.key] = extracted_raw[label][m.key]['val']

        for m in METRICS:
            if not m.is_calculated and m.group == 'profitability':
                q_data = extracted_raw[label][m.key]
                if q_label == '1Q':
                    val = q_data['cum']
                elif q_label in ['2Q', '3Q']:
                    prev_label = f"1Q{str(yr_label)[2:]}" if q_label == '2Q' else f"2Q{str(yr_label)[2:]}"
                    prev_cum = extracted_raw.get(prev_label, {}).get(m.key, {}).get('cum', 0.0)
                    sub_val = q_data['cum'] - prev_cum

                    if q_data['ind'] > 0.0 and q_data['ind'] != q_data['cum']:
                        val = q_data['ind']
                    else:
                        val = sub_val
                else:
                    prev_label = f"3Q{str(yr_label)[2:]}"
                    prev_cum = extracted_raw.get(prev_label, {}).get(m.key, {}).get('cum', 0.0)
                    val = q_data['cum'] - prev_cum

                if m.key in ['operating_income', 'net_income']:
                    quarterly_series[label][m.key] = val
                else:
                    quarterly_series[label][m.key] = max(0.0, val)

    for label in labels:
        for m in METRICS:
            if m.is_calculated:
                quarterly_series[label][m.key] = m.calc_fn(quarterly_series[label])

    return quarterly_series, labels


# ---------------------------------------------------------------------------
# 12. TTM (연환산) 시계열 변환 엔진 (원본 유지)
# ---------------------------------------------------------------------------

def calculate_ttm_series(quarterly_series, labels):
    ttm_series = {}
    for idx, label in enumerate(labels):
        if idx < 3:
            continue

        last_4_labels = labels[idx-3 : idx+1]
        ttm_rec = {}

        for m in METRICS:
            if m.group == 'profitability' and not m.is_calculated:
                ttm_rec[m.key] = sum(quarterly_series[q][m.key] for q in last_4_labels)

        for m in METRICS:
            if m.group == 'stability' and not m.is_calculated:
                ttm_rec[m.key] = quarterly_series[label][m.key]

        for m in METRICS:
            if m.is_calculated:
                ttm_rec[m.key] = m.calc_fn(ttm_rec)

        ttm_series[label] = ttm_rec

    valid_labels = labels[3:]
    return ttm_series, valid_labels


# ---------------------------------------------------------------------------
# 13. 연도별 (Annual) 시계열 변환 엔진 (원본 유지)
# ---------------------------------------------------------------------------

def calculate_annual_series(quarterly_series, labels):
    years_data = {}
    for label in labels:
        q_label = label[:2]
        yr = 2000 + int(label[2:])
        if yr not in years_data:
            years_data[yr] = []
        years_data[yr].append(label)

    annual_series = {}
    for yr, q_labels in sorted(years_data.items()):
        q4_label = f"4Q{str(yr)[2:]}"
        if q4_label not in q_labels:
            continue

        annual_rec = {}
        for m in METRICS:
            if m.group == 'profitability' and not m.is_calculated:
                annual_rec[m.key] = sum(quarterly_series[q][m.key] for q in q_labels)

        for m in METRICS:
            if m.group == 'stability' and not m.is_calculated:
                annual_rec[m.key] = quarterly_series[q4_label][m.key]

        for m in METRICS:
            if m.is_calculated:
                annual_rec[m.key] = m.calc_fn(annual_rec)

        annual_series[f"{yr}년"] = annual_rec

    return annual_series, sorted(list(annual_series.keys()))


# ---------------------------------------------------------------------------
# 13-1. 역사적 주가 매칭 및 밸류에이션(PER/PBR/PSR) 연산 엔진
# ---------------------------------------------------------------------------

def estimate_ttm_flow(quarterly_series, ttm_series, label, key):
    """TTM 값 조회. TTM이 없는 초기 분기(전체 기간의 첫 3개 분기)는 원본과 같은 방식으로 연환산."""
    if label in ttm_series:
        return ttm_series[label].get(key, 0.0)

    q = label[:2]
    yr = 2000 + int(label[2:])
    q_val = quarterly_series.get(label, {}).get(key, 0.0)
    if q == '1Q':
        return q_val * 4
    if q == '2Q':
        prev_1q = f"1Q{str(yr)[2:]}"
        prev_val = quarterly_series.get(prev_1q, {}).get(key, 0.0)
        return (q_val + prev_val) * 2
    prev_1q = f"1Q{str(yr)[2:]}"
    prev_2q = f"2Q{str(yr)[2:]}"
    val1 = quarterly_series.get(prev_1q, {}).get(key, 0.0)
    val2 = quarterly_series.get(prev_2q, {}).get(key, 0.0)
    return (q_val + val1 + val2) * (4.0 / 3.0)


def calculate_historical_valuation(quarterly_series, ttm_series, q_labels, df_prices, shares):
    """분기말 주가와 TTM 이익·자본·매출을 매칭해 PER/PBR/PSR을 계산한다.

    기존 PER·PBR 계산식은 그대로 유지하고 PSR(시가총액 ÷ TTM 매출)을 함께 기록한다.
    """
    valuation_records = []

    for label in q_labels:
        q = label[:2]
        yr = 2000 + int(label[2:])

        if q == '1Q':
            q_end_date = pd.Timestamp(year=yr, month=3, day=31)
        elif q == '2Q':
            q_end_date = pd.Timestamp(year=yr, month=6, day=30)
        elif q == '3Q':
            q_end_date = pd.Timestamp(year=yr, month=9, day=30)
        else:
            q_end_date = pd.Timestamp(year=yr, month=12, day=31)

        price = 0.0
        if df_prices is not None and not df_prices.empty:
            prior_prices = df_prices[df_prices.index <= q_end_date]
            if not prior_prices.empty:
                price = float(prior_prices.iloc[-1]['Close'])
            else:
                price = float(df_prices.iloc[0]['Close'])

        net_income_ttm = estimate_ttm_flow(quarterly_series, ttm_series, label, 'net_income')
        revenue_ttm = estimate_ttm_flow(quarterly_series, ttm_series, label, 'revenue')

        equity = quarterly_series[label].get('total_equity', 0.0)

        eps = (net_income_ttm / shares) if shares > 0 else 0.0
        bps = (equity / shares) if shares > 0 else 0.0

        per = (price / eps) if eps > 0 else 0.0
        pbr = (price / bps) if bps > 0 else 0.0

        market_cap = (price * shares) if (price > 0 and shares > 0) else 0.0
        psr = (market_cap / revenue_ttm) if revenue_ttm > 0 else 0.0

        valuation_records.append({
            'label': label,
            'date': q_end_date,
            'price': price,
            'net_income_ttm': net_income_ttm,
            'revenue_ttm': revenue_ttm,
            'equity': equity,
            'market_cap': market_cap,
            'eps': eps,
            'bps': bps,
            'per': per,
            'pbr': pbr,
            'psr': psr,
        })

    return valuation_records


# ---------------------------------------------------------------------------
# 신규: 밸류에이션 분포·피어 요약 헬퍼
# ---------------------------------------------------------------------------

def filter_valuation_records_by_price_window(valuation_records, df_prices):
    """주가 데이터가 존재하는 기간(최근 3개년)의 분기말 레코드만 남긴다.

    주가 시작 전 분기 기록은 원본 로직상 첫 주가로 대체되므로 분포 통계에서 제외한다.
    """
    if not valuation_records or df_prices is None or df_prices.empty:
        return list(valuation_records or [])
    price_start = pd.Timestamp(df_prices.index.min()).normalize()
    filtered = [r for r in valuation_records if pd.Timestamp(r['date']) >= price_start]
    return filtered if filtered else list(valuation_records)


def calculate_valuation_stats(valuation_records, keys=("per", "pbr", "psr")):
    """최근 분기말 멀티플의 최소·중앙·평균·최대·현재값·백분위 위치."""
    stats = {}
    for key in keys:
        vals = [
            float(r.get(key, 0.0))
            for r in (valuation_records or [])
            if r.get(key) is not None and float(r.get(key, 0.0)) > 0
        ]
        if not vals:
            stats[key] = None
            continue

        vals_sorted = sorted(vals)
        n = len(vals_sorted)
        median = (
            vals_sorted[n // 2]
            if n % 2 == 1
            else (vals_sorted[n // 2 - 1] + vals_sorted[n // 2]) / 2.0
        )
        raw_latest = valuation_records[-1].get(key) if valuation_records else None
        latest_val = float(raw_latest) if raw_latest is not None else 0.0
        percentile = None
        if latest_val > 0:
            below = sum(1 for v in vals_sorted if v <= latest_val)
            percentile = below / n * 100.0

        stats[key] = {
            "current": latest_val,
            "min": vals_sorted[0],
            "median": median,
            "mean": sum(vals_sorted) / n,
            "max": vals_sorted[-1],
            "n": n,
            "percentile": percentile,
        }
    return stats


def summarize_latest_ttm(quarterly_series, ttm_series, ttm_labels, latest_label,
                         shares=0.0, price=0.0, valuation_records=None):
    """피어 비교·AI 요약용 최신 TTM 지표 묶음. 계산 불가 시 None."""
    if not latest_label or latest_label not in quarterly_series:
        return None

    latest_q = quarterly_series[latest_label]
    revenue_ttm = estimate_ttm_flow(quarterly_series, ttm_series, latest_label, 'revenue')
    operating_income_ttm = estimate_ttm_flow(quarterly_series, ttm_series, latest_label, 'operating_income')
    net_income_ttm = estimate_ttm_flow(quarterly_series, ttm_series, latest_label, 'net_income')

    equity = latest_q.get('total_equity', 0.0)
    liabilities = latest_q.get('total_liabilities', 0.0)
    assets = latest_q.get('total_assets', 0.0)
    debt = latest_q.get('total_debt', 0.0)
    cash = latest_q.get('cash', 0.0)
    inventories = latest_q.get('inventories', 0.0)

    revenue_growth_yoy = None
    if ttm_labels and latest_label in ttm_labels:
        idx = list(ttm_labels).index(latest_label)
        if idx >= 4:
            prev_label = ttm_labels[idx - 4]
            prev_rev = ttm_series.get(prev_label, {}).get('revenue', 0.0)
            if prev_rev > 0:
                revenue_growth_yoy = (revenue_ttm / prev_rev - 1.0) * 100.0

    operating_margin = (operating_income_ttm / revenue_ttm * 100.0) if revenue_ttm > 0 else 0.0
    net_margin = (net_income_ttm / revenue_ttm * 100.0) if revenue_ttm > 0 else 0.0
    roe = (net_income_ttm / equity * 100.0) if equity > 0 else 0.0
    roa = (net_income_ttm / assets * 100.0) if assets > 0 else 0.0
    debt_ratio = (liabilities / equity * 100.0) if equity > 0 else 0.0
    debt_to_asset = (debt / assets * 100.0) if assets > 0 else 0.0

    shares = float(shares or 0.0)
    price = float(price or 0.0)
    market_cap = (price * shares) if (price > 0 and shares > 0) else 0.0
    eps = (net_income_ttm / shares) if shares > 0 else 0.0
    bps = (equity / shares) if shares > 0 else 0.0
    per = (market_cap / net_income_ttm) if (market_cap > 0 and net_income_ttm > 0) else 0.0
    pbr = (market_cap / equity) if (market_cap > 0 and equity > 0) else 0.0
    psr = (market_cap / revenue_ttm) if (market_cap > 0 and revenue_ttm > 0) else 0.0

    summary = {
        'label': latest_label,
        'revenue_ttm': revenue_ttm,
        'operating_income_ttm': operating_income_ttm,
        'net_income_ttm': net_income_ttm,
        'revenue_growth_yoy': revenue_growth_yoy,
        'operating_margin': operating_margin,
        'net_margin': net_margin,
        'roe': roe,
        'roa': roa,
        'debt_ratio': debt_ratio,
        'debt_to_asset': debt_to_asset,
        'equity': equity,
        'liabilities': liabilities,
        'assets': assets,
        'total_debt': debt,
        'cash': cash,
        'inventories': inventories,
        'shares': shares,
        'price': price,
        'market_cap': market_cap,
        'eps': eps,
        'bps': bps,
        'per': per,
        'pbr': pbr,
        'psr': psr,
        'per_hist_median': None,
        'per_percentile': None,
        'pbr_hist_median': None,
        'pbr_percentile': None,
        'psr_hist_median': None,
        'psr_percentile': None,
    }

    if valuation_records:
        stats = calculate_valuation_stats(valuation_records)
        for key in ('per', 'pbr', 'psr'):
            s = stats.get(key)
            if s:
                summary[f'{key}_hist_median'] = s['median']
                summary[f'{key}_percentile'] = s['percentile']

    return summary


# ---------------------------------------------------------------------------
# 15. 동적 포맷팅 데이터 테이블 생성 엔진 (원본 유지)
# ---------------------------------------------------------------------------

def generate_display_table(series_data, labels, scale_factor, scale_name):
    rows = []

    ordered_keys = [
        ('revenue', '영업수익 (매출액)', '이익지표'),
        ('gross_profit', '매출총이익', '이익지표'),
        ('operating_income', '영업이익', '이익지표'),
        ('depreciation', '감가상각비', '이익지표'),
        ('amortization', '무형자산상각비', '이익지표'),
        ('ebitda', 'EBITDA', '이익지표'),
        ('net_income', '당기순이익', '이익지표'),
        ('gross_margin', '매출총이익률 (GPM)', '이익지표'),
        ('operating_margin', '영업이익률 (OPM)', '이익지표'),
        ('net_margin', '당기순이익률 (NPM)', '이익지표'),

        ('total_assets', '총 자산', '재무상태표'),
        ('total_liabilities', '부채총계', '재무상태표'),
        ('total_equity', '자본총계', '재무상태표'),
        ('total_debt', '총 차입금', '재무상태표'),
        ('cash', '현금성 자산', '재무상태표'),
        ('inventories', '재고자산', '재무상태표'),
        ('debt_to_equity', '부채비율', '재무상태표'),
        ('debt_to_asset', '차입금의존도', '재무상태표'),
        ('roe', '자기자본이익률 (ROE)', '재무상태표'),
        ('roa', '총자산이익률 (ROA)', '재무상태표'),
    ]

    for key, label_desc, group_desc in ordered_keys:
        m = next((item for item in METRICS if item.key == key), None)
        if not m:
            continue

        row_dict = {
            '구분': group_desc,
            '계정과목': label_desc,
            '단위': m.unit if m.is_ratio else scale_name
        }

        for col_label in labels:
            val = series_data.get(col_label, {}).get(key, 0.0)
            if val is None:
                row_dict[col_label] = "-"
            elif m.is_ratio:
                row_dict[col_label] = f"{val:.1f}%"
            else:
                scaled_val = val / scale_factor
                row_dict[col_label] = f"{scaled_val:,.1f}"

        rows.append(row_dict)

    df = pd.DataFrame(rows)
    return df
