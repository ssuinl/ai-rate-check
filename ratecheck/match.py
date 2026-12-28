"""뽑은 금리 주장을 금감원 공시와 맞춘다."""
import re
from collections import defaultdict

from .banks import norm

PRODUCT_OF = {"depositProductsSearch": "deposit", "savingProductsSearch": "saving"}
TOLERANCE = 0.005  # 같은 금리로 보는 차이(%p)

_PAREN = re.compile(r"\([^)]*\)")
_KEEP = re.compile(r"[^0-9a-z가-힣]")


def squash(s):
    """상품 이름 비교용 표기: 괄호 속 설명, 공백, 기호를 떼고 소문자로. 'JB 1·2·3 정기예금' 과 'JB 123 정기예금 (만기일시지급식)' 이 같아진다."""
    return _KEEP.sub("", _PAREN.sub("", s or "").lower())


def index(finlife_files):
    """공시 파일들을 은행별 금리 줄로 편다. 한 줄 = 한 상품의 한 기간."""
    rows = defaultdict(list)
    names = {}
    for f in finlife_files:
        product = PRODUCT_OF.get(f["endpoint"])
        base = {(b["fin_co_no"], b["fin_prdt_cd"]): b for b in f["baseList"]}
        for o in f["optionList"]:
            b = base.get((o["fin_co_no"], o["fin_prdt_cd"]))
            if not b:
                continue
            key = norm(b["kor_co_nm"])
            names[key] = b["kor_co_nm"]
            try:
                months = int(o.get("save_trm"))
            except (TypeError, ValueError):
                months = None
            name = " ".join((b.get("fin_prdt_nm") or "").split())
            rows[key].append({
                "product": product, "name": name, "name_key": squash(name), "months": months,
                "base": o.get("intr_rate"), "max": o.get("intr_rate2"),
                "disclosed": b.get("dcls_strt_day"),
            })
    return rows, names


def _named(text, cand):
    """문장에 이름이 나오는 공시 상품의 줄들. 여러 이름이 나오면 가장 긴 이름만 친다
    ('비대면정기예금' 이 있으면 그 안의 '정기예금' 은 치지 않는다)."""
    t = squash(text)
    hits = {r["name_key"] for r in cand if len(r["name_key"]) >= 4 and r["name_key"] in t}
    if not hits:
        return []
    # 짧은 이름이 긴 이름에 포함된 경우만 제거한다. 서로 다른 상품 두 개가
    # 나온 문장을 가장 긴 이름 하나에 몰아주지 않는다.
    hits = {k for k in hits if not any(k != other and k in other for other in hits)}
    return [r for r in cand if r["name_key"] in hits]


def _nearest(claim, cand):
    fields = {"max": ("max",), "base": ("base",)}.get(claim["kind"], ("base", "max"))
    best = None
    for r in cand:
        for f in fields:
            v = r.get(f)
            if v is None:
                continue
            diff = round(claim["rate"] - float(v), 2)
            if best is None or abs(diff) < abs(best["diff"]):
                best = {"diff": diff, "disclosed_rate": float(v), "field": f,
                        "product_name": r["name"], "months": r["months"], "disclosed": r["disclosed"]}
    return best


def check(claim, rows):
    """주장 하나의 판정.

    match: 은행·상품·기간이 확인되고 같은 금리(종류가 불명이면 기본/최고 중 하나)가 있다.
    differ: 같은 은행·상품·기간에서 공시 금리와 다르다.
    uncertain: 상품 또는 기간을 확정하지 못했거나 같은 기간의 공시 옵션이 없다.
    not_listed: 그 은행은 공시에 있지만 해당 상품을 찾지 못했다. AI가 틀렸다는 뜻이 아니다.
    no_disclosure: 공시에 그 은행이 없다(증권사, 신협, 새마을금고 등).
    no_bank: 답변에서 어느 은행의 금리인지 짚지 못했다.
    out_of_scope: 파킹통장처럼 이 공시가 다루지 않는 상품이다.
    """
    if claim["product"] == "parking":
        return {"verdict": "out_of_scope"}
    if not claim["bank_key"]:
        return {"verdict": "no_bank"}
    bank_rows = rows.get(claim["bank_key"])
    if not bank_rows:
        return {"verdict": "no_disclosure"}
    context = claim.get("context") or claim.get("text", "")
    named = _named(context, bank_rows)
    if claim.get("product"):
        named = [r for r in named if r["product"] == claim["product"]]
    if len({(r["product"], r["name_key"]) for r in named}) > 1:
        return {"verdict": "uncertain", "reason": "multiple_products"}
    if not named:
        # 은행 전체에서 같은 수치가 나와도 주장한 상품의 검증 성공은 아니다.
        candidates = [r for r in bank_rows if not claim.get("product") or r["product"] == claim["product"]]
        if claim.get("months"):
            candidates = [r for r in candidates if r["months"] == claim["months"]]
        best = _nearest(claim, candidates)
        if best and abs(best["diff"]) <= TOLERANCE:
            return {**best, "verdict": "uncertain", "reason": "product_unconfirmed", "named_product": False}
        return {"verdict": "not_listed"}
    if not claim.get("months"):
        return {"verdict": "uncertain", "reason": "term_unconfirmed", "named_product": True,
                "product_name": named[0]["name"]}
    cand = [r for r in named if r["months"] == claim["months"]]
    if not cand:
        return {"verdict": "uncertain", "reason": "term_not_listed", "named_product": True}
    best = _nearest(claim, cand)
    if best is None:
        return {"verdict": "uncertain", "reason": "rate_unavailable", "named_product": True}
    best["verdict"] = "match" if abs(best["diff"]) <= TOLERANCE else "differ"
    best["named_product"] = True
    return best
