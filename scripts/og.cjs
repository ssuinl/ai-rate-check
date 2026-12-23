// site/og-manifest.json 을 읽어 페이지마다 공유 그림(1200x630 PNG)을 site/og/ 에 만든다.
// 사이트와 같은 글꼴과 색을 쓰려고 브라우저로 그린다.
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const SITE = path.join(__dirname, "..", "site");
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function html(it) {
  const cell = (k, v, said) => (v ? `<div><div class="k">${esc(k)}</div><div class="v${said ? " said" : ""}"><span>${esc(v)}</span></div></div>` : "");
  const pair = it.left_v || it.right_v
    ? `<div class="label">${esc(it.label)}</div><div class="row">${cell(it.left_k, it.left_v, Boolean(it.seal))}${cell(it.right_k, it.right_v, false)}</div>`
    : "";
  const seal = it.seal ? `<div class="seal ${it.seal === "같음" ? "ok" : ""}">${esc(it.seal)}</div>` : "";
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Hahmlet:wght@600;700&family=IBM+Plex+Sans+KR:wght@400;500&display=swap" rel="stylesheet">
<style>
body{margin:0;width:1200px;height:630px;background:#f0f4ee;color:#1a2547;font-family:"IBM Plex Sans KR",sans-serif;position:relative;overflow:hidden;word-break:keep-all}
.in{position:absolute;inset:64px 84px 96px 84px;display:flex;flex-direction:column;justify-content:${pair ? "space-between" : "center"}}
h1{font:600 68px/1.3 "Hahmlet",serif;letter-spacing:-.02em;margin:0}
.label{font-size:27px;font-weight:500;margin-bottom:14px}
.row{display:flex;gap:64px;align-items:flex-end;border-top:3px solid #1a2547;border-bottom:3px solid #1a2547;background:#fbfcf9;padding:22px 34px;width:640px;box-sizing:border-box}
.k{font-size:23px;color:#55607d}.v{font:600 62px/1.15 "Hahmlet",serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.said span{background:linear-gradient(transparent 52%,#f6e45c 52%,#f6e45c 92%,transparent 92%);padding:0 .12em}
.seal{position:absolute;right:130px;bottom:118px;width:170px;height:170px;border:6px solid #c4322b;border-radius:50%;color:#c4322b;font:700 48px/1 "Hahmlet",serif;display:grid;place-items:center;transform:rotate(-9deg);opacity:.9}
.seal.ok{border-color:#1d6b57;color:#1d6b57}
.f{position:absolute;left:84px;right:84px;bottom:38px;font-size:22px;color:#55607d;display:flex;justify-content:space-between}
</style></head><body><div class="in"><h1 id="h">${esc(it.headline)}</h1><div>${pair}</div></div>${seal}
<div class="f"><span>AI 금리 대조</span><span>${pair && !it.seal ? "공시 출처 금융감독원 금융상품 한눈에" : "AI 답변 출처 GenRank.com" + (it.week ? ", " + esc(it.week) : "")}</span></div></body></html>`;
}

(async () => {
  const items = JSON.parse(fs.readFileSync(path.join(SITE, "og-manifest.json"), "utf8"));
  fs.mkdirSync(path.join(SITE, "og"), { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  for (const it of items) {
    await page.setContent(html(it), { waitUntil: "networkidle" });
    // 제목이 길면 숫자 줄과 겹치지 않을 때까지 글자를 줄인다.
    await page.evaluate(async (hasPair) => {
      await document.fonts.ready;
      const h = document.getElementById("h");
      const limit = hasPair ? 250 : 420;
      let size = 68;
      while (h.offsetHeight > limit && size > 38) h.style.fontSize = (size -= 2) + "px";
    }, Boolean(it.left_v || it.right_v));
    await page.screenshot({ path: path.join(SITE, it.file) });
  }
  await browser.close();
  fs.unlinkSync(path.join(SITE, "og-manifest.json"));
  console.log(`공유 그림 ${items.length}장을 만들었습니다.`);
})().catch((err) => { console.error(err); process.exit(1); });
