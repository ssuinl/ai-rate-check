"""AI 답변 글에서 '어느 은행이 연 몇 %' 라는 금리 주장을 뽑는다.

규칙으로만 뽑는다. 은행을 못 짚은 수치는 버리지 않고 bank=None 으로 남겨
보고서가 '대조 불가'로 셀 수 있게 한다.
"""
import re
from dataclasses import dataclass, asdict

from .banks import norm

RATE = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)\s?%")
RANGE = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s?(?:~|∼|-|–|—|에서)\s?(\d{1,2}(?:\.\d{1,2})?)\s?%")
TERM = re.compile(r"(\d{1,2})\s?개월|(\d)\s?년")
# 은행 하나의 금리가 아닌 문장: 세율, 무리 전체의 평균·범위, 한도·비율.
TAX = re.compile(r"이자소득세|세금|과세|원천징수")
GROUP = re.compile(r"평균|중위|5대 은행|4대 은행|시중은행(?:은|의|들)|저축은행(?:은|의|들|권)|수준|안팎|내외")
MAX_WORD = re.compile(r"최고|최대")
LINK = re.compile(r"\]\(https?://|^\[\d+\]")
BASE_WORD = re.compile(r"기본")


@dataclass
class Claim:
    bank: str | None      # 답변에 적힌 은행 이름
    bank_key: str | None  # 맞춰 보기 위한 표기
    rate: float
    kind: str             # max | base | unknown
    product: str | None   # deposit | saving | parking
    months: int | None
    text: str             # 수치가 나온 문장

    def as_dict(self):
        return asdict(self)


def _segments(text):
    """줄 단위, 긴 줄은 문장 단위. (구획 제목, 문장) 을 돌려준다."""
    heading = ""
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        bare = re.sub(r"[*#>\-\s]", "", line)
        is_heading = (line.startswith("#") or line.startswith("**")) and not RATE.search(line)
        if is_heading:
            heading = bare
            continue
        for sent in re.split(r"(?<=[다요음])\.\s+|(?<=\))\.\s+", line):
            if sent.strip():
                yield heading, sent.strip()


def _product(s):
    if re.search(r"파킹|입출금|수시입출", s):
        return "parking"
    if "적금" in s and "예적금" not in s:
        return "saving"
    if re.search(r"예금|정기예금", s) and "예적금" not in s:
        return "deposit"
    return None


def _months(s):
    m = TERM.search(s)
    if not m:
        return None
    return int(m.group(1)) if m.group(1) else int(m.group(2)) * 12


def extract(text, bank_names):
    """text 에서 금리 주장을 뽑는다. bank_names 는 찾을 은행 이름들(답변의 entities 와 공시의 은행 이름)."""
    names = {n for n in bank_names if n and len(n) >= 2}
    # '우리', '하나' 처럼 더 긴 이름의 앞머리인 짧은 이름은 상품 이름('우리아이적금') 안에서 잘못 잡히므로 뺀다.
    names = sorted({n for n in names if not any(o != n and o.startswith(n) for o in names)}, key=len, reverse=True)
    claims = []
    for heading, sent in _segments(text):
        if TAX.search(sent) or LINK.search(sent):
            continue  # 세율 문장과 출처 목록(글 제목 속 수치)은 금리 주장이 아니다
        in_range = {m.start(2) for m in RANGE.finditer(sent)}
        # 문장 안 은행 이름의 위치. 긴 이름이 먼저 자리를 차지해 '우리'가 '우리은행' 안에서 또 잡히지 않게 한다.
        spans = []
        for n in names:
            for m in re.finditer(re.escape(n), sent):
                if not any(a <= m.start() < b for a, b, _ in spans):
                    spans.append((m.start(), m.end(), n))
        spans.sort()
        for m in RATE.finditer(sent):
            if m.start(1) in in_range or sent[m.end():m.end() + 1] == "대":
                continue  # '3.6~3.75%' 같은 범위나 '4%대' 같은 어림은 한 은행의 금리가 아니다
            rate = float(m.group(1))
            if not 0.5 <= rate <= 15:
                continue
            before = [s for s in spans if s[1] <= m.start()]
            bank = before[-1][2] if before else None
            # 은행 이름과 수치 사이에 무리 표현이 끼면 그 은행의 금리가 아니다.
            between = sent[before[-1][1]:m.start()] if before else sent[:m.start()]
            if bank and GROUP.search(between) and not MAX_WORD.search(between):
                bank = None
            if not bank and GROUP.search(sent):
                continue
            near = sent[max(0, m.start() - 14):m.start()]
            kind = "max" if MAX_WORD.search(near) else "base" if BASE_WORD.search(near) else "unknown"
            claims.append(Claim(
                bank=bank, bank_key=norm(bank) if bank else None, rate=rate, kind=kind,
                product=_product(sent) or _product(heading), months=_months(sent), text=sent[:300],
            ))
    return claims
