"""실제 AI 답변(GenRank.com 2026-12-20 주)에서 가져온 문장으로 뽑기와 맞추기를 확인한다."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ratecheck import claims, match  # noqa: E402
from ratecheck.banks import norm  # noqa: E402

NAMES = ["SC제일은행", "전북은행", "부산은행", "광주은행", "우리은행", "우리", "카카오뱅크", "케이뱅크", "KB국민은행"]


def got(text):
    return [(c.bank, c.rate, c.kind) for c in claims.extract(text, NAMES)]


class Extract(unittest.TestCase):
    def test_base_and_max_in_one_sentence(self):
        self.assertEqual(
            got("**SC제일은행 e-그린세이브예금**은 12개월 기준 기본금리 연 4.05%, 최고 연 4.25%입니다"),
            [("SC제일은행", 4.05, "base"), ("SC제일은행", 4.25, "max")])

    def test_each_rate_goes_to_the_bank_before_it(self):
        self.assertEqual(
            got("광주은행 디지털예금(최고 4.30%), 부산은행 Only One 주거래 우대예금(4.20%), 전북은행 JB 1·2·3 정기예금(4.10%) 등이 상위권이었습니다"),
            [("광주은행", 4.3, "max"), ("부산은행", 4.2, "unknown"), ("전북은행", 4.1, "unknown")])

    def test_short_name_inside_product_name_is_not_a_bank(self):
        self.assertEqual(
            got("케이뱅크 마이키즈 적금과 카카오뱅크 우리아이적금은 기본 3.00%, 최고 7.00%입니다"),
            [("카카오뱅크", 3.0, "base"), ("카카오뱅크", 7.0, "max")])

    def test_skips_tax_ranges_groups_and_source_lists(self):
        self.assertEqual(got("이자소득세(15.4%)를 떼고 받게 됩니다."), [])
        self.assertEqual(got("5대 은행 대표 금리는 12월 중 연 3.6~3.75% 수준입니다."), [])
        self.assertEqual(got("[2] [예금, 적금 이자 높은 은행 (ft. 최대 연 5.1%)](https://blog.naver.com/x/1)"), [])
        self.assertEqual(got("인터넷은행 예금은 연 3%대 금리를 제공합니다"), [])

    def test_table_row(self):
        self.assertEqual(got("| 정기예금 | 전북은행 | JB 1·2·3 정기예금 | 4.20% |"), [("전북은행", 4.2, "unknown")])

    def test_product_and_term(self):
        c = claims.extract("12월 19일 기준 12개월 만기 정기예금 최고금리는 SC제일은행의 연 4.25%였습니다", NAMES)[0]
        self.assertEqual((c.product, c.months), ("deposit", 12))


class Match(unittest.TestCase):
    # 금감원 응답의 모양을 본뜬 시험용 값. 실제 공시 금리가 아니다.
    FILES = [{"endpoint": "depositProductsSearch", "group": "020000",
              "baseList": [{"fin_co_no": "1", "fin_prdt_cd": "A", "kor_co_nm": "한국스탠다드차타드은행",
                            "fin_prdt_nm": "시험예금", "dcls_strt_day": "20261201"}],
              "optionList": [{"fin_co_no": "1", "fin_prdt_cd": "A", "save_trm": "12", "intr_rate": 4.05, "intr_rate2": 4.25},
                             {"fin_co_no": "1", "fin_prdt_cd": "A", "save_trm": "6", "intr_rate": 3.5, "intr_rate2": 3.7}]}]

    def setUp(self):
        self.rows, _ = match.index(self.FILES)

    def claim(self, **kw):
        base = {"bank": "SC제일은행", "bank_key": norm("SC제일은행"), "rate": 4.25, "kind": "max", "product": "deposit",
                "months": 12, "text": "SC제일은행 시험예금은 최고 연 4.25%입니다"}
        return {**base, **kw}

    def test_same_rate_matches(self):
        self.assertEqual(match.check(self.claim(), self.rows)["verdict"], "match")

    def test_other_rate_differs_with_gap(self):
        r = match.check(self.claim(rate=4.4), self.rows)
        self.assertEqual((r["verdict"], r["disclosed_rate"], r["diff"]), ("differ", 4.25, 0.15))

    def test_max_claim_is_not_matched_against_base_rate(self):
        self.assertEqual(match.check(self.claim(rate=4.05), self.rows)["verdict"], "differ")

    def test_term_narrows(self):
        self.assertEqual(match.check(self.claim(rate=3.7, months=12), self.rows)["verdict"], "differ")
        self.assertEqual(match.check(self.claim(rate=3.7, months=6), self.rows)["verdict"], "match")

    def test_product_named_differently_in_text_is_found(self):
        self.assertEqual(match.squash("JB 1·2·3 정기예금"), match.squash("JB 123 정기예금\n (만기일시지급식)"))

    def test_unlisted_product_is_not_called_wrong(self):
        r = match.check(self.claim(rate=4.4, text="SC제일은행 첫거래우대예금은 최고 연 4.40%입니다"), self.rows)
        self.assertEqual(r["verdict"], "not_listed")

    def test_unnamed_product_matches_any_rate_of_the_bank(self):
        r = match.check(self.claim(text="SC제일은행이 연 4.25%로 가장 높았습니다"), self.rows)
        self.assertEqual(r["verdict"], "match")

    def test_unknown_bank_missing_bank_and_parking(self):
        self.assertEqual(match.check(self.claim(bank_key=norm("하나증권")), self.rows)["verdict"], "no_disclosure")
        self.assertEqual(match.check(self.claim(bank=None, bank_key=None), self.rows)["verdict"], "no_bank")
        self.assertEqual(match.check(self.claim(product="parking"), self.rows)["verdict"], "out_of_scope")


if __name__ == "__main__":
    unittest.main()
