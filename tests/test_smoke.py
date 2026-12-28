"""의존성 최소 스모크 테스트 (stdlib unittest + 프로젝트 requirements).

실행: 프로젝트 루트에서 `python -m unittest discover -s tests -v`
외부 API(DART·FinanceDataReader·Gemini)는 호출하지 않으며, 가짜 리더와 임시 SQLite DB로
캐시 정책·계산 회귀·키 없음 fallback을 검증한다.
"""

import datetime
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd

import ai_summary
import calculator
import charts
import config
import dart_client
import db


# ---------------------------------------------------------------------------
# 합성 DART 재무제표 생성 헬퍼
# ---------------------------------------------------------------------------

def _row(account_id, account_nm, sj_div, amount, add_amount=None):
    return {
        "rcept_no": "20260101000001",
        "reprt_code": "11013",
        "bsns_year": "2025",
        "corp_code": "00126380",
        "sj_nm": "",
        "sj_div": sj_div,
        "account_id": account_id,
        "account_nm": account_nm,
        "thstrm_nm": "당기",
        "thstrm_dt": "2025-01-01 ~ 2025-03-31",
        "thstrm_amount": str(amount),
        "frmtrm_nm": "",
        "frmtrm_dt": "",
        "frmtrm_amount": "",
        "bfefrmtrm_nm": "",
        "bfefrmtrm_dt": "",
        "bfefrmtrm_amount": "",
        "ord": "1",
        "currency": "KRW",
        "thstrm_add_amount": str(add_amount) if add_amount is not None else "",
    }


def _quarter_df(q_idx, flows, bs):
    """q_idx: 0..3 (1Q..4Q). flows/bs: dict with quarterly amounts.

    - 1Q(11013): thstrm_amount = Q1 단독
    - 2Q/3Q: thstrm_amount = 분기 단독(ind), thstrm_add_amount = 누적(cum)
    - 4Q(11011): thstrm_amount = 연간 누적
    """
    cum = lambda key: sum(flows[k][key] for k in range(q_idx + 1))
    rows = []
    for key, acc_id, name in (
        ("rev", "ifrs-full_Revenue", "매출액"),
        ("op", "dart_OperatingIncomeLoss", "영업이익"),
        ("net", "ifrs-full_ProfitLoss", "당기순이익"),
    ):
        ind = flows[q_idx][key]
        if q_idx == 0:
            rows.append(_row(acc_id, name, "IS", ind))
        elif q_idx == 3:
            rows.append(_row(acc_id, name, "IS", cum(key)))
        else:
            rows.append(_row(acc_id, name, "IS", ind, cum(key)))

    bs_rows = bs[q_idx]
    rows.extend([
        _row("ifrs-full_Assets", "자산총계", "BS", bs_rows["assets"]),
        _row("ifrs-full_Liabilities", "부채총계", "BS", bs_rows["liab"]),
        _row("ifrs-full_Equity", "자본총계", "BS", bs_rows["equity"]),
        _row("ifrs-full_CashAndCashEquivalents", "현금및현금성자산", "BS", bs_rows["cash"]),
        _row("dart_ShortTermBorrowings", "단기차입금", "BS", bs_rows["debt"]),
        _row("ifrs-full_Inventories", "재고자산", "BS", bs_rows["inv"]),
    ])
    return pd.DataFrame(rows)


def build_synthetic_results():
    """2024 4개 분기 + 2025 4개 분기 + 2026 1~3Q 공시, 2026 4Q/2027은 미공시."""
    year_data = {
        2024: {
            "flows": [
                {"rev": 80, "op": 12, "net": 10},
                {"rev": 90, "op": 14, "net": 12},
                {"rev": 100, "op": 15, "net": 14},
                {"rev": 110, "op": 16, "net": 16},
            ],
            "bs": [
                {"assets": 900, "liab": 380, "equity": 520, "cash": 80, "debt": 90, "inv": 40},
                {"assets": 920, "liab": 390, "equity": 530, "cash": 85, "debt": 95, "inv": 42},
                {"assets": 940, "liab": 395, "equity": 545, "cash": 90, "debt": 98, "inv": 45},
                {"assets": 960, "liab": 400, "equity": 560, "cash": 95, "debt": 100, "inv": 48},
            ],
        },
        2025: {
            "flows": [
                {"rev": 100, "op": 20, "net": 15},
                {"rev": 150, "op": 15, "net": 13},
                {"rev": 170, "op": 10, "net": -3},
                {"rev": 180, "op": 20, "net": 20},
            ],
            "bs": [
                {"assets": 1000, "liab": 400, "equity": 600, "cash": 100, "debt": 100, "inv": 50},
                {"assets": 1100, "liab": 480, "equity": 620, "cash": 110, "debt": 120, "inv": 60},
                {"assets": 1200, "liab": 560, "equity": 640, "cash": 120, "debt": 90, "inv": 70},
                {"assets": 1300, "liab": 640, "equity": 660, "cash": 130, "debt": 100, "inv": 80},
            ],
        },
        2026: {
            "flows": [
                {"rev": 110, "op": 22, "net": 18},
                {"rev": 160, "op": 18, "net": 17},
                {"rev": 180, "op": 15, "net": 15},
            ],
            "bs": [
                {"assets": 1350, "liab": 650, "equity": 700, "cash": 140, "debt": 105, "inv": 85},
                {"assets": 1400, "liab": 660, "equity": 740, "cash": 150, "debt": 110, "inv": 90},
                {"assets": 1450, "liab": 670, "equity": 780, "cash": 160, "debt": 115, "inv": 95},
            ],
        },
    }
    report_codes = ["11013", "11012", "11014", "11011"]
    results = {}
    for yr, data in year_data.items():
        for q_idx in range(len(data["flows"])):
            label = f"{q_idx + 1}Q{str(yr)[2:]}"
            results[label] = {
                "year": yr,
                "report_code": report_codes[q_idx],
                "df": _quarter_df(q_idx, data["flows"], data["bs"]),
            }
    # 4Q26 사업보고서는 아직 미공시(빈 DataFrame), 2027년은 아예 없음
    results["4Q26"] = {"year": 2026, "report_code": "11011", "df": pd.DataFrame()}
    return results


def build_price_df():
    dates = pd.to_datetime([
        "2025-06-30", "2025-09-30", "2025-12-31",
        "2026-03-31", "2026-06-30", "2026-09-30", "2026-12-31",
    ])
    return pd.DataFrame(
        {"Close": [10000.0, 12000.0, 15000.0, 14000.0, 16000.0, 18000.0, 17000.0],
         "Change": [0.0, 0.01, 0.02, -0.01, 0.03, 0.02, -0.02]},
        index=dates,
    )


class ConfigTest(unittest.TestCase):
    def test_metrics_and_presets(self):
        keys = [m.key for m in config.METRICS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("operating_income", keys)
        self.assertIn("roe", keys)
        for preset, items in config.PEER_PRESETS.items():
            self.assertTrue(items, preset)
            for item in items:
                self.assertEqual(len(item["stock_code"]), 6, item)
                self.assertTrue(item["stock_code"].isdigit(), item)

    def test_dynamic_year(self):
        now = datetime.datetime(2027, 2, 1)
        self.assertEqual(config.get_current_year(now), 2027)
        self.assertEqual(config.default_year_range(now), (2022, 2027))
        self.assertEqual(config.report_code_for("3Q"), "11014")


class CalculatorTest(unittest.TestCase):
    def setUp(self):
        self.results = build_synthetic_results()
        self.series, self.labels = calculator.process_data_series(self.results, 2024, 2027)

    def test_undisclosed_quarters_trimmed(self):
        self.assertEqual(self.labels[0], "1Q24")
        self.assertEqual(self.labels[-1], "3Q26")
        self.assertNotIn("4Q26", self.labels)
        self.assertFalse(any(lbl.endswith("27") for lbl in self.labels))

    def test_quarterly_derivation_preserved(self):
        rev = [self.series[lbl]["revenue"] for lbl in self.labels]
        expected_rev = [80, 90, 100, 110, 100, 150, 170, 180, 110, 160, 180]
        for got, exp in zip(rev, expected_rev):
            self.assertAlmostEqual(got, exp, places=6)

        # 2Q25=15, 3Q25=10 (ind override), 4Q25=20 (annual 65 - 3Q cum 45)
        self.assertAlmostEqual(self.series["2Q25"]["operating_income"], 15.0)
        self.assertAlmostEqual(self.series["3Q25"]["operating_income"], 10.0)
        self.assertAlmostEqual(self.series["4Q25"]["operating_income"], 20.0)
        # 3Q25 순이익은 음수(ind<0 → 누적 차감 경로) 그대로 유지
        self.assertAlmostEqual(self.series["3Q25"]["net_income"], -3.0)
        # 자본총계(BS)는 분기말 값 그대로
        self.assertAlmostEqual(self.series["3Q26"]["total_equity"], 780.0)
        # 계산 비율
        self.assertAlmostEqual(self.series["3Q26"]["operating_margin"], 15.0 / 180.0 * 100.0, places=6)
        self.assertAlmostEqual(self.series["3Q26"]["roe"], 15.0 / 780.0 * 100.0, places=6)
        self.assertAlmostEqual(self.series["3Q26"]["debt_to_equity"], 670.0 / 780.0 * 100.0, places=6)

    def test_ttm_and_annual(self):
        ttm_series, ttm_labels = calculator.calculate_ttm_series(self.series, self.labels)
        self.assertEqual(ttm_labels[0], "4Q24")
        self.assertEqual(ttm_labels[-1], "3Q26")
        self.assertAlmostEqual(ttm_series["4Q25"]["revenue"], 600.0)
        self.assertAlmostEqual(ttm_series["3Q26"]["revenue"], 630.0)
        self.assertAlmostEqual(ttm_series["3Q26"]["net_income"], 70.0)
        self.assertAlmostEqual(ttm_series["3Q26"]["operating_income"], 75.0)

        annual_series, annual_labels = calculator.calculate_annual_series(self.series, self.labels)
        self.assertEqual(annual_labels, ["2024년", "2025년"])
        self.assertAlmostEqual(annual_series["2025년"]["revenue"], 600.0)
        self.assertAlmostEqual(annual_series["2024년"]["net_income"], 52.0)

    def test_historical_valuation_and_fallback_ttm(self):
        df_prices = build_price_df()
        shares = 1000.0
        ttm_series, ttm_labels = calculator.calculate_ttm_series(self.series, self.labels)
        records = calculator.calculate_historical_valuation(self.series, ttm_series, self.labels, df_prices, shares)
        by_label = {r["label"]: r for r in records}

        # 3Q26: 주가 18,000 / TTM 순이익 70 / 자본 780 / TTM 매출 630
        r = by_label["3Q26"]
        self.assertAlmostEqual(r["price"], 18000.0)
        self.assertAlmostEqual(r["eps"], 70.0 / 1000.0)
        self.assertAlmostEqual(r["per"], 18000.0 / 0.07, places=4)
        self.assertAlmostEqual(r["bps"], 0.78)
        self.assertAlmostEqual(r["pbr"], 18000.0 / 0.78, places=4)
        self.assertAlmostEqual(r["psr"], 18000.0 * 1000.0 / 630.0, places=4)

        # 1Q24는 TTM이 없으므로 기존 연환산 fallback(1Q × 4)과 주가 첫 값 fallback 검증
        r_2024q1 = by_label["1Q24"]
        self.assertAlmostEqual(r_2024q1["net_income_ttm"], 40.0)
        self.assertAlmostEqual(r_2024q1["price"], 10000.0)
        self.assertAlmostEqual(r_2024q1["per"], 10000.0 / 0.04, places=4)

    def test_valuation_stats_and_window_filter(self):
        df_prices = build_price_df()
        ttm_series, _ = calculator.calculate_ttm_series(self.series, self.labels)
        records = calculator.calculate_historical_valuation(self.series, ttm_series, self.labels, df_prices, 1000.0)
        recent = calculator.filter_valuation_records_by_price_window(records, df_prices)
        self.assertTrue(all(r["date"] >= df_prices.index.min() for r in recent))
        self.assertLess(len(recent), len(records))

        stats = calculator.calculate_valuation_stats(records)
        self.assertIsNotNone(stats["pbr"])
        self.assertGreaterEqual(stats["pbr"]["max"], stats["pbr"]["median"])
        self.assertGreaterEqual(stats["pbr"]["median"], stats["pbr"]["min"])
        self.assertTrue(0.0 <= stats["pbr"]["percentile"] <= 100.0)

        toy = [{"per": 10.0, "pbr": 0.0, "psr": 0.0}, {"per": 20.0, "pbr": 0.0, "psr": 0.0}, {"per": 30.0, "pbr": 0.0, "psr": 0.0}]
        toy_stats = calculator.calculate_valuation_stats(toy)
        self.assertEqual(toy_stats["per"]["median"], 20.0)
        self.assertEqual(toy_stats["per"]["percentile"], 100.0)
        self.assertIsNone(toy_stats["pbr"])

    def test_peer_summary(self):
        ttm_series, ttm_labels = calculator.calculate_ttm_series(self.series, self.labels)
        df_prices = build_price_df()
        records = calculator.calculate_historical_valuation(self.series, ttm_series, self.labels, df_prices, 1000.0)
        recent = calculator.filter_valuation_records_by_price_window(records, df_prices)
        summary = calculator.summarize_latest_ttm(
            self.series, ttm_series, ttm_labels, "3Q26",
            shares=1000.0, price=18000.0, valuation_records=recent,
        )
        self.assertIsNotNone(summary)
        self.assertAlmostEqual(summary["revenue_ttm"], 630.0)
        self.assertAlmostEqual(summary["revenue_growth_yoy"], (630.0 / 530.0 - 1.0) * 100.0, places=6)
        self.assertAlmostEqual(summary["operating_margin"], 75.0 / 630.0 * 100.0, places=6)
        self.assertAlmostEqual(summary["roe"], 70.0 / 780.0 * 100.0, places=6)
        self.assertAlmostEqual(summary["per"], 18000.0 * 1000.0 / 70.0, places=4)
        self.assertAlmostEqual(summary["pbr"], 18000.0 * 1000.0 / 780.0, places=4)
        self.assertAlmostEqual(summary["psr"], 18000.0 * 1000.0 / 630.0, places=4)

    def test_2027_all_empty_is_safe(self):
        results = {
            "1Q27": {"year": 2027, "report_code": "11013", "df": pd.DataFrame()},
            "2Q27": {"year": 2027, "report_code": "11012", "df": pd.DataFrame()},
            "3Q27": {"year": 2027, "report_code": "11014", "df": pd.DataFrame()},
            "4Q27": {"year": 2027, "report_code": "11011", "df": pd.DataFrame()},
        }
        series, labels = calculator.process_data_series(results, 2027, 2027)
        self.assertEqual(series, {})
        self.assertEqual(labels, [])
        ttm_series, ttm_labels = calculator.calculate_ttm_series(series, labels)
        self.assertEqual(ttm_series, {})
        self.assertEqual(ttm_labels, [])
        annual_series, annual_labels = calculator.calculate_annual_series(series, labels)
        self.assertEqual(annual_series, {})
        self.assertEqual(annual_labels, [])
        val = calculator.calculate_historical_valuation(series, ttm_series, labels, pd.DataFrame(), 0.0)
        self.assertEqual(val, [])

    def test_2027_with_2026_q4_disclosed(self):
        results = build_synthetic_results()
        # 4Q26 공시 데이터 추가 (2026 연간 revenue 110+160+180+190 = 640)
        results["4Q26"] = {
            "year": 2026,
            "report_code": "11011",
            "df": _quarter_df(3, [
                {"rev": 110, "op": 22, "net": 18},
                {"rev": 160, "op": 18, "net": 17},
                {"rev": 180, "op": 15, "net": 15},
                {"rev": 190, "op": 25, "net": 20},
            ], [
                {"assets": 1350, "liab": 650, "equity": 700, "cash": 140, "debt": 105, "inv": 85},
                {"assets": 1400, "liab": 660, "equity": 740, "cash": 150, "debt": 110, "inv": 90},
                {"assets": 1450, "liab": 670, "equity": 780, "cash": 160, "debt": 115, "inv": 95},
                {"assets": 1500, "liab": 680, "equity": 820, "cash": 170, "debt": 120, "inv": 100},
            ]),
        }
        series, labels = calculator.process_data_series(results, 2026, 2027)
        self.assertEqual(labels[0], "1Q26")
        self.assertEqual(labels[-1], "4Q26")
        self.assertNotIn("1Q27", labels)
        annual_series, annual_labels = calculator.calculate_annual_series(series, labels)
        self.assertEqual(annual_labels, ["2026년"])
        self.assertAlmostEqual(annual_series["2026년"]["revenue"], 640.0)

    def test_display_table(self):
        df = calculator.generate_display_table(self.series, self.labels, 1.0, "원")
        self.assertEqual(set(df["구분"]), {"이익지표", "재무상태표"})
        self.assertEqual(len(df), 20)
        self.assertIn("3Q26", df.columns)


class DbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "sub", "finance_cache.db")
        db.init_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_creates_dir_and_file(self):
        self.assertTrue(os.path.exists(self.db_path))

    def test_finstate_roundtrip_and_overwrite(self):
        self.assertIsNone(db.get_finstate("00126380", 2025, "11013", db_path=self.db_path))
        records = [{"account_nm": "매출액", "thstrm_amount": "1,000"}]
        db.set_finstate("00126380", 2025, "11013", records, db_path=self.db_path)
        got = db.get_finstate("00126380", 2025, "11013", db_path=self.db_path)
        self.assertEqual(got["records"], records)
        self.assertTrue(got["fetched_at"])

        # 빈 결과(미공시)도 캐시되는지, 덮어쓰기 동작 확인
        db.set_finstate("00126380", 2026, "11011", [], db_path=self.db_path)
        empty = db.get_finstate("00126380", 2026, "11011", db_path=self.db_path)
        self.assertEqual(empty["records"], [])

        db.set_finstate("00126380", 2025, "11013", [{"account_nm": "수익"}], db_path=self.db_path)
        self.assertEqual(db.count_finstate(db_path=self.db_path), 2)
        self.assertEqual(db.get_finstate("00126380", 2025, "11013", db_path=self.db_path)["records"], [{"account_nm": "수익"}])

    def test_shares_stockcode_prices_meta(self):
        db.set_shares("00126380", 2025, "11011", 5919637922.0, db_path=self.db_path)
        self.assertEqual(db.get_shares("00126380", 2025, "11011", db_path=self.db_path)["shares"], 5919637922.0)

        db.set_stock_code("00126380", "005930", db_path=self.db_path)
        self.assertEqual(db.get_stock_code("00126380", db_path=self.db_path)["stock_code"], "005930")

        price_records = [{"date": "2026-12-26", "close": 123000.0, "change": 0.01}]
        db.set_prices("005930", "2026-01-01", "2026-12-27", price_records, db_path=self.db_path)
        self.assertEqual(
            db.get_prices("005930", "2026-01-01", "2026-12-27", db_path=self.db_path)["records"],
            price_records,
        )

        db.set_meta("corp_codes", [{"corp_code": "00126380", "corp_name": "삼성전자"}], db_path=self.db_path)
        self.assertEqual(db.get_meta("corp_codes", db_path=self.db_path)["payload"][0]["corp_name"], "삼성전자")

    def test_hours_since(self):
        now = datetime.datetime(2026, 12, 27, 12, 0, tzinfo=datetime.timezone.utc)
        self.assertAlmostEqual(db.hours_since("2026-12-27T09:00:00+00:00", now=now), 3.0)
        self.assertEqual(db.hours_since(None, now=now), float("inf"))


class DartClientCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "finance_cache.db")
        db.init_db(self.db_path)
        self.env_patch = mock.patch.dict(os.environ, {"FINANCE_DB_PATH": self.db_path})
        self.env_patch.start()
        # 테스트 실행 연도와 무관하게 '현재 연도=2026'으로 고정 (캐시 정책 검증)
        self.year_patch = mock.patch.object(dart_client.config, "get_current_year", return_value=2026)
        self.year_patch.start()

        self.finstate_calls = []
        self.report_calls = []
        self.corp_codes = pd.DataFrame([
            {"corp_code": "00126380", "corp_name": "삼성전자", "stock_code": "005930", "modify_date": "20260101"},
            {"corp_code": "00000001", "corp_name": "비상장테스트", "stock_code": " ", "modify_date": "20260101"},
        ])

        outer = self

        class FakeDart:
            def __init__(self, api_key):
                self.api_key = api_key
                self.corp_codes = outer.corp_codes

            def finstate_all(self, corp_code, year, report_code, fs_div="CFS"):
                outer.finstate_calls.append((corp_code, int(year), report_code))
                if int(year) == 2026 and report_code == "11011" and not getattr(outer, "return_2026_q4", False):
                    return pd.DataFrame()
                return pd.DataFrame([{
                    "account_id": "ifrs-full_Revenue", "account_nm": "매출액", "sj_div": "IS",
                    "thstrm_amount": "1,000", "thstrm_add_amount": "",
                }])

            def report(self, corp_code, key_word, year, report_code):
                outer.report_calls.append((corp_code, key_word, int(year), report_code))
                return pd.DataFrame([{"se": "보통주", "istc_totqy": "1,234,567", "distb_stock_co": "1,000"}])

        self.fake_reader_factory = lambda api_key: FakeDart(api_key)
        self.reader_patch = mock.patch.object(dart_client, "_create_reader", side_effect=self.fake_reader_factory)
        self.reader_patch.start()

    def tearDown(self):
        self.reader_patch.stop()
        self.year_patch.stop()
        self.env_patch.stop()
        self.tmp.cleanup()

    def test_finstate_cache_and_refresh_policy(self):
        df1 = dart_client.get_finstate("KEY", "00126380", 2024, "11013")
        self.assertFalse(df1.empty)
        self.assertEqual(len(self.finstate_calls), 1)
        # 캐시 히트 (같은 요청)
        dart_client.get_finstate("KEY", "00126380", 2024, "11013")
        self.assertEqual(len(self.finstate_calls), 1)

        # 과거 연도(2024)는 refresh=True여도 캐시 유지
        dart_client.get_finstate("KEY", "00126380", 2024, "11013", refresh=True)
        self.assertEqual(len(self.finstate_calls), 1)

        # 전년도 이내(2025 ≥ current_year-1)는 refresh=True면 재조회
        dart_client.get_finstate("KEY", "00126380", 2025, "11013")
        self.assertEqual(len(self.finstate_calls), 2)
        dart_client.get_finstate("KEY", "00126380", 2025, "11013", refresh=True)
        self.assertEqual(len(self.finstate_calls), 3)

    def test_empty_result_cache_ttl_and_refresh(self):
        # 2026 4Q 미공시 → 빈 결과 캐시
        df = dart_client.get_finstate("KEY", "00126380", 2026, "11011")
        self.assertTrue(df.empty)
        self.assertEqual(len(self.finstate_calls), 1)
        # 24시간 이내 빈 캐시는 재사용
        dart_client.get_finstate("KEY", "00126380", 2026, "11011")
        self.assertEqual(len(self.finstate_calls), 1)
        # refresh=True(최근 연도) → 재조회
        dart_client.get_finstate("KEY", "00126380", 2026, "11011", refresh=True)
        self.assertEqual(len(self.finstate_calls), 2)

        # 오래된 빈 캐시는 refresh 없이도 재조회해 새 공시를 반영
        db.set_finstate("00126380", 2026, "11011", [], fetched_at="2020-01-01T00:00:00+00:00")
        self.return_2026_q4 = True
        df_new = dart_client.get_finstate("KEY", "00126380", 2026, "11011")
        self.assertFalse(df_new.empty)
        self.assertEqual(len(self.finstate_calls), 3)

    def test_shares_cached(self):
        shares = dart_client.get_shares_outstanding("KEY", "00126380", 2025, "11011")
        self.assertEqual(shares, 1234567.0)
        self.assertEqual(len(self.report_calls), 1)
        dart_client.get_shares_outstanding("KEY", "00126380", 2025, "11011")
        self.assertEqual(len(self.report_calls), 1)
        # 최근 연도 refresh=True → 재조회
        dart_client.get_shares_outstanding("KEY", "00126380", 2025, "11011", refresh=True)
        self.assertEqual(len(self.report_calls), 2)

    def test_corp_codes_and_normalize(self):
        df = dart_client.get_corp_codes("KEY")
        self.assertEqual(len(df), 2)
        self.assertEqual(df.loc[0, "stock_code"], "005930")
        self.assertEqual(df.loc[1, "stock_code"], "")

        normalized = dart_client._normalize_corp_codes_df(pd.DataFrame([
            {"corp_code": "126380", "corp_name": "삼성전자", "stock_code": "5930", "modify_date": "20260101"},
            {"corp_code": 26380, "corp_name": "테스트", "stock_code": None, "modify_date": "20260101"},
        ]))
        self.assertEqual(list(normalized["corp_code"]), ["00126380", "00026380"])
        self.assertEqual(list(normalized["stock_code"]), ["005930", ""])

        sc = dart_client.resolve_stock_code("KEY", "00126380", corp_codes=df)
        self.assertEqual(sc, "005930")
        # SQLite stock_code 캐시 확인
        self.assertEqual(db.get_stock_code("00126380")["stock_code"], "005930")

    def test_prepare_price_df(self):
        records = [
            {"date": "2026-12-24", "close": 120000.0, "change": 0.01},
            {"date": "2026-12-26", "close": 123000.0, "change": -0.02},
        ]
        df = dart_client.prepare_price_df(pd.DataFrame(records))
        self.assertEqual(len(df), 2)
        self.assertEqual(list(df.columns), ["Close", "Change"])
        self.assertEqual(df.index.name, "Date")
        self.assertEqual(float(df.iloc[-1]["Close"]), 123000.0)
        self.assertTrue(dart_client.prepare_price_df(pd.DataFrame()).empty)

    def test_fetch_all_quarters_marks_errors(self):
        def failing_reader(api_key):
            class Bad:
                corp_codes = self.corp_codes
                def finstate_all(self, *a, **k):
                    raise RuntimeError("boom")
            return Bad()

        with mock.patch.object(dart_client, "_create_reader", side_effect=failing_reader):
            results = dart_client.fetch_all_quarters_concurrently("KEY", "00999999", 2025, 2025)
        self.assertEqual(len(results), 4)
        for info in results.values():
            self.assertTrue(info["df"].empty)
            self.assertIn("boom", info.get("error", ""))


class AiSummaryTest(unittest.TestCase):
    def test_missing_key_fallback(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GEMINI_MODEL": ""}, clear=False):
            ok, text, model = ai_summary.generate_insight("some context")
        self.assertFalse(ok)
        self.assertIn("GEMINI_API_KEY", text)
        self.assertEqual(model, config.DEFAULT_GEMINI_MODEL)

    def test_model_override(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GEMINI_MODEL": "gemini-2.5-pro"}, clear=False):
            ok, text, model = ai_summary.generate_insight("some context")
        self.assertFalse(ok)
        self.assertEqual(model, "gemini-2.5-pro")

    def test_empty_context_fallback(self):
        ok, text, _ = ai_summary.generate_insight("", api_key="dummy-not-used")
        self.assertFalse(ok)
        self.assertIn("요약할 재무 데이터가 없습니다", text)

    def test_model_fallback_on_404(self):
        calls = []

        class FakeModels:
            def generate_content(self, model, contents, config):
                calls.append(model)
                if model == "gemini-2.5-flash":
                    raise RuntimeError(
                        "404 NOT_FOUND: This model models/gemini-2.5-flash is no longer available to new users"
                    )
                return type("Resp", (), {"text": "### 실적 모멘텀\n본문"})()

        class FakeClient:
            def __init__(self, api_key):
                self.models = FakeModels()

        class FakeGenai:
            Client = FakeClient

        class FakeTypes:
            @staticmethod
            def GenerateContentConfig(**kwargs):
                return kwargs

        with mock.patch.object(ai_summary, "_load_genai_sdk", return_value=(FakeGenai, FakeTypes)), \
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GEMINI_MODEL": ""}, clear=False):
            ok, text, used = ai_summary.generate_insight("ctx", api_key="dummy", model="gemini-2.5-flash")
        self.assertTrue(ok)
        self.assertEqual(used, config.GEMINI_FALLBACK_MODELS[0])
        self.assertEqual(calls, ["gemini-2.5-flash", config.GEMINI_FALLBACK_MODELS[0]])

    def test_non_404_error_not_retried(self):
        calls = []

        class FakeModels:
            def generate_content(self, model, contents, config):
                calls.append(model)
                raise RuntimeError("403 PERMISSION_DENIED invalid api key")

        class FakeClient:
            def __init__(self, api_key):
                self.models = FakeModels()

        class FakeGenai:
            Client = FakeClient

        class FakeTypes:
            @staticmethod
            def GenerateContentConfig(**kwargs):
                return kwargs

        with mock.patch.object(ai_summary, "_load_genai_sdk", return_value=(FakeGenai, FakeTypes)):
            ok, text, used = ai_summary.generate_insight("ctx", api_key="dummy", model="gemini-3.5-flash-lite")
        self.assertFalse(ok)
        self.assertEqual(len(calls), 1)
        self.assertIn("Gemini 호출 중 오류", text)

    def test_all_models_unavailable(self):
        calls = []

        class FakeModels:
            def generate_content(self, model, contents, config):
                calls.append(model)
                raise RuntimeError(f"404 NOT_FOUND: model {model} not found")

        class FakeClient:
            def __init__(self, api_key):
                self.models = FakeModels()

        class FakeGenai:
            Client = FakeClient

        class FakeTypes:
            @staticmethod
            def GenerateContentConfig(**kwargs):
                return kwargs

        with mock.patch.object(ai_summary, "_load_genai_sdk", return_value=(FakeGenai, FakeTypes)):
            ok, text, used = ai_summary.generate_insight("ctx", api_key="dummy", model="gemini-3.5-flash-lite")
        self.assertFalse(ok)
        self.assertIn("대체 모델", text)
        self.assertEqual(len(calls), 1 + len(config.GEMINI_FALLBACK_MODELS))

    def test_build_context_sections(self):
        results = build_synthetic_results()
        series, labels = calculator.process_data_series(results, 2024, 2027)
        ttm_series, ttm_labels = calculator.calculate_ttm_series(series, labels)
        df_prices = build_price_df()
        records = calculator.calculate_historical_valuation(series, ttm_series, labels, df_prices, 1000.0)
        recent = calculator.filter_valuation_records_by_price_window(records, df_prices)
        context = ai_summary.build_context(
            corp_name="테스트기업", stock_code="005930", corp_code="00126380",
            q_labels=labels, quarterly_series=series, ttm_series=ttm_series, ttm_labels=ttm_labels,
            latest_label="3Q26", valuation_records=recent, shares=1000.0, price=18000.0,
        )
        self.assertIn("최근 8분기 실적", context)
        self.assertIn("TTM 요약 (3Q26 기준", context)
        self.assertIn("역사적 밸류에이션 분포", context)
        self.assertIn("PER", context)
        self.assertIn("PSR", context)
        self.assertNotIn("1Q24 |", context)  # 최근 8분기만 포함(1Q24 제외)
        self.assertIn("3Q26 |", context)

        # 비상장(종목코드 없음) 컨텍스트도 오류 없이 생성
        ctx2 = ai_summary.build_context(
            corp_name="비상장사", q_labels=labels, quarterly_series=series,
            ttm_series=ttm_series, ttm_labels=ttm_labels, latest_label="3Q26",
        )
        self.assertIn("비상장", ctx2)


class ChartsTest(unittest.TestCase):
    def test_charts_build(self):
        results = build_synthetic_results()
        series, labels = calculator.process_data_series(results, 2024, 2027)
        ttm_series, _ = calculator.calculate_ttm_series(series, labels)
        df_prices = build_price_df()
        records = calculator.calculate_historical_valuation(series, ttm_series, labels, df_prices, 1000.0)

        fig_is = charts.create_financial_chart(series, labels, ["revenue", "operating_income", "operating_margin"], 1e8, "억 원")
        self.assertGreaterEqual(len(fig_is.data), 3)

        fig_val = charts.create_valuation_chart(df_prices, records)
        self.assertEqual(len(fig_val.data), 3)

        peer_df = pd.DataFrame([
            {"종목명": "A", "roe": 10.0, "pbr": 1.2, "operating_margin": 15.0, "per": 12.0, "market_cap": 1e12},
            {"종목명": "B", "roe": 20.0, "pbr": 2.4, "operating_margin": 25.0, "per": 18.0, "market_cap": 5e11},
        ])
        fig_sc = charts.create_peer_scatter(peer_df, "roe", "pbr", size_col="market_cap", x_title="ROE", y_title="PBR")
        self.assertEqual(len(fig_sc.data), 2)
        self.assertTrue(charts.create_peer_scatter(pd.DataFrame(), "x", "y").data == ())


class RegressionFixTest(unittest.TestCase):
    def test_db_recovers_after_external_delete_and_concurrent_init(self):
        import concurrent.futures

        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "cache.db")
            db.init_db(db_path)
            db.set_finstate("00126380", 2025, "11013", [{"account_nm": "매출액"}], db_path=db_path)
            self.assertEqual(db.count_finstate(db_path=db_path), 1)

            # 외부에서 DB 파일 삭제 시 _connect가 스키마를 자동 재생성해야 함
            for suffix in ("", "-wal", "-shm", "-journal"):
                p = db_path + suffix
                if os.path.exists(p):
                    os.remove(p)

            def worker(idx):
                db.set_finstate("00126380", 2020 + idx, "11013", [{"idx": idx}], db_path=db_path)
                return db.get_finstate("00126380", 2020 + idx, "11013", db_path=db_path)

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                results = list(ex.map(worker, range(8)))
            self.assertEqual(len(results), 8)
            self.assertTrue(all(r and r["records"] for r in results))

    def test_fetch_all_quarters_skips_reader_when_all_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "cache.db")
            db.init_db(db_path)
            for rcode in config.REPORT_CODES.values():
                db.set_finstate("00126380", 2024, rcode, [{"account_nm": "매출액"}], db_path=db_path)

            created = []
            with mock.patch.dict(os.environ, {"FINANCE_DB_PATH": db_path}), \
                    mock.patch.object(dart_client.config, "get_current_year", return_value=2026), \
                    mock.patch.object(dart_client, "_create_reader", side_effect=lambda k: created.append(k)):
                results = dart_client.fetch_all_quarters_concurrently("KEY", "00126380", 2024, 2024)
            self.assertEqual(len(results), 4)
            self.assertEqual(created, [])

    def test_prepare_price_df_drops_nan_close_and_normalizes_numeric_stock_code(self):
        records = [
            {"date": "2026-12-24", "close": 120000.0, "change": 0.01},
            {"date": "2026-12-26", "close": None, "change": 0.0},
        ]
        df = dart_client.prepare_price_df(pd.DataFrame(records))
        self.assertEqual(len(df), 1)
        self.assertEqual(float(df.iloc[-1]["Close"]), 120000.0)

        norm = dart_client._normalize_corp_codes_df(pd.DataFrame([
            {"corp_code": 126380, "corp_name": "삼성전자", "stock_code": 5930},
            {"corp_code": 1, "corp_name": "비상장", "stock_code": float("nan")},
        ]))
        self.assertEqual(list(norm["stock_code"]), ["005930", ""])

    def test_valuation_stats_handles_none_latest(self):
        records = [
            {"per": 10.0, "pbr": 1.0, "psr": 2.0},
            {"per": None, "pbr": 1.5, "psr": None},
        ]
        stats = calculator.calculate_valuation_stats(records)
        self.assertEqual(stats["per"]["current"], 0.0)
        self.assertIsNone(stats["per"]["percentile"])
        self.assertEqual(stats["pbr"]["current"], 1.5)

    def test_ai_config_does_not_expose_key_and_masks_errors_and_retries_404_without_model_word(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "secret-test-key-123", "GEMINI_MODEL": ""}, clear=False):
            cfg = ai_summary.get_config()
        self.assertTrue(cfg["has_key"])
        self.assertNotIn("api_key", cfg)

        calls = []

        class FakeModels:
            def generate_content(self, model, contents, config):
                calls.append(model)
                if len(calls) == 1:
                    raise RuntimeError("404 NOT_FOUND: Requested entity was not found.")
                raise RuntimeError("403 PERMISSION_DENIED for key secret-test-key-123")

        class FakeClient:
            def __init__(self, api_key):
                self.models = FakeModels()

        class FakeGenai:
            Client = FakeClient

        class FakeTypes:
            @staticmethod
            def GenerateContentConfig(**kwargs):
                return kwargs

        with mock.patch.object(ai_summary, "_load_genai_sdk", return_value=(FakeGenai, FakeTypes)):
            ok, text, _ = ai_summary.generate_insight("ctx", api_key="secret-test-key-123", model="gemini-3.5-flash-lite")
        self.assertFalse(ok)
        self.assertEqual(len(calls), 2)  # 404 without "model" word triggered fallback
        self.assertNotIn("secret-test-key-123", text)
        self.assertIn("***", text)


if __name__ == "__main__":
    unittest.main()
