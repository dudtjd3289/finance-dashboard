"""QuantVision 지능형 다차원 재무 대시보드 — Streamlit UI 오케스트레이션.

역할별 모듈:
- config.py       : 메트릭 명세·기본 설정·기간/피어 프리셋
- dart_client.py  : OpenDartReader / FinanceDataReader 수집 + SQLite 캐시 정책
- db.py           : SQLite 영구 캐시 계층 (data/finance_cache.db)
- calculator.py   : XBRL/계정명 추출, 누적→분기 역산, TTM·연간, Historical 밸류에이션
- charts.py       : Plotly 차트 함수
- ai_summary.py   : Gemini API 재무·공시 인사이트 요약 헬퍼
- app.py          : 화면 구성 (이 파일)
"""

import datetime
import hashlib
import html
import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import ai_summary
import calculator
import charts
import config
import dart_client
import db

# 1. .env 파일 자동 로드 및 DART API 키 확인
load_dotenv()
DEFAULT_API_KEY = (os.getenv("DART_API_KEY") or "").strip()

# 2. 웹 페이지 브라우저 탭 상단 설정
st.set_page_config(page_title=config.APP_TITLE, layout="wide")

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


# ---------------------------------------------------------------------------
# 4-1. 기업 데이터 스냅샷 로더 (메인 분석 · 피어 비교 공용)
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False, ttl=3600)
def load_corp_codes(api_key):
    """DART 기업 목록. SQLite meta 캐시(+ Streamlit 메모리 캐시 1시간)를 사용한다."""
    return dart_client.get_corp_codes(api_key)


def load_company_dataset(api_key, corp_code, corp_name, stock_code, start_year, end_year, refresh=False):
    """한 종목의 분기 재무 · 주가 · 주식수 · 밸류에이션을 모아 dict로 반환한다."""
    start_year = int(start_year)
    end_year = int(end_year)
    stock_code = str(stock_code or "").strip()
    is_listed = len(stock_code) == 6 and stock_code.isdigit()

    snapshot = {
        "corp_code": str(corp_code),
        "corp_name": corp_name,
        "stock_code": stock_code,
        "start_year": start_year,
        "end_year": end_year,
        "is_listed": is_listed,
        "results_raw": {},
        "quarterly_series": {},
        "q_labels": [],
        "ttm_series": {},
        "ttm_labels": [],
        "annual_series": {},
        "a_labels": [],
        "df_prices": pd.DataFrame(),
        "shares": 0.0,
        "latest_valid_label": None,
        "valuation_records": [],
        "fetch_errors": [],
        "price_error": None,
    }

    results_raw = dart_client.fetch_all_quarters_concurrently(
        api_key, str(corp_code), start_year, end_year, refresh=refresh
    )
    snapshot["results_raw"] = results_raw
    snapshot["fetch_errors"] = sorted({
        f"{label}: {info['error']}"
        for label, info in results_raw.items()
        if info.get("error")
    })

    # 분기 역산 (미공시 분기는 calculator가 자동 트림)
    quarterly_series, q_labels = calculator.process_data_series(results_raw, start_year, end_year)
    snapshot["quarterly_series"] = quarterly_series
    snapshot["q_labels"] = q_labels
    if not q_labels:
        return snapshot

    latest_valid_label = q_labels[-1]
    snapshot["latest_valid_label"] = latest_valid_label

    ttm_series, ttm_labels = calculator.calculate_ttm_series(quarterly_series, q_labels)
    annual_series, a_labels = calculator.calculate_annual_series(quarterly_series, q_labels)
    snapshot["ttm_series"] = ttm_series
    snapshot["ttm_labels"] = ttm_labels
    snapshot["annual_series"] = annual_series
    snapshot["a_labels"] = a_labels

    if is_listed:
        # [기존 로직 유지] 데이터가 실제로 존재하는 최신 공시 보고서부터 역순 탐색해 발행주식수 조회
        shares = 0.0
        for label in reversed(q_labels):
            df_check = results_raw.get(label, {}).get("df", pd.DataFrame())
            if df_check is not None and not df_check.empty:
                q_name = label[:2]
                yr_name = 2000 + int(label[2:])
                rcode_name = config.REPORT_CODES[q_name]
                shares = dart_client.get_shares_outstanding(
                    api_key, str(corp_code), yr_name, rcode_name, refresh=refresh
                )
                if shares > 0:
                    break
        snapshot["shares"] = shares

        # 일별 주가 (최근 3개년, 기존 로직 유지)
        today = datetime.date.today()
        end_date_str = today.strftime("%Y-%m-%d")
        start_date_str = (today - datetime.timedelta(days=config.PRICE_LOOKBACK_DAYS)).strftime("%Y-%m-%d")
        try:
            df_prices = dart_client.get_prices(stock_code, start_date_str, end_date_str, refresh=refresh)
        except Exception as e:
            df_prices = pd.DataFrame()
            snapshot["price_error"] = f"{type(e).__name__}: {e}"
        snapshot["df_prices"] = df_prices

        if not df_prices.empty and shares > 0:
            snapshot["valuation_records"] = calculator.calculate_historical_valuation(
                quarterly_series, ttm_series, q_labels, df_prices, shares
            )

    return snapshot


def _resolve_corp_by_item(corp_codes, item):
    """프리셋 항목{name, stock_code} → {name, stock_code, corp_code} (종목코드 우선, 이름 보조)."""
    stock_code = str(item.get("stock_code") or "").strip()
    if stock_code and "stock_code" in corp_codes.columns:
        sub = corp_codes[corp_codes["stock_code"].astype(str).str.strip() == stock_code]
        if not sub.empty:
            row = sub.iloc[0]
            return {
                "name": str(row.get("corp_name") or item.get("name") or ""),
                "stock_code": stock_code,
                "corp_code": str(row.get("corp_code") or "").strip(),
            }
    if "corp_name" in corp_codes.columns:
        sub = corp_codes[corp_codes["corp_name"] == item.get("name")]
        if not sub.empty:
            row = sub.iloc[0]
            sc = row.get("stock_code")
            return {
                "name": str(row.get("corp_name") or item.get("name") or ""),
                "stock_code": sc.strip() if isinstance(sc, str) else "",
                "corp_code": str(row.get("corp_code") or "").strip(),
            }
    return None


# ---------------------------------------------------------------------------
# 4-2. 피어 비교 탭
# ---------------------------------------------------------------------------

def render_peer_tab(corp_codes, main_end_year, refresh_flag):
    st.markdown("### 🧩 다중 종목 피어(Peer) 비교")
    st.caption(
        "프리셋 또는 직접 검색한 종목들의 최신 TTM 지표를 한 표와 산점도로 비교합니다. "
        "과거 분기는 SQLite 캐시에서 즉시 읽고, 당해 연도 최신 분기는 상단의 "
        "‘🔄 당해 연도 최신 공시 재조회’ 버튼을 눌렀을 때만 다시 조회합니다."
    )

    preset_names = list(config.PEER_PRESETS.keys())
    col_preset, col_pick = st.columns([1, 2])
    with col_preset:
        preset_name = st.selectbox("📚 프리셋 선택", preset_names + ["직접 선택"], index=0, key="peer_preset")

    preset_items = config.PEER_PRESETS.get(preset_name, [])
    with col_pick:
        if preset_items:
            preset_labels = [item["name"] for item in preset_items]
            preset_selected = st.multiselect(
                "프리셋 종목 (필요 없는 종목은 빼세요)",
                preset_labels,
                default=preset_labels,
                key=f"peer_preset_sel_{preset_name}",
            )
        else:
            preset_selected = []
            st.info("아래 검색창에서 상장 종목을 찾아 추가하세요.")

    extra_query = st.text_input(
        "🔎 다른 상장 종목 추가 검색",
        placeholder="예: LG화학, 현대해상, 셀트리온...",
        key="peer_extra_query",
    )
    extra_items = []
    if extra_query:
        matches = corp_codes[corp_codes["corp_name"].str.contains(extra_query, case=False, na=False, regex=False)].copy()
        matches["stock_code_str"] = matches["stock_code"].apply(
            lambda x: str(x).strip() if isinstance(x, str) else ""
        )
        matches = matches[matches["stock_code_str"].apply(lambda x: len(x) == 6 and x.isdigit())]
        if matches.empty:
            st.warning("⚠️ 검색어와 일치하는 상장 종목을 찾지 못했습니다.")
        else:
            options = []
            option_map = {}
            for _, row in matches.head(15).iterrows():
                sc = str(row["stock_code"]).strip()
                label = f"{row['corp_name']} ({sc})"
                options.append(label)
                option_map[label] = {
                    "name": str(row["corp_name"]),
                    "stock_code": sc,
                    "corp_code": str(row["corp_code"]).strip(),
                }
            picked = st.multiselect("검색 결과에서 추가할 종목", options, key="peer_extra_sel")
            extra_items = [option_map[o] for o in picked]

    peers = []
    seen = set()
    unresolved = []
    for name in preset_selected:
        item = next((p for p in preset_items if p["name"] == name), None)
        if not item:
            continue
        resolved = _resolve_corp_by_item(corp_codes, item)
        if resolved and resolved["corp_code"] and resolved["corp_code"] not in seen:
            peers.append(resolved)
            seen.add(resolved["corp_code"])
        elif resolved is None:
            unresolved.append(name)
    for item in extra_items:
        if item["corp_code"] not in seen:
            peers.append(item)
            seen.add(item["corp_code"])
    if unresolved:
        st.warning("⚠️ DART 기업 목록에서 찾지 못한 종목: " + ", ".join(unresolved))

    peer_start_year = max(config.MIN_YEAR, int(main_end_year) - config.DEFAULT_YEAR_SPAN)
    peer_end_year = int(main_end_year)
    st.caption(f"📅 조회 기간: {peer_start_year}년 ~ {peer_end_year}년 · 비교 종목 {len(peers)}개 (최신 TTM 기준)")

    run_clicked = st.button("🚀 선택 종목 피어 비교 실행", key="peer_run")

    if not peers:
        st.info("비교할 종목을 하나 이상 선택해 주세요.")
        return

    sig = (tuple((p["corp_code"], p["name"], p["stock_code"]) for p in peers), peer_start_year, peer_end_year)
    cache = st.session_state.setdefault("peer_results", {})

    if run_clicked or (refresh_flag and sig in cache):
        rows_raw = []
        failed = []
        total = len(peers)
        progress = st.progress(0.0, text="피어 데이터를 수집하는 중...")
        for i, p in enumerate(peers):
            progress.progress(i / total, text=f"📥 {p['name']} 데이터 수집 중... ({i + 1}/{total})")
            try:
                snap = load_company_dataset(
                    DEFAULT_API_KEY, p["corp_code"], p["name"], p["stock_code"],
                    peer_start_year, peer_end_year, refresh=refresh_flag,
                )
                if not snap["q_labels"]:
                    reason = "공시된 분기 재무 데이터 없음"
                    if snap.get("fetch_errors"):
                        reason += f" ({snap['fetch_errors'][0]})"
                    failed.append((p["name"], reason))
                    continue
                if not snap["is_listed"] or snap["df_prices"].empty or snap["shares"] <= 0:
                    if not snap["is_listed"]:
                        reason = "비상장 종목"
                    elif snap.get("price_error"):
                        reason = f"주가 조회 실패 — {snap['price_error']}"
                    else:
                        reason = "주가 또는 발행주식수 정보 없음"
                    failed.append((p["name"], reason))
                    continue

                price = float(snap["df_prices"].iloc[-1]["Close"])
                recent_val = calculator.filter_valuation_records_by_price_window(
                    snap["valuation_records"], snap["df_prices"]
                )
                summary = calculator.summarize_latest_ttm(
                    snap["quarterly_series"], snap["ttm_series"], snap["ttm_labels"],
                    snap["latest_valid_label"], shares=snap["shares"], price=price,
                    valuation_records=recent_val,
                )
                if summary is None:
                    failed.append((p["name"], "TTM 지표 계산 실패"))
                    continue
                summary["종목명"] = p["name"]
                summary["종목코드"] = p["stock_code"]
                summary["corp_code"] = p["corp_code"]
                rows_raw.append(summary)
            except Exception as e:
                failed.append((p["name"], f"{type(e).__name__}: {e}"))
        progress.progress(1.0, text="피어 데이터 수집 완료")
        progress.empty()
        cache[sig] = {"rows": rows_raw, "failed": failed}

    result = cache.get(sig)
    if result is None:
        st.info("프리셋·종목을 확인한 뒤 **‘🚀 선택 종목 피어 비교 실행’** 버튼을 누르면 비교가 시작됩니다.")
        return

    rows_raw = result["rows"]
    failed = result["failed"]
    if failed:
        st.warning(
            "⚠️ 일부 종목은 조회에 실패해 제외했습니다: "
            + " / ".join(f"**{n}** — {r}" for n, r in failed)
        )
    if not rows_raw:
        st.error("표시할 수 있는 피어 데이터가 없습니다. 잠시 후 다시 시도하거나 종목을 바꿔 보세요.")
        return

    df_raw = pd.DataFrame(rows_raw)
    display_rows = []
    for r in rows_raw:
        display_rows.append({
            "종목명": r["종목명"],
            "코드": r["종목코드"],
            "기준분기": r["label"],
            "현재가": f"{r['price']:,.0f}원",
            "시가총액": f"{r['market_cap'] / 1e8:,.0f}억",
            "매출(TTM)": f"{r['revenue_ttm'] / 1e8:,.0f}억",
            "매출성장률(YoY)": f"{r['revenue_growth_yoy']:+.1f}%" if r["revenue_growth_yoy"] is not None else "-",
            "영업이익률": f"{r['operating_margin']:.1f}%",
            "순이익률": f"{r['net_margin']:.1f}%",
            "ROE(TTM)": f"{r['roe']:.1f}%",
            "부채비율": f"{r['debt_ratio']:.1f}%",
            "PER": f"{r['per']:.1f}배" if r["per"] > 0 else "N/A",
            "PBR": f"{r['pbr']:.2f}배" if r["pbr"] > 0 else "N/A",
            "PSR": f"{r['psr']:.2f}배" if r["psr"] > 0 else "N/A",
        })
    st.markdown(f"##### 📋 최신 TTM 기준 피어 비교 표 ({len(rows_raw)}종목)")
    st.dataframe(pd.DataFrame(display_rows), width="stretch", hide_index=True)
    st.caption(
        "PER·PBR·PSR은 적자·자본잠식 등으로 산출 불가 시 N/A로 표시됩니다. "
        "매출성장률은 TTM 매출을 전년 동기 TTM 매출과 비교했습니다."
    )

    st.markdown("##### 📈 산점도 비교")
    scatter_left, scatter_right = st.columns(2)
    df_roe = df_raw[df_raw["pbr"] > 0].copy()
    df_opm = df_raw[df_raw["per"] > 0].copy()
    with scatter_left:
        if df_roe.empty:
            st.info("PBR을 산출할 수 있는 종목이 없어 ROE vs PBR 산점도를 표시할 수 없습니다.")
        else:
            fig_roe = charts.create_peer_scatter(
                df_roe, x_col="roe", y_col="pbr", name_col="종목명", size_col="market_cap",
                x_title="ROE (TTM, %)", y_title="PBR (배)",
                title="ROE vs PBR (버블 크기 = 시가총액)",
            )
            st.plotly_chart(fig_roe, width="stretch")
    with scatter_right:
        if df_opm.empty:
            st.info("PER을 산출할 수 있는 종목이 없어 영업이익률 vs PER 산점도를 표시할 수 없습니다.")
        else:
            fig_opm = charts.create_peer_scatter(
                df_opm, x_col="operating_margin", y_col="per", name_col="종목명", size_col="market_cap",
                x_title="영업이익률 (TTM, %)", y_title="PER (배)",
                title="영업이익률 vs PER (버블 크기 = 시가총액)",
            )
            st.plotly_chart(fig_opm, width="stretch")
    st.caption("※ 산점도에는 해당 배수를 산출할 수 있는 종목만 표시됩니다. 비교는 참고용이며 투자 권유가 아닙니다.")


# ---------------------------------------------------------------------------
# 5. 기업 목록 데이터 로드
# ---------------------------------------------------------------------------

if not DEFAULT_API_KEY:
    st.error("💡 .env 파일에 DART_API_KEY가 올바르게 설정되어 있지 않습니다. 로컬 환경의 .env를 확인해 주세요.")
else:
    try:
        DB_PATH = db.init_db()
    except Exception as e:
        DB_PATH = db.get_db_path()
        st.warning(f"⚠️ SQLite 캐시 초기화에 실패했습니다: {type(e).__name__}: {e}")

    with st.spinner("DART 전체 등록 기업 목록을 동기화하는 중..."):
        corp_codes = load_corp_codes(DEFAULT_API_KEY)

    if corp_codes is None or corp_codes.empty:
        st.error("⚠️ DART 기업 목록 데이터를 로드할 수 없습니다. API 키 상태를 다시 확인해 주세요.")
    else:
        # 17. 메인 화면 상단 설정 패널
        st.markdown("### ⚙️ 분석 검색 및 범위 설정")
        current_year = config.get_current_year()
        default_start, default_end = config.default_year_range()

        col_search, col_start, col_end, col_unit = st.columns([3, 1, 1, 1])

        with col_search:
            search_query = st.text_input(
                "🔍 분석할 기업명을 입력하세요",
                placeholder="예: 에코마케팅, 삼성전자, 카카오...",
                value="",
            )

        with col_start:
            start_year = st.number_input(
                "시작 연도",
                min_value=config.MIN_YEAR,
                max_value=int(current_year),
                value=int(max(config.MIN_YEAR, min(default_start, current_year))),
                step=1,
            )

        with col_end:
            end_year = st.number_input(
                "종료 연도",
                min_value=config.MIN_YEAR,
                max_value=int(current_year),
                value=int(current_year),
                step=1,
            )

        with col_unit:
            unit_option = st.selectbox(
                "화폐 표시 단위",
                ["억 원", "십억 원", "백만 원", "원"],
                index=0,
            )

        scale_factor, scale_name = {
            "억 원": (1e8, "억 원"),
            "십억 원": (1e9, "십억 원"),
            "백만 원": (1e6, "백만 원"),
            "원": (1.0, "원"),
        }[unit_option]

        col_refresh, col_db_info = st.columns([1, 3])
        with col_refresh:
            refresh_flag = st.button(
                "🔄 당해 연도 최신 공시 재조회",
                key="refresh_latest",
                help="당해 연도·전년도 분기만 캐시를 건너뛰고 DART에서 다시 조회합니다. 과거 확정 분기는 항상 캐시를 사용합니다.",
            )
        with col_db_info:
            try:
                rel_db = os.path.relpath(DB_PATH, config.PROJECT_ROOT)
            except ValueError:
                rel_db = DB_PATH
            st.caption(
                f"💾 SQLite 영구 캐시: `{rel_db}` — 과거 확정 분기는 캐시에서 즉시 읽고, "
                "당해 연도·전년도 최신 분기는 위 버튼으로 재조회합니다."
            )

        if start_year > end_year:
            st.error("⚠️ 시작 연도는 종료 연도보다 같거나 작아야 합니다.")
            selected_corp_code = None
        else:
            selected_corp_code = None
            selected_corp_name = ""
            selected_stock_code = ""

            if search_query:
                matches = corp_codes[corp_codes['corp_name'].str.contains(search_query, case=False, na=False, regex=False)].copy()
                matches['is_listed'] = matches['stock_code'].apply(
                    lambda x: isinstance(x, str) and len(x.strip()) == 6 and x.strip().isdigit()
                )
                sort_cols = ['is_listed']
                ascending = [False]
                if 'modify_date' in matches.columns:
                    sort_cols.append('modify_date')
                    ascending.append(False)
                matches = matches.sort_values(by=sort_cols, ascending=ascending)

                if not matches.empty:
                    top_matches = matches.head(15).reset_index(drop=True)
                    options = []
                    for _, row in top_matches.iterrows():
                        stock = row['stock_code']
                        stock_str = stock.strip() if isinstance(stock, str) else ""
                        if stock_str:
                            suffix = f"({stock_str})"
                        else:
                            suffix = f"(비상장 · {str(row['corp_code']).strip()})"
                        options.append(f"{row['corp_name']} {suffix}")

                    selected_index = st.selectbox(
                        "🎯 상세 대상을 최종 선택해 주세요:",
                        options=list(range(len(options))),
                        format_func=lambda i: options[i],
                    )
                    selected_row = top_matches.iloc[selected_index]

                    selected_corp_code = str(selected_row['corp_code']).strip()
                    selected_corp_name = str(selected_row['corp_name'])
                    selected_stock_code = str(selected_row['stock_code']).strip() if isinstance(selected_row['stock_code'], str) else ""
                else:
                    st.warning("⚠️ 입력하신 검색어와 일치하는 기업을 DART 고유 번호 목록에서 찾을 수 없습니다.")

            # 분석 실행 로직
            if selected_corp_code:
                _, btn_col, _ = st.columns([1, 1, 1])
                with btn_col:
                    analyze_button = st.button("📊 실시간 다차원 시계열 분석 시작")

                prev_state = st.session_state.get('analysis_state')
                should_analyze = analyze_button or (
                    isinstance(prev_state, dict) and prev_state.get('corp_code') == selected_corp_code
                )

                if should_analyze:
                    st.session_state.analysis_state = {
                        'corp_code': selected_corp_code,
                        'corp_name': selected_corp_name,
                        'stock_code': selected_stock_code,
                    }

                    # 같은 종목·기간이면 세션에 보관한 스냅샷 재사용 (재조회 버튼 클릭 시 갱신)
                    snap_sig = (selected_corp_code, int(start_year), int(end_year))
                    if (
                        refresh_flag
                        or st.session_state.get('snap_sig') != snap_sig
                        or 'snapshot' not in st.session_state
                    ):
                        with st.spinner(
                            f"DART API로 {selected_corp_name}의 {start_year}년~{end_year}년 분기별 보고서를 수집·파싱 중..."
                        ):
                            snapshot = load_company_dataset(
                                DEFAULT_API_KEY, selected_corp_code, selected_corp_name,
                                selected_stock_code, int(start_year), int(end_year), refresh=refresh_flag,
                            )
                        st.session_state['snapshot'] = snapshot
                        st.session_state['snap_sig'] = snap_sig

                    snapshot = st.session_state['snapshot']
                    corp_code = snapshot['corp_code']
                    corp_name = snapshot['corp_name']
                    stock_code = snapshot['stock_code']
                    is_listed = snapshot['is_listed']
                    quarterly_series = snapshot['quarterly_series']
                    q_labels = snapshot['q_labels']
                    ttm_series = snapshot['ttm_series']
                    ttm_labels = snapshot['ttm_labels']
                    annual_series = snapshot['annual_series']
                    a_labels = snapshot['a_labels']
                    df_prices = snapshot['df_prices']
                    shares = snapshot['shares']
                    latest_valid_label = snapshot['latest_valid_label']
                    valuation_records = snapshot['valuation_records']

                    if snapshot.get('fetch_errors'):
                        with st.expander(f"⚠️ 일부 분기 조회에서 오류가 발생했습니다 ({len(snapshot['fetch_errors'])}건)"):
                            for err in snapshot['fetch_errors'][:20]:
                                st.write(f"- {err}")

                    if not q_labels:
                        st.warning(
                            "⚠️ 선택한 기간에 공시된 재무 데이터가 없습니다. 기간을 넓히거나 "
                            "‘🔄 당해 연도 최신 공시 재조회’를 눌러 다시 시도해 주세요."
                        )
                    else:
                        # 기업 프로필 배너 표시
                        is_listed_str = "KOSPI/KOSDAQ 상장" if is_listed else "비상장"
                        safe_name = html.escape(str(corp_name))
                        safe_code = html.escape(str(corp_code))
                        safe_stock = html.escape(str(stock_code))
                        profile_html = f"""
                        <div class="profile-card">
                            <div class="profile-title">{safe_name}</div>
                            <div class="profile-tag">{is_listed_str}</div>
                            <div class="profile-info">DART 고유번호: <strong>{safe_code}</strong></div>
                            {f'<div class="profile-info">종목코드: <strong>{safe_stock}</strong></div>' if is_listed else ''}
                            <div class="profile-info">분석 범위: <strong>{snapshot['start_year']}년 ~ {snapshot['end_year']}년</strong> · 최신 공시 분기: <strong>{html.escape(str(latest_valid_label))}</strong></div>
                            {f'<div class="profile-info">발행주식수: <strong>{shares:,.0f} 주</strong></div>' if shares > 0 else ''}
                        </div>
                        """
                        st.markdown(profile_html, unsafe_allow_html=True)

                        if is_listed and snapshot.get('price_error'):
                            st.error(f"주가 데이터를 가져오는데 실패했습니다: {snapshot['price_error']}")

                        # 3. 실시간 투자 지표 PER, PBR, PSR 연산 및 metric 배너 노출
                        current_price_val = 0.0
                        if is_listed and not df_prices.empty and shares > 0:
                            current_price = float(df_prices.iloc[-1]['Close'])
                            current_price_val = current_price
                            change_won = (
                                float(df_prices.iloc[-1]['Close'] - df_prices.iloc[-2]['Close'])
                                if len(df_prices) >= 2 else 0.0
                            )
                            change_pct = (
                                float(df_prices.iloc[-1]['Change'] * 100)
                                if 'Change' in df_prices.columns and len(df_prices) >= 1 else 0.0
                            )

                            # [기존 로직 유지] 실제 유효한 데이터 분기 기준으로 TTM 당기순이익 및 자본총계 추출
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

                            latest_revenue_ttm = (
                                calculator.estimate_ttm_flow(quarterly_series, ttm_series, latest_valid_label, 'revenue')
                                if latest_valid_label else 0.0
                            )
                            curr_market_cap = current_price * shares
                            curr_psr = (curr_market_cap / latest_revenue_ttm) if latest_revenue_ttm > 0 else 0.0

                            st.markdown("### 📈 실시간 투자 가치 및 주가 지표 (Real-time Valuation)")
                            col_price, col_per, col_pbr, col_psr = st.columns(4)
                            with col_price:
                                st.metric(
                                    label="현재 주가",
                                    value=f"{current_price:,.0f} 원",
                                    delta=f"{change_won:+,.0f} 원 ({change_pct:+.2f}%)",
                                )
                            with col_per:
                                if curr_per > 0:
                                    st.metric(
                                        label="실시간 PER",
                                        value=f"{curr_per:.2f} 배",
                                        help="최근 유효 분기 TTM 당기순이익 대비 현재 주가 수준 배수",
                                    )
                                else:
                                    st.metric(
                                        label="실시간 PER",
                                        value="N/A (적자)",
                                        help="당기순이익이 적자이거나 누락되어 연산할 수 없습니다.",
                                    )
                            with col_pbr:
                                if curr_pbr > 0:
                                    st.metric(
                                        label="실시간 PBR",
                                        value=f"{curr_pbr:.2f} 배",
                                        help="최근 유효 분기 자본총계 대비 현재 주가 수준 배수",
                                    )
                                else:
                                    st.metric(label="실시간 PBR", value="N/A")
                            with col_psr:
                                if curr_psr > 0:
                                    st.metric(
                                        label="실시간 PSR",
                                        value=f"{curr_psr:.2f} 배",
                                        help="시가총액 ÷ 최근 TTM 매출액",
                                    )
                                else:
                                    st.metric(label="실시간 PSR", value="N/A")
                            st.markdown("---")

                        # 뷰 타입 토글 제어판
                        st.markdown("### 📅 데이터 시계열 뷰 타입 선택")
                        view_type = st.radio(
                            "화면 표시 기준을 선택하세요. 그래프와 아래의 세부 표가 선택한 기준에 맞추어 실시간 동기화되어 재계산됩니다.",
                            ["📅 분기별 (Quarterly)", "🔄 연환산 (TTM - Trailing Twelve Months)", "📆 연도별 (Annual)"],
                            horizontal=True,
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
                        tab_is, tab_bs, tab_val, tab_peer, tab_ai = st.tabs([
                            "💰 손익계산서 및 수익성 지표 (Income Statement & Profitability)",
                            "🛡️ 재무상태표 및 자본 건전성 지표 (Balance Sheet & Stability)",
                            "📈 투자 가치 지표 (Valuation)",
                            "🧩 피어 비교 (Peer Comparison)",
                            "🤖 AI 인사이트 (Gemini)",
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
                                'ebitda': 'EBITDA',
                                'net_income': '당기순이익',
                                'gross_margin': '매출총이익률 (GPM)',
                                'operating_margin': '영업이익률 (OPM)',
                                'net_margin': '당기순이익률 (NPM)',
                            }

                            default_is_selections = ['revenue', 'operating_income', 'ebitda', 'operating_margin']

                            st.markdown("##### 🔍 그래프에 표시할 지표 선택")
                            selected_is_keys = st.multiselect(
                                "보고 싶은 재무 항목을 선택하면 그래프에 추가/제거됩니다. (Plotly 우측 범례를 직접 클릭하여 토글할 수도 있습니다)",
                                options=list(all_is_metric_labels.keys()),
                                default=default_is_selections,
                                format_func=lambda x: all_is_metric_labels[x],
                                key="multiselect_is",
                            )

                            if not selected_is_keys:
                                st.warning("⚠️ 최소 하나 이상의 지표를 선택해야 그래프가 표시됩니다.")
                            else:
                                fig_is = charts.create_financial_chart(
                                    current_series, current_labels, selected_is_keys, scale_factor, scale_name
                                )
                                st.plotly_chart(fig_is, width='stretch')

                            st.markdown(f"##### 📋 {desc_prefix} - 세부 계정과목 그리드 데이터 표")
                            df_is_display = calculator.generate_display_table(
                                current_series, current_labels, scale_factor, scale_name
                            )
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
                                'inventories': '재고자산',
                                'debt_to_equity': '부채비율 (%)',
                                'debt_to_asset': '차입금의존도 (%)',
                                'roe': '자기자본이익률 (ROE, %)',
                                'roa': '총자산이익률 (ROA)',
                            }

                            default_bs_selections = [
                                'total_assets', 'total_liabilities', 'total_equity',
                                'total_debt', 'inventories', 'debt_to_equity', 'roe',
                            ]

                            st.markdown("##### 🔍 그래프에 표시할 지표 선택")
                            selected_bs_keys = st.multiselect(
                                "보고 싶은 재무 항목을 선택하면 그래프에 추가/제거됩니다. (Plotly 우측 범례를 직접 클릭하여 토글할 수도 있습니다)",
                                options=list(all_bs_metric_labels.keys()),
                                default=default_bs_selections,
                                format_func=lambda x: all_bs_metric_labels[x],
                                key="multiselect_bs",
                            )

                            if not selected_bs_keys:
                                st.warning("⚠️ 최소 하나 이상의 지표를 선택해야 그래프가 표시됩니다.")
                            else:
                                fig_bs = charts.create_financial_chart(
                                    current_series, current_labels, selected_bs_keys, scale_factor, scale_name
                                )
                                st.plotly_chart(fig_bs, width='stretch')

                            st.markdown(f"##### 📋 {desc_prefix} - 세부 계정과목 그리드 데이터 표")
                            df_bs_display = calculator.generate_display_table(
                                current_series, current_labels, scale_factor, scale_name
                            )
                            df_bs_display = df_bs_display[df_bs_display['구분'] == '재무상태표'].drop(columns=['구분'])
                            st.dataframe(df_bs_display, width='stretch', hide_index=True)

                        # 3) 투자 가치 지표 탭
                        recent_valuation_records = (
                            calculator.filter_valuation_records_by_price_window(valuation_records, df_prices)
                            if valuation_records else []
                        )
                        with tab_val:
                            if not is_listed:
                                st.info("💡 비상장 기업은 주식 시장 가격이 없으므로 투자 가치 지표 분석을 제공할 수 없습니다.")
                            elif df_prices.empty or shares <= 0:
                                st.warning("⚠️ 주가 데이터 또는 발행주식수 정보를 가져올 수 없어 투자 가치 지표를 산출할 수 없습니다.")
                            elif not valuation_records:
                                st.warning("⚠️ 밸류에이션 지표를 계산할 수 없습니다.")
                            else:
                                st.markdown("### 📈 주가 및 밸류에이션(PER/PBR) 복합 시각화 차트")
                                st.caption(
                                    "이 차트는 최근 3개년 동안의 일별 종가 흐름(파란색 선, 좌측 Y축)과 "
                                    "동일 기간의 분기별 밸류에이션 지표 PER(노란색 막대, 우측 Y축) 및 PBR(초록색 막대, 우측 Y축)을 연동하여 비교해 줍니다."
                                )

                                fig_val = charts.create_valuation_chart(df_prices, valuation_records)
                                st.plotly_chart(fig_val, width='stretch')

                                stats = calculator.calculate_valuation_stats(recent_valuation_records)
                                if any(stats.get(k) for k in ('per', 'pbr', 'psr')):
                                    stat_rows = []
                                    for key, name in (('per', 'PER'), ('pbr', 'PBR'), ('psr', 'PSR')):
                                        s = stats.get(key)
                                        if not s:
                                            continue
                                        stat_rows.append({
                                            '지표': name,
                                            '현재': f"{s['current']:.2f}배" if s['current'] > 0 else '-',
                                            '최소': f"{s['min']:.2f}배",
                                            '중앙값': f"{s['median']:.2f}배",
                                            '평균': f"{s['mean']:.2f}배",
                                            '최대': f"{s['max']:.2f}배",
                                            '현재 위치(백분위)': f"{s['percentile']:.0f}%" if s['percentile'] is not None else '-',
                                            '표본 수': s['n'],
                                        })
                                    st.markdown("##### 📊 역사적 밸류에이션 분포 (최근 3년 분기말 기준)")
                                    st.dataframe(pd.DataFrame(stat_rows), width='stretch', hide_index=True)

                                st.markdown("##### 📋 분기별 주가 및 투자 가치 지표 데이터 표")
                                val_rows = []
                                for r in valuation_records:
                                    val_rows.append({
                                        '분기': r['label'],
                                        '분기 기준일': r['date'].strftime('%Y-%m-%d'),
                                        '분기말 주가': f"{r['price']:,.0f} 원" if r['price'] > 0 else "-",
                                        'TTM 당기순이익': f"{r['net_income_ttm']/1e8:,.1f} 억 원" if r['net_income_ttm'] != 0.0 else "-",
                                        'TTM 매출액': f"{r['revenue_ttm']/1e8:,.1f} 억 원" if r['revenue_ttm'] != 0.0 else "-",
                                        '자본총계': f"{r['equity']/1e8:,.1f} 억 원" if r['equity'] != 0.0 else "-",
                                        'TTM EPS': f"{r['eps']:,.1f} 원" if r['eps'] > 0 else "-",
                                        'BPS': f"{r['bps']:,.1f} 원" if r['bps'] > 0 else "-",
                                        'PER (배)': f"{r['per']:.2f} 배" if r['per'] > 0 else "-",
                                        'PBR (배)': f"{r['pbr']:.2f} 배" if r['pbr'] > 0 else "-",
                                        'PSR (배)': f"{r['psr']:.2f} 배" if r['psr'] > 0 else "-",
                                    })
                                st.dataframe(pd.DataFrame(val_rows), width='stretch', hide_index=True)

                        # 4) 피어 비교 탭
                        with tab_peer:
                            render_peer_tab(corp_codes, snapshot['end_year'], refresh_flag)

                        # 5) Gemini AI 인사이트 탭
                        with tab_ai:
                            st.markdown("### 🤖 Gemini 기반 재무·공시 인사이트 요약")
                            gemini_cfg = ai_summary.get_config()
                            key_status = "설정됨" if gemini_cfg["has_key"] else "미설정 (.env의 GEMINI_API_KEY)"
                            st.caption(
                                f"모델: `{gemini_cfg['model']}` · API 키: {key_status} · "
                                "현재 선택 종목의 최근 8분기 실적과 밸류에이션 지표를 컨텍스트로 전송합니다."
                            )

                            ai_context = ai_summary.build_context(
                                corp_name=corp_name,
                                stock_code=stock_code,
                                corp_code=corp_code,
                                q_labels=q_labels,
                                quarterly_series=quarterly_series,
                                ttm_series=ttm_series,
                                ttm_labels=ttm_labels,
                                latest_label=latest_valid_label,
                                valuation_records=recent_valuation_records,
                                shares=shares,
                                price=current_price_val,
                            )

                            with st.expander("📋 Gemini에 전달할 데이터 미리보기", expanded=False):
                                st.code(ai_context, language="text")

                            ctx_hash = hashlib.sha256(ai_context.encode("utf-8")).hexdigest()[:12]
                            ai_key = (corp_code, str(latest_valid_label), gemini_cfg["model"], ctx_hash)
                            ai_cache = st.session_state.setdefault("ai_reports", {})
                            gen_clicked = st.button("✨ Gemini 재무·공시 인사이트 생성", key="ai_generate")

                            if gen_clicked:
                                with st.spinner(f"Gemini({gemini_cfg['model']})가 리포트를 작성하는 중..."):
                                    ok, text, model_used = ai_summary.generate_insight(ai_context)
                                ai_cache[ai_key] = {
                                    "ok": ok,
                                    "text": text,
                                    "model": model_used,
                                    "created": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                }

                            report = ai_cache.get(ai_key)
                            if report:
                                if report["ok"]:
                                    st.success(f"Gemini({report['model']}) 생성 결과 · {report['created']}")
                                    st.markdown(report["text"])
                                else:
                                    st.info(report["text"])
                            else:
                                st.caption(
                                    "버튼을 누르면 ① 실적 모멘텀 ② 수익성·재무건전성 변화 "
                                    "③ 현재 멀티플의 역사적 위치 ④ 체크할 리스크 순서의 한국어 리포트를 생성합니다. "
                                    "(버튼을 누를 때만 Gemini API가 호출되며 소액의 크레딧이 사용됩니다.)"
                                )

                            st.caption("ℹ️ 본 리포트는 공시 데이터 기반 정보 제공 목적이며 투자 권유가 아닙니다.")

                        # 6) 전체 통합 그리드 뷰
                        st.markdown("---")
                        with st.expander("🔍 전체 통합 재무제표 그리드 표 열기 (전체 요약)"):
                            df_all_display = calculator.generate_display_table(
                                current_series, current_labels, scale_factor, scale_name
                            )
                            st.dataframe(df_all_display, width='stretch', hide_index=True)
