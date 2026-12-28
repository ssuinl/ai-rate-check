# ai-rate-check

AI에게 "예적금 금리 높은 은행 추천해 줘"라고 물으면 답에 금리 숫자가 나옵니다. 이 저장소는 그 숫자를 금융감독원 공시와 하나씩 맞춰 봅니다.

사이트: https://ssuinl.github.io/ai-rate-check/

## 누가 언제 쓰나

AI에게 금리 높은 예금을 물어보고 답에 나온 숫자를 믿고 가입하려는 사람이, 가입 직전에 그 숫자가 오늘 공시와 같은지 확인할 때 씁니다. 다른 금리는 차이가 큰 순서로 나오고, 맡길 돈을 넣으면 이자 차이가 원 단위로 나옵니다. 은행 이름을 누르면 그 은행의 공시 금리 전체로 이어집니다.

- AI 답변 출처: GenRank.com (Source: GenRank.com)
- 공시 금리 출처: 금융감독원 금융상품 한눈에

## 하는 일

1. `scripts/collect_genrank.py`: 은행 카테고리의 금리 질문 두 개에 대한 이번 주 AI 답변 원문을 받아 `data/genrank/<측정 주>/`에 저장합니다.
2. `scripts/collect_finlife.py`: 은행과 저축은행의 정기예금·적금 공시 금리를 받아 `data/finlife/<조회일>/`에 저장합니다.
3. `scripts/report.py`: 답변에서 "어느 은행이 연 몇 %"를 뽑아 공시와 맞추고 `reports/<측정 주>.md`와 `.json`을 씁니다.
4. `scripts/build_site.py`: 대조 결과와 공시 금리로 정적 사이트를 `site/`에 만듭니다. 첫 화면, 은행별, AI별, 주별 페이지가 나옵니다.

판정은 일곱 가지입니다: 공시와 같음, 같은 상품인데 공시와 다름, 공시 목록에서 상품을 못 찾음, 상품·기간 등 확인 필요, 공시에 은행 없음, 은행을 못 짚음, 공시 범위 밖(파킹통장).

## 실행

파이썬 3.10 이상, 추가 패키지 없음.

```bash
export GENRANK_API_KEY=...   # https://www.genrank.com/api-key
export FINLIFE_API_KEY=...   # https://finlife.fss.or.kr 오픈 API 인증키
python scripts/collect_genrank.py
python scripts/collect_finlife.py
python scripts/report.py
# 재검증: python scripts/report.py --week 2026-12-27 --disclosure-date 2026-12-28
python scripts/build_site.py
node scripts/og.cjs          # 페이지별 공유 그림. playwright 가 있어야 합니다
python -m unittest discover -s tests
```

GitHub Actions(`.github/workflows/collect.yml`)가 매주 월요일 09:30 KST에 같은 순서로 실행해 결과를 저장소에 남기고 GitHub Pages에 올립니다. 코드만 고쳤을 때는 `site.yml`이 저장해 둔 자료로 사이트만 다시 만듭니다. 두 키는 저장소의 Actions 비밀값 `GENRANK_API_KEY`, `FINLIFE_API_KEY`로 넣습니다. 키는 코드와 화면 어디에도 넣지 않습니다.

## 쓰는 GenRank.com API 경로

- `GET /api/v2/runs`: 측정이 끝난 가장 최근 주 확인
- `GET /api/v2/questions/{slug}/results`: 질문 하나의 AI별 답변 원문

질문은 `config.json`에 적혀 있습니다.

## 알아 둘 점

- 금리 주장은 은행별 구간으로 나누어 규칙으로 뽑습니다. 같은 은행·상품·기간을 확인했을 때만 같음/다름으로 판정하고, 조건이 부족하면 확인 필요로 남깁니다. 문장이 복잡하면 은행을 못 짚거나 잘못 짚을 수 있어, 보고서에 원문 문장을 함께 적습니다.
- 답변은 질문마다 AI 6곳, 주 1회입니다. 통계가 아닌 "이번 주 답변 몇 건"으로 읽어야 합니다.
- 금감원 공시는 정기예금과 적금을 다룹니다. 파킹통장 금리는 대조하지 않습니다.
- 공시에는 은행이 등록한 상품만 있습니다. AI가 말한 상품을 공시에서 못 찾으면 "다름"이 아닌 "못 찾음"으로 셉니다.
- AI가 추천한 빈도는 품질이나 금리 순위가 아닙니다.

## 다른 곳의 자료

- 금융감독원 금융상품 한눈에 오픈 API(`depositProductsSearch`, `savingProductsSearch`)를 인증키로 호출해 은행(020000)과 저축은행(030300)의 공시 금리를 받습니다. 페이지를 긁어 오지 않습니다.
- 글꼴은 Google Fonts의 Hahmlet과 IBM Plex Sans KR입니다.

## 만든 방법

기획과 방향 결정, 검증 판단은 사람이 했고, 코드와 화면은 AI 코딩 도구(Claude Code)로 작성했습니다. 대조 결과는 실제 응답으로 돌려 건별로 확인했습니다.
