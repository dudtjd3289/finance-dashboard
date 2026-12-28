"""Gemini API(google-genai) 기반 재무·공시 인사이트 요약 헬퍼.

- .env의 GEMINI_API_KEY를 사용하고, 모델은 GEMINI_MODEL 환경변수(기본 gemini-3.5-flash-lite)로 지정한다.
  모델이 404(제공 종료)로 실패하면 GEMINI_FALLBACK_MODELS의 대체 모델을 순서대로 재시도한다.
- API 키가 없거나 SDK/호출 오류가 나도 예외를 던지지 않고 (ok=False, 안내 메시지)를 반환해
  Streamlit UI가 깨지지 않도록 한다.
"""

import os

import calculator
from config import DEFAULT_GEMINI_MODEL, GEMINI_FALLBACK_MODELS

SYSTEM_INSTRUCTION = (
    "당신은 한국 기업의 분기 재무제표와 밸류에이션 데이터를 분석하는 재무 애널리스트입니다. "
    "제공된 데이터에 명시된 수치만 근거로 삼아 한국어로 명확하고 균형 있게 서술합니다. "
    "데이터에 없는 사실을 추정하거나 만들어내지 않으며, 투자 권유나 매수·매도 추천은 하지 않습니다."
)


def _get_api_key():
    """내부 전용: .env를 로드해 GEMINI_API_KEY 문자열을 읽는다."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def get_config():
    """현재 환경의 Gemini 설정. 키 값 자체는 반환하지 않고 설정 여부만 노출한다."""
    api_key = _get_api_key()
    model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
    return {
        "has_key": bool(api_key),
        "model": model,
    }


# ---------------------------------------------------------------------------
# 컨텍스트 포맷팅
# ---------------------------------------------------------------------------

def _fmt_eok(val):
    if val is None:
        return "N/A"
    try:
        return f"{float(val) / 1e8:,.1f}"
    except (TypeError, ValueError):
        return "N/A"


def _fmt_pct(val):
    if val is None:
        return "N/A"
    try:
        return f"{float(val):.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def _fmt_mult(val):
    if val is None:
        return "N/A"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "N/A"
    if num <= 0:
        return "N/A"
    return f"{num:.2f}배"


def build_context(corp_name, stock_code="", corp_code="", q_labels=None, quarterly_series=None,
                  ttm_series=None, ttm_labels=None, latest_label=None, valuation_records=None,
                  shares=0.0, price=0.0, max_quarters=8):
    """선택 종목의 최근 분기 실적·TTM·밸류에이션을 Gemini 입력용 텍스트로 정리한다."""
    q_labels = list(q_labels or [])
    quarterly_series = quarterly_series or {}
    ttm_series = ttm_series or {}
    ttm_labels = list(ttm_labels or [])
    valuation_records = list(valuation_records or [])

    lines = ["[기업 정보]", f"- 기업명: {corp_name}"]
    if stock_code:
        lines.append(f"- 종목코드: {stock_code}")
    if corp_code:
        lines.append(f"- DART 고유번호: {corp_code}")
    lines.append("")

    lines.append("[분석 기준]")
    lines.append(f"- 최신 공시 분기: {latest_label or 'N/A'} (선택 기간 내 공시된 최신 분기 기준)")

    summary = None
    if latest_label and latest_label in quarterly_series:
        summary = calculator.summarize_latest_ttm(
            quarterly_series, ttm_series, ttm_labels, latest_label,
            shares=shares, price=price, valuation_records=valuation_records,
        )

    if stock_code:
        if price and shares:
            lines.append(
                f"- 현재 주가: {price:,.0f}원 / 발행주식수: {shares:,.0f}주 / "
                f"시가총액: {price * shares / 1e8:,.0f}억원"
            )
        else:
            lines.append("- 주가·발행주식수 정보 없음: 밸류에이션 지표(PER/PBR/PSR) 산출 불가")
    else:
        lines.append("- 비상장 종목: 주가·밸류에이션 지표 없음")
    lines.append("")

    last_labels = q_labels[-max_quarters:] if max_quarters else q_labels
    if last_labels:
        lines.append(f"[최근 {len(last_labels)}분기 실적 (분기 개별 기준, 금액 단위: 억원)]")
        lines.append("분기 | 매출액 | 영업이익 | 영업이익률 | 당기순이익 | 순이익률 | ROE | 부채비율 | 차입금의존도 | 재고자산")
        for label in last_labels:
            q = quarterly_series.get(label, {})
            lines.append(" | ".join([
                str(label),
                _fmt_eok(q.get("revenue")),
                _fmt_eok(q.get("operating_income")),
                _fmt_pct(q.get("operating_margin")),
                _fmt_eok(q.get("net_income")),
                _fmt_pct(q.get("net_margin")),
                _fmt_pct(q.get("roe")),
                _fmt_pct(q.get("debt_to_equity")),
                _fmt_pct(q.get("debt_to_asset")),
                _fmt_eok(q.get("inventories")),
            ]))
        lines.append("※ ROE·부채비율·차입금의존도는 해당 분기 개별 실적(분기 순이익 ÷ 기말 자본 등) 기준입니다.")
        lines.append("")

    if summary:
        lines.append(f"[TTM 요약 ({latest_label} 기준, 최근 4개 분기 합산)]")
        growth = summary.get("revenue_growth_yoy")
        lines.append(
            f"- 매출액(TTM): {_fmt_eok(summary.get('revenue_ttm'))}억원 / "
            f"매출 YoY 성장률(TTM vs 전년 TTM): {_fmt_pct(growth) if growth is not None else 'N/A (비교 기간 부족)'}"
        )
        lines.append(
            f"- 영업이익(TTM): {_fmt_eok(summary.get('operating_income_ttm'))}억원 / "
            f"영업이익률: {_fmt_pct(summary.get('operating_margin'))}"
        )
        lines.append(
            f"- 당기순이익(TTM): {_fmt_eok(summary.get('net_income_ttm'))}억원 / "
            f"순이익률: {_fmt_pct(summary.get('net_margin'))}"
        )
        lines.append(
            f"- ROE(TTM): {_fmt_pct(summary.get('roe'))} / ROA(TTM): {_fmt_pct(summary.get('roa'))} / "
            f"부채비율: {_fmt_pct(summary.get('debt_ratio'))} / 차입금의존도: {_fmt_pct(summary.get('debt_to_asset'))}"
        )
        lines.append(
            f"- 자본총계: {_fmt_eok(summary.get('equity'))}억원 / 총 차입금: {_fmt_eok(summary.get('total_debt'))}억원 / "
            f"현금성 자산: {_fmt_eok(summary.get('cash'))}억원 / 재고자산: {_fmt_eok(summary.get('inventories'))}억원"
        )
        if summary.get("market_cap", 0) > 0:
            lines.append(
                f"- 시가총액: {summary['market_cap'] / 1e8:,.0f}억원 / PER: {_fmt_mult(summary.get('per'))} / "
                f"PBR: {_fmt_mult(summary.get('pbr'))} / PSR: {_fmt_mult(summary.get('psr'))}"
            )
            lines.append(f"- EPS(TTM): {summary.get('eps', 0):,.0f}원 / BPS: {summary.get('bps', 0):,.0f}원")
        else:
            lines.append("- 시가총액·PER/PBR/PSR: 산출 불가 (주가·주식수 없음 또는 적자)")
        lines.append("")

    stats = calculator.calculate_valuation_stats(valuation_records)
    if any(stats.get(k) for k in ("per", "pbr", "psr")):
        lines.append("[역사적 밸류에이션 분포 (최근 3년 일별 주가를 분기말에 매칭한 값 기준)]")
        for key, name in (("per", "PER"), ("pbr", "PBR"), ("psr", "PSR")):
            s = stats.get(key)
            if not s:
                lines.append(f"- {name}: 산출 가능한 과거 값 없음")
                continue
            cur = f"{s['current']:.2f}배" if s["current"] > 0 else "N/A"
            pos = f"{s['percentile']:.0f} 백분위" if s["percentile"] is not None else "N/A"
            lines.append(
                f"- {name}: 현재 {cur} | 최소 {s['min']:.2f} / 중앙값 {s['median']:.2f} / "
                f"평균 {s['mean']:.2f} / 최대 {s['max']:.2f} (표본 {s['n']}개) | 현재 위치 {pos}"
            )
        lines.append("※ 백분위는 과거 양수 값 표본에서 현재 값 이하가 차지하는 비율(0%=최저, 100%=최고)입니다.")
    else:
        lines.append("[역사적 밸류에이션 분포] 산출 가능한 밸류에이션 데이터 없음")

    return "\n".join(lines)


def build_prompt(context_text):
    return (
        "아래는 한국 기업의 DART 분기 재무 데이터와 밸류에이션 지표입니다.\n"
        "이 데이터에 명시된 수치만 근거로 삼아, 다음 4개 항목으로 구성된 구조화된 한국어 리포트를 작성하세요.\n"
        "데이터에 없는 수치는 추정하거나 만들어내지 말고, 산출 불가 항목은 '확인 불가'로 표시하세요.\n\n"
        "1. **실적 모멘텀** — 최근 8분기 매출·영업이익·순이익 추이, 전분기 대비(QoQ)와 전년 동기 대비(YoY), "
        "TTM 매출 성장률의 방향과 변곡점을 정리\n"
        "2. **수익성·재무건전성 변화** — 매출총이익률·영업이익률·순이익률·ROE, 부채비율·차입금의존도·현금·재고자산의 "
        "변화 추이를 정리\n"
        "3. **현재 멀티플의 역사적 위치** — PER·PBR·PSR 현재값을 최근 3년 분기말 분포(최소·중앙값·최대·백분위)와 "
        "비교해 어느 구간인지 서술\n"
        "4. **체크할 리스크** — 위 데이터에서 드러나는 리스크 요인 2~4가지를 근거 수치와 함께 제시\n\n"
        "각 항목은 소제목(###)으로 구분하고, 핵심 수치는 굵게 표시하며, 각 항목은 3~5문장으로 간결하게 작성하세요.\n"
        "마지막 줄에 '※ 본 리포트는 공시 데이터 기반 정보 제공 목적이며 투자 권유가 아닙니다.' 문구를 넣으세요.\n\n"
        f"[데이터]\n{context_text}"
    )


def _load_genai_sdk():
    """google-genai SDK 로드 (테스트에서 monkeypatch 가능하도록 분리)."""
    from google import genai
    from google.genai import types
    return genai, types


def _is_model_unavailable_error(exc):
    """모델 폐지·미존재(404/NOT_FOUND) 오류인지 판별해 대체 모델로 재시도할지 결정한다."""
    if getattr(exc, "code", None) == 404 or getattr(exc, "status_code", None) == 404:
        return True
    msg = str(exc).lower()
    if "404" in msg or "not_found" in msg or "not found" in msg:
        return True
    if "model" in msg and ("no longer available" in msg or "not supported" in msg):
        return True
    return False


def _sanitize_error(exc, api_key):
    """오류 메시지에 API 키가 포함되더라도 UI에 노출되지 않도록 마스킹한다."""
    text = f"{type(exc).__name__}: {exc}"
    if api_key:
        text = text.replace(api_key, "***")
    return text


def _candidate_models(configured_model):
    models = [configured_model]
    for m in GEMINI_FALLBACK_MODELS:
        if m and m not in models:
            models.append(m)
    return models


def generate_insight(context_text, api_key=None, model=None):
    """Gemini로 인사이트 리포트를 생성한다.

    설정 모델이 404(폐지·미존재)로 실패하면 GEMINI_FALLBACK_MODELS의 대체 모델을 순서대로 시도한다.
    반환: (ok: bool, text: str, model_used: str)
    ok=False일 때 text는 UI에 그대로 보여 줄 친절한 안내 메시지다.
    """
    cfg = get_config()
    key = (api_key if api_key is not None else _get_api_key()).strip()
    model_name = (model or cfg["model"] or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    if not key:
        return (
            False,
            "GEMINI_API_KEY가 설정되어 있지 않습니다. 프로젝트 루트의 `.env` 파일에 "
            "`GEMINI_API_KEY=...`를 추가한 뒤 다시 시도해 주세요. (`.env.example` 참고)",
            model_name,
        )

    if not (context_text or "").strip():
        return False, "요약할 재무 데이터가 없습니다. 먼저 기업 분석을 실행해 주세요.", model_name

    try:
        genai, types = _load_genai_sdk()
    except Exception as e:
        return (
            False,
            "`google-genai` 패키지를 불러올 수 없습니다. `pip install -r requirements.txt`로 설치한 뒤 "
            f"다시 시도해 주세요. ({type(e).__name__}: {e})",
            model_name,
        )

    unavailable_notes = []
    for candidate in _candidate_models(model_name):
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model=candidate,
                contents=build_prompt(context_text),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.35,
                ),
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                return False, "Gemini가 빈 응답을 반환했습니다. 잠시 후 다시 시도해 주세요.", candidate
            return True, text, candidate
        except Exception as e:
            safe_err = _sanitize_error(e, key)
            if _is_model_unavailable_error(e):
                unavailable_notes.append(f"{candidate}: {safe_err}")
                continue
            return (
                False,
                f"Gemini 호출 중 오류가 발생했습니다: {safe_err}\n\n"
                "API 키·크레딧·모델명(`GEMINI_MODEL`) 설정을 확인한 뒤 다시 시도해 주세요.",
                candidate,
            )

    return (
        False,
        "설정된 모델과 대체 모델을 모두 사용할 수 없습니다. `.env`의 `GEMINI_MODEL`을 "
        "현재 제공 중인 모델명으로 바꿔 주세요.\n\n- " + "\n- ".join(unavailable_notes),
        model_name,
    )
