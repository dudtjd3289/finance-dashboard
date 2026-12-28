# 📊 QuantVision — 지능형 다차원 재무 대시보드

Open DART(전자공시) 분기 재무제표와 일별 주가를 결합해 기업의 **분기 / TTM(연환산) / 연간** 실적과
수익성·재무건전성·밸류에이션(PER·PBR·PSR) 추이를 분석하는 Streamlit 대시보드입니다.

## 주요 기능

- **손익·재무상태표·투자 가치 분석**: DART XBRL 계정 ID·계정명 기반 추출, 누적 실적 → 분기 역산,
  TTM·연간 시계열, 최근 3개년 일별 주가 기반 분기말 Historical PER/PBR/PSR 및 역사적 분포(최소·중앙·평균·최대·백분위)
- **SQLite 영구 캐시**: `data/finance_cache.db`에 `(corp_code, year, report_code)` 단위로 재무제표·상장주식수
  (및 종목코드·주가·기업 목록)을 저장. 과거 확정 분기는 캐시에서 즉시 읽고, 당해 연도·전년도 최신 분기는
  화면 상단의 **🔄 당해 연도 최신 공시 재조회** 버튼으로만 다시 조회
- **2027년 등 미공시 분기 안전 처리**: 연도 선택 범위가 `datetime.now().year` 기준으로 동적이며,
  아직 공시되지 않은 뒤쪽 분기는 자동으로 잘라내 직전 확정 분기까지만 표시
- **🧩 피어 비교 탭**: 반도체·2차전지·인터넷·자동차·은행 프리셋 또는 직접 검색한 여러 종목의 최신 TTM
  매출성장률·영업이익률·ROE·부채비율·PER·PBR·PSR을 한 표와 산점도(ROE vs PBR, 영업이익률 vs PER)로 비교.
  일부 종목 조회 실패 시 실패 종목만 안내하고 나머지 비교는 계속
- **🤖 AI 인사이트 탭 (Gemini)**: 최근 8분기 실적·TTM·밸류에이션 지표를 컨텍스트로 `google-genai` SDK를
  호출해 ① 실적 모멘텀 ② 수익성·재무건전성 변화 ③ 현재 멀티플의 역사적 위치 ④ 체크할 리스크 리포트 생성.
  API 키가 없거나 호출 오류 시에도 UI는 깨지지 않고 안내 메시지만 표시.
  모델은 `GEMINI_MODEL`로 바꿀 수 있고(기본 `gemini-3.5-flash-lite`), 설정 모델이 404(제공 종료)면
  `gemini-3.5-flash` → `gemini-2.5-flash` 순서로 자동 재시도

## 모듈 구조

| 파일 | 역할 |
|---|---|
| `app.py` | Streamlit UI 오케스트레이션 (검색·설정·탭·피어 비교·AI 인사이트) |
| `config.py` | 메트릭 명세(`METRICS`), 기본 설정·경로, 연도 계산, 피어 프리셋 |
| `dart_client.py` | OpenDartReader / FinanceDataReader 수집 로직 + SQLite 캐시 정책 |
| `db.py` | SQLite 영구 캐시 계층 (`data/finance_cache.db`) |
| `calculator.py` | XBRL/계정명 추출, 누적→분기 역산, TTM·연간 시계열, Historical 밸류에이션, 피어 요약 |
| `charts.py` | Plotly 차트 함수 (이중축 재무차트, 밸류에이션 차트, 피어 산점도) |
| `ai_summary.py` | Gemini API 재무·공시 인사이트 요약 헬퍼 |
| `tests/test_smoke.py` | 외부 API 없이 도는 stdlib `unittest` 스모크 테스트 |

## 설치 및 실행

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate / macOS·Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env   # .env에 DART_API_KEY, GEMINI_API_KEY 입력
streamlit run app.py
```

## 환경 변수 (`.env`)

| 변수 | 필수 | 설명 |
|---|---|---|
| `DART_API_KEY` | ✅ | Open DART API 키 ([opendart.fss.or.kr](https://opendart.fss.or.kr)) |
| `GEMINI_API_KEY` | 선택 | Gemini API 키. 없으면 AI 인사이트 탭에서 안내 메시지만 표시 |
| `GEMINI_MODEL` | 선택 | 기본값 `gemini-3.5-flash-lite` (2026-12-27 실호출 기준 `gemini-2.5-flash`는 신규 키에 404) |
| `FINANCE_DB_PATH` | 선택 | SQLite 캐시 경로. 기본값 `data/finance_cache.db` |

> `.env`, `data/*.db`, `.streamlit/secrets.toml` 등 비밀·로컬 DB 파일은 `.gitignore`로 제외됩니다.
> `.env.example`의 값은 예시이며 실제 키를 저장소에 올리지 마세요.

## SQLite 캐시 동작

- 위치: `data/finance_cache.db` (없으면 자동 생성)
- 테이블: `finstate`(재무제표) · `shares`(상장주식수) · `stock_code` · `prices`(일별 주가) · `meta`(기업 목록 등)
- 캐시 정책
  - 실제 공시가 있는 과거 분기(전년도 이전): 항상 캐시 사용 (새로고침 버튼으로도 재조회하지 않음)
  - 당해 연도·전년도 분기: 새로고침 버튼을 누른 실행에서만 DART 재조회 후 캐시 갱신
  - 미공시(빈 결과) 캐시: 24시간이 지나면 자동으로 재조회해 새 공시를 반영
- 캐시를 비우고 싶으면 `data/finance_cache.db*` 파일을 삭제하면 됩니다.

## 테스트

```bash
python -m unittest discover -s tests -v
```

외부 API를 호출하지 않고 다음을 검증합니다: 합성 재무제표 기반 분기 역산·TTM·연간·Historical
밸류에이션 회귀, 2027년 미공시 분기 처리, 임시 SQLite 캐시 생성/읽기/덮어쓰기, 캐시 정책(과거=캐시,
최근 연도=선택 재조회, 미공시 TTL), `GEMINI_API_KEY` 없음/모델 오버라이드/404 시 대체 모델 fallback, 차트 생성.

## 참고

- DART 재무데이터는 2015년 이후부터 제공됩니다.
- 본 대시보드의 수치와 AI 리포트는 정보 제공 목적이며 투자 권유가 아닙니다.
