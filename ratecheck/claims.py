"""AI 답변 글에서 '어느 은행이 연 몇 %' 라는 금리 주장을 뽑는다.

규칙으로만 뽑는다. 은행을 못 짚은 수치는 버리지 않고 bank=None 으로 남겨
보고서가 '대조 불가'로 셀 수 있게 한다.
"""
import re
from dataclasses import dataclass, asdict

from .banks import ALIASES, norm

RATE = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)\s?%")
RANGE = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s?(?:~|∼|-|–|—|에서)\s?(\d{1,2}(?:\.\d{1,2})?)\s?%")
TERM = re.compile(r"(\d{1,2})\s?개월|(\d)\s?년")
# 은행 하나의 금리가 아닌 문장: 세율, 무리 전체의 평균·범위, 한도·비율.
TAX = re.compile(r"이자소득세|세금|과세|원천징수")
GROUP = re.compile(r"평균|중위|5대 은행|4대 은행|시중은행(?:은|의|들)|저축은행(?:은|의|들|권)|수준|안팎|내외")
MAX_WORD = re.compile(r"최고|최대")
LINK = re.compile(r"\]\(https?://|^\[\d+\]")
BASE_WORD = re.compile(r"기본")
# 알려진 이름을 못 찾더라도 새 은행 이름처럼 보이는 표기를 앞 은행에 붙이지 않는다.
BANK_LIKE = re.compile(r"(?<![0-9A-Za-z가-힣])([A-Za-z가-힣]{2,}은행)")
GENERIC = {"시중은행", "저축은행", "인터넷은행", "일반은행", "중앙은행", "상업은행"}
SHORT_ALIAS = {"우리", "하나", "신한", "국민", "농협"}



@dataclass
class Claim:
    bank: str | None      # 답변에 적힌 은행 이름
    bank_key: str | None  # 맞춰 보기 위한 표기
    rate: float
    kind: str             # max | base | unknown
    product: str | None   # deposit | saving | parking
    months: int | None
    text: str             # 수치가 나온 원문 문장
    context: str = ""     # 금리와 같은 은행 구간 (상품·기간 비교용)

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
    if "예적금" in s:
        return None
    saving, deposit = "적금" in s, "예금" in s
    if saving != deposit:
        return "saving" if saving else "deposit"
    return None


def _months(s):
    periods = {int(m.group(1)) if m.group(1) else int(m.group(2)) * 12 for m in TERM.finditer(s)}
    return periods.pop() if len(periods) == 1 else None


def extract(text, bank_names):
    """text 에서 금리 주장을 뽑는다. bank_names 는 찾을 은행 이름들(답변의 entities 와 공시의 은행 이름)."""
    names = {n for n in bank_names if n and len(n) >= 2}
    known_keys = {norm(n) for n in names}
    # 짧지만 명확한 브랜드 별칭(SC제일, Sh수협 등)은 긴 이름과 공존한다.
    # '우리', '하나' 등 일반 단어는 상품명 안에서 은행으로 오인하기 쉬워 제외한다.
    names.update(a for a, canonical in ALIASES.items() if canonical in known_keys and a not in SHORT_ALIAS)
    names = sorted({n for n in names if n.casefold() not in SHORT_ALIAS}, key=lambda n: (-len(n), n))
    claims = []
    for heading, sent in _segments(text):
        if TAX.search(sent) or LINK.search(sent):
            continue
        in_range = {m.start(2) for m in RANGE.finditer(sent)}
        spans = []
        for n in names:
            for m in re.finditer(re.escape(n), sent, flags=re.IGNORECASE):
                if not any(m.start() < b and a < m.end() for a, b, _ in spans):
                    spans.append((m.start(), m.end(), m.group()))
        for m in BANK_LIKE.finditer(sent):
            token = m.group(1)
            if token not in GENERIC and not any(m.start() < b and a < m.end() for a, b, _ in spans):
                # 새 은행 이름을 확인하지 못했으므로 앞 은행에 귀속하지 않는다.
                spans.append((m.start(), m.end(), None))
        spans.sort()
        previous_rate_end = 0
        for m in RATE.finditer(sent):
            near_start = max(previous_rate_end, m.start() - 20, 0)
            previous_rate_end = m.end()
            if m.start(1) in in_range or sent[m.end():m.end() + 1] == "대":
                continue
            rate = float(m.group(1))
            if not 0.5 <= rate <= 15:
                continue
            before = [s for s in spans if s[1] <= m.start()]
            after = [s for s in spans if s[0] >= m.end()]
            span = before[-1] if before else None
            bank = span[2] if span else None
            between = sent[span[1]:m.start()] if span else sent[:m.start()]
            if bank and GROUP.search(between) and not MAX_WORD.search(between):
                bank = None
            if not bank and GROUP.search(sent):
                continue
            # 여러 은행이 한 문장에 등장하면 상품·기간도 해당 은행 구간만 사용한다.
            # 단일 은행 문장은 수치 앞에 설명된 만기/상품도 포함한다.
            start = span[0] if span and len(spans) > 1 else 0
            end = after[0][0] if after else len(sent)
            context = sent[start:end].strip(" ,;")
            near = sent[max(near_start, span[1] if span else 0):m.start()]
            kind = "max" if MAX_WORD.search(near) else "base" if BASE_WORD.search(near) else "unknown"
            claims.append(Claim(
                bank=bank, bank_key=norm(bank) if bank else None, rate=rate, kind=kind,
                product=_product(context) or _product(heading), months=_months(context),
                text=sent[:300], context=context,
            ))
    return claims
