"""GenRank.com API v2 읽기. 키는 환경 변수 GENRANK_API_KEY 에서만 읽는다."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.genrank.com/api/v2"


class GenRankError(RuntimeError):
    pass


def get(path, **params):
    key = os.environ.get("GENRANK_API_KEY")
    if not key:
        raise GenRankError("GENRANK_API_KEY 환경 변수가 없습니다.")
    url = f"{BASE}/{path.lstrip('/')}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}",
        "User-Agent": "ai-rate-check/0.1",
        "Accept": "application/json",
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                info = json.loads(body)
            except ValueError:
                info = {}
            if e.code == 429 and info.get("code") == "RATE_LIMITED" and attempt < 2:
                time.sleep(min(int(info.get("retry_after_seconds", 30)) + 1, 65))
                continue
            raise GenRankError(f"{path}: HTTP {e.code} {info.get('code', '')} {info.get('error', body[:200])}") from None
    raise GenRankError(f"{path}: 재시도 끝에 실패")


def latest_completed_week(language="ko"):
    """측정이 끝난 가장 최근 주(일요일, YYYY-MM-DD)."""
    runs = get("runs", language=language, weeks=8)["runs"]
    done = sorted(r["week_start"] for r in runs if r["status"] == "completed" and r["scope"] == "national")
    if not done:
        raise GenRankError("완료된 측정 주가 없습니다.")
    return done[-1]
