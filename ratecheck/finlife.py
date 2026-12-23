"""금융감독원 '금융상품 한눈에' 오픈 API 읽기. 키는 환경 변수 FINLIFE_API_KEY 에서만 읽는다.

인증키가 주소에 들어가므로 주소를 로그나 오류 메시지에 그대로 찍지 않는다.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://finlife.fss.or.kr/finlifeapi"


class FinlifeError(RuntimeError):
    pass


def _page(endpoint, group, page):
    key = os.environ.get("FINLIFE_API_KEY")
    if not key:
        raise FinlifeError("FINLIFE_API_KEY 환경 변수가 없습니다.")
    q = urllib.parse.urlencode({"auth": key, "topFinGrpNo": group, "pageNo": page})
    req = urllib.request.Request(f"{BASE}/{endpoint}.json?{q}", headers={"User-Agent": "ai-rate-check/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            data = json.load(res)
    except urllib.error.HTTPError as e:
        raise FinlifeError(f"{endpoint} {group} {page}쪽: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise FinlifeError(f"{endpoint} {group} {page}쪽: 연결 실패 ({type(e.reason).__name__})") from None
    result = data.get("result") or {}
    if str(result.get("err_cd", "")) not in ("000", ""):
        raise FinlifeError(f"{endpoint} {group}: {result.get('err_cd')} {result.get('err_msg')}")
    return result


def fetch(endpoint, group):
    """한 권역의 한 상품 종류 전체. baseList(상품)와 optionList(기간별 금리)를 쪽마다 이어 붙인다."""
    first = _page(endpoint, group, 1)
    base = list(first.get("baseList") or [])
    options = list(first.get("optionList") or [])
    for page in range(2, int(first.get("max_page_no") or 1) + 1):
        more = _page(endpoint, group, page)
        base += more.get("baseList") or []
        options += more.get("optionList") or []
    return {"endpoint": endpoint, "group": group, "total_count": first.get("total_count"),
            "baseList": base, "optionList": options}
