"""SQLite 영구 캐시 계층 (기본 경로: data/finance_cache.db).

기존 `.dart_cache/*.json` 파일 캐시를 대체하는 로컬 캐시다.
- finstate(corp_code, year, report_code): DART 재무제표 원본 레코드(JSON)
- shares(corp_code, year, report_code): 상장주식수
- stock_code(corp_code): 종목코드
- prices(stock_code, start_date, end_date): 일별 주가(종가/등락률)
- meta(key): 기업 목록(corp_codes) 등 메타데이터

모든 함수는 호출 시점에 새 연결을 열고 닫으므로 ThreadPoolExecutor의
병렬 수집(get_finstate)에서도 안전하다.
"""

import datetime
import json
import os
import sqlite3
import threading

from config import DEFAULT_DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS finstate (
    corp_code TEXT NOT NULL,
    year INTEGER NOT NULL,
    report_code TEXT NOT NULL,
    payload TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (corp_code, year, report_code)
);

CREATE TABLE IF NOT EXISTS shares (
    corp_code TEXT NOT NULL,
    year INTEGER NOT NULL,
    report_code TEXT NOT NULL,
    shares REAL NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (corp_code, year, report_code)
);

CREATE TABLE IF NOT EXISTS stock_code (
    corp_code TEXT PRIMARY KEY,
    stock_code TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prices (
    stock_code TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    payload TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (stock_code, start_date, end_date)
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

_INITIALIZED_INODES = {}
_INIT_LOCK = threading.Lock()


def _file_identity(path):
    """파일 기반 DB의 (st_dev, st_ino) 반환. 파일이 없거나 0바이트면 None."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    if st.st_size == 0:
        return None
    return (st.st_dev, st.st_ino)


def get_db_path(db_path=None):
    """캐시 DB 경로. 우선순위: 인자 > FINANCE_DB_PATH 환경변수 > data/finance_cache.db."""
    path = db_path or os.getenv("FINANCE_DB_PATH") or DEFAULT_DB_PATH
    return path


def _now_iso(now=None):
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    return now.astimezone(datetime.timezone.utc).isoformat(timespec="seconds")


def _parse_ts(value):
    if not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def hours_since(ts, now=None):
    """ISO 타임스탬프 이후 경과 시간(시간). 파싱 실패 시 inf."""
    dt = _parse_ts(ts)
    if dt is None:
        return float("inf")
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    return (now - dt).total_seconds() / 3600.0


def _is_file_path(path):
    return path != ":memory:" and not str(path).startswith("file:")


def _ensure_parent_dir(path):
    if not _is_file_path(path):
        return
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def _init_db_unlocked(path, abs_path):
    _ensure_parent_dir(path)
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.execute("PRAGMA busy_timeout=30000")
        if _is_file_path(path):
            conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA)
        conn.commit()
    finally:
        conn.close()
    _INITIALIZED_INODES[abs_path] = _file_identity(abs_path) if _is_file_path(path) else True


def init_db(db_path=None):
    """DB 디렉터리·스키마를 준비하고 실제 경로를 반환한다. 여러 번·멀티스레드에서 불러도 안전."""
    path = get_db_path(db_path)
    abs_path = os.path.abspath(path) if _is_file_path(path) else path
    with _INIT_LOCK:
        _init_db_unlocked(path, abs_path)
    return path


def _connect(db_path=None):
    path = get_db_path(db_path)
    is_file = _is_file_path(path)
    abs_path = os.path.abspath(path) if is_file else path
    cur_id = _file_identity(abs_path) if is_file else True
    if cur_id is None or _INITIALIZED_INODES.get(abs_path) != cur_id:
        with _INIT_LOCK:
            cur_id = _file_identity(abs_path) if is_file else True
            if cur_id is None or _INITIALIZED_INODES.get(abs_path) != cur_id:
                _init_db_unlocked(path, abs_path)
    _ensure_parent_dir(path)
    conn = sqlite3.connect(path, timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# finstate (재무제표)
# ---------------------------------------------------------------------------

def get_finstate(corp_code, year, report_code, db_path=None):
    """{'records': list, 'fetched_at': str} 또는 캐시 미스 시 None."""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT payload, fetched_at FROM finstate WHERE corp_code=? AND year=? AND report_code=?",
            (str(corp_code), int(year), str(report_code)),
        ).fetchone()
        if row is None:
            return None
        try:
            records = json.loads(row["payload"])
        except (TypeError, json.JSONDecodeError):
            records = []
        return {"records": records if isinstance(records, list) else [], "fetched_at": row["fetched_at"]}
    finally:
        conn.close()


def set_finstate(corp_code, year, report_code, records, fetched_at=None, db_path=None):
    """재무제표 레코드 목록을 저장(덮어쓰기). 빈 목록은 '미공시' 캐시로 저장된다."""
    payload = json.dumps(records if records is not None else [], ensure_ascii=False)
    ts = fetched_at or _now_iso()
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO finstate (corp_code, year, report_code, payload, fetched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(corp_code, year, report_code) DO UPDATE SET payload=excluded.payload, fetched_at=excluded.fetched_at",
            (str(corp_code), int(year), str(report_code), payload, ts),
        )
        conn.commit()
    finally:
        conn.close()


def count_finstate(db_path=None):
    conn = _connect(db_path)
    try:
        return int(conn.execute("SELECT COUNT(*) FROM finstate").fetchone()[0])
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# shares (상장주식수)
# ---------------------------------------------------------------------------

def get_shares(corp_code, year, report_code, db_path=None):
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT shares, fetched_at FROM shares WHERE corp_code=? AND year=? AND report_code=?",
            (str(corp_code), int(year), str(report_code)),
        ).fetchone()
        if row is None:
            return None
        return {"shares": float(row["shares"]), "fetched_at": row["fetched_at"]}
    finally:
        conn.close()


def set_shares(corp_code, year, report_code, shares, fetched_at=None, db_path=None):
    ts = fetched_at or _now_iso()
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO shares (corp_code, year, report_code, shares, fetched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(corp_code, year, report_code) DO UPDATE SET shares=excluded.shares, fetched_at=excluded.fetched_at",
            (str(corp_code), int(year), str(report_code), float(shares), ts),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# stock_code (corp_code → 종목코드)
# ---------------------------------------------------------------------------

def get_stock_code(corp_code, db_path=None):
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT stock_code, updated_at FROM stock_code WHERE corp_code=?",
            (str(corp_code),),
        ).fetchone()
        if row is None:
            return None
        return {"stock_code": row["stock_code"] or "", "updated_at": row["updated_at"]}
    finally:
        conn.close()


def set_stock_code(corp_code, stock_code, updated_at=None, db_path=None):
    ts = updated_at or _now_iso()
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO stock_code (corp_code, stock_code, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(corp_code) DO UPDATE SET stock_code=excluded.stock_code, updated_at=excluded.updated_at",
            (str(corp_code), str(stock_code or ""), ts),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# prices (일별 주가)
# ---------------------------------------------------------------------------

def get_prices(stock_code, start_date, end_date, db_path=None):
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT payload, fetched_at FROM prices WHERE stock_code=? AND start_date=? AND end_date=?",
            (str(stock_code), str(start_date), str(end_date)),
        ).fetchone()
        if row is None:
            return None
        try:
            records = json.loads(row["payload"])
        except (TypeError, json.JSONDecodeError):
            records = []
        return {"records": records if isinstance(records, list) else [], "fetched_at": row["fetched_at"]}
    finally:
        conn.close()


def set_prices(stock_code, start_date, end_date, records, fetched_at=None, db_path=None):
    payload = json.dumps(records if records is not None else [], ensure_ascii=False)
    ts = fetched_at or _now_iso()
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO prices (stock_code, start_date, end_date, payload, fetched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(stock_code, start_date, end_date) DO UPDATE SET payload=excluded.payload, fetched_at=excluded.fetched_at",
            (str(stock_code), str(start_date), str(end_date), payload, ts),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# meta (기업 목록 등)
# ---------------------------------------------------------------------------

def get_meta(key, db_path=None):
    """{'payload': <JSON 역직렬화 값>, 'updated_at': str} 또는 None."""
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT payload, updated_at FROM meta WHERE key=?", (str(key),)).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["payload"])
        except (TypeError, json.JSONDecodeError):
            payload = None
        return {"payload": payload, "updated_at": row["updated_at"]}
    finally:
        conn.close()


def set_meta(key, payload, updated_at=None, db_path=None):
    ts = updated_at or _now_iso()
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO meta (key, payload, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
            (str(key), json.dumps(payload, ensure_ascii=False), ts),
        )
        conn.commit()
    finally:
        conn.close()
