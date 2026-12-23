"""은행·저축은행의 정기예금·적금 공시 금리를 금감원 API 에서 받아 data/finlife/<오늘>/ 에 저장한다."""
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ratecheck import finlife  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    today = datetime.datetime.now(KST).date().isoformat()
    out = ROOT / "data" / "finlife" / today
    out.mkdir(parents=True, exist_ok=True)
    for endpoint in cfg["finlife_products"]:
        for group in cfg["finlife_groups"]:
            data = finlife.fetch(endpoint, group)
            data["fetched_on"] = today
            path = out / f"{endpoint}-{group}.json"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"저장: {path.relative_to(ROOT)} (상품 {len(data['baseList'])}개, 금리 줄 {len(data['optionList'])}개)")


if __name__ == "__main__":
    try:
        main()
    except finlife.FinlifeError as e:
        sys.exit(f"금감원 API 오류: {e}")
