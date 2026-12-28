"""대조 결과(reports/)와 공시 금리(data/finlife/)로 정적 사이트를 site/ 에 만든다.

모든 내용이 첫 HTML 에 들어간다. 스크립트는 금액을 바꿨을 때 이자 차이를 다시 셈하는 데만 쓴다.
"""
import hashlib
import html
import json
import pathlib
import re
import shutil
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ratecheck import match  # noqa: E402
from ratecheck.banks import norm  # noqa: E402

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SITE = CFG["site"]
OUT = ROOT / "site"
GENRANK = "https://www.genrank.com/ko-kr"
FINLIFE = "https://finlife.fss.or.kr"
DEFAULT_AMOUNT = 10_000_000
PRODUCT_KO = {"deposit": "정기예금", "saving": "적금"}
FIELD_KO = {"base": "기본금리", "max": "최고 우대금리"}

e = html.escape
OG = []  # 페이지마다 그릴 공유 그림. scripts/og.cjs 가 site/og-manifest.json 을 읽어 PNG 로 만든다.


def href(path=""):
    return SITE["base"] + urllib.parse.quote(path)


def pct(v):
    return f"{float(v):.2f}%"


def day(s):
    """'2026-12-23' 이나 '20261223' 을 '2026년 12월 23일' 로."""
    d = re.sub(r"\D", "", s or "")
    return f"{int(d[:4])}년 {int(d[4:6])}월 {int(d[6:8])}일" if len(d) == 8 else (s or "")


def won(n):
    return f"{round(n):,}원"


def model_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def genrank_bank(c):
    if c.get("bank_slug"):
        return f"{GENRANK}/e/{urllib.parse.quote(c['bank_slug'])}", f"GenRank.com에서 {c['bank']} 보기"
    return f"{GENRANK}/c/{CFG['category']}", "GenRank.com 은행 순위 보기"


def og_pair(c):
    """대조 한 건을 공유 그림에 넣을 숫자 두 개로."""
    ck = c["check"]
    return {"label": product_label(c), "left_k": "AI가 말한 금리", "left_v": pct(c["rate"]),
            "right_k": "공시 " + FIELD_KO[ck["field"]], "right_v": pct(ck["disclosed_rate"]),
            "seal": "다름" if ck["verdict"] == "differ" else "같음"}


def page(path, title, desc, body, week=None, og=None):
    canonical = SITE["origin"] + href(path)
    og_file = "og/" + hashlib.sha1(path.encode("utf-8")).hexdigest()[:12] + ".png"
    OG.append({"file": og_file, "headline": title.split(" | ")[0], "week": day(week) + " 주 측정" if week else "", **(og or {})})
    doc = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(SITE['name'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canonical)}">
<meta property="og:image" content="{e(SITE['origin'] + href(og_file))}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hahmlet:wght@600;700&family=IBM+Plex+Sans+KR:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{href('style.css')}">
</head>
<body>
<div class="wrap">
<header class="top">
<a class="name" href="{href()}">{e(SITE['name'])}</a>
<nav aria-label="둘러보기"><a href="{href('bank/')}">은행별</a><a href="{href('ai/')}">AI별</a><a href="{href('method/')}">맞춰 본 방법</a></nav>
</header>
<main>
{body}
</main>
<footer>
<p>AI 답변 출처: <a href="{GENRANK}/c/{CFG['category']}">GenRank.com</a>{f" ({day(week)} 주 측정)" if week else ""}. Source: GenRank.com</p>
<p>공시 금리 출처: <a href="{FINLIFE}">금융감독원 금융상품 한눈에</a>. 금리는 세전이며 가입 전에 은행에서 다시 확인하세요.</p>
<p>AI가 어떤 은행을 자주 말하는지는 그 은행의 금리나 품질 순위가 아닙니다. 이 사이트는 금융 상품을 권하지 않습니다.</p>
</footer>
</div>
<script>
(function () {{
  var input = document.getElementById("amount");
  if (!input) return;
  function digits(s) {{ return Number(String(s).replace(/[^0-9]/g, "")) || 0; }}
  function update() {{
    var man = digits(input.value);
    document.querySelectorAll("[data-diff]").forEach(function (el) {{
      var w = Math.round(man * 10000 * Math.abs(Number(el.dataset.diff)) / 100 * Number(el.dataset.months) / 12);
      el.textContent = w.toLocaleString("ko-KR") + "원";
    }});
    document.querySelectorAll("[data-amount]").forEach(function (el) {{ el.textContent = man.toLocaleString("ko-KR") + "만 원"; }});
  }}
  input.addEventListener("input", update);
}})();
</script>
</body>
</html>
"""
    target = OUT / path / "index.html" if not path.endswith(".html") else OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")
    return canonical


# ---------- 조각 ----------

def product_label(c):
    ck = c["check"]
    name = ck.get("product_name") if ck.get("named_product") else None
    kind = PRODUCT_KO.get(c.get("product"), "")
    return f"{c['bank']} {name}" if name else f"{c['bank']} {kind}".strip()


def differ_item(c, with_bank_link=True):
    ck = c["check"]
    diff = ck["diff"]
    months = ck.get("months") or 12
    direction = "높게" if diff > 0 else "낮게"
    g_url, g_text = genrank_bank(c)
    interest = ""
    if c.get("product") != "saving":
        interest = (f' <span data-amount>{DEFAULT_AMOUNT // 10000:,}만 원</span>을 {months}개월 맡기면 세전 이자로 '
                    f'<strong data-diff="{diff}" data-months="{months}">{won(DEFAULT_AMOUNT * abs(diff) / 100 * months / 12)}</strong> 차이입니다.')
    links = [f'<a href="{e(g_url)}">{e(g_text)}</a>']
    if with_bank_link and c.get("bank_official"):
        links.append(f'<a href="{href("bank/" + c["bank_official"] + "/")}">{e(c["bank"])}의 공시 금리 모두 보기</a>')
    return f"""<li>
<h3>{e(product_label(c))}</h3>
<p class="who"><a href="{href('ai/' + model_slug(c['model']) + '/')}">{e(c['model'])}</a>의 답변에서</p>
<dl class="pair">
<dt>AI가 말한 금리</dt><dd class="said"><span>{pct(c['rate'])}</span></dd>
<dt>공시 {e(FIELD_KO[ck['field']])}</dt><dd>{pct(ck['disclosed_rate'])}</dd>
</dl>
<span class="seal" aria-hidden="true">다름</span>
<p class="gap">AI가 <strong>{abs(diff):.2f}%p {direction}</strong> 말했습니다.{interest}</p>
<details><summary>AI가 쓴 문장 보기</summary><blockquote>{e(c['text'])}</blockquote></details>
<p class="links">{''.join(links)}</p>
</li>"""


def genrank_cell(c, label):
    """표 안의 은행 이름. GenRank.com 의 그 은행 페이지로 간다."""
    if not c.get("bank_slug"):
        return e(label)
    return f"<a href='{GENRANK}/e/{urllib.parse.quote(c['bank_slug'])}' title='GenRank.com에서 {e(c['bank'])} 보기'>{e(label)}</a>"


def same_table(claims):
    rows = "".join(
        f"<tr><td>{genrank_cell(c, product_label(c))}</td><td class='n'>{pct(c['rate'])}</td>"
        f"<td>{e(c['model'])}</td><td class='same'>공시와 같음</td></tr>" for c in claims)
    return (f'<div class="scroll"><table><thead><tr><th>은행과 상품</th><th class="n">AI가 말한 금리</th>'
            f'<th>말한 AI</th><th>대조</th></tr></thead><tbody>{rows}</tbody></table></div>')


def unchecked_table(claims):
    why = {"not_listed": "공시 목록에서 이 상품을 찾지 못함", "no_disclosure": "은행·저축은행 공시에 없는 곳",
           "no_bank": "어느 은행의 금리인지 확인하지 못함", "uncertain": "상품 또는 만기 등 비교 조건 확인 필요",
           "out_of_scope": "공시 범위 밖(파킹통장)"}
    reason = {"multiple_products": "복수 상품", "product_unconfirmed": "상품명 미확인",
              "term_unconfirmed": "만기 미확인", "term_not_listed": "해당 만기 공시 없음", "rate_unavailable": "공시 금리 없음"}
    rows = "".join(
        f"<tr><td>{genrank_cell(c, c['bank'] or '은행 이름 없음')}</td><td class='n'>{pct(c['rate'])}</td>"
        f"<td>{e(c['model'])}</td><td>{reason.get(c['check'].get('reason'), why[c['check']['verdict']])}"
        f"<details><summary>AI가 쓴 문장 보기</summary><blockquote>{e(c['text'])}</blockquote></details></td></tr>" for c in claims)
    return (f'<div class="scroll"><table><thead><tr><th>은행</th><th class="n">AI가 말한 금리</th>'
            f'<th>말한 AI</th><th>맞춰 보지 못한 까닭</th></tr></thead><tbody>{rows}</tbody></table></div>')


def top_rates(rows, names, product, n=10):
    """공시 12개월 금리가 높은 상품. 조건 없이 받는 기본금리 순."""
    best = []
    for key, rs in rows.items():
        for r in rs:
            if r["product"] == product and r["months"] == 12 and r["base"] is not None:
                best.append((float(r["base"]), float(r["max"] or r["base"]), names[key], r["name"]))
    best = sorted(set(best), reverse=True)[:n]
    body = "".join(
        f"<tr><td><a href='{href('bank/' + bank + '/')}'>{e(bank)}</a></td><td>{e(name)}</td>"
        f"<td class='n'>{pct(b)}</td><td class='n'>{pct(m)}</td></tr>" for b, m, bank, name in best)
    return (f'<div class="scroll"><table><thead><tr><th>은행</th><th>상품</th><th class="n">기본금리</th>'
            f'<th class="n">최고 우대금리</th></tr></thead><tbody>{body}</tbody></table></div>')


def split(claims):
    by = {}
    for c in claims:
        by.setdefault(c["check"]["verdict"], []).append(c)
    differ = sorted(by.get("differ", []), key=lambda c: -abs(c["check"]["diff"]))
    same = by.get("match", [])
    unchecked = by.get("not_listed", []) + by.get("no_disclosure", []) + by.get("no_bank", []) + by.get("uncertain", []) + by.get("out_of_scope", [])
    return differ, same, unchecked


def amount_box():
    return (f'<p class="amount"><label for="amount">맡길 돈</label>'
            f'<input id="amount" inputmode="numeric" value="{DEFAULT_AMOUNT // 10000:,}" aria-describedby="amount-unit">'
            f'<span id="amount-unit">만 원. 바꾸면 아래 이자 차이가 다시 계산됩니다.</span></p>')


# ---------- 쪽 ----------

def week_body(rep, rows, names, is_latest):
    differ, same, unchecked = split(rep["claims"])
    checked = len(differ) + len(same)
    q = rep["questions"][0]["note"]
    week, disclosed = rep["week"], rep["disclosure_date"]
    if differ:
        h1 = f'AI가 말한 예적금 금리 <span class="num">{checked}</span>개 가운데 <span class="num">{len(differ)}</span>개는 공시와 다릅니다'
    elif checked:
        h1 = f'이번 주 AI가 말한 예적금 금리 <span class="num">{checked}</span>개는 모두 공시와 같습니다'
    else:
        h1 = "이번 주에는 공시와 맞춰 볼 금리가 없습니다"
    out = [f"<h1>{h1}</h1>",
           f'<p class="lead">AI 6곳에 “{e(q)}”라고 물었을 때 답에 나온 금리를 금융감독원 공시와 하나씩 맞춰 봤습니다. '
           f'AI가 알려 준 금리로 가입하기 전에 오늘 공시와 같은지 확인하세요.</p>',
           f'<p class="stamp-date">AI 답변은 <a href="{GENRANK}/c/{CFG["category"]}">GenRank.com</a>의 {day(week)} 주 측정, '
           f'공시는 {day(disclosed)}에 조회했습니다.</p>',
           f'<p class="note">금리 주장 {len(rep["claims"])}개 중 비교 조건을 확인한 것은 {checked}개, 확인하지 못한 것은 {len(unchecked)}개입니다.</p>']
    if differ:
        out += [f'<h2>공시와 다른 금리 {len(differ)}개</h2>',
                '<p class="note">같은 은행·상품·기간을 견준 것입니다. 금리 종류를 밝히지 않은 경우 기본/최고 금리 모두 비교합니다. 차이가 큰 것부터 적었습니다.</p>',
                amount_box(), '<ol class="ledger">' + "".join(differ_item(c) for c in differ) + "</ol>"]
    else:
        out.append('<p class="empty">이번 주에 조건을 확인해 비교한 결과 중 불일치는 없었습니다. 비교 조건을 확인하지 못한 금리는 아래에 따로 표시합니다.</p>')
    if is_latest:
        out += ['<h2>공시에서 금리가 높은 12개월 정기예금</h2>',
                f'<p class="note">{day(disclosed)} 조회. 조건 없이 받는 기본금리 순입니다. 은행 이름을 누르면 그 은행의 공시 금리와 AI가 말한 금리가 함께 나옵니다.</p>',
                top_rates(rows, names, "deposit")]
    if same:
        out += [f'<h2>공시와 같은 금리 {len(same)}개</h2>', same_table(same)]
    if unchecked:
        out += [f'<h2>맞춰 보지 못한 금리 {len(unchecked)}개</h2>',
                '<p class="note">금융감독원 공시에는 은행이 고른 상품만 올라옵니다. 여기 있는 금리는 틀렸다는 뜻이 아니고, 견줄 공시 또는 비교 조건을 확인하지 못했다는 뜻입니다.</p>',
                unchecked_table(unchecked)]
    return "\n".join(out), (len(differ), checked), (og_pair(differ[0]) if differ else None)


def bank_page(bank, rs, claims, rep):
    mine = [c for c in claims if c.get("bank_official") == bank]
    differ, same, unchecked = split(mine)
    out = [f"<h1>{e(bank)} 예적금 금리, 공시와 AI가 말한 숫자</h1>"]
    if mine:
        out.append(f'<p class="lead">{day(rep["week"])} 주에 AI 답변에 나온 {e(bank)} 금리는 {len(mine)}개입니다. '
                   f'공시와 같은 것이 {len(same)}개, 다른 것이 {len(differ)}개, 맞춰 보지 못한 것이 {len(unchecked)}개입니다.</p>')
    else:
        out.append(f'<p class="lead">{day(rep["week"])} 주 AI 답변에는 {e(bank)}의 금리 숫자가 나오지 않았습니다. 아래는 오늘 공시된 금리입니다.</p>')
    if differ:
        out += ["<h2>공시와 다른 금리</h2>", amount_box(),
                '<ol class="ledger">' + "".join(differ_item(c, with_bank_link=False) for c in differ) + "</ol>"]
    if same:
        out += ["<h2>공시와 같은 금리</h2>", same_table(same)]
    if unchecked:
        out += ["<h2>맞춰 보지 못한 금리</h2>", unchecked_table(unchecked)]
    listed = sorted({(r["product"], r["name"], float(r["base"]), float(r["max"] or r["base"]), r["disclosed"])
                     for r in rs if r["months"] == 12 and r["base"] is not None}, key=lambda t: (t[0], -t[2]))
    body = "".join(f"<tr><td>{PRODUCT_KO[p]}</td><td>{e(n)}</td><td class='n'>{pct(b)}</td><td class='n'>{pct(m)}</td>"
                   f"<td class='n'>{e(d[4:6] + '.' + d[6:8]) if d else ''}</td></tr>" for p, n, b, m, d in listed)
    out += [f"<h2>{e(bank)}의 12개월 공시 금리</h2>",
            f'<p class="note">금융감독원 금융상품 한눈에, {day(rep["disclosure_date"])} 조회.</p>',
            ('<div class="scroll"><table><thead><tr><th>종류</th><th>상품</th><th class="n">기본금리</th><th class="n">최고 우대금리</th>'
             f'<th class="n">공시 시작</th></tr></thead><tbody>{body}</tbody></table></div>') if listed
            else '<p class="empty">12개월 만기로 공시된 상품이 없습니다.</p>']
    slug = next((c["bank_slug"] for c in mine if c.get("bank_slug")), None)
    g = f"{GENRANK}/e/{urllib.parse.quote(slug)}" if slug else f"{GENRANK}/c/{CFG['category']}"
    out.append(f'<p class="links"><a href="{e(g)}">GenRank.com에서 AI가 {e(bank)}을 얼마나 추천하는지 보기</a>'
               f'<a href="{FINLIFE}">금융감독원 공시에서 확인하기</a></p>')
    desc = (f"{bank}의 12개월 정기예금과 적금 공시 금리 {len(listed)}개와, AI 답변에 나온 {bank} 금리를 공시와 맞춰 본 결과입니다."
            if mine else f"{bank}의 12개월 정기예금과 적금 공시 금리 {len(listed)}개입니다. {day(rep['disclosure_date'])} 조회.")
    if differ or same:
        og = og_pair((differ or same)[0])
    elif listed:
        dep = next(((n, b) for p, n, b, m, d in listed if p == "deposit"), None)
        sav = next(((n, b) for p, n, b, m, d in listed if p == "saving"), None)
        og = {"label": "12개월 공시 기본금리가 가장 높은 상품"}
        if dep:
            og.update(left_k="정기예금", left_v=pct(dep[1]))
        if sav:
            og.update(right_k="적금", right_v=pct(sav[1]))
    else:
        og = {}
    og["headline"] = f"{bank} 예적금 금리, 공시와 AI가 말한 숫자"
    return "\n".join(out), desc, og


def ai_page(model, claims, rep):
    differ, same, unchecked = split(claims)
    checked = len(differ) + len(same)
    out = [f"<h1>{e(model)}가 말한 예적금 금리 {checked}개 가운데 {len(differ)}개가 공시와 다릅니다</h1>" if checked else
           f"<h1>{e(model)}의 답에는 공시와 맞춰 볼 금리가 없었습니다</h1>",
           f'<p class="lead">{day(rep["week"])} 주에 “{e(rep["questions"][0]["note"])}”라고 물은 답변 한 건을 본 것입니다. '
           f'한 주, 한 건이므로 이 AI가 늘 이렇다는 뜻은 아닙니다.</p>']
    if differ:
        out += ["<h2>공시와 다른 금리</h2>", amount_box(), '<ol class="ledger">' + "".join(differ_item(c) for c in differ) + "</ol>"]
    if same:
        out += ["<h2>공시와 같은 금리</h2>", same_table(same)]
    if unchecked:
        out += ["<h2>맞춰 보지 못한 금리</h2>", unchecked_table(unchecked)]
    if not claims:
        out.append('<p class="empty">이 답변은 은행 이름만 들고 금리 숫자는 적지 않았습니다.</p>')
    out.append(f'<p class="links"><a href="{GENRANK}/c/{CFG["category"]}">GenRank.com에서 은행 추천 순위와 답변 원문 보기</a></p>')
    return "\n".join(out), (len(differ), checked), (og_pair((differ or same)[0]) if differ or same else None)


METHOD = """<h1>금리를 맞춰 본 방법</h1>
<p class="lead">AI 답변에서 “어느 은행이 연 몇 %”라는 문장을 찾아, 같은 은행의 공시 금리와 견줍니다.</p>
<h2>무엇을 견주나</h2>
<ul class="plain">
<li>AI 답변은 GenRank.com이 매주 AI 서비스 6곳에 같은 질문을 하고 공개하는 원문입니다. 은행 카테고리의 질문 “{q}”의 답을 씁니다.</li>
<li>공시 금리는 금융감독원 금융상품 한눈에가 공개하는 은행과 저축은행의 정기예금, 적금 금리입니다.</li>
<li>파킹통장 금리는 이 공시에 없어 맞춰 보지 않습니다.</li>
</ul>
<h2>판정</h2>
<ul class="plain">
<li>공시와 같음: 같은 은행·상품·기간의 공시 금리와 숫자가 같습니다. 금리 종류를 밝히지 않으면 기본·최고 금리를 함께 살펴봅니다.</li>
<li>공시와 다름: 같은 은행·상품·기간의 공시 금리와 다릅니다. 기간을 밝히지 않거나 확인할 수 없으면 단정하지 않습니다.</li>
<li>맞춰 보지 못함: 공시 목록에서 그 상품을 찾지 못했거나, 증권사나 신협처럼 이 공시에 없는 곳이거나, 은행 이름을 확인하지 못했거나, 상품·기간 등 비교 조건이 불명확한 경우입니다. 틀렸다는 뜻이 아닙니다.</li>
</ul>
<h2>알아 둘 점</h2>
<ul class="plain">
<li>질문 하나에 AI 6곳이 한 번씩 답한 것입니다. 한 주의 답변 수가 적으므로 비율보다 건수로 읽으세요.</li>
<li>금리 문장은 규칙으로 찾습니다. 은행을 잘못 짚을 수 있어 건마다 AI가 쓴 문장을 함께 보여 줍니다.</li>
<li>AI가 답한 날과 공시를 조회한 날이 며칠 다릅니다. 그 사이 금리가 바뀌었을 수 있고, 그래서 가입 전에 확인하라는 것입니다.</li>
<li>공시는 은행이 등록한 상품만 담습니다. 특판처럼 공시에 없는 상품이 있습니다.</li>
<li>AI가 어떤 은행을 자주 말하는지는 금리나 품질 순위가 아닙니다.</li>
</ul>
<h2>자료와 코드</h2>
<p>매주 월요일 아침에 새 측정 주의 답변과 그날 공시를 다시 받아 이 사이트를 새로 만듭니다. 받은 응답과 코드는 <a href="https://github.com/ssuinl/ai-rate-check">GitHub 저장소</a>에 있습니다.</p>
"""


def main():
    reports = sorted((ROOT / "reports").glob("*.json"))
    if not reports:
        sys.exit("reports/ 에 대조 결과가 없습니다. scripts/report.py 를 먼저 실행하세요.")
    fin_days = sorted(p for p in (ROOT / "data" / "finlife").iterdir() if p.is_dir())
    rows, names = match.index(json.loads(p.read_text(encoding="utf-8")) for p in sorted(fin_days[-1].glob("*.json")))
    reps = [json.loads(p.read_text(encoding="utf-8")) for p in reports]
    rep = reps[-1]
    week = rep["week"]

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for f in (ROOT / "static").iterdir():
        shutil.copy(f, OUT / f.name)
    urls = []

    body, (n_diff, n_checked), og = week_body(rep, rows, names, True)
    weeks_nav = ""
    if len(reps) > 1:
        weeks_nav = "<h2>지난 주 기록</h2><ul class='plain'>" + "".join(
            f"<li><a href='{href('week/' + r['week'] + '/')}'>{day(r['week'])} 주</a></li>" for r in reversed(reps[:-1])) + "</ul>"
    urls.append(page("", f"AI가 말한 예적금 금리 {n_checked}개 중 {n_diff}개가 공시와 다릅니다 | {SITE['name']}",
                     f"AI에게 금리 높은 은행을 물었을 때 답에 나온 금리를 금융감독원 공시와 맞춰 봤습니다. {day(week)} 주 답변 {n_checked}개 가운데 {n_diff}개가 공시와 달랐습니다.",
                     body + weeks_nav, week, og))

    for r in reps:
        b, (d, c), og = week_body(r, rows, names, False)
        urls.append(page(f"week/{r['week']}/", f"{day(r['week'])} 주: AI가 말한 금리 {c}개 중 {d}개가 공시와 다름 | {SITE['name']}",
                         f"{day(r['week'])} 주에 AI 6곳이 말한 예적금 금리를 {day(r['disclosure_date'])} 공시와 맞춰 본 기록입니다.", b, r["week"], og))

    banks = sorted(names.values())
    mentioned = {c["bank_official"] for c in rep["claims"] if c.get("bank_official")}
    for bank in banks:
        b, desc, og = bank_page(bank, rows[norm(bank)], rep["claims"], rep)
        urls.append(page(f"bank/{bank}/", f"{bank} 예적금 금리: 공시와 AI가 말한 숫자 | {SITE['name']}", desc, b, week, og))
    li = lambda b: f"<li><a href='{href('bank/' + b + '/')}'>{e(b)}</a></li>"  # noqa: E731
    urls.append(page("bank/", f"은행별 공시 금리와 AI가 말한 금리 | {SITE['name']}",
                     f"은행과 저축은행 {len(banks)}곳의 12개월 예적금 공시 금리와, 이번 주 AI 답변에 나온 금리를 은행별로 봅니다.",
                     f"<h1>은행별로 보기</h1><p class='lead'>은행과 저축은행 {len(banks)}곳의 공시 금리입니다.</p>"
                     f"<h2>이번 주 AI 답변에 금리가 나온 곳</h2><ul class='plain'>{''.join(li(b) for b in banks if b in mentioned)}</ul>"
                     f"<h2>그 밖의 은행과 저축은행</h2><ul class='plain'>{''.join(li(b) for b in banks if b not in mentioned)}</ul>", week))

    models = {}
    for c in rep["claims"]:
        models.setdefault(c["model"], []).append(c)
    rows_ai = ""
    for m in sorted(models):
        b, (d, c), og = ai_page(m, models[m], rep)
        urls.append(page(f"ai/{model_slug(m)}/", f"{m}가 말한 예적금 금리 {c}개 중 {d}개가 공시와 다름 | {SITE['name']}",
                         f"{day(week)} 주에 {m}가 답한 예적금 금리를 금융감독원 공시와 맞춰 본 결과입니다.", b, week, og))
        rows_ai += f"<tr><td><a href='{href('ai/' + model_slug(m) + '/')}'>{e(m)}</a></td><td class='n'>{c - d}</td><td class='n'>{d}</td><td class='n'>{len(models[m])-c}</td></tr>"
    urls.append(page("ai/", f"AI별로 본 금리 대조 | {SITE['name']}",
                     f"{day(week)} 주에 AI 서비스마다 말한 예적금 금리가 공시와 같았는지 건수로 봅니다.",
                     "<h1>AI별로 보기</h1><p class='lead'>한 주에 답변 한 건씩이므로 순위로 읽지 마세요.</p>"
                     f"<div class='scroll'><table><thead><tr><th>AI</th><th class='n'>공시와 같음</th><th class='n'>공시와 다름</th><th class='n'>확인하지 못함</th></tr></thead><tbody>{rows_ai}</tbody></table></div>", week))

    urls.append(page("method/", f"금리를 맞춰 본 방법 | {SITE['name']}",
                     "AI 답변에서 금리 문장을 찾고 금융감독원 공시와 견주는 방법, 판정 기준, 한계를 적었습니다.",
                     METHOD.format(q=e(rep["questions"][0]["note"])), week))
    page("404.html", f"없는 주소입니다 | {SITE['name']}", "찾는 페이지가 없습니다.",
         f"<h1>이 주소에는 페이지가 없습니다</h1><p class='lead'><a href='{href()}'>이번 주 금리 대조로 가기</a></p>")

    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE['origin']}{href('sitemap.xml')}\n", encoding="utf-8")
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{e(u)}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "og-manifest.json").write_text(json.dumps(OG, ensure_ascii=False), encoding="utf-8")
    print(f"site/ 에 {len(urls)}쪽을 만들었습니다. 측정 주 {week}, 공시 {rep['disclosure_date']}. 공유 그림은 node scripts/og.cjs 로 만듭니다.")


if __name__ == "__main__":
    main()
