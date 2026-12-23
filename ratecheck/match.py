"""뽑은 금리 주장을 금감원 공시와 맞춘다."""
from collections import defaultdict

from .banks import norm

PRODUCT_OF = {"depositProductsSearch": "deposit", "savingProductsSearch": "saving"}
TOLERANCE = 0.005  # 같은 금리로 보는 차이(%p)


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
            rows[key].append({
                "product": product, "name": b.get("fin_prdt_nm"), "months": months,
                "base": o.get("intr_rate"), "max": o.get("intr_rate2"),
                "disclosed": b.get("dcls_strt_day"),
            })
    return rows, names


def check(claim, rows):
    """주장 하나의 판정.

    match: 그 은행이 지금 공시한 금리 가운데 같은 수치가 있다.
    differ: 그 은행의 공시에 같은 수치가 없다(가장 가까운 공시 금리와 차이를 함께 준다).
    no_disclosure: 공시에 그 은행이 없다.
    no_bank: 답변에서 어느 은행의 금리인지 짚지 못했다.
    out_of_scope: 파킹통장처럼 이 공시가 다루지 않는 상품이다.
    """
    if claim["product"] == "parking":
        return {"verdict": "out_of_scope"}
    if not claim["bank_key"]:
        return {"verdict": "no_bank"}
    cand = rows.get(claim["bank_key"])
    if not cand:
        return {"verdict": "no_disclosure"}
    # 상품 종류와 기간을 답변이 밝혔으면 그 안에서만 맞춘다. 좁혀서 남는 게 없으면 좁히지 않는다.
    for field in ("product", "months"):
        if claim.get(field):
            narrowed = [r for r in cand if r[field] == claim[field]]
            cand = narrowed or cand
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
    if best is None:
        return {"verdict": "no_disclosure"}
    best["verdict"] = "match" if abs(best["diff"]) <= TOLERANCE else "differ"
    return best
