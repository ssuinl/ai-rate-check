"""가장 최근 측정 주의 AI 답변에서 금리 주장을 뽑아 가장 최근 공시와 맞추고 reports/<측정 주>.md 를 쓴다.

공시 파일이 아직 없으면 뽑은 주장만 적는다.
"""
import argparse
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ratecheck import claims as claims_mod, match  # noqa: E402
from ratecheck.banks import norm  # noqa: E402

REASONS = {"multiple_products": "복수 상품", "product_unconfirmed": "상품명 미확인",
           "term_unconfirmed": "만기 미확인", "term_not_listed": "해당 만기 공시 없음", "rate_unavailable": "공시 금리 없음"}
LABEL = {"match": "공시와 같음", "differ": "같은 상품인데 공시와 다름", "not_listed": "공시 목록에서 상품을 못 찾음",
         "uncertain": "상품·기간 등 확인 필요", "no_disclosure": "공시에 은행 없음", "no_bank": "은행을 못 짚음", "out_of_scope": "공시 범위 밖(파킹통장)"}


def latest(folder):
    days = sorted(p for p in folder.iterdir() if p.is_dir()) if folder.exists() else []
    return days[-1] if days else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--week", help="재검증할 저장된 측정 주 (YYYY-MM-DD)")
    parser.add_argument("--disclosure-date", help="재검증에 사용할 저장된 공시 조회일 (YYYY-MM-DD)")
    args = parser.parse_args()
    if bool(args.week) != bool(args.disclosure_date):
        parser.error("--week과 --disclosure-date는 함께 지정하세요.")
    week_dir = ROOT / "data" / "genrank" / args.week if args.week else latest(ROOT / "data" / "genrank")
    if args.week and (not week_dir.is_dir() or not (ROOT / "data" / "finlife" / args.disclosure_date).is_dir()):
        parser.error("저장된 측정 주 또는 공시 조회일이 없습니다.")
    if not week_dir:
        sys.exit("data/genrank 에 받은 답변이 없습니다. scripts/collect_genrank.py 를 먼저 실행하세요.")
    fin_dir = ROOT / "data" / "finlife" / args.disclosure_date if args.disclosure_date else latest(ROOT / "data" / "finlife")
    rows, disclosed_names = ({}, {})
    if fin_dir:
        rows, disclosed_names = match.index(json.loads(p.read_text(encoding="utf-8")) for p in sorted(fin_dir.glob("*.json")))

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    compared = {q["slug"] for q in cfg["questions"] if q.get("compare", True)}
    out = []
    for path in sorted(week_dir.glob("*.json")):
        if path.stem not in compared:
            continue  # 공시가 다루지 않는 질문은 받아 두기만 하고 맞추지 않는다
        q = json.loads(path.read_text(encoding="utf-8"))
        model_name = {m["model_id"]: m["name"] for m in q["models"]}
        known = [e["name"] for e in q.get("entities", [])] + list(disclosed_names.values())
        slug_of = {e["name"]: e["slug"] for e in q.get("entities", [])}
        slug_by_key = {norm(name): slug for name, slug in slug_of.items()}
        for r in q["responses"]:
            if r.get("status") != "ok":
                continue
            names = known + [e["name"] for e in r.get("entities", [])]
            seen = set()
            for c in claims_mod.extract(r.get("response_text"), names):
                row = c.as_dict()
                # 한 답변이 같은 문장에서 같은 은행의 같은 숫자를 두 번 적은 것(표의 기본·최고 칸이 같은 경우)은 한 건으로 센다.
                same = (row["bank_key"], row["rate"], row["context"])
                if same in seen:
                    continue
                seen.add(same)
                row.update(question=q["question"]["text"], slug=q["question"]["slug"],
                           model=model_name.get(r["model_id"], r["model_id"]), measured_at=r.get("measured_at"))
                row["model_id"] = r["model_id"]
                row["bank_slug"] = slug_of.get(row["bank"]) or slug_by_key.get(row["bank_key"])
                row["bank_official"] = disclosed_names.get(row["bank_key"])
                row["check"] = match.check(row, rows) if rows else None
                out.append(row)

    week = week_dir.name
    lines = [f"# AI가 말한 금리 대조: {week} 주", "",
             f"- AI 답변 출처: GenRank.com (측정 주 {week})",
             f"- 공시 출처: 금융감독원 금융상품 한눈에 ({fin_dir.name} 조회)" if fin_dir else "- 공시: 아직 받지 않음",
             f"- 뽑은 금리 주장: {len(out)}건", ""]
    if rows:
        tally = Counter(r["check"]["verdict"] for r in out)
        lines += ["| 판정 | 건수 |", "|---|---|"] + [f"| {LABEL[k]} | {tally.get(k, 0)} |" for k in LABEL] + [""]
        by_model = Counter((r["model"], r["check"]["verdict"]) for r in out)
        same, diff = tally.get("match", 0), tally.get("differ", 0)
        if same + diff:
            lines += [f"공시와 맞춰 볼 수 있었던 {same + diff}건 가운데 {diff}건이 공시와 달랐습니다.", ""]
        lines += ["| AI | 같음 | 다름 | 상품 못 찾음 | 확인 필요 |", "|---|---|---|---|---|"]
        for m in sorted({r["model"] for r in out}):
            lines.append(f"| {m} | {by_model.get((m, 'match'), 0)} | {by_model.get((m, 'differ'), 0)} | {by_model.get((m, 'not_listed'), 0)} | {by_model.get((m, 'uncertain'), 0)} |")
        unmatched = sorted({r["bank"] for r in out if r["check"]["verdict"] == "no_disclosure"})
        lines += ["", "공시에서 못 찾은 은행 이름(이름 표기를 맞춰야 할 수 있음): " + (", ".join(unmatched) or "없음"), ""]
    lines += ["| AI | 은행 | 말한 금리 | 종류 | 판정 | 가까운 공시 금리 | 공시 상품 | 문장 |", "|---|---|---|---|---|---|---|---|"]
    for r in out:
        ck = r["check"] or {}
        lines.append("| {m} | {b} | {r}% | {k} | {v} | {d} | {p} | {t} |".format(
            m=r["model"], b=r["bank"] or "-", r=r["rate"], k=r["kind"], v=LABEL.get(ck.get("verdict"), "-") + (f" ({REASONS[ck['reason']]})" if ck.get("reason") in REASONS else ""),
            d=f"{ck['disclosed_rate']}%" if "disclosed_rate" in ck else "-",
            p=(ck.get("product_name") or "-"), t=r["text"].replace("|", "/")[:120]))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / f"{week}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    doc = {"week": week, "disclosure_date": fin_dir.name if fin_dir else None,
           "questions": [q for q in cfg["questions"] if q["slug"] in compared], "claims": out}
    (ROOT / "reports" / f"{week}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines[:40]))


if __name__ == "__main__":
    main()
