"""QuantVision 대시보드 공통 설정: 경로·기간 상수·메트릭 명세·피어 프리셋."""

import datetime
import os

APP_TITLE = "QuantVision 지능형 다차원 재무 대시보드"

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "finance_cache.db")

# 연도 범위 (사이드바/상단 설정에서 datetime.now().year 기준으로 동적 계산)
MIN_YEAR = 2015
DEFAULT_YEAR_SPAN = 5

# 주가 조회 기간(기존 3개년 유지)
PRICE_LOOKBACK_DAYS = 3 * 365

# DART 보고서 코드 (1분기 11013, 반기 11012, 3분기 11014, 사업보고서 11011)
REPORT_CODES = {"1Q": "11013", "2Q": "11012", "3Q": "11014", "4Q": "11011"}
QUARTER_ORDER = ("1Q", "2Q", "3Q", "4Q")

# SQLite 영구 캐시 정책
CORP_CODES_TTL_HOURS = 24      # DART 기업 목록 재조회 주기
EMPTY_RESULT_TTL_HOURS = 24    # 미공시(빈 결과) 캐시를 다시 확인하는 주기

# Gemini 요약 기본 설정
# 2026-12-27 실호출 확인: gemini-2.5-flash는 신규 API 키에 404(더 이상 제공 안 함,
# gemini-3.5-flash-lite 권장)로 응답해 기본값을 권장 모델로 바꿨다. GEMINI_MODEL로 오버라이드 가능.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = ("gemini-3.5-flash", "gemini-2.5-flash")


def get_current_year(now=None):
    """datetime.now().year 기반 현재 연도 (테스트에서 now 주입 가능)."""
    if isinstance(now, int):
        return now
    return (now or datetime.datetime.now()).year


def default_year_range(now=None):
    """기본 시작·종료 연도: (현재 연도 - 5, 현재 연도)."""
    current_year = get_current_year(now)
    return max(MIN_YEAR, current_year - DEFAULT_YEAR_SPAN), current_year


def report_code_for(q_label):
    """'1Q' 같은 분기 라벨 → DART reprt_code."""
    return REPORT_CODES[q_label[:2]]


# 다중 종목 피어 비교 프리셋 (종목코드 기준으로 corp_code를 해석하므로 코드 오기 위험을 줄임)
PEER_PRESETS = {
    "반도체": [
        {"name": "삼성전자", "stock_code": "005930"},
        {"name": "SK하이닉스", "stock_code": "000660"},
        {"name": "삼성전기", "stock_code": "009150"},
        {"name": "DB하이텍", "stock_code": "000990"},
    ],
    "2차전지": [
        {"name": "LG에너지솔루션", "stock_code": "373220"},
        {"name": "삼성SDI", "stock_code": "006400"},
        {"name": "포스코퓨처엠", "stock_code": "003670"},
        {"name": "에코프로비엠", "stock_code": "247540"},
    ],
    "인터넷·플랫폼": [
        {"name": "NAVER", "stock_code": "035420"},
        {"name": "카카오", "stock_code": "035720"},
    ],
    "자동차": [
        {"name": "현대차", "stock_code": "005380"},
        {"name": "기아", "stock_code": "000270"},
        {"name": "현대모비스", "stock_code": "012330"},
    ],
    "은행": [
        {"name": "KB금융", "stock_code": "105560"},
        {"name": "신한지주", "stock_code": "055550"},
        {"name": "하나금융지주", "stock_code": "086790"},
        {"name": "우리금융지주", "stock_code": "316140"},
    ],
}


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

