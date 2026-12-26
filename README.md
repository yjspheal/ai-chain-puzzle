# AI 꼬리물기

**주간 마케팅 회의 10분 전, 브랜드 담당자가 AI 답변에서 자기 브랜드가 어떤 경쟁·연관 브랜드와 함께 묶이는지 3분 안에 확인하고 한 판으로 검증하는 퍼즐입니다.** 출발 단어에서 목표 단어까지, AI 6곳 답변에서 실제로 연결된 이웃만 보고 누르며 최소 칸수로 이어 가는 길찾기 퍼즐이고, 홈 첫 화면 위쪽의 **내 브랜드 경로 확인하기**에서 내 브랜드를 출발에, 비교할 브랜드를 도착에 넣으면 이번 주 데이터에서 실제로 이어진 최단 경로를 한 판으로 바로 열어 줍니다. 홈 맨 위 한 줄 바에는 **오늘의 퍼즐**(날짜 기준 18개 중 하나가 매일 바뀜)과 **푼 퍼즐 수 / 연속 도전 일수**가 있고, 스크롤 아래에는 **데이터에서 찾은 최단 연결 6가지**, **분야별로 보기 45곳**, **브랜드별로 보기 2,681곳**이 정적 HTML로 있습니다.

- 배포 주소: https://yjspheal.github.io/ai-chain-puzzle/
- 저장소: https://github.com/yjspheal/ai-chain-puzzle
- 데이터: [GenRank.com](https://www.genrank.com/ko-kr) API v2, 2026-52주(2026-12-20) 스냅샷. 저장소의 **`scripts/fetch_genrank.py`** 가 `https://www.genrank.com/api/v2` 를 직접 호출합니다.

## 화면 (v10, 실제 저장소 `docs/screenshots/`, 모바일 390x844와 PC 1280x800)

<p>
  <img src="docs/screenshots/mobile_home.png" alt="모바일 홈 첫 화면 390x844: 오늘의 퍼즐 바와 랜덤 한 판, 대표 퍼즐 보드 8개 선택지" width="260">
  <img src="docs/screenshots/mobile_surprise.png" alt="모바일 이번 주 가장 의외의 연결 390x844: 아이스크림에서 자동차 보험까지 3칸, 질문 원문과 AI 서비스, 인용 도메인" width="260">
  <img src="docs/screenshots/mobile_result_next_actions.png" alt="모바일 결과 다음 할 일 390x844: 브랜드 페이지 링크와 단계별 경로 비교" width="260">
</p>
<p>
  <img src="docs/screenshots/mobile_connections.png" alt="모바일 최단 연결 6가지 390x844" width="260">
  <img src="docs/screenshots/mobile_brand_page.png" alt="모바일 브랜드 페이지 390x844: 하나은행의 AI 답변 이웃과 같은 분야 브랜드" width="260">
  <img src="docs/screenshots/mobile_custom_path.png" alt="모바일 내 브랜드 경로 확인하기 390x844" width="260">
</p>
<p>
  <img src="docs/screenshots/mobile_design.png" alt="모바일 디자인과 데이터 근거 페이지 390x844" width="260">
  <img src="docs/screenshots/mobile_error_state.png" alt="모바일 오류 화면 390x844: 불러오지 못했습니다와 다시 불러오기" width="260">
  <img src="docs/screenshots/mobile_empty_state.png" alt="모바일 빈 결과 화면 390x844" width="260">
</p>
<p>
  <img src="docs/screenshots/desktop_home.png" alt="PC 홈 첫 화면 1280x800: 오늘의 퍼즐 바, 대표 퍼즐 보드, 아래 가장 의외의 연결" width="400">
  <img src="docs/screenshots/desktop_surprise.png" alt="PC 이번 주 가장 의외의 연결 1280x800: 경로 4개, 칸별 질문과 AI 서비스, 같은 출처 kcsi.kmac.co.kr" width="400">
</p>
<p>
  <img src="docs/screenshots/desktop_design.png" alt="PC 디자인과 데이터 근거 페이지 1280x800" width="400">
  <img src="docs/screenshots/desktop_result_next_actions.png" alt="PC 결과 다음 할 일 1280x800" width="400">
</p>
<p>
  <img src="docs/screenshots/desktop_connections.png" alt="PC 최단 연결 6가지 1280x800" width="400">
  <img src="docs/screenshots/desktop_brand_page.png" alt="PC 브랜드 페이지 1280x800" width="400">
</p>

## 디자인 시스템 한눈에 보기 (배포 화면 `/design/`)

| 항목 | 값 | 기준 |
| --- | --- | --- |
| 바탕 | `#FFFFFF` 순백 | 색 띠, 그림자, 그라데이션 없음 |
| 보조면 | `#F6F7F9`, 놀이판 `#EEF6F5` | 영역은 `1px solid #E5E7EB` 테두리로 나눔, 놀이판은 `1.5px #CFE3DF` |
| 포인트 색 | `#0F766E` 한 가지 | 선택과 도착에 `#F0FDFA` 바탕, `#99F6E4` 테두리 |
| 경고 | `#B45309` / `#FEF3C7` | 남은 칸이 2칸 이하일 때만 |
| 글꼴 | Pretendard, 자간 -0.02em | 숫자는 tabular-nums |
| 글자 크기 | PC 제목 40px / 22px, 본문 16px. 모바일 퍼즐 제목 19px, 선택지 16px, 안내 12~14px | 모바일 390x844에서 선택지 8개가 첫 화면에 들어옴 |
| 여백 | 4, 8, 12, 16, 24, 32, 56px | 8px 눈금만 사용 |
| 터치 영역 | 선택지 56px, 주요 버튼 44px 이상 | 모바일 기준 |
| 대비 | 본문 17.7:1, 보조 4.8:1, 포인트 5.5:1, 놀이판 태그 5.6:1 | WCAG AA 4.5:1 이상 |

흔한 AI 디자인은 쓰지 않습니다: 보라와 파랑 그라데이션, 유리 효과(반투명 흐림), 그림자로 띄운 카드, 이모지 아이콘, 아이콘 3열 카드, 형용사 홍보 문구, 가운데 점 구분. 대신 단색 포인트, 1px 테두리, 활자 라벨, 실제 경로와 질문 원문, 빗금(/)과 줄바꿈만 씁니다.

같은 표와 모바일 6장, PC 6장 캡처를 배포 사이트 **https://yjspheal.github.io/ai-chain-puzzle/design/** (`/design/`)에 정적으로 올려 두었습니다. 모든 페이지 아래 footer의 `디자인과 데이터 근거` 링크로도 들어옵니다.

## 이번 주 가장 의외의 연결 (홈 상단)

아이스크림 Häagen-Dazs(아이스크림 및 빙과)에서 삼성화재(보험)까지 3칸: `Häagen-Dazs → 월드콘 → 이케아 → 삼성화재`. 45개 분야 990쌍 가운데 4단계 안에 서로 이어지는 쌍은 30쌍뿐입니다. 마지막 다리는 '가성비 좋은 가구 브랜드는?'과 '자동차 보험에 가장 좋은 보험사는?' 답변(GPT-6 Luna)이 같은 출처 `kcsi.kmac.co.kr`를 함께 인용해서 생겼습니다. 1칸은 Google AI Overviews(가장 맛있는 아이스크림은?), 2칸은 Naver AI Briefing(가성비 좋은 아이스크림은?) 답변입니다. 홈 퍼즐 보드 바로 아래에 칸마다 질문 원문, 답한 AI 서비스, 인용 원문 발췌, 같은 출처 도메인, GenRank.com 링크와 함께 펼쳐 두었고 `p02` 퍼즐로 바로 풀 수 있습니다.

## 바로 실행하기

```bash
# 0) 준비: Python 3.10+, pillow(og-image용), playwright(verify_site.py용)
# 1) GenRank API 키 (저장소에 저장하지 않습니다)
export GENRANK_API_KEY="발급받은_키"

# 2) GenRank.com API v2 호출 + 그래프 + 정적 페이지 생성 한 번에
python3 scripts/fetch_genrank.py refresh
#    수집만 하려면: python3 scripts/fetch_genrank.py snapshot
#    이번 주 측정 상태만 보려면: python3 scripts/fetch_genrank.py runs

# 3) 정적 사이트 로컬 서버 (수집 없이도 실행 가능)
python3 -m http.server 8765 --directory docs
# http://127.0.0.1:8765/
```

## 호출하는 GenRank API v2 경로 (5개 GET)

| 경로 (base `https://www.genrank.com/api/v2`, `Authorization: Bearer <GENRANK_API_KEY>`) | 용도 | 저장 |
| --- | --- | --- |
| `GET /runs?language=ko&weeks=2` | 측정 주가 completed인지 확인 | `raw/runs.json` |
| `GET /categories?language=ko&limit=1000` | 분야 45개 key와 이름 | `raw/categories.json` |
| `GET /categories/{key}/questions?language=ko&limit=200` | 분야별 질문 목록 (45개 분야) | `raw/questions_{key}.json` |
| `GET /categories/{key}/rankings?language=ko&limit=20` | 분야별 상위 20위 | `raw/rankings_{key}.json` |
| `GET /questions/results?language=ko&slugs=...` | 질문별 AI 6곳 답변 원문, 엔티티, 인용 출처 (50문항씩 3회) | `raw/results_*.json` -> `data/graph.json`, `data/evidence.json` |

## 빈 결과와 실패 처리

| 상황 | 동작 |
| --- | --- |
| 수집 실패 (`fetch_genrank.py`) | 429는 `Retry-After`만큼 기다려 3회까지, 500/503도 3회까지 재시도. 401/403/404/410, 30초 타임아웃, 빈 응답, 비JSON은 이유를 stderr에 적고 종료. 모든 호출이 성공한 뒤에만 임시 폴더를 `os.replace`로 원자적으로 바꾸고, 실패하면 이전 `data/`, `docs/`를 그대로 둡니다 |
| 로딩 실패 (화면) | "퍼즐 데이터를 불러오지 못했습니다" + 이유(시간 초과 / HTTP 상태 / JSON 오류 / 네트워크) + **다시 불러오기** 버튼 (누르면 다시 요청) |
| 응답 지연 (화면) | 7초가 넘으면 "응답이 평소보다 늦어지고 있습니다" 안내와 다시 시도, 15초 타임아웃이면 오류 화면 |
| 빈 결과 (화면) | 그래프가 비면 "이번 주 데이터가 비어 있습니다", 퍼즐이 비면 "이번 주에는 열 수 있는 퍼즐이 없습니다" + **다시 불러오기** 버튼 |
| 빈 검색 (직접 경로) | "찾지 못했습니다. 분야를 전체 분야로 바꾸거나 다른 이름을 넣어 보세요." 안내를 목록 자리에 표시 |
| 근거 로딩 실패 | 결과 화면에 **근거 다시 불러오기** 버튼 |

## 페이지마다 다른 메타 태그 (표본 5개)

브랜드 2,681개, 분야 45개, 퍼즐 18개 페이지는 모두 고유한 `<title>`, `<meta name="description">`, `og:title`, `og:description`, `og:image`, `twitter:image`, `canonical`, JSON-LD를 갖습니다. 공유 그림은 빌더가 페이지마다 1200x630 PNG로 직접 그려 `docs/og/`에 두고(2,751장), 검증 스크립트가 전 페이지의 `og:image`가 겹치지 않는지와 파일 크기를 확인합니다.

| 페이지 | title | description (앞부분) | og:image |
| --- | --- | --- | --- |
| [`/brand/하나은행/`](https://yjspheal.github.io/ai-chain-puzzle/brand/%ED%95%98%EB%82%98%EC%9D%80%ED%96%89/) | 하나은행: AI 답변 연결 14개, 은행 및 뱅킹 분야 / AI 꼬리물기 | 2026-52주 (2026-12-20) GenRank.com AI 6곳 답변에서 4개 답변에 이름이 오른 하나은행. 은행 및 뱅킹 분야 순위 5위, AI 답변에 함께 언급된 이웃 14개(신한은행, ...) | `og/brand/하나은행.png` |
| [`/brand/häagen-dazs/`](https://yjspheal.github.io/ai-chain-puzzle/brand/h%C3%A4agen-dazs/) | Häagen-Dazs: AI 답변 연결 60개, 아이스크림 및 빙과 분야 / AI 꼬리물기 | 2026-52주 (2026-12-20) GenRank.com AI 6곳 답변에서 10개 답변에 이름이 오른 Häagen-Dazs. 아이스크림 및 빙과 분야 순위 1위, ... | `og/brand/häagen-dazs.png` |
| [`/brand/chatgpt-2/`](https://yjspheal.github.io/ai-chain-puzzle/brand/chatgpt-2/) | ChatGPT: AI 답변 연결 31개, AI 어시스턴트 및 챗봇 분야 / AI 꼬리물기 | 2026-52주 (2026-12-20) GenRank.com AI 6곳 답변에서 21개 답변에 이름이 오른 ChatGPT. AI 어시스턴트 및 챗봇 분야 순위 1위, ... | `og/brand/chatgpt-2.png` |
| [`/category/services-financial-banks/`](https://yjspheal.github.io/ai-chain-puzzle/category/services-financial-banks/) | 은행 및 뱅킹 분야 AI 답변 브랜드 33개와 연결 지도 / AI 꼬리물기 | 2026-52주 (2026-12-20) GenRank.com 기준 은행 및 뱅킹 분야 브랜드 33개, 질문 2개. AI 답변에 함께 언급된 연결과 최단 경로 퍼즐, 브랜드별 페이지로 이어집니다. | `og/category/services-financial-banks.png` |
| [`/category/products-food-snacks/`](https://yjspheal.github.io/ai-chain-puzzle/category/products-food-snacks/) | 스낵 및 과자 분야 AI 답변 브랜드 105개와 연결 지도 / AI 꼬리물기 | 2026-52주 (2026-12-20) GenRank.com 기준 스낵 및 과자 분야 브랜드 105개, 질문 3개. AI 답변에 함께 언급된 연결과 최단 경로 퍼즐, 브랜드별 페이지로 이어집니다. | `og/category/products-food-snacks.png` |

## v10에서 바뀐 점

1. **디자인을 다시 다듬고 `/design/` 페이지로 근거를 펼쳤습니다.** 모바일 390x844에서 안내 글자를 12~14px로 키우고 행간을 1.55로 맞췄으며, 놀이판 분야 태그와 최단 칸 글자를 `#5B6B68`(흰 바탕 5.6:1, 놀이판 5.1:1)로 바꿔 작은 글자 대비를 WCAG AA 이상으로 올렸습니다. 조작 버튼(`← 뒤로`, `다시 시작`, `힌트`, `포기하고 정답 보기`)은 44px, 선택지는 56px, 첫 화면 진입 버튼은 36px로 키웠습니다. 같은 디자인 표와 화면 캡처를 `/design/`에 정적으로 두고 footer와 홈 아래에 `디자인과 데이터 근거` 링크를 넣었습니다.
2. **페이지마다 공유 이미지(og:image)가 다릅니다.** 브랜드 2,681장, 분야 45장, 퍼즐 18장, 허브 7장을 1200x630 PNG로 `scripts/build_site.py`가 직접 그리고(2,751장) 각 페이지의 `og:image`, `twitter:image`, `og:image:alt`에 넣습니다. 검증 스크립트가 2,681개 브랜드 페이지와 45개 분야 페이지의 `og:image`가 모두 다르고 파일이 1200x630인지 확인합니다.
3. **가장 의외의 연결을 홈 상단에 펼쳤습니다.** 아이스크림에서 자동차 보험까지 3칸(하겐다즈 → 월드콘 → 이케아 → 삼성화재)을 칸마다 질문 원문, 답한 AI 서비스(Google AI Overviews, Naver AI Briefing, GPT-6 Luna), 인용 원문 발췌, 같은 출처 도메인(kcsi.kmac.co.kr), GenRank.com 링크와 함께 보여 주고 `p02`로 바로 풀게 했습니다.
4. **브랜드 담당자가 아니어도 다시 찾을 이유를 보강했습니다.** 오늘의 퍼즐 바에 `랜덤 한 판` 링크를, 퍼즐 목록에 `아무 퍼즐이나 한 판 뽑기` 버튼을 넣었습니다. 푼 퍼즐 수와 연속 도전 일수, 완료 표시는 그대로 이 브라우저에 저장됩니다.

## 화면 캡처 전체 (v10, `docs/screenshots/`)

<p>
  <img src="docs/screenshots/desktop_custom_path.png" alt="PC 내 브랜드 경로 확인하기 1280x800" width="400">
  <img src="docs/screenshots/desktop_error_state.png" alt="PC 오류 화면 1280x800: 불러오지 못했습니다와 다시 불러오기" width="400">
</p>
<p>
  <img src="docs/screenshots/desktop_empty_state.png" alt="PC 빈 결과 화면 1280x800" width="400">
  <img src="docs/screenshots/desktop_design_gallery.png" alt="PC 디자인 페이지 캡처 갤러리 1280x800" width="400">
</p>

## v9에서 바뀐 점 (이전)

1. **사용자와 여는 순간을 정했습니다.** 주간 마케팅 회의 10분 전, 브랜드 담당자가 AI 답변에서 자기 브랜드가 어떤 경쟁·연관 브랜드와 함께 묶이는지 3분 안에 확인하고 한 판으로 검증하는 장면입니다. 홈 첫 화면 인트로, 메타 설명, 소개 페이지, 이 README 첫 문단이 같은 장면을 씁니다. 홈 첫 화면 위쪽에는 **내 브랜드 경로 확인하기** 버튼을 두어 설명을 읽지 않아도 바로 시작할 수 있습니다.
2. **직접 경로 만들기(커스텀 퍼즐)를 넣었습니다.** 홈의 `내 브랜드 경로 확인하기` 영역과 전용 페이지 `/custom/` 에서 출발 브랜드와 도착 브랜드를 검색해 고르거나 분야로 좁히면, 이번 주 그래프에서 BFS 최단 경로를 계산해 바로 한 판을 엽니다. 두 브랜드가 이어지지 않으면 가장 가까운 허브 브랜드와 대안 경로 버튼(예: 하나은행 → 전북은행 2칸 풀기, 필립스 → 로보락 2칸 풀기)을 보여 줍니다.
3. **브랜드별 정적 페이지 2,681개 (`/brand/{slug}/`)와 분야별 정적 페이지 45개 (`/category/{key}/`)** 를 실제 데이터로 전부 생성합니다. 브랜드 페이지에는 AI 답변에 함께 언급된 이웃과 관계 배지, 질문 링크, 같은 분야 브랜드, 바로 풀 수 있는 퍼즐, GenRank.com 브랜드/질문 분야 링크가 있고, 분야 페이지에는 이 분야 브랜드 전체, 질문, 자주 이어진 연결, 이 분야 퍼즐이 있습니다. 모든 페이지에 고유한 `<title>`, `<meta name="description">`, `og:title`, `og:description`, `og:image`, `canonical`, JSON-LD를 넣고 `sitemap.xml`에 전부 수록합니다. 홈과 퍼즐 페이지에서도 브랜드/분야 페이지로 내부 링크가 이어집니다.
4. **결과 화면의 다음 할 일을 강화했습니다.** 출발 브랜드의 브랜드 페이지(`/brand/{slug}/`)로 가는 버튼, **같은 출발에서 다른 도착 브랜드로 이어 풀기** 원클릭 버튼, 경유한 브랜드별 브랜드 페이지 링크, 내가 찾은 경로 vs AI 최단 경로 비교표, 결과 공유 복사, GenRank.com 원문 링크를 함께 둡니다.
5. **안정성을 화면에서 증명합니다.** 빈 검색, 빈 그래프, 빈 퍼즐 목록, 스냅샷 로딩 실패마다 화면에 안내 문구와 **다시 불러오기** 버튼이 나오고, 다시 불러오기가 실제로 데이터를 다시 요청해 복구합니다. 검증 스크립트가 요청을 가로채 이 화면들을 스크린샷으로 남깁니다.

## 노는 법

1. 홈 맨 위 한 줄 바에는 **오늘의 퍼즐**(날짜 시드로 18개 중 하나가 매일 바뀜), 퍼즐 페이지로 가는 링크, **푼 퍼즐 수 / 연속 도전 일수**가 보입니다. 그 아래 홈 첫 화면은 대표 퍼즐 **p01 하나은행 → DB손해보험 (최단 4칸)** 으로 항상 열리고, 나머지 17개 퍼즐은 퍼즐 목록과 `/puzzles/pXX/` 주소에서 엽니다. 퍼즐 헤더 아래에는 출발과 목표 단어가 나온 GenRank.com 원문 페이지(브랜드 `/ko-kr/e/`, 질문 분야 순위 `/ko-kr/c/`, 질문 `/ko-kr/q/`)와 측정 주가 바로 보입니다. 선택지 8개에는 분야가 골고루 섞여 있습니다.
2. 화면에는 매 턴 지금 단어와 **실제로 연결된 이웃 중 6~8개만** 보여 줍니다. 가짜 오답은 없습니다. 목표가 바로 이웃이면 목표를, 아니면 BFS 최단 경로로 이어지는 이웃 1~2개를 반드시 넣고, 나머지는 질문 분야가 최대한 겹치지 않게(다른 분야로 건너가는 다리 우선) 채운 뒤 `(퍼즐 id, 현재 노드)` 시드로 순서를 섞어 매번 같은 공정한 보드를 만듭니다. 검색창, 필터 줄, `더 보기`는 없습니다.
3. 이웃 버튼은 단어 이름과 아주 옅은 분야 태그 한 개(`은행`, `신용카드`, `증권`, `보험` 등)만 보여 줍니다. 다만 태그가 정답을 가리키는 턴에서는 태그를 아예 표시하지 않습니다. 8개 중 6개 이상이 같은 태그이거나, 최단 경로로 이어지는 정답 이웃만 혼자 다른 태그(그 태그를 단 유일한 버튼)일 때입니다. 예를 들어 예전 `맘스터치 → LG전자` 첫 화면은 `메가커피`(커피) 1개와 치킨 브랜드 7개(외식)로 정답이 한눈에 보였는데, 이제 이런 턴은 태그 없이 단어만 보여 줍니다. 누르면 한 칸 이동하고, **관계 카드**가 바로 뜹니다. 카드 기본 표시는 두 단어와 관계 배지(`AI 답변에 함께 언급` / `같은 출처 사이트 인용 (도메인)`), 질문 한 줄과 모델, AI 답변 원문의 짧은 발췌(두 단어 `<mark>` 하이라이트, 2~3줄, 글자 잘림 없음)뿐입니다. 인용문 아래 `원문 전체 보기` 버튼을 누르거나 인용문을 눌러(키보드 Enter/Space도 됨) **원문 전체 보기 창**을 열면, 스크롤되는 큰 글씨(16~17px, 줄간격 1.75)로 AI 답변 원문 전체를 보여 주고 그 아래에 `GenRank 브랜드`, `GenRank 질문 분야`, `GenRank 질문` 링크와 측정 주 `2026-52주 (2026-12-20)`를 바로 열 수 있습니다. `닫기` 버튼, `Escape`, 바깥 클릭으로 닫힙니다. GenRank 브랜드(`/ko-kr/e/`), 질문 분야(`/ko-kr/c/`), 질문(`/ko-kr/q/`) 링크와 측정 주, 같은 출처의 두 질문 비교는 `출처 링크 보기`를 열면 그대로 접힌 채로 들어 있습니다. `GenRank 질문 분야`는 그 이름이 나온 질문의 분류이며 회사의 사업 분류를 뜻하지 않습니다. 지나온 경로는 위쪽 경로 막대에 쌓입니다.
4. 두 단어는 아래 둘 중 하나를 만족하면 연결입니다.
   - **A. 같은 AI 답변에서 함께 언급**: 한 질문의 한 모델 답변에 두 이름이 모두 나옴
   - **B. 같은 출처를 함께 인용**: 서로 다른 두 답변이 같은 URL을 인용했고, 각 답변에 두 이름이 하나씩 나옴 (블로그, 포털, 커뮤니티, 쇼핑몰, 위키, 유튜브 같은 일반 플랫폼 도메인 제외)
5. 최단 거리보다 **2번까지 더** 누를 수 있습니다. 상단에 `남은 N칸` 배지와 옅은 `최단 S칸`이 보이고, 2칸 이하가 되면 앰버(`#B45309` / `#FEF3C7`)로 바뀝니다. `← 뒤로`는 쓴 횟수 1번을 돌려주고, `다시 시작`은 언제든 누를 수 있습니다. 남은 칸이 0칸인데 목표에 닿지 못하면 이웃이 잠기고 `아쉽지만 이동 횟수를 다 썼어요` 카드와 `다시 도전하기` / `최단 경로 보기` 버튼이 나옵니다. 플레이 영역은 흰 페이지 위에 `#EEF6F5` 바탕, `1.5px solid #CFE3DF` 테두리, `16px` 모서리의 둥근 박스로 두고 그 안에 흰 선택지 타일을 둡니다.
6. 목표에 닿으면 `성공! N칸 만에 도착 (최단 K칸)` 요약과 칸마다 같은 관계 카드가 나오고, 바로 아래 **다음 할 일** 카드가 붙습니다. (1) 경유한 브랜드마다 GenRank.com 브랜드 페이지(`/ko-kr/e/`)와 질문 분야 순위(`/ko-kr/c/`)로 바로 가는 링크, (2) **내가 찾은 경로 vs AI 최단 경로** 두 줄 비교와 **단계별 비교**(1칸씩 `내 경로`와 `AI 최단`을 나란히 두고, 각 단어를 GenRank.com 브랜드 페이지로 링크, 다른 칸은 `다름`, 같은 칸은 `같음` 표시), 경로에 쓰인 질문 원문 링크(`/ko-kr/q/`), (3) **다음 퍼즐 바로 풀기** 버튼, **오늘의 퍼즐 결과 복사** 버튼, **사실 근거 보러 가기**(홈의 최단 연결 6가지 섹션으로 스크롤) 링크입니다. 게임 오버와 `최단 경로 보기` 결과 카드에도 같은 다음 할 일 카드가 붙습니다. 내 경로가 최단보다 길었으면 `최단 경로 보기`로 비교하고, 공유 텍스트는 `AI 꼬리물기 #1 / 하나은행→DB손해보험 4/4칸` 형식입니다.

기록(푼 퍼즐, 연속 도전 일수)은 브라우저 `localStorage`(`acp.v1.records`, `acp.v1.days`)에만 저장합니다. 퍼즐을 한 번이라도 이동하면 그날을 도전일로 세고, 연속 도전 일수는 도전하거나 푼 날이 끊기지 않고 이어진 날 수입니다.

처음 방문한 `/`, `/puzzles/pXX/` 화면에서는 규칙 2줄(최단 거리보다 **2번까지 더** 누를 수 있고 못 가면 **처음부터 다시** 하거나 **정답 보기**를 할 수 있다는 안내, **AI 답변에 함께 언급된 단어**와 **예상 밖의 분야** 강조)과 2칸 미니 체험(실제 그래프의 `출발 이케아 → 목표 메로나`, 이케아의 실제 이웃 6개는 `아이스크림` / `보험` / `가구` 태그가 붙은 2×3 버튼)을 담은 안내 카드가 한 번 뜹니다. 이웃을 누르면 같은 관계 카드(기본 접힘 `출처 링크 보기`, 인용 발췌 + `원문 전체 보기`)가 바로 뜨고, `월드콘` → `메로나`로 2칸 도착을 체험합니다. 가짜 오답이나 4지선다는 없으며, 어느 이웃을 눌러도 실제 연결로 이동합니다. 확인 여부는 `localStorage`(`acp.v6.tutorial`)에 저장하고, 상단 `놀이 방법` 버튼으로 언제든 다시 열 수 있습니다. 카드 내용은 `scripts/build_site.py`가 `data/graph.json`과 `data/evidence.json`에서 직접 만들어 `docs/data/tutorial.json`과 정적 HTML에 넣습니다.

## 이번 주 스냅샷 (2026-52주, 2026-12-20)

| 항목 | 값 |
| --- | ---: |
| 분야 | 45개 |
| 질문 | 123개 (이번 주 전체 2,938개 중 약 4%) |
| 답변 | 738개 (모델 6곳 x 123문항) |
| 단어(노드) | 2,681개 |
| 답변 안 이름 언급 | 4,805건 |
| 연결(엣지) | 17,563개 (같은 답변 15,926 / 같은 출처 4,090, 둘 다 포함) |
| 공유 출처 URL | 99개 |
| 노이즈로 뺀 이름 | 59개 (쿠팡, 네이버, 유튜브, 편의점, 마켓, 통신 결합 등) |
| 퍼즐 | 18개 (최단 2~4단계, 서로 다른 두 분야) |
| 그래프에서 찾은 사실 | 6개 |

모델 6곳: Claude Haiku 5.5, Gemini 3.5 Flash-Lite, GPT-6 Luna, Google AI Overviews, Naver AI Tab, Naver AI Briefing.

### 대표 퍼즐 3개

| 퍼즐 | 경로 | 단계 |
| --- | --- | ---: |
| p01 하나은행 → DB손해보험 | 하나은행 → 신한은행 → 토스증권 → 토스 → DB손해보험 | 4 |
| p02 Häagen-Dazs → 삼성화재 | Häagen-Dazs → 월드콘 → 이케아 → 삼성화재 | 3 |
| p07 루이 비통 → 코베아 | 루이 비통 → Longchamp → 노스페이스 → 코베아 | 3 |

p02의 마지막 다리는 가구 질문과 자동차 보험 질문이 같은 산업별 조사 보고서(KCSI)를 함께 인용해서 생겼습니다.
p01의 각 단계는 `data/puzzles.json`과 `data/evidence.json`에 근거(질문, 모델, 원문 문장, 공유 출처 URL)가 저장되어 있습니다. 예전 오늘의 퍼즐이던 `맘스터치 → LG전자`는 첫 화면 선택지가 `메가커피`(커피) 1개와 치킨 브랜드 7개(외식)로 정답이 태그로 드러나서, 2026-12-22 6차 개편에서 분야가 고루 섞이는 `하나은행 → DB손해보험`으로 대표 퍼즐을 바꿨습니다. `맘스터치 → LG전자` 같은 7:1 보드가 나오는 턴은 이제 태그를 숨깁니다. 7차 개편(v7)에서 홈 첫 화면은 날짜와 무관하게 이 대표 퍼즐 p01로 고정해 정적 HTML과 브라우저 화면이 항상 같도록 했습니다.

## 화면 구성 (정적 생성, SSG)

| 주소 | 내용 |
| --- | --- |
| `/` | 오늘의 퍼즐 한 줄 바(날짜 시드 + 푼 퍼즐/연속 도전 기록 + `랜덤 한 판`), 대표 퍼즐 p01(하나은행 → DB손해보험) 바로 플레이. 첫 HTML에 출발/목표 단어, GenRank 원문 링크, 선택지 8칸이 정적으로 들어 있음. 보드 바로 아래 `이번 주 가장 의외의 연결`(아이스크림에서 자동차 보험까지 3칸), `내 브랜드 경로 확인하기`, `데이터에서 찾은 최단 연결 6가지`, `퍼즐을 풀면` 안내, 퍼즐 18개 목록, 디자인 근거 링크 |
| `/puzzles/` | 퍼즐 목록 |
| `/puzzles/{id}/` | 퍼즐별 고유 페이지 (18개). 첫 HTML에 그 퍼즐의 출발/도착 단어, GenRank 직링크, 선택지 8칸, `퍼즐을 풀면` 안내, 노는 법 |
| `/facts/` | 데이터에서 찾은 사실 6개를 최단 연결 카드(경로, AI 답변 발췌, 같은 출처 비교, 실측 수치, GenRank 브랜드/질문/분야 링크)로 보여 주는 페이지 |
| `/custom/` | 내 브랜드 경로 확인하기 전용 페이지: 출발/도착 브랜드 검색, 분야 필터, 도달 불가 시 허브/대안 경로 안내 |
| `/brand/{slug}/` | 브랜드별 정적 페이지 2,681개. AI 답변 이웃, 같은 분야 브랜드, 퍼즐, GenRank 링크, custom 링크 |
| `/category/{key}/` | 분야별 정적 페이지 45개. 분야 브랜드 전체, 질문, 자주 이어진 연결, 분야 퍼즐 |
| `/brands/`, `/categories/` | 브랜드 2,681개와 분야 45개를 한데 모은 목록 페이지 |
| `/about/` | 규칙, 데이터 구조, API 경로, 노이즈 필터, 한계, 라이선스 |
| `/design/` | 디자인 시스템 표, 흔한 AI 디자인 배제 내역, 모바일 6장·PC 6장 화면 캡처, 데이터의 새 쓰임, 페이지별 메타 태그 표본, 검증 명령 |
| `/og/brand/{slug}.png`, `/og/category/{key}.png`, `/og/puzzle/{pXX}.png`, `/og/page/{name}.png` | 페이지마다 다른 1200x630 공유 그림 2,751장. 빌더가 Pillow로 직접 그림 |
| `/og-image.png` | 1200x630 공유 그림. `scripts/build_site.py`가 Pillow로 직접 그림 |
| `/robots.txt`, `/sitemap.xml` | 검색 노출용. `noindex` 없음, 모든 페이지 첫 HTML에 본문 텍스트 포함 |

페이지마다 고유 `<title>`, `<meta name="description">`, Open Graph(`og:title`, `og:description`, `og:image`, `og:image:alt`, `og:url`), `twitter:image`, canonical, JSON-LD를 넣습니다. `og:image`는 페이지마다 다른 1200x630 PNG입니다.

### 데이터에서 찾은 최단 연결 6가지

홈과 `/facts/`에 사실 6개를 **실제 최단 연결**로 펼쳐 보여 줍니다. 카드마다 `출발 → 경유 → 도착` 경로(각 단어는 GenRank.com 브랜드 `/ko-kr/e/` 링크), 그 칸을 만든 AI 답변 원문 발췌(질문 `/ko-kr/q/` 링크, 모델, 두 이름 `<mark>` 강조) 또는 같은 출처 비교, GenRank 브랜드/질문/질문 분야 링크와 측정 주가 클릭 없이 바로 보입니다. 데이터는 `data/facts.json`의 각 사실에 `connection`으로 저장되고 `scripts/build_site.py`가 그래프와 근거에서 매주 다시 계산합니다.

| 사실 | 최단 연결 경로 | 단계 |
| --- | --- | ---: |
| 1. 최단 경로가 가장 많이 지나가는 다리 단어 (Hoka, 11,012개 경로) | 코오롱스포츠 → Hoka → ASICS | 2 |
| 2. Häagen-Dazs에서 삼성화재까지 (마지막 다리는 같은 출처 인용) | Häagen-Dazs → 월드콘 → 이케아 → 삼성화재 | 3 |
| 3. 분야를 넘는 연결은 드물다 (45개 분야 990쌍 중 4단계 안 30쌍, 직접 17쌍) | Google Gemini → Adobe Firefly → Photoshop | 2 |
| 4. AI 6곳이 같은 이름을 부른 정도 (평균 21.1%, AI 어시스턴트 55.5%) | ChatGPT → 뤼튼 (Wrtn) → 클로바 X | 2 |
| 5. 모델마다 답변 하나에 담은 이름 수 (Claude Haiku 5.5 9.4개 / GPT-6 Luna 3.7개) | Technivorm Moccamaster KBGV Select → 필립스 1200 시리즈 → Breville Bambino Plus | 2 |
| 6. 두 분야에 함께 나오는 다리 이름 33개 | 전북은행 → KB증권 → 토스증권 | 2 |

목록의 경로는 2026-52주 스냅샷 기준이며, 측정 주가 바뀌어 이름이 사라지면 빌더가 실제 근거가 있는 상위 연결로 자동 대체합니다.

## 저장소의 GenRank.com API 호출 (`scripts/fetch_genrank.py`)

이 저장소에서 **GenRank.com API v2를 직접 호출하는 파일은 `scripts/fetch_genrank.py`** 입니다. Python 표준 라이브러리(`urllib.request`)로 `https://www.genrank.com/api/v2` 의 GET 경로를 부르고, 응답을 검증한 뒤 `raw/` 에 저장합니다.

- 인증: `Authorization: Bearer <GENRANK_API_KEY>` 헤더. 키는 **환경변수 `GENRANK_API_KEY`에서만** 읽고 저장소, 로그, 화면 어디에도 쓰지 않습니다.
- 기본 주소: `https://www.genrank.com/api/v2` (20개가 넘는 경로 중 아래 5개만 부릅니다).
- 브라우저는 GenRank API를 직접 부르지 않습니다(CORS 헤더 없음, 키 노출 방지). 정적 JSON 스냅샷만 읽습니다.

| 경로 (전체 주소) | 용도 | 저장 필드 (raw 파일 -> data) |
| --- | --- | --- |
| `GET https://www.genrank.com/api/v2/runs?language=ko&weeks=2` | 측정 주가 `completed`인지, 질문이 다 측정됐는지 확인 | `week_start`, `status`, `questions_total`, `questions_completed`, `completed_at` -> `raw/runs.json`, 확인 뒤 `meta.week_start` / `week_label`  |
| `GET https://www.genrank.com/api/v2/categories?language=ko&limit=1000` | 불러올 분야(45개)의 key와 이름 확인 | `categories[].key`, `name_ko`, `questions` -> `raw/categories.json`, `graph.cats` |
| `GET https://www.genrank.com/api/v2/categories/{key}/questions?language=ko&limit=200` | 분야별 질문 목록 (45개 분야) | `questions[].slug`, `text`, `status` -> `raw/questions_{key}.json`, `graph.questions`, `scripts/snapshot_config.json` |
| `GET https://www.genrank.com/api/v2/categories/{key}/rankings?language=ko&limit=20` | 분야별 상위 20위 (단어의 분야 순위 표시) | `rankings[].name`, `slug`, `rank` -> `raw/rankings_{key}.json`, `graph.nodes[].rank` |
| `GET https://www.genrank.com/api/v2/questions/results?language=ko&slugs=...` | 질문별 AI 6곳 답변 원문, 엔티티, 인용 출처 (50문항씩 3회, 123문항) | `responses[].model_id`, `response_text`, `entities[].id/slug/name/rank`, `citations[].url/domain/title` -> `raw/results_*.json`, `graph.nodes`, `graph.edges`, `evidence.json`(스니펫, 같은 출처), `puzzles.json`, `facts.json` |

### 실행 방법

```bash
# 0) 준비: Python 3.10+, pillow(og-image용)
# 1) API 키 설정 (저장소에 저장하지 마세요)
export GENRANK_API_KEY="발급받은_키"

# 2) GenRank.com API v2 호출 (runs -> raw/runs.json, raw/categories.json,
#    raw/questions_*.json, raw/rankings_*.json, raw/results_*.json)
python3 scripts/fetch_genrank.py snapshot
#    한 번에 수집 + 그래프 + 정적 페이지까지 다시 만들려면
python3 scripts/fetch_genrank.py refresh
#    주간 측정 상태만 보려면
python3 scripts/fetch_genrank.py runs

# 3) 정적 사이트 로컬 서버 (수집 없이도 실행 가능)
python3 -m http.server 8765 --directory docs
# http://127.0.0.1:8765/
```

- `--help`로 전체 명령과 부를 엔드포인트를 볼 수 있습니다. `scripts/fetch_data.py`는 예전 명령 이름을 `fetch_genrank.py`로 넘기는 호환용 파일입니다.
- 준비물: **Python 3.10 이상**을 먼저 설치합니다(python.org의 설치 파일 또는 OS 패키지 관리자 `apt`/`brew`). `pillow`는 og-image(`docs/og-image.png`)를 다시 만들 때, `playwright`는 `scripts/verify_site.py`를 돌릴 때만 필요합니다: `python3 -m pip install pillow playwright && python3 -m playwright install chromium`.
- 한 번의 갱신(`refresh`)에 약 215 쿼터(질문 목록 45 + 질문 123문항 + 랭킹 45 + runs/categories 2)를 쓰고, 호출 사이에 2.2초를 쉬어 30회/분 버켓 안에 둡니다.
- 이번 첫 스냅샷은 앞선 스파이크에서 받아 둔 16개 분야 36문항을 재사용해 추가 146 쿼터로 마쳤습니다.
- `scripts/snapshot_config.json`에 갱신할 분야 45개와 질문 123개 목록이 있습니다.
- `raw/`는 `.gitignore`에 넣었습니다. `data/`와 `docs/data/`의 JSON(약 1.1MB)이 사이트가 쓰는 저장 스냅샷입니다.

## 주간 갱신

`.github/workflows/refresh.yml`이 매주 월요일 09:30 KST(00:30 UTC)과 `workflow_dispatch` 수동 실행으로 같은 파이프라인을 돌립니다.

1. `GENRANK_API_KEY` 시크릿을 환경변수로 넣고 `scripts/fetch_genrank.py refresh` 실행 (일요일 측정 완료 주를 월요일에 받아 일요일 하루 한도 100을 피함)
2. `scripts/fetch_genrank.py`가 `raw/`에 스냅샷 저장 -> `scripts/build_graph.py` -> `scripts/build_site.py`
3. 빈 결과 검사(그래프, 퍼즐, 근거, meta)를 통과하고 `data/`와 `docs/`가 바뀌면 커밋과 푸시 (GitHub Pages가 `main` 브랜치 `docs/` 폴더를 서빙)

저장소 Settings > Secrets and variables > Actions 에 `GENRANK_API_KEY`를 등록해야 합니다.
시크릿이 비어 있거나 401/403/429/빈 응답이 나오면 워크플로가 실패하며, 이전 `data/`와 `docs/`는 커밋되지 않고 그대로 남습니다.

## 퍼즐을 검증하는 방법

- 시작, 목표 쌍은 `scripts/build_graph.py`의 `CURATED_PAIRS`에 있습니다. 빌드할 때마다 BFS로 다시 검증합니다:
  - 두 단어 모두 노이즈가 아니고 "주요 단어"(언급 2회 이상 또는 분야 상위 10위)
  - 두 단어의 분야 집합이 겹치지 않음
  - 최단 거리가 2~4칸이고, 모든 칸에 근거(같은 답변 또는 같은 출처)가 존재
- 검증에 실패한 쌍은 자동 선택(주요 단어 쌍을 점수순으로 골라 카테고리/단어 중복 제거)으로 채웁니다.
- 최단 경로는 동점일 때 유명한(언급이 많은) 중간 단어와 노이즈가 아닌 단어를 고릅니다.
- `scripts/verify_site.py`는 현재 `data/graph.json`과 `data/evidence.json`으로 퍼즐 18개 모두에 대해 BFS 최단 거리 == `steps`, 경로의 모든 칸이 실제 엣지, 모든 칸에 근거가 있는지 다시 확인합니다.

## 안정성과 오류 처리

| 상황 | 화면 |
| --- | --- |
| 데이터 로딩 중 | 스피너와 "퍼즐 데이터를 불러오는 중입니다…" (첫 HTML에는 이 문구 대신 실제 퍼즐 보드와 GenRank 링크가 들어 있음) |
| 응답이 느릴 때 (**7초 초과**) | "응답이 평소보다 늦어지고 있습니다" 안내 + "다시 시도" 버튼 (요청은 계속 기다림) |
| 네트워크 오류, **15초 타임아웃** | "퍼즐 데이터를 불러오지 못했습니다" + 이유(시간 초과 / HTTP 상태 / JSON 오류 / 네트워크) + "다시 시도" 버튼 |
| 그래프, 퍼즐 데이터가 비었을 때 (빈 결과) | "이번 주 데이터가 비어 있습니다" / "이번 주에는 열 수 있는 퍼즐이 없습니다" + "다시 불러오기" 버튼 |
| 근거 파일 로딩 실패 | 결과 화면에 "근거 다시 불러오기" 버튼 |
| 없는 퍼즐 번호 (`?p=`, 주소) | "요청한 퍼즐을 찾을 수 없습니다" + 오늘의 퍼즐/목록 링크 |
| 직접 경로에서 이어지지 않는 두 브랜드 | "이번 주 데이터에서 이어지지 않습니다" + 가장 가까운 허브 브랜드와 대안 경로 버튼 |
| 수집 스크립트 (`fetch_genrank.py`) 오류 | 429는 Retry-After만큼 기다려 3회까지 재시도, 500/503도 3회 재시도, 401/403/404/410, 30초 타임아웃, 빈 응답, 비JSON은 이유를 stderr에 적고 종료. 파일은 임시 파일 -> `os.replace`로 원자적으로 쓰고, 모든 호출이 성공한 뒤에만 `raw/`를 바꿈 |

## 디자인 결정

- 순백색 바탕 `#FFFFFF`, 옅은 쿨그레이 보조면 `#F6F7F9`, `1px solid #E5E7EB` 테두리만 씁니다. 그림자, 그라데이션, 유리 효과, 색 띠 카드, 이모지 아이콘은 쓰지 않습니다.
- 포인트 색은 딥 틸-에메랄드 `#0F766E` 하나입니다. 선택/도착 상태에는 옅은 `#F0FDFA`와 `#99F6E4` 테두리를 씁니다.
- 글꼴은 Pretendard(jsDelivr CDN, 오픈소스 OFL)에 시스템 산세리프 폴백, 자간 `-0.02em`, 숫자는 `tabular-nums`입니다.
- 모바일 390x844에서 가로 넘침이 없고, 버튼과 이웃 카드는 높이 44px 이상을 유지합니다. 화면 문구는 "같은 답변에서 함께 부른 이름"처럼 데이터의 의미를 그대로 적습니다. 첫 방문 안내 카드도 같은 팔레트와 1px 테두리만 쓰고 그림자를 쓰지 않습니다.
- og-image는 Pillow로 흰 바탕과 틸 포인트의 단어 사슬 그래픽을 직접 그립니다 (`og-image.png`, 1200x630).
- 2026-12-22 개편: 4지선다 찍기 튜토리얼을 없애고, 본 게임과 튜토리얼 모두 실제로 연결된 이웃만 보여 주는 길찾기로 통일했습니다. 튜토리얼 확인 키도 `acp.v2.tutorial`로 올려 기존 방문자도 새 튜토리얼을 한 번 봅니다.
- 2026-12-22 2차 개편: 퍼즐마다 이동 횟수 제한(최단 거리보다 2번 더 누를 수 있고, 다 쓰면 그 자리에서 멈춤)과 게임 오버를 넣고, 근거 카드를 관계 카드로 다시 설계했습니다. 카드 맨 위에 `단어 A → 단어 B`와 관계 배지를 두고, AI 답변 원문의 두 단어를 `<mark>`(`#CCFBF1` / `#0F766E`)로 표시합니다. 같은 출처 연결은 두 질문의 2행 비교로 보여 줍니다. 튜토리얼 예시는 `이케아`(가구 / 아이스크림 및 빙과 / 보험 이웃 6개)로 바꾸고 확인 키를 `acp.v3.tutorial`로 올렸습니다. `scripts/build_graph.py`의 `find_snippet`은 한 답변 안에서 두 이름이 문장을 넘어 떨어져 있어도 이름 주변만 잘라 `…`로 이어 붙여 원문 발췌를 만듭니다.
- 2026-12-22 3차 개편: 브랜드의 사업 분류를 단정하던 `같은 업종` / `다른 업종 연결` 배지를 없애고, 실제 데이터에 있는 두 가지 연결만 표시합니다. `AI 답변에 함께 언급`(같은 질문의 같은 AI 답변에 두 이름이 함께 나옴)과 `같은 출처 사이트 인용 (도메인)`(서로 다른 두 답변이 같은 출처 페이지를 인용함)입니다. 카드 하단 라벨은 `GenRank 질문 분야`로 바꾸고, 게임 안내와 튜토리얼에 참고 문구와 이케아 예시를 넣었습니다.
- 2026-12-22 5차 개편: 상단을 한 줄 게임 바(`출발 → 목표` + `남은 N칸` + 옅은 `최단 S칸`)와 짧은 경로 칩으로 줄이고, 검색창, 필터, `더 보기`를 없앴습니다. 매 턴 실제 이웃 중 6~8개를 분야 다양성과 시드 셔플로 고정 선택하며(목표 인접 시 목표, 아니면 최단 경로 이웃 1~2개 필수 포함, 18개 퍼즐 전부 최단 도착 시뮬레이션 검증), 선택지 버튼은 단어 이름과 짧은 분야 태그 한 개만 둡니다. 관계 카드는 기본 3요소(두 단어+배지, 질문 한 줄, 짧은 인용)만 보이고 GenRank 링크, 측정 주, 같은 출처 비교는 `출처 링크 보기` `<details>` 안에 그대로 보존합니다. 플레이 영역은 `#EEF6F5` 둥근 박스로 구분하고 튜토리얼은 규칙 2줄로 줄여 확인 키를 `acp.v5.tutorial`로 올렸습니다.
- 2026-12-22 6차 개편: (1) 인용문 글자 반 잘림을 없앴습니다. `-webkit-line-clamp`/`overflow: hidden`을 없애고 짧게 발췌한 문장을 줄간격 그대로 보여 주며, 인용문을 누르거나 `원문 전체 보기` 버튼을 누르면 스크롤되는 원문 전체 창(16~17px, 줄간격 1.75)이 열려 `evidence.json`의 실제 스니펫 전체와 `GenRank 브랜드`, `질문 분야`, `질문` 링크, 측정 주를 보여 줍니다(`닫기`, `Escape`, 바깥 클릭으로 닫음). `출처 링크 보기` `<details>`는 그대로 접혀 있습니다. (2) 선택지 분야 태그 스포일러를 없앴습니다. 8개 중 6개 이상이 같은 태그이거나 최단 경로 정답이 혼자 다른 태그인 턴은 태그를 표시하지 않고, 태그는 화면이 실제로 섞인 턴에서만 보여 줍니다. 오늘의 퍼즐 p01을 분야가 고루 섞이는(은행 3, 신용카드 3, 증권 2) `하나은행 → DB손해보험`으로 바꾸고, 18개 퍼즐 턴별 분야 태그를 점검해 검증 리포트에 남깁니다. (3) 튜토리얼 규칙을 자연스러운 일상 한국어로 다시 쓰고 핵심만 `#0F766E` 굵은 글씨로 강조합니다(확인 키 `acp.v6.tutorial`).
- 2026-12-23 7차 개편(v7): (1) `scripts/fetch_genrank.py`와 `.github/workflows/refresh.yml`을 추가해 저장소에서 GenRank.com API v2를 직접 호출하는 코드와 주간 자동 갱신을 분명히 했습니다. (2) 첫 HTML에 p01의 출발과 목표 단어, GenRank.com 원문 링크(브랜드, 질문 분야 순위, 질문), 선택지 8칸을 정적으로 넣었습니다(`scripts/build_site.py`의 `static_board_for`가 `app.js`와 같은 결정적 규칙을 계산). 홈 첫 화면은 날짜와 무관하게 p01로 고정해 정적 HTML과 브라우저 화면이 항상 같습니다. (3) 퍼즐 헤더 아래에 출발과 목표의 GenRank.com 개별 페이지 직링크와 측정 주를 바로 보여 주는 원문 줄(`src-strip`)을 두었습니다. (4) 결과 카드와 게임 오버 카드에 `다음 할 일`(경유한 브랜드 GenRank 브랜드, 분야 순위 링크, `내가 찾은 경로 vs AI 최단 경로` 비교, 경로의 질문 원문 링크, 결과 공유하기)을 넣었습니다. (5) 첫 화면 부제, 갱신 안내 한 줄, 7초 느림 안내와 15초 타임아웃 오류 이유, 다시 시도 버튼을 추가했습니다.
- 2026-12-24 8차 개편(v8): (1) 홈 맨 위 한 줄 바에 **오늘의 퍼즐**(날짜 시드로 18개 중 하나가 매일 00:00 KST에 바뀜)과 `localStorage` 기반 **푼 퍼즐 수 / 연속 도전 일수**를 넣었습니다. 홈 첫 화면 문구를 "내 브랜드가 AI 답변에서 어떤 말과 묶이는지, 매일 한 판씩 따라가 보세요"로 바꿨습니다. (2) 홈과 `/facts/`에 **데이터에서 찾은 최단 연결 6가지**(출발→경유→도착 경로, AI 답변 원문 발췌 `<mark>` 강조, 같은 출처 비교, GenRank 브랜드/질문/질문 분야 링크)를 정적 HTML로 펼쳤습니다. (3) 결과의 `다음 할 일`에 **단계별 경로 비교**(1칸씩 `내 경로` vs `AI 최단`, 단어마다 GenRank 브랜드 링크), **다음 퍼즐 바로 풀기**, **오늘의 퍼즐 결과 복사**, **사실 근거 보러 가기**를 추가했습니다. (4) 정적 HTML에 `퍼즐을 풀면` 안내를 넣어 JS 없이도 핵심 기능 흐름을 읽을 수 있게 했고, `docs/screenshots/`에 모바일·PC 화면을 커밋했습니다. (5) Häagen-Dazs의 한국어 표기(하겐다즈) 별칭을 스니펫 추출에만 보태 연결 카드에 AI 답변 원문 발췌가 보이게 했습니다.

- 2026-12-25 9차 개편(v9): (1) 구체 사용자와 여는 순간(주간 마케팅 회의 10분 전 브랜드 담당자)을 홈 인트로, 메타, 소개, README에 통일하고 홈 첫 화면 위쪽에 **내 브랜드 경로 확인하기** 진입 버튼을 넣었습니다. (2) 직접 경로 만들기(커스텀 퍼즐)를 홈과 `/custom/` 전용 페이지에 넣었습니다. 출발/도착 브랜드 검색, 분야 필터, 즉시 플레이, 이어지지 않을 때 가장 가까운 허브 브랜드와 대안 경로 버튼을 안내합니다. (3) 브랜드 페이지 2,681개와 분야 페이지 45개, `/brands/`, `/categories/`를 정적 생성하고 각 페이지에 고유 title/description/OG/canonical/JSON-LD와 sitemap 수록을 넣었습니다. (4) 결과 화면 다음 할 일에 출발 브랜드 페이지 링크, 같은 출발에서 다른 도착 브랜드로 이어 풀기 버튼, 브랜드별 페이지 링크를 추가했습니다. (5) 로딩 실패/빈 그래프/빈 퍼즐/빈 검색 안내와 **다시 불러오기** 복구 동작을 넣고 요청 가로채기로 검증했습니다.
- 2026-12-26 10차 개편(v10): (1) 흰 바탕·1px 테두리·`#0F766E`·Pretendard 원칙 위에서 모바일 390x844 조판을 다시 잡았습니다. 안내 글자 12~14px, 행간 1.55, 놀이판 분야 태그·최단 칸 `#5B6B68`, 선택지 56px, 조작 버튼 44px, 첫 화면 진입 버튼 36px. (2) `/design/` 페이지에 디자인 시스템 표, 흔한 AI 디자인 배제 표, 화면 캡처 12장, 페이지별 메타 태그 표본, 검증 명령을 정적으로 올렸습니다. (3) 브랜드 2,681장, 분야 45장, 퍼즐 18장, 허브 7장의 1200x630 공유 그림을 빌더가 직접 그려 페이지마다 다른 `og:image`로 넣습니다. (4) 홈 보드 바로 아래에 이번 주 가장 의외의 연결(아이스크림에서 자동차 보험까지 3칸)을 질문 원문, 답한 AI 서비스, 인용 발췌, 같은 출처 도메인과 함께 펼쳤습니다. (5) 일반 사용자를 위해 오늘의 퍼즐 바에 `랜덤 한 판`, 퍼즐 목록에 `아무 퍼즐이나 한 판 뽑기`를 넣었습니다.

## 검증

```bash
# 로컬: docs/ 를 8765 포트로 띄운 뒤
python3 scripts/verify_site.py http://127.0.0.1:8765/ downloads/ai_chain_puzzle_v10/verify_local

# 배포 URL
python3 scripts/verify_site.py https://yjspheal.github.io/ai-chain-puzzle/ downloads/ai_chain_puzzle_v10/verify_live
```

`scripts/verify_site.py`는 Playwright(Chromium)로 다음을 확인합니다.

- 현재 데이터로 퍼즐 18개 BFS 최단 거리, 경로 엣지, 칸별 근거 존재 검증
- 정적 HTML: `index.html` 원문에 "불러오는 중"이 없고 p01의 `하나은행`/`DB손해보험`, 선택지 8칸(data-node), GenRank `/ko-kr/e/`, `/ko-kr/c/`, `/ko-kr/q/` 직링크가 들어 있는지, JS 로드 후 보드가 정적 HTML과 같은지
- 첫 화면 `src-strip`의 출발과 목표 GenRank 개별 링크와 측정 주, 결과, 게임 오버 화면의 `다음 할 일` 카드(브랜드 링크, 경로 비교 2줄, 질문 링크, 공유 버튼)
- 1280x800(PC)과 390x844(모바일)에서 첫 화면, 플레이 중(방금 이어진 근거 카드), 도착 결과(칸별 GenRank `/ko-kr/c/`, `/ko-kr/e/`, `/ko-kr/q/` 링크와 측정 주) 스크린샷
- 첫 방문(`localStorage` 비움) 상태에서 튜토리얼 카드 표시, 규칙 2줄(최단 거리보다 `2번까지 더`, `처음부터 다시`, `정답 보기`, `AI 답변에 함께 언급된 단어`, `예상 밖의 분야`를 `#0F766E` 굵은 글씨로 강조), `이케아`의 실제 이웃 6개만 표시(가구 / 아이스크림 및 빙과 / 보험 3개 분야, 가짜 오답, `data-correct` 없음), 시몬스, 현대해상, 월드콘을 눌러 관계 카드 배지와 두 단어 `<mark>` 하이라이트, 같은 출처 2행 비교 표시, 인용 발췌에 잘림이 없는지, `원문 전체 보기` 창이 튜토리얼 위에 열리고 `Escape`에 창만 닫히는지, `월드콘` → `메로나` 2칸 도착 `성공! 2칸 만에 도착 (최단 2칸)`, `오늘의 퍼즐 시작하기` 닫기와 `acp.v6.tutorial` 저장, 새로고침 후 재표시 안 됨, `놀이 방법` 재오픈, `Escape`/바깥 클릭/건너뛰기 닫기, `/puzzles/pXX/` 첫 방문 표시
- 튜토리얼 카드가 1280x800과 390x844 뷰포트 안에 들어오고 버튼 높이가 44px 이상인지, `docs/data/tutorial.json`의 노드가 `data/graph.json`과 일치하고 이웃이 모두 실제 엣지이며 `data/evidence.json` 근거, 발췌와 맞는지
- 본 게임: `출발` → `목표`, `남은 N칸` / `최단 S칸`, `← 뒤로`가 이동 1번을 돌려주는지, `다시 시작`이 항상 누를 수 있는지, 보이는 이웃이 모두 실제 이웃인지, 검색, 연결 유형 필터, 정렬, `더 보기` 토글, 칸 이동 후 관계 카드(단어 쌍, 관계 배지, 질문+모델, 하이라이트 발췌에 잘림 없음, `원문 전체 보기` 창에 실제 증빙 스니펫 전체, 큰 글씨, 스크롤, GenRank 링크, 측정 주, `닫기`/`Escape`/바깥 클릭 닫기), `출처 링크 보기`가 열리고 링크, 측정 주를 보여 주는지, 결과 `성공! N칸 만에 도착 (최단 K칸)`, 칸별 관계 카드, 결과 공유 텍스트(`AI 꼬리물기 #1 / 하나은행→DB손해보험 4/4칸`), 최단보다 긴 경로에서 `최단 경로 보기` 비교
- 태그 스포일러 방지: 18개 퍼즐 53턴 시뮬레이션에서 6개 이상 동일 태그 또는 정답 단독 태그인 보드(수정 전 19턴, 그중 `7:1` 정답 단독 태그 3턴 중 맘스터치 1턴은 p01 교체로 사라지고 남은 2턴은 숨김)는 태그를 숨기고, 실제 UI 18개 퍼즐 주행에서 매 턴 표시 여부와 태그 값이 모델과 일치하는지
- 이동 제한: 남은 이동 2칸 이하에서 `.is-warn` 앰버(`rgb(180, 83, 9)`), 0칸 미도착에서 게임 오버 카드(`아쉽지만 이동 횟수를 다 썼어요`), 이웃 잠금, `다시 도전하기` 초기화, `최단 경로 보기` 결과 전환
- v8 오늘의 퍼즐 바: KST 날짜로 계산한 오늘의 퍼즐과 링크(`puzzles/pXX/`) 일치, 새 브라우저는 "아직 푼 퍼즐이 없습니다", 풀이 뒤 `푼 퍼즐 N개 / 연속 도전 1일`과 `오늘 퍼즐 완료` 표시, 새로고침 뒤에도 기록 유지
- v8 최단 연결 6가지: `docs/data/facts.json` 6개 `connection`이 실재 엣지와 근거(같은 답변 발췌 또는 같은 출처 비교), GenRank `/e/` `/q/` `/c/` 링크, 측정 주를 갖는지; 정적 `index.html`·`facts/index.html`에 6장 카드(경로 노드 3개 이상, `출발`/`경유`/`도착`, `conn-quote` + `rel-mark`, `/ko-kr/e/`, `/ko-kr/q/`); 실제 UI(데스크톱·모바일)에 6장이 보이고 가로 넘침 없음
- v8 다음 할 일: `.na-step` 행 수 = 최단 칸 수, 각 행 `내 경로`/`AI 최단` 단어 2+2개와 GenRank 브랜드 링크 4개, 같은 경로는 전부 `같음`, `다음 퍼즐 바로 풀기` 클릭 시 `puzzles/p02/`로 이동, `오늘의 퍼즐 결과 복사`와 `사실 근거 보러 가기`(홈 결과에서 페이지 이동 없이 `#connections` 제목으로 스크롤)
- README가 가리키는 `docs/screenshots/`에 모바일·데스크톱 PNG 18장(오류·빈 결과·가장 의외의 연결·디자인 페이지 포함)이 실제 커밋돼 있고 README가 모두 참조하는지
- API 키 노출 0: 공개 `docs/`의 HTML/JS/CSS/JSON과 라이브 `index.html`·`app.js`·`style.css`·`data/facts.json`·`about/`에서 `Bearer <실제값>`, `GENRANK_API_KEY=<값>`, `api_key=...` 패턴 0건이며 브라우저가 GenRank API를 직접 부르지 않음
- 콘솔 에러, 페이지 에러, 실패한 요청 0건
- 모바일에서 `scrollWidth > clientWidth` 넘침 0건, 터치 영역 44px 미만 0건
- 내부 링크와 자산 HTTP 200 확인
- 생성된 HTML/JS/CSS와 화면 UI 문구에 가운데 점(`, `) 없음 (GenRank 원문 인용 제외)
- 화면 UI 문구와 생성된 HTML/JS/CSS에 `업종` 없음, 관계 배지가 `AI 답변에 함께 언급` / `같은 출처 사이트 인용 (도메인)` 규칙과 일치
- 퍼즐 페이지, 자유 모드(단어 검색과 시작), 사실/소개/목록 페이지 확인
- v9 정적 페이지: 브랜드 페이지 2,681개/분야 페이지 45개 생성 수 일치, 모든 페이지의 title/description/OG/canonical/JSON-LD와 링크 확인, 대표 페이지 HTTP 200, sitemap에 전 브랜드/분야 URL 수록
- v9 직접 경로: 홈 CTA 첫 화면 노출과 입력란 포커스 이동, 빈 검색 안내, 분야 필터 추천, 도달 가능 쌍 즉시 플레이, 도달 불가 쌍의 허브/대안 경로 버튼과 클릭 후 보드 열림, `/custom/?from=`, `/custom/?from=&to=` 로딩
- v9 결과 다음 할 일: 출발 브랜드 페이지 링크(`/brand/{slug}/`), 경유 브랜드별 브랜드 페이지 링크, 다른 도착 브랜드로 이어 풀기 클릭 시 같은 출발의 새 보드 열림, 단계별 비교/공유/GenRank 링크 유지
- v9 브랜드/분야 페이지 UI: 이웃 브랜드 링크 이동, GenRank `/e/` `/c/` `/q/` 링크, custom 링크 미리 채우기, 가로 넘침 0, 가운데 점/`업종` 0
- v9 오류/빈 결과: 그래프 요청 실패 시 오류 안내와 다시 불러오기 복구, 빈 그래프/빈 퍼즐 안내와 다시 불러오기 버튼, 데스크톱과 모바일 스크린샷
- v9 README 상단(첫 12,000자)에 실행 명령, API v2 5개 경로, 오류/빈 결과 요약, 사용자 장면이 들어 있는지
- v10 og:image: 브랜드 2,681개, 분야 45개, 퍼즐 18개 페이지 전부의 `og:image`와 `twitter:image`가 페이지마다 다른 `og/...png`를 가리키는지, 2,751장 PNG 파일이 실제 있고 1200x630인지; 표본 5개(브랜드 3, 분야 2) 페이지의 title, description, og:title, og:description, og:image가 모두 다른지
- v10 가장 의외의 연결: 홈 보드 바로 아래에 경로 4개, 칸 3개, 인용 발췌 2개, AI 서비스 이름(Google AI Overviews, Naver AI Briefing, GPT-6 Luna), 같은 출처 도메인(kcsi.kmac.co.kr), GenRank `/e/` `/q/` `/c/` 링크, `puzzles/p02/` 링크, 사실 페이지 링크, 가로 넘침 0
- v10 `/design/`: 디자인 시스템 표·AI 디자인 배제 표·메타 표본 표 3개, 캡처 12장 실제 로드, `#0F766E` `Pretendard` `1px` `44px` `390x844` `1280x800` `5.6:1` 포함, footer 링크, sitemap 수록, 모바일 가로 넘침 0
- v10 모바일 조판: 첫 화면 선택지 8개가 390x844 안에 들어오고, 분야 태그 색 `rgb(91, 107, 104)`, 안내 14px/12px, 선택지 56px·조작 버튼 44px 이상
- v10 랜덤 한 판: 홈 오늘의 퍼즐 바의 `랜덤 한 판` 링크, 퍼즐 목록의 `아무 퍼즐이나 한 판 뽑기` 버튼을 누르면 퍼즐 페이지(`puzzles/pXX/`)가 열리는지
- v10 README 상단(첫 12,000자)에 화면 갤러리, 디자인 시스템 표, `/design/` 링크, 메타 표본, 가장 의외의 연결이 들어 있는지

## 보안 원칙

- `GENRANK_API_KEY`는 `os.environ["GENRANK_API_KEY"]`로만 읽고, 저장소 파일, JSON, 로그, 커밋, 프론트엔드 어디에도 쓰지 않습니다. `scripts/fetch_genrank.py`는 오류 메시지에도 키를 넣지 않습니다.
- GitHub Actions에서는 `${{ secrets.GENRANK_API_KEY }}`만 환경변수로 넘깁니다.
- 브라우저는 GenRank API를 직접 부르지 않습니다. 정적 JSON 스냅샷만 읽습니다.
- 인덱스 전체를 다시 배포하지 않고 이 화면에 보여 주는 45개 분야 123개 질문의 결과와 파생 그래프만 저장합니다.

## 출처와 라이선스

- 데이터 출처: [GenRank.com](https://www.genrank.com/ko-kr). GenRank.com 이용약관 제3조에 따라 출처를 표시합니다. 측정 주 2026-52주(2026-12-20), 방법론 v7.2.
- AI가 더 자주, 함께 부른 이름은 품질이나 판매 순위가 아닙니다. GenRank.com은 이 퍼즐의 내용을 보증하지 않습니다.
- 글꼴: Pretendard (SIL OFL 1.1, CDN), Noto Sans KR (SIL OFL 1.1, og-image 생성에만 사용).
- 만든 사람: 유정님이 Pickle(AI 비서)과 함께 만들었습니다. 데이터 수집, 그래프 계산, 정적 페이지 생성은 저장소의 Python 스크립트가 맡습니다.
