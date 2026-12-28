"""OpenDartReader / FinanceDataReader 수집 로직과 SQLite 캐시 정책.

- 과거 확정 분기(전년도 이전)는 SQLite 캐시(data/finance_cache.db)에서 즉시 반환한다.
- 당해 연도·전년도 최신 분기는 refresh=True일 때 다시 조회해 새 공시를 반영한다.
- 미공시(빈 결과) 캐시는 EMPTY_RESULT_TTL_HOURS(24시간)가 지나면 자동으로 재조회한다.
"""

import concurrent.futures
import datetime
import json

import pandas as pd

import config
import db

try:
    import OpenDartReader
except Exception:  # pragma: no cover - 선택적 의존성
    OpenDartReader = None

try:
    import FinanceDataReader as fdr
except Exception:  # pragma: no cover - 선택적 의존성
    fdr = None


# ---------------------------------------------------------------------------
# 데이터 변환 유틸리티
# ---------------------------------------------------------------------------

def df_to_records(df):
    """DataFrame → JSON 직렬화 가능한 레코드 목록 (NaN → null).

    큰 금액(수 조 원)의 부동소수점 정밀도 손실을 막기 위해 double_precision=15를 쓴다.
    """
    if df is None or df.empty:
        return []
    return json.loads(df.to_json(orient="records", force_ascii=False, double_precision=15))


def records_to_df(records):
    if not records:
        return pd.DataFrame()
    return pd.DataFrame(records)


def _create_reader(api_key):
    """OpenDartReader 인스턴스 생성 (테스트에서 monkeypatch 가능하도록 분리)."""
    if OpenDartReader is None:
        raise RuntimeError("OpenDartReader 패키지가 설치되어 있지 않습니다. `pip install -r requirements.txt` 후 다시 실행하세요.")
    return OpenDartReader(api_key)


def _normalize_corp_codes_df(df):
    """corp_code는 8자리, stock_code는 6자리 문자열로 정규화 (앞자리 0 보존)."""
    if df is None or df.empty:
        return df
    df = df.copy()
    if "corp_code" in df.columns:
        df["corp_code"] = df["corp_code"].apply(
            lambda x: str(x).strip().split(".")[0].zfill(8) if pd.notna(x) and str(x).strip() else ""
        )
    if "stock_code" in df.columns:
        def _norm_stock(x):
            if pd.isna(x):
                return ""
            s = str(x).strip().split(".")[0]
            return s.zfill(6) if s.isdigit() else ""
        df["stock_code"] = df["stock_code"].apply(_norm_stock)
    return df


# ---------------------------------------------------------------------------
# 캐시 사용 여부 정책
# ---------------------------------------------------------------------------

def should_use_cached_finstate(entry, year, refresh=False, now=None):
    """재무제표 캐시 항목을 그대로 사용할지 판단.

    entry: db.get_finstate() 결과 {'records': [...], 'fetched_at': str} 또는 None
    """
    if entry is None:
        return False
    current_year = config.get_current_year(now)
    is_recent_year = int(year) >= current_year - 1
    records = entry.get("records") or []

    if records:
        # 실제 공시 데이터가 있으면 과거 연도는 항상 캐시 사용, 최근 연도는 refresh 시 재조회
        if refresh and is_recent_year:
            return False
        return True

    # 미공시(빈 결과) 캐시: 새 공시가 올라올 수 있으므로 오래되면 재조회
    if refresh and is_recent_year:
        return False
    return db.hours_since(entry.get("fetched_at"), now=now) < config.EMPTY_RESULT_TTL_HOURS


def should_use_cached_shares(entry, year, refresh=False, now=None):
    if entry is None or entry.get("shares", 0) <= 0:
        return False
    current_year = config.get_current_year(now)
    is_recent_year = int(year) >= current_year - 1
    if refresh and is_recent_year:
        return False
    return True


# ---------------------------------------------------------------------------
# DART: 기업 목록
# ---------------------------------------------------------------------------

def get_corp_codes(api_key, force_refresh=False, now=None):
    """DART 전체 기업 목록(DataFrame). SQLite meta에 캐시하며 하루에 한 번 갱신한다."""
    entry = None
    try:
        entry = db.get_meta("corp_codes")
    except Exception:
        entry = None
    if (
        entry is not None
        and not force_refresh
        and db.hours_since(entry.get("updated_at"), now=now) < config.CORP_CODES_TTL_HOURS
    ):
        df = records_to_df(entry.get("payload"))
        if not df.empty:
            return df

    try:
        dart = _create_reader(api_key)
        df = _normalize_corp_codes_df(dart.corp_codes)
        if df is None or df.empty:
            raise RuntimeError("DART 기업 목록이 비어 있습니다.")
        try:
            db.set_meta("corp_codes", df_to_records(df))
        except Exception:
            pass
        return df
    except Exception:
        # 오프라인·일시 오류 시 만료된 캐시라도 있으면 사용
        if entry is not None:
            df = records_to_df(entry.get("payload"))
            if not df.empty:
                return df
        return None


# ---------------------------------------------------------------------------
# DART: 재무제표
# ---------------------------------------------------------------------------

def get_finstate(api_key, corp_code, year, report_code, refresh=False, db_path=None):
    """단일 (corp_code, year, report_code) 재무제표 DataFrame.

    캐시 미스 시 DART에서 조회해 SQLite에 저장한다. 조회 실패는 예외로 전파해
    호출자가 오류를 기록할 수 있게 한다.
    """
    entry = db.get_finstate(corp_code, year, report_code, db_path=db_path)
    if should_use_cached_finstate(entry, year, refresh=refresh):
        return records_to_df(entry.get("records"))

    dart = _create_reader(api_key)
    df = dart.finstate_all(corp_code, int(year), report_code)
    records = df_to_records(df)
    db.set_finstate(corp_code, year, report_code, records, db_path=db_path)
    return records_to_df(records)


# ---------------------------------------------------------------------------
# DART: 상장주식수
# ---------------------------------------------------------------------------

def get_shares_outstanding(api_key, corp_code, year, report_code, refresh=False, db_path=None):
    """DART '주식총수' 보고서에서 보통주 발행주식수를 추출한다 (기존 파싱 로직 유지)."""
    entry = db.get_shares(corp_code, year, report_code, db_path=db_path)
    if should_use_cached_shares(entry, year, refresh=refresh):
        return float(entry["shares"])

    try:
        dart = _create_reader(api_key)
        df = dart.report(corp_code, "주식총수", int(year), report_code)
        if df is not None and not df.empty:
            df = df.copy()
            df["se_clean"] = df["se"].str.replace(" ", "").str.strip() if "se" in df.columns else ""

            common_rows = df[df["se_clean"].str.contains("보통주", na=False)]
            if common_rows.empty:
                common_rows = df
            row = common_rows.iloc[0]
            val_str = str(row.get("istc_totqy", "0")).replace(",", "").strip()
            if val_str in ("-", "", "N/A", "0", "None", "nan"):
                val_str = str(row.get("distb_stock_co", "0")).replace(",", "").strip()

            shares = float(val_str) if val_str not in ("-", "", "N/A", "None", "nan") else 0.0
            if shares > 0:
                db.set_shares(corp_code, year, report_code, shares, db_path=db_path)
            return shares
    except Exception:
        pass
    return 0.0


# ---------------------------------------------------------------------------
# DART: corp_code → 종목코드
# ---------------------------------------------------------------------------

def resolve_stock_code(api_key, corp_code, corp_codes=None):
    """종목코드(6자리) 조회. stock_code 테이블에 캐시한다."""
    entry = db.get_stock_code(corp_code)
    if entry is not None and entry.get("stock_code"):
        return entry["stock_code"]

    df = corp_codes if corp_codes is not None else get_corp_codes(api_key)
    if df is not None and not df.empty and "corp_code" in df.columns:
        sub = df[df["corp_code"].astype(str) == str(corp_code)]
        if not sub.empty:
            raw = sub.iloc[0].get("stock_code")
            sc = str(raw).strip() if isinstance(raw, str) else ""
            if len(sc) == 6 and sc.isdigit():
                db.set_stock_code(corp_code, sc)
                return sc
    return ""


# ---------------------------------------------------------------------------
# FinanceDataReader: 일별 주가
# ---------------------------------------------------------------------------

def prepare_price_df(df):
    """'date','close','change' 컬럼 DataFrame → 원본 fdr 형식(Date 인덱스, Close/Change)으로 복원."""
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()
    rename_map = {}
    if "close" in df.columns:
        rename_map["close"] = "Close"
    if "change" in df.columns:
        rename_map["change"] = "Change"
    if rename_map:
        df = df.rename(columns=rename_map)
    if "Close" not in df.columns:
        return pd.DataFrame()
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna(subset=["Close"])
    if df.empty:
        return pd.DataFrame()
    if "Change" not in df.columns:
        df["Change"] = 0.0
    df["Change"] = pd.to_numeric(df["Change"], errors="coerce").fillna(0.0)
    df.index = pd.to_datetime(df.index)
    df.index.name = "Date"
    return df[["Close", "Change"]]


def get_prices(stock_code, start_date, end_date, refresh=False, db_path=None):
    """FinanceDataReader 일별 주가. (stock_code, 시작일, 종료일) 단위로 SQLite 캐시."""
    entry = db.get_prices(stock_code, start_date, end_date, db_path=db_path)
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    if entry is not None and not (refresh and str(end_date) >= today_str):
        df = prepare_price_df(records_to_df(entry.get("records")))
        if not df.empty:
            return df

    if fdr is None:
        raise RuntimeError("FinanceDataReader 패키지가 설치되어 있지 않습니다. `pip install -r requirements.txt` 후 다시 실행하세요.")

    raw = fdr.DataReader(stock_code, start_date, end_date)
    records = []
    if raw is not None and not raw.empty:
        tmp = raw.copy()
        tmp.index = pd.to_datetime(tmp.index)
        for ts, row in tmp.iterrows():
            rec = {
                "date": ts.strftime("%Y-%m-%d"),
                "close": float(row["Close"]) if "Close" in tmp.columns and pd.notna(row["Close"]) else None,
            }
            if "Change" in tmp.columns:
                rec["change"] = float(row["Change"]) if pd.notna(row["Change"]) else 0.0
            else:
                rec["change"] = 0.0
            records.append(rec)
    db.set_prices(stock_code, start_date, end_date, records, db_path=db_path)
    return prepare_price_df(records_to_df(records))


# ---------------------------------------------------------------------------
# 병렬 분기 수집
# ---------------------------------------------------------------------------

def fetch_all_quarters_concurrently(api_key, corp_code, start_year, end_year, refresh=False):
    """start_year~end_year의 1Q~4Q 보고서를 ThreadPoolExecutor로 수집한다.

    반환: {label: {'year': int, 'report_code': str, 'df': DataFrame, 'error'?: str}}
    """
    tasks = []
    for yr in range(int(start_year), int(end_year) + 1):
        for q in config.QUARTER_ORDER:
            tasks.append((yr, config.REPORT_CODES[q], f"{q}{str(yr)[2:]}"))

    # 캐시 미스가 1건 이상 있을 때만 메인 스레드에서 OpenDartReader corp_codes 캐시 워밍업 수행
    needs_fetch = False
    for yr, rcode, _ in tasks:
        try:
            entry = db.get_finstate(corp_code, yr, rcode)
        except Exception:
            entry = None
        if not should_use_cached_finstate(entry, yr, refresh=refresh):
            needs_fetch = True
            break

    if needs_fetch:
        try:
            _create_reader(api_key)
        except Exception:
            pass

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        future_to_task = {
            executor.submit(get_finstate, api_key, corp_code, yr, rcode, refresh): (yr, rcode, label)
            for yr, rcode, label in tasks
        }

        for future in concurrent.futures.as_completed(future_to_task):
            yr, rcode, label = future_to_task[future]
            try:
                df = future.result()
                results[label] = {
                    "year": yr,
                    "report_code": rcode,
                    "df": df if df is not None else pd.DataFrame(),
                }
            except Exception as e:
                results[label] = {
                    "year": yr,
                    "report_code": rcode,
                    "df": pd.DataFrame(),
                    "error": f"{type(e).__name__}: {e}",
                }
    return results
