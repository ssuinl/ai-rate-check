"""금리 질문의 이번 주 AI 답변을 GenRank.com API 에서 받아 data/genrank/<측정 주>/ 에 저장한다."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ratecheck import genrank  # noqa: E402


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    lang = cfg["language"]
    week = genrank.latest_completed_week(lang)
    out = ROOT / "data" / "genrank" / week
    out.mkdir(parents=True, exist_ok=True)
    for q in cfg["questions"]:
        path = out / f"{q['slug']}.json"
        if path.exists():
            print(f"이미 있음: {path.relative_to(ROOT)}")
            continue
        data = genrank.get(f"questions/{q['slug']}/results", language=lang, week=week)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"저장: {path.relative_to(ROOT)} (답변 {len(data.get('responses', []))}건)")
    print(f"측정 주: {week}")


if __name__ == "__main__":
    try:
        main()
    except genrank.GenRankError as e:
        sys.exit(f"GenRank.com API 오류: {e}")
