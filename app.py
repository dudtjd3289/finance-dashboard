import streamlit as st
import OpenDartReader
import FinanceDataReader as fdr
import pandas as pd
import os
import json
import concurrent.futures
import datetime
from dotenv import load_dotenv
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import re

# 1. .env 파일 자동 로드 및 DART API 키 확인
load_dotenv()
DEFAULT_API_KEY = os.getenv("DART_API_KEY", "")

# 2. 웹 페이지 브라우저 탭 상단 설정
st.set_page_config(page_title="QuantVision 지능형 다차원 재무 대시보드", layout="wide")

# 3. 프리미엄 라이트 테마 커스텀 CSS 주입
st.markdown("""
<style>
/* 글로벌 레이아웃 및 폰트 */
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=Noto+Sans+KR:wght@300;400;500;700;900&display=swap');

.stApp {
    font-family: 'Outfit', 'Noto Sans KR', sans-serif;
    background-color: #f8fafc;
    color: #1e293b;
}

/* 상단 히어로 배너 */
.hero-container {
    background: linear-gradient(135deg, #eef2ff 0%, #f5f3ff 100%);
    padding: 2rem 2.2rem;
    border-radius: 16px;
    margin-bottom: 1.8rem;
    border: 1px solid #e0e7ff;
    box-shadow: 0 4px 20px rgba(99, 102, 241, 0.05);
}
.hero-text {
    flex: 1;
}
.hero-container h1 {
    color: #1e1b4b !important;
    font-size: 2.3rem !important;
    font-weight: 800 !important;
    margin-bottom: 0.6rem !important;
    letter-spacing: -1px;
}
.hero-container h1 span {
    background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.hero-container p {
    color: #475569 !important;
    font-size: 1.05rem !important;
    margin: 0 !important;
}

/* 설정 및 검색 컨트롤 카드 */
.controls-card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 1.5rem;
    margin-bottom: 1.8rem;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.02);
}

/* 기업 프로필 카드 */
.profile-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 1.2rem 1.8rem;
    margin-bottom: 1.8rem;
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
    align-items: center;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.02);
}
.profile-title {
    font-size: 1.6rem;
    font-weight: 800;
    color: #0f172a;
}
.profile-tag {
    background: rgba(99, 102, 241, 0.08);
    color: #4f46e5;
    border: 1px solid rgba(99, 102, 241, 0.2);
    padding: 0.25rem 0.75rem;
    border-radius: 9999px;
    font-size: 0.85rem;
    font-weight: 700;
}
.profile-info {
    color: #475569;
    font-size: 0.95rem;
}
.profile-info strong {
    color: #0f172a;
}

/* 대시보드 메인 탭바 스타일링 */
.stTabs [data-baseweb="tab-list"] {
    gap: 12px;
    border-bottom: 2px solid #e2e8f0;
    padding-bottom: 4px;
}
.stTabs [data-baseweb="tab"] {
    border-radius: 8px 8px 0px 0px;
    padding: 0.8rem 1.6rem;
    font-weight: 700;
    background-color: #ffffff !important;
    border: 1px solid #e2e8f0 !important;
    color: #64748b !important;
    transition: all 0.2s ease;
}
.stTabs [data-baseweb="tab"][aria-selected="true"] {
    background-color: #4f46e5 !important;
    border-color: #4f46e5 !important;
    color: #ffffff !important;
    box-shadow: 0 4px 15px rgba(79, 70, 229, 0.2);
}

/* 분석 실행 버튼 */
div.stButton > button:first-child {
    background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%);
    color: #ffffff;
    border: none;
    padding: 0.6rem 1.8rem;
    border-radius: 8px;
    font-weight: 700;
    transition: all 0.3s;
    box-shadow: 0 4px 15px rgba(79, 70, 229, 0.2);
    width: 100%;
    margin-top: 1.7rem;
}
div.stButton > button:first-child:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 20px rgba(79, 70, 229, 0.35);
    background: linear-gradient(135deg, #4f46e5 0%, #3730a3 100%);
    color: #ffffff;
}

/* 데이터 프레임 뷰어 스타일 */
div[data-testid="stDataFrame"] {
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    background-color: #ffffff;
}

/* 라디오 버튼 가로 정렬 카드 */
div[data-testid="stHorizontalBlock"] {
    background-color: #ffffff;
    padding: 0.6rem 1.2rem;
    border-radius: 12px;
    border: 1px solid #e2e8f0;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.01);
}
</style>
""", unsafe_allow_html=True)

# 4. 상단 메인 헤더 배너 출력
st.markdown("""
<div class="hero-container">
    <div class="hero-text">
        <h1>📊 QuantVision <span>지능형 다차원 재무 대시보드</span></h1>
        <p>오픈다트(Open DART) API와 실시간 캐싱 엔진을 결합하여, 기업의 분기별/연환산(TTM)/연도별 재무 상태 및 핵심 비율의 시계열 추이를 심층 분석합니다.</p>
    </div>
</div>
""", unsafe_allow_html=True)

# 5. 캐시 디렉터리 설정
CACHE_DIR = ".dart_cache"
os.makedirs(CACHE_DIR, exist_ok=True)

# 6. DART 데이터 수집 및 캐싱 엔진
@st.cache_data
def get_cached_corp_codes(api_key):
    try:
        dart = OpenDartReader(api_key)
        return dart.corp_codes
    except Exception as e:
        return None

def get_cached_finstate_all(api_key, corp_code, year, report_code):
    cache_file = os.path.join(CACHE_DIR, f"{corp_code}_{year}_{report_code}.json")
    
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not data:
                return pd.DataFrame()
            return pd.DataFrame(data)
        except Exception:
            pass
            
    try:
        dart = OpenDartReader(api_key)
        df = dart.finstate_all(corp_code, year, report_code)
        
        if df is None or df.empty:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump([], f)
            return pd.DataFrame()
            
        records = df.to_dict(orient='records')
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
            
        return df
    except Exception as e:
        return pd.DataFrame()

# 6-1. DART 주식의총수(상장주식수) 캐싱 수집 함수
def get_cached_shares_outstanding(api_key, corp_code, year, report_code):
    cache_file = os.path.join(CACHE_DIR, f"shares_{corp_code}_{year}_{report_code}.json")
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data.get('shares', 0.0)
        except Exception:
            pass
            
    try:
        dart = OpenDartReader(api_key)
        df = dart.report(corp_code, '주식총수', year, report_code)
        if df is not None and not df.empty:
            df = df.copy()
            df['se_clean'] = df['se'].str.replace(' ', '').str.strip() if 'se' in df.columns else ''
            
            common_rows = df[df['se_clean'].str.contains('보통주', na=False)]
            if common_rows.empty:
                common_rows = df
            row = common_rows.iloc[0]
            val_str = str(row.get('istc_totqy', '0')).replace(',', '').strip()
            if val_str == '-' or val_str == '' or val_str == 'N/A' or val_str == '0':
                val_str = str(row.get('distb_stock_co', '0')).replace(',', '').strip()
                
            shares = float(val_str)
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump({'shares': shares}, f)
            return shares
    except Exception:
        pass
    return 0.0

# 7. 병렬 호출(Concurrent Fetching) 엔진 정의
def fetch_all_quarters_concurrently(api_key, corp_code, start_year, end_year):
    tasks = []
    for yr in range(start_year, end_year + 1):
        tasks.append((yr, '11013', f"1Q{str(yr)[2:]}"))
        tasks.append((yr, '11012', f"2Q{str(yr)[2:]}"))
        tasks.append((yr, '11014', f"3Q{str(yr)[2:]}"))
        tasks.append((yr, '11011', f"4Q{str(yr)[2:]}"))
        
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        future_to_task = {
            executor.submit(get_cached_finstate_all, api_key, corp_code, yr, rcode): (yr, rcode, label)
            for yr, rcode, label in tasks
        }
        
        for future in concurrent.futures.as_completed(future_to_task):
            yr, rcode, label = future_to_task[future]
            try:
                df = future.result()
                results[label] = {
                    'year': yr,
                    'report_code': rcode,
                    'df': df
                }
            except Exception:
                results[label] = {
                    'year': yr,
                    'report_code': rcode,
                    'df': pd.DataFrame()
                }
    return results

# 8. 재무 계정 추출 명세 정의 및 계산 로직 구성
class MetricConfig:
    def __init__(self, key, label, group, sj_divs=None, xbrl_ids=None, names=None, sum_all=False, unit="원", is_ratio=False, is_calculated=False, calc_fn=None):
        self.key = key
        self.label = label
        self.group = group
        self.sj_divs = sj_divs
        self.xbrl_ids = xbrl_ids
        self.names = names
        self.sum_all = sum_all
        self.unit = unit
        self.is_ratio = is_ratio
        self.is_calculated = is_calculated
        self.calc_fn = calc_fn

METRICS = [
    MetricConfig(
        key='revenue',
        label='매출액',
        group='profitability',
        sj_divs=['IS', 'CIS'],
        xbrl_ids=['ifrs-full_Revenue', 'ifrs-full_RevenueFromContractsWithCustomers', 'dart_Revenue'],
        names=['매출액', '수익', '영업수익', '매출']
    ),
    MetricConfig(
        key='gross_profit',
        label='매출총이익',
        group='profitability',
        sj_divs=['IS', 'CIS'],
        xbrl_ids=['ifrs-full_GrossProfit', 'dart_GrossProfit'],
        names=['매출총이익', '매출총손실']
    ),
    MetricConfig(
        key='operating_income',
        label='영업이익',
        group='profitability',
        sj_divs=['IS', 'CIS'],
        xbrl_ids=['dart_OperatingIncomeLoss', 'ifrs-full_OperatingProfitLoss'],
        names=['영업이익', '영업이익(손실)']
    ),
    MetricConfig(
        key='depreciation',
        label='감가상각비',
        group='profitability',
        sj_divs=['CF'],
        xbrl_ids=['dart_AdjustmentsForDepreciationExpense', 'ifrs-full_AdjustmentsForDepreciationAndAmortisationExpense', 'ifrs-full_DepreciationAndAmortisationExpense'],
        names=['감가상각비', '감가상각', '유형자산감가상각']
    ),
    MetricConfig(
        key='amortization',
        label='무형자산상각비',
        group='profitability',
        sj_divs=['CF'],
        xbrl_ids=['dart_AdjustmentsForAmortisationExpense'],
        names=['무형자산상각비', '무형자산상각', '개발비상각']
    ),
    MetricConfig(
        key='ebitda',
        label='EBITDA',
        group='profitability',
        unit='원',
        is_ratio=False,
        is_calculated=True,
        calc_fn=lambda d: d.get('operating_income', 0.0) + d.get('depreciation', 0.0) + d.get('amortization', 0.0)
    ),
    MetricConfig(
        key='net_income',
        label='당기순이익',
        group='profitability',
        sj_divs=['IS', 'CIS'],
        xbrl_ids=['ifrs-full_ProfitLoss', 'ifrs-full_ProfitLossAttributableToOwnersOfParent', 'dart_NetIncome'],
        names=['당기순이익', '당기순이익(손실)', '분기순이익', '반기순이익']
    ),
    
    MetricConfig(
        key='total_assets',
        label='총 자산',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=['ifrs-full_Assets'],
        names=['자산총계', '자산총합', '자산']
    ),
    MetricConfig(
        key='total_liabilities',
        label='부채',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=['ifrs-full_Liabilities'],
        names=['부채총계', '부채총합', '부채']
    ),
    MetricConfig(
        key='total_equity',
        label='자본',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=['ifrs-full_Equity', 'ifrs-full_EquityAttributableToOwnersOfParent'],
        names=['자본총계', '자본총합', '자본']
    ),
    MetricConfig(
        key='cash',
        label='현금성 자산',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=['ifrs-full_CashAndCashEquivalents', 'dart_CashAndCashEquivalents'],
        names=['현금및현금성자산', '현금성자산', '현금및현금당등액']
    ),
    MetricConfig(
        key='total_debt',
        label='총 차입금',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=[
            'dart_ShortTermBorrowings', 'ifrs-full_ShortTermBorrowings',
            'dart_LongTermBorrowings', 'ifrs-full_LongTermBorrowings', 'ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued',
            'dart_CurrentPortionOfLongTermBorrowings', 'ifrs-full_CurrentPortionOfLongtermBorrowings',
            'dart_BondsIssued', 'ifrs-full_BondsIssued', 'ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived'
        ],
        names=['단기차입금', '장기차입금', '유동성장기부채', '유동성장기차입금', '사채', '유동성사채'],
        sum_all=True
    ),
    MetricConfig(
        key='inventories',
        label='재고자산',
        group='stability',
        sj_divs=['BS'],
        xbrl_ids=['ifrs-full_Inventories', 'ifrs-full_CurrentInventories', 'dart_ShortTermInventories'],
        names=['재고자산', '재고']
    ),
    
    MetricConfig(
        key='gross_margin',
        label='매출총이익률',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['gross_profit'] / d['revenue'] * 100) if d.get('revenue', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='operating_margin',
        label='영업이익률',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['operating_income'] / d['revenue'] * 100) if d.get('revenue', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='net_margin',
        label='당기순이익률',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['net_income'] / d['revenue'] * 100) if d.get('revenue', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='debt_to_equity',
        label='부채비율',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['total_liabilities'] / d['total_equity'] * 100) if d.get('total_equity', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='debt_to_asset',
        label='차입금의존도',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['total_debt'] / d['total_assets'] * 100) if d.get('total_assets', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='roe',
        label='자기자본이익률 (ROE)',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['net_income'] / d['total_equity'] * 100) if d.get('total_equity', 0.0) != 0.0 else 0.0
    ),
    MetricConfig(
        key='roa',
        label='총자산이익률 (ROA)',
        group='ratios',
        unit='%',
        is_ratio=True,
        is_calculated=True,
        calc_fn=lambda d: (d['net_income'] / d['total_assets'] * 100) if d.get('total_assets', 0.0) != 0.0 else 0.0
    )
]

# 9. 유틸리티 정제 함수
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

# 10. 단일 보고서 내 계정 추출 유틸리티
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

# 11. 누적 데이터 차감 및 시계열 처리 엔진
def process_data_series(results, start_year, end_year):
    labels = []
    for yr in range(start_year, end_year + 1):
        for q in ['1Q', '2Q', '3Q', '4Q']:
            label = f"{q}{str(yr)[2:]}"
            labels.append(label)
            
    extracted_raw = {}
    for label in labels:
        q_label = label[:2]
        yr_label = 2000 + int(label[2:])
        rcode = {'1Q': '11013', '2Q': '11012', '3Q': '11014', '4Q': '11011'}[q_label]
        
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

# 12. TTM (연환산) 시계열 변환 엔진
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

# 13. 연도별 (Annual) 시계열 변환 엔진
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

# 13-1. 역사적 주가 매칭 및 밸류에이션(PER/PBR) 연산 엔진
def calculate_historical_valuation(quarterly_series, ttm_series, q_labels, df_prices, shares):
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
                
        net_income_ttm = 0.0
        if label in ttm_series:
            net_income_ttm = ttm_series[label].get('net_income', 0.0)
        else:
            q_val = quarterly_series[label].get('net_income', 0.0)
            if q == '1Q':
                net_income_ttm = q_val * 4
            elif q == '2Q':
                prev_1q = f"1Q{str(yr)[2:]}"
                prev_val = quarterly_series.get(prev_1q, {}).get('net_income', 0.0)
                net_income_ttm = (q_val + prev_val) * 2
            else:
                prev_1q = f"1Q{str(yr)[2:]}"
                prev_2q = f"2Q{str(yr)[2:]}"
                val1 = quarterly_series.get(prev_1q, {}).get('net_income', 0.0)
                val2 = quarterly_series.get(prev_2q, {}).get('net_income', 0.0)
                net_income_ttm = (q_val + val1 + val2) * (4.0 / 3.0)
                
        equity = quarterly_series[label].get('total_equity', 0.0)
        
        eps = (net_income_ttm / shares) if shares > 0 else 0.0
        bps = (equity / shares) if shares > 0 else 0.0
        
        per = (price / eps) if eps > 0 else 0.0
        pbr = (price / bps) if bps > 0 else 0.0
        
        valuation_records.append({
            'label': label,
            'date': q_end_date,
            'price': price,
            'net_income_ttm': net_income_ttm,
            'equity': equity,
            'eps': eps,
            'bps': bps,
            'per': per,
            'pbr': pbr
        })
        
    return valuation_records

# 14. 동적 Plotly 이중 축 차트 생성 엔진
def create_financial_chart(series_data, labels, selected_metric_keys, scale_factor, scale_name):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    colors = {
        'revenue': '#1d4ed8',
        'gross_profit': '#059669',
        'operating_income': '#dc2626',
        'depreciation': '#6b7280',
        'amortization': '#9ca3af',
        'ebitda': '#6366f1',
        'net_income': '#7c3aed',
        
        'total_assets': '#2563eb',
        'total_liabilities': '#4b5563',
        'total_equity': '#047857',
        'cash': '#0891b2',
        'total_debt': '#e11d48',
        'inventories': '#d97706',
        
        'gross_margin': '#059669',
        'operating_margin': '#d97706',
        'net_margin': '#db2777',
        'debt_to_equity': '#dc2626',
        'debt_to_asset': '#e11d48',
        'roe': '#7c3aed',
        'roa': '#0891b2'
    }
    
    for key in selected_metric_keys:
        m = next((item for item in METRICS if item.key == key), None)
        if not m or m.is_ratio:
            continue
            
        y_data = [series_data.get(label, {}).get(key, 0.0) for label in labels]
        scaled_y_data = [v / scale_factor for v in y_data]
        
        fig.add_trace(
            go.Bar(
                x=labels,
                y=scaled_y_data,
                name=m.label,
                marker_color=colors.get(key, '#3b82f6'),
                text=[f"{v:,.0f}" if v != 0.0 else "" for v in scaled_y_data],
                textposition="outside",
                textfont=dict(color='#0f172a', size=9),
                hovertemplate="%{x}<br>%{customdata}: <b>%{y:,.1f} " + scale_name + "</b><extra></extra>",
                customdata=[m.label] * len(labels)
            ),
            secondary_y=False
        )
        
    for key in selected_metric_keys:
        m = next((item for item in METRICS if item.key == key), None)
        if not m or not m.is_ratio:
            continue
            
        y_data = [series_data.get(label, {}).get(key, 0.0) for label in labels]
        
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=y_data,
                name=m.label,
                mode='lines+markers+text',
                text=[f"{v:.1f}%" if v != 0.0 else "" for v in y_data],
                textposition="top center",
                line=dict(color=colors.get(key, '#d97706'), width=3),
                marker=dict(size=8, symbol='circle'),
                textfont=dict(color='#0f172a', size=10),
                hovertemplate="%{x}<br>%{customdata}: <b>%{y:.1f}%</b><extra></extra>",
                customdata=[m.label] * len(labels)
            ),
            secondary_y=True
        )
        
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="'Outfit', 'Noto Sans KR', sans-serif", color='#1e293b'),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="right",
            x=1,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='#e2e8f0',
            borderwidth=1
        ),
        margin=dict(l=20, r=20, t=60, b=20),
        hovermode="x unified",
        bargap=0.25,
        bargroupgap=0.03
    )
    
    fig.update_xaxes(
        showgrid=False,
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b')
    )
    
    fig.update_yaxes(
        title_text=f"금액 ({scale_name})",
        secondary_y=False,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1'
    )
    
    fig.update_yaxes(
        title_text="비율 (%)",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=11, color='#64748b'),
        zeroline=False
    )
    
    return fig

# 14-1. 복합 시각화 차트 생성 엔진
def create_valuation_chart(df_prices, valuation_records):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    # 1. 일별 종가선 추가
    fig.add_trace(
        go.Scatter(
            x=df_prices.index,
            y=df_prices['Close'],
            name="일별 종가 (주가)",
            line=dict(color='#2563eb', width=2),
            hovertemplate="%{x}<br>종가: <b>%{y:,.0f} 원</b><extra></extra>"
        ),
        secondary_y=False
    )
    
    q_dates = [r['date'] for r in valuation_records]
    q_pers = [r['per'] for r in valuation_records]
    q_pbrs = [r['pbr'] for r in valuation_records]
    
    bar_width_ms = 20 * 24 * 60 * 60 * 1000
    
    # 2. 분기별 PER 막대 추가
    fig.add_trace(
        go.Bar(
            x=q_dates,
            y=q_pers,
            name="분기별 PER (배)",
            marker_color='#fbbf24',
            width=bar_width_ms,
            text=[f"{v:.1f}배" if v > 0 else "" for v in q_pers],
            textposition="outside",
            textfont=dict(color='#0f172a', size=9),
            hovertemplate="%{x}<br>PER: <b>%{y:.2f} 배</b><extra></extra>"
        ),
        secondary_y=True
    )
    
    # 3. 분기별 PBR 막대 추가
    fig.add_trace(
        go.Bar(
            x=q_dates,
            y=q_pbrs,
            name="분기별 PBR (배)",
            marker_color='#10b981',
            width=bar_width_ms,
            text=[f"{v:.1f}배" if v > 0 else "" for v in q_pbrs],
            textposition="outside",
            textfont=dict(color='#0f172a', size=9),
            hovertemplate="%{x}<br>PBR: <b>%{y:.2f} 배</b><extra></extra>"
        ),
        secondary_y=True
    )
    
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="'Outfit', 'Noto Sans KR', sans-serif", color='#1e293b'),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="right",
            x=1,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='#e2e8f0',
            borderwidth=1
        ),
        margin=dict(l=20, r=20, t=60, b=20),
        hovermode="x unified",
        barmode='group'
    )
    
    fig.update_xaxes(
        showgrid=False,
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b')
    )
    
    fig.update_yaxes(
        title_text="주가 (원)",
        secondary_y=False,
        showgrid=True,
        gridcolor='#f1f5f9',
        linecolor='#cbd5e1',
        tickfont=dict(size=11, color='#64748b'),
        zeroline=True,
        zerolinecolor='#cbd5e1'
    )
    
    fig.update_yaxes(
        title_text="배수 (배)",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=11, color='#64748b'),
        zeroline=False
    )
    
    return fig

# 15. 동적 포맷팅 데이터 테이블 생성 엔진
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

# 16. 기업 목록 데이터 로드
if not DEFAULT_API_KEY:
    st.error("💡 .env 파일에 DART_API_KEY가 올바르게 설정되어 있지 않습니다. 로컬 환경의 .env를 확인해 주세요.")
else:
    with st.spinner("DART 전체 등록 기업 목록을 동기화하는 중..."):
        corp_codes = get_cached_corp_codes(DEFAULT_API_KEY)
        
    if corp_codes is None or corp_codes.empty:
        st.error("⚠️ DART 기업 목록 데이터를 로드할 수 없습니다. API 키 상태를 다시 확인해 주세요.")
    else:
        # 17. 메인 화면 상단 설정 패널
        st.markdown("### ⚙️ 분석 검색 및 범위 설정")
        
        col_search, col_start, col_end, col_unit = st.columns([3, 1, 1, 1])
        
        with col_search:
            search_query = st.text_input(
                "🔍 분석할 기업명을 입력하세요", 
                placeholder="예: 에코마케팅, 삼성전자, 카카오...",
                value=""
            )
            
        with col_start:
            start_year = st.number_input("시작 연도", min_value=2015, max_value=2026, value=2019)
            
        with col_end:
            end_year = st.number_input("종료 연도", min_value=2015, max_value=2026, value=2026)
            
        with col_unit:
            unit_option = st.selectbox(
                "화폐 표시 단위",
                ["억 원", "십억 원", "백만 원", "원"],
                index=0
            )
            
        scale_factor, scale_name = {
            "억 원": (1e8, "억 원"),
            "십억 원": (1e9, "십억 원"),
            "백만 원": (1e6, "백만 원"),
            "원": (1.0, "원")
        }[unit_option]
        


        if start_year > end_year:
            st.error("⚠️ 시작 연도는 종료 연도보다 같거나 작아야 합니다.")
            selected_corp_code = None
        else:
            selected_corp_code = None
            selected_corp_name = ""
            selected_stock_code = ""
            
            if search_query:
                matches = corp_codes[corp_codes['corp_name'].str.contains(search_query, case=False, na=False)]
                matches = matches.copy()
                matches['is_listed'] = matches['stock_code'].apply(lambda x: isinstance(x, str) and len(x.strip()) == 6 and x.strip().isdigit())
                matches = matches.sort_values(by=['is_listed', 'modify_date'], ascending=[False, False])
                
                if not matches.empty:
                    options = []
                    for idx, row in matches.head(15).iterrows():
                        stock = row['stock_code']
                        suffix = f"({stock})" if stock and stock.strip() else "(비상장)"
                        options.append(f"{row['corp_name']} {suffix}")
                        
                    selected_option = st.selectbox("🎯 상세 대상을 최종 선택해 주세요:", options)
                    selected_index = options.index(selected_option)
                    selected_row = matches.iloc[selected_index]
                    
                    selected_corp_code = selected_row['corp_code']
                    selected_corp_name = selected_row['corp_name']
                    selected_stock_code = selected_row['stock_code']
                else:
                    st.warning("⚠️ 입력하신 검색어와 일치하는 기업을 DART 고유 번호 목록에서 찾을 수 없습니다.")

            # 분석 실행 로직
            if selected_corp_code:
                _, btn_col, _ = st.columns([1, 1, 1])
                with btn_col:
                    analyze_button = st.button("📊 실시간 다차원 시계열 분석 시작")
                
                if analyze_button or 'analysis_state' in st.session_state and st.session_state.analysis_state['corp_code'] == selected_corp_code:
                    st.session_state.analysis_state = {
                        'corp_code': selected_corp_code,
                        'corp_name': selected_corp_name,
                        'stock_code': selected_stock_code
                    }
                    
                    # 1. 재무 데이터 병렬 수집
                    with st.spinner(f"DART API로 {selected_corp_name}의 {start_year}년~{end_year}년 분기별 보고서를 실시간 수집 및 파싱 중..."):
                        results_raw = fetch_all_quarters_concurrently(DEFAULT_API_KEY, selected_corp_code, int(start_year), int(end_year))
                        
                    # 개별 분기값 연산
                    quarterly_series, q_labels = process_data_series(results_raw, int(start_year), int(end_year))
                    
                    # TTM 연산
                    ttm_series, ttm_labels = calculate_ttm_series(quarterly_series, q_labels)
                    
                    # 연간 연산
                    annual_series, a_labels = calculate_annual_series(quarterly_series, q_labels)
                    
                    # 2. 주가 데이터 연동
                    df_prices = pd.DataFrame()
                    shares = 0.0
                    
                    is_listed = selected_stock_code and selected_stock_code.strip().isdigit()
                    
                    if is_listed:
                        with st.spinner(f"FinanceDataReader를 통해 {selected_corp_name}의 최근 3개년 주가 정보를 받아오는 중..."):
                            end_date_str = datetime.date.today().strftime('%Y-%m-%d')
                            start_date_str = (datetime.date.today() - datetime.timedelta(days=3*365)).strftime('%Y-%m-%d')
                            try:
                                df_prices = fdr.DataReader(selected_stock_code, start_date_str, end_date_str)
                            except Exception as e:
                                st.error(f"주가 데이터를 가져오는데 실패했습니다: {e}")
                                
                        with st.spinner("DART 공시 보고서에서 발행주식수를 분석하는 중..."):
                            # [버그 픽스] 이론상 최신 분기가 아닌, 데이터가 실제로 존재하는 최신 공시 보고서를 역순 탐색
                            shares = 0.0
                            latest_valid_label = None
                            for label in reversed(q_labels):
                                df_check = results_raw.get(label, {}).get('df', pd.DataFrame())
                                if df_check is not None and not df_check.empty:
                                    latest_valid_label = label
                                    q_name = label[:2]
                                    yr_name = 2000 + int(label[2:])
                                    rcode_name = {'1Q': '11013', '2Q': '11012', '3Q': '11014', '4Q': '11011'}[q_name]
                                    shares = get_cached_shares_outstanding(DEFAULT_API_KEY, selected_corp_code, yr_name, rcode_name)
                                    if shares > 0:
                                        break
                    
                    # 기업 프로필 배너 표시
                    is_listed_str = "KOSPI/KOSDAQ 상장" if is_listed else "비상장"
                    profile_html = f"""
                    <div class="profile-card">
                        <div class="profile-title">{selected_corp_name}</div>
                        <div class="profile-tag">{is_listed_str}</div>
                        <div class="profile-info">DART 고유번호: <strong>{selected_corp_code}</strong></div>
                        {f'<div class="profile-info">종목코드: <strong>{selected_stock_code}</strong></div>' if is_listed else ''}
                        <div class="profile-info">분석 범위: <strong>{start_year}년 ~ {end_year}년</strong></div>
                        {f'<div class="profile-info">발행주식수: <strong>{shares:,.0f} 주</strong></div>' if shares > 0 else ''}
                    </div>
                    """
                    st.markdown(profile_html, unsafe_allow_html=True)
                    
                    # 3. 실시간 투자 지표 PER, PBR 연산 및 metric 배너 노출
                    if is_listed and not df_prices.empty and shares > 0:
                        current_price = float(df_prices.iloc[-1]['Close'])
                        change_won = float(df_prices.iloc[-1]['Close'] - df_prices.iloc[-2]['Close']) if len(df_prices) >= 2 else 0.0
                        change_pct = float(df_prices.iloc[-1]['Change'] * 100) if 'Change' in df_prices.columns and len(df_prices) >= 1 else 0.0
                        
                        # [버그 픽스] 실제 유효한 데이터 분기 기준으로 TTM 당기순이익 및 자본총계 추출
                        latest_net_income_ttm = 0.0
                        latest_equity = 0.0
                        
                        if latest_valid_label:
                            latest_net_income_ttm = ttm_series.get(latest_valid_label, {}).get('net_income', 0.0)
                            if latest_net_income_ttm == 0.0:
                                latest_net_income_ttm = quarterly_series[latest_valid_label].get('net_income', 0.0) * 4
                            latest_equity = quarterly_series[latest_valid_label].get('total_equity', 0.0)
                        
                        curr_eps = latest_net_income_ttm / shares
                        curr_bps = latest_equity / shares
                        
                        curr_per = current_price / curr_eps if curr_eps > 0 else 0.0
                        curr_pbr = current_price / curr_bps if curr_bps > 0 else 0.0
                        
                        st.markdown("### 📈 실시간 투자 가치 및 주가 지표 (Real-time Valuation)")
                        col_price, col_per, col_pbr = st.columns(3)
                        with col_price:
                            st.metric(
                                label="현재 주가", 
                                value=f"{current_price:,.0f} 원", 
                                delta=f"{change_won:+,.0f} 원 ({change_pct:+.2f}%)"
                            )
                        with col_per:
                            if curr_per > 0:
                                st.metric(
                                    label="실시간 PER", 
                                    value=f"{curr_per:.2f} 배", 
                                    help="최근 유효 분기 TTM 당기순이익 대비 현재 주가 수준 배수"
                                )
                            else:
                                st.metric(label="실시간 PER", value="N/A (적자)", help="당기순이익이 적자이거나 누락되어 연산할 수 없습니다.")
                        with col_pbr:
                            if curr_pbr > 0:
                                st.metric(
                                    label="실시간 PBR", 
                                    value=f"{curr_pbr:.2f} 배", 
                                    help="최근 유효 분기 자본총계 대비 현재 주가 수준 배수"
                                )
                            else:
                                st.metric(label="실시간 PBR", value="N/A")
                        st.markdown("---")
                    
                    # 뷰 타입 토글 제어판
                    st.markdown("### 📅 데이터 시계열 뷰 타입 선택")
                    view_type = st.radio(
                        "화면 표시 기준을 선택하세요. 그래프와 아래의 세부 표가 선택한 기준에 맞추어 실시간 동기화되어 재계산됩니다.",
                        ["📅 분기별 (Quarterly)", "🔄 연환산 (TTM - Trailing Twelve Months)", "📆 연도별 (Annual)"],
                        horizontal=True
                    )
                    
                    if "분기별" in view_type:
                        current_series = quarterly_series
                        current_labels = q_labels
                        desc_prefix = "분기별 개별 실적"
                    elif "연환산" in view_type:
                        current_series = ttm_series
                        current_labels = ttm_labels
                        desc_prefix = "최근 12개월 누적 연환산(TTM)"
                    else:
                        current_series = annual_series
                        current_labels = a_labels
                        desc_prefix = "연간 누적 결산 실적"
                        
                    st.markdown("---")
                    
                    # 메인 탭 분할
                    tab_is, tab_bs, tab_val = st.tabs([
                        "💰 손익계산서 및 수익성 지표 (Income Statement & Profitability)",
                        "🛡️ 재무상태표 및 자본 건전성 지표 (Balance Sheet & Stability)",
                        "📈 투자 가치 지표 (Valuation - 신규 추가)"
                    ])
                    
                    # 1) 손익계산서 탭
                    with tab_is:
                        st.markdown(f"### 💰 {desc_prefix} - 이익지표 시계열 분석")
                        
                        all_is_metric_labels = {
                            'revenue': '매출액 (영업수익)',
                            'gross_profit': '매출총이익',
                            'operating_income': '영업이익',
                            'depreciation': '감가상각비',
                            'amortization': '무형자산상각비',
                            'ebitda': 'EBITDA (신규 추가)',
                            'net_income': '당기순이익',
                            'gross_margin': '매출총이익률 (GPM)',
                            'operating_margin': '영업이익률 (OPM)',
                            'net_margin': '당기순이익률 (NPM)'
                        }
                        
                        default_is_selections = ['revenue', 'operating_income', 'ebitda', 'operating_margin']
                        
                        st.markdown("##### 🔍 그래프에 표시할 지표 선택")
                        selected_is_keys = st.multiselect(
                            "보고 싶은 재무 항목을 선택하면 그래프에 추가/제거됩니다. (Plotly 우측 범례를 직접 클릭하여 토글할 수도 있습니다)",
                            options=list(all_is_metric_labels.keys()),
                            default=default_is_selections,
                            format_func=lambda x: all_is_metric_labels[x],
                            key="multiselect_is"
                        )
                        
                        if not selected_is_keys:
                            st.warning("⚠️ 최소 하나 이상의 지표를 선택해야 그래프가 표시됩니다.")
                        else:
                            fig_is = create_financial_chart(current_series, current_labels, selected_is_keys, scale_factor, scale_name)
                            st.plotly_chart(fig_is, width='stretch')
                            
                        st.markdown(f"##### 📋 {desc_prefix} - 세부 계정과목 그리드 데이터 표")
                        df_is_display = generate_display_table(current_series, current_labels, scale_factor, scale_name)
                        df_is_display = df_is_display[df_is_display['구분'] == '이익지표'].drop(columns=['구분'])
                        st.dataframe(df_is_display, width='stretch', hide_index=True)
                        
                    # 2) 재무상태표 탭
                    with tab_bs:
                        st.markdown(f"### 🛡️ {desc_prefix} - 자산 부채 구성 및 안정성 분석")
                        
                        all_bs_metric_labels = {
                            'total_assets': '총 자산',
                            'total_liabilities': '부채총계',
                            'total_equity': '자본총계',
                            'total_debt': '총 차입금',
                            'cash': '현금성 자산',
                            'inventories': '재고자산 (신규 추가)',
                            'debt_to_equity': '부채비율 (%, 신규 추가)',
                            'debt_to_asset': '차입금의존도 (%)',
                            'roe': '자기자본이익률 (ROE, %, 신규 추가)',
                            'roa': '총자산이익률 (ROA)'
                        }
                        
                        default_bs_selections = ['total_assets', 'total_liabilities', 'total_equity', 'total_debt', 'inventories', 'debt_to_equity', 'roe']
                        
                        st.markdown("##### 🔍 그래프에 표시할 지표 선택")
                        selected_bs_keys = st.multiselect(
                            "보고 싶은 재무 항목을 선택하면 그래프에 추가/제거됩니다. (Plotly 우측 범례를 직접 클릭하여 토글할 수도 있습니다)",
                            options=list(all_bs_metric_labels.keys()),
                            default=default_bs_selections,
                            format_func=lambda x: all_bs_metric_labels[x],
                            key="multiselect_bs"
                        )
                        
                        if not selected_bs_keys:
                            st.warning("⚠️ 최소 하나 이상의 지표를 선택해야 그래프가 표시됩니다.")
                        else:
                            fig_bs = create_financial_chart(current_series, current_labels, selected_bs_keys, scale_factor, scale_name)
                            st.plotly_chart(fig_bs, width='stretch')
                            
                        st.markdown(f"##### 📋 {desc_prefix} - 세부 계정과목 그리드 데이터 표")
                        df_bs_display = generate_display_table(current_series, current_labels, scale_factor, scale_name)
                        df_bs_display = df_bs_display[df_bs_display['구분'] == '재무상태표'].drop(columns=['구분'])
                        st.dataframe(df_bs_display, width='stretch', hide_index=True)
                        
                    # 3) 투자 가치 지표 탭
                    with tab_val:
                        if not is_listed:
                            st.info("💡 비상장 기업은 주식 시장 가격이 없으므로 투자 가치 지표 분석을 제공할 수 없습니다.")
                        elif df_prices.empty or shares <= 0:
                            st.warning("⚠️ 주가 데이터 또는 발행주식수 정보를 가져올 수 없어 투자 가치 지표를 산출할 수 없습니다.")
                        else:
                            st.markdown("### 📈 주가 및 밸류에이션(PER/PBR) 복합 시각화 차트")
                            st.caption(
                                "이 차트는 최근 3개년 동안의 일별 종가 흐름(파란색 선, 좌측 Y축)과 "
                                "동일 기간의 분기별 밸류에이션 지표 PER(노란색 막대, 우측 Y축) 및 PBR(초록색 막대, 우측 Y축)을 연동하여 비교해 줍니다."
                            )
                            
                            # 역사적 분기별 밸류에이션 레코드 연산
                            valuation_records = calculate_historical_valuation(quarterly_series, ttm_series, q_labels, df_prices, shares)
                            
                            # 이중축 Plotly 시각화 차트 생성 및 노출
                            fig_val = create_valuation_chart(df_prices, valuation_records)
                            st.plotly_chart(fig_val, width='stretch')
                            
                            # 세부 매칭 표 노출
                            st.markdown("##### 📋 분기별 주가 및 투자 가치 지표 데이터 표")
                            val_rows = []
                            for r in valuation_records:
                                val_rows.append({
                                    '분기': r['label'],
                                    '분기 기준일': r['date'].strftime('%Y-%m-%d'),
                                    '분기말 주가': f"{r['price']:,.0f} 원" if r['price'] > 0 else "-",
                                    'TTM 당기순이익': f"{r['net_income_ttm']/1e8:,.1f} 억 원" if r['net_income_ttm'] != 0.0 else "-",
                                    '자본총계': f"{r['equity']/1e8:,.1f} 억 원" if r['equity'] != 0.0 else "-",
                                    'TTM EPS': f"{r['eps']:,.1f} 원" if r['eps'] > 0 else "-",
                                    'BPS': f"{r['bps']:,.1f} 원" if r['bps'] > 0 else "-",
                                    'PER (배)': f"{r['per']:.2f} 배" if r['per'] > 0 else "-",
                                    'PBR (배)': f"{r['pbr']:.2f} 배" if r['pbr'] > 0 else "-"
                                })
                            df_val = pd.DataFrame(val_rows)
                            st.dataframe(df_val, width='stretch', hide_index=True)
                    
                    # 4) 전체 통합 그리드 뷰
                    st.markdown("---")
                    with st.expander("🔍 전체 통합 재무제표 그리드 표 열기 (전체 요약)"):
                        df_all_display = generate_display_table(current_series, current_labels, scale_factor, scale_name)
                        st.dataframe(df_all_display, width='stretch', hide_index=True)
