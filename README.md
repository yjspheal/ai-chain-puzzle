# AI 꼬리물기

출발 단어에서 목표 단어까지, AI 6곳 답변에서 실제로 연결된 이웃만 보고 누르며 최소 칸수로 이어 가는 위키백과 게임식 길찾기 퍼즐입니다.
데이터는 [GenRank.com](https://www.genrank.com/ko-kr) API v2의 2026-52주(2026-12-20 측정) 스냅샷을 씁니다.

- 배포 주소: https://yjspheal.github.io/ai-chain-puzzle/
- 저장소: https://github.com/yjspheal/ai-chain-puzzle

<p>
  <img src="screenshots/mobile_01_start.png" alt="모바일 첫 화면 (390px)" width="270">
  <img src="screenshots/mobile_02_playing.png" alt="모바일 플레이 중 (390px)" width="270">
  <img src="screenshots/mobile_03_result.png" alt="모바일 도착 결과와 연결 근거 (390px)" width="270">
</p>

<img src="screenshots/desktop_01_start.png" alt="데스크톱 첫 화면 (1280px)" width="820">

## 노는 법

1. 오늘의 퍼즐은 서로 다른 두 분야의 단어로 시작합니다. 2026년 12월 22일의 퍼즐은 **출발 맘스터치 → 목표 LG전자 (최단 4칸)** 입니다.
2. 화면에는 지금 단어와 **실제로 연결된 이웃만** 모두 보여 줍니다. 가짜 오답은 없습니다. 이웃이 많으면 이름 검색, 연결 유형(전체 / 같은 AI 답변 / 같은 출처) 필터, 연결 강도순 / 가나다순 정렬, 상위 12개 먼저와 `더 보기` 토글로 좁혀 봅니다.
3. 이웃을 누르면 한 칸 이동하고, **방금 이어진 근거**가 바로 뜹니다. 근거에는 `같은 AI 답변 / 모델`, 질문, 발췌 원문, GenRank 브랜드(`/ko-kr/e/`), 분야(`/ko-kr/c/`), 질문(`/ko-kr/q/`) 링크와 측정 주 `2026-52주 (2026-12-20)`가 붙습니다. 지나온 경로는 위쪽 경로 막대에 쌓입니다.
4. 두 단어는 아래 둘 중 하나를 만족하면 연결입니다.
   - **A. 같은 AI 답변에서 함께 언급**: 한 질문의 한 모델 답변에 두 이름이 모두 나옴
   - **B. 같은 출처를 함께 인용**: 서로 다른 두 답변이 같은 URL을 인용했고, 각 답변에 두 이름이 하나씩 나옴 (블로그, 포털, 커뮤니티, 쇼핑몰, 위키, 유튜브 같은 일반 플랫폼 도메인 제외)
5. 목표에 닿으면 `성공! N칸 만에 도착 (최단 K칸)` 요약과 칸별 GenRank 링크 근거가 나옵니다. 내 경로가 최단보다 길었으면 `최단 경로 보기`로 비교하고, `결과 공유 (텍스트 복사)`는 `AI 꼬리물기 #1 / 맘스터치→LG전자 4/4칸` 형식의 텍스트를 복사합니다.
6. 뒤로가기(한 칸 되돌리기), 힌트 1회(다음 단어 첫 글자와 분야, 남은 최단 칸), 포기하고 정답 보기가 있습니다. 완료하면 다음 퍼즐 풀기, **임의의 두 단어 이어 보기(자유 모드)** 로 이어집니다.

기록(완료한 퍼즐, 연속 일수)은 브라우저 `localStorage`에만 저장합니다.

처음 방문한 `/`, `/puzzles/pXX/` 화면에서는 규칙 3줄과 2칸 미니 체험(실제 그래프의 `출발 맘스터치 → 목표 illy`, 맘스터치의 실제 이웃 6개 중 `메가커피`를 누르면 AI 답변 근거가 뜨고, `illy`가 목표로 이어짐)을 담은 안내 카드가 한 번 뜹니다. 가짜 오답이나 4지선다는 없으며, 어느 이웃을 눌러도 실제 연결로 이동합니다. 확인 여부는 `localStorage`(`acp.v2.tutorial`)에 저장하고, 제목 위 `놀이 방법` 버튼으로 언제든 다시 열 수 있습니다. 카드 내용은 `scripts/build_site.py`가 `data/graph.json`과 `data/evidence.json`에서 직접 만들어 `docs/data/tutorial.json`과 정적 HTML에 넣습니다.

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
| p01 맘스터치 → LG전자 | 맘스터치 → 메가커피 → illy → 필립스 → LG전자 | 4 |
| p02 Häagen-Dazs → 삼성화재 | Häagen-Dazs → 월드콘 → 이케아 → 삼성화재 | 3 |
| p07 루이 비통 → 코베아 | 루이 비통 → Longchamp → 노스페이스 → 코베아 | 3 |

p02의 마지막 다리는 가구 질문과 자동차 보험 질문이 같은 산업별 조사 보고서(KCSI)를 함께 인용해서 생겼습니다.
p01의 각 단계는 `data/puzzles.json`과 `data/evidence.json`에 근거(질문, 모델, 원문 문장, 공유 출처 URL)가 저장되어 있습니다.

## 화면 구성 (정적 생성, SSG)

| 주소 | 내용 |
| --- | --- |
| `/` | 오늘의 퍼즐(바로 플레이), 그래프에서 찾은 사실 미리보기, 퍼즐 18개 목록 |
| `/puzzles/` | 퍼즐 목록 |
| `/puzzles/{id}/` | 퍼즐별 고유 페이지 (18개). 시작/도착 단어, GenRank 링크, 노는 법 |
| `/facts/` | 데이터에서 찾은 사실 6개 (실측 수치와 GenRank 근거 링크) |
| `/about/` | 규칙, 데이터 구조, API 경로, 노이즈 필터, 한계, 라이선스 |
| `/og-image.png` | 1200x630 공유 그림. `scripts/build_site.py`가 Pillow로 직접 그림 |
| `/robots.txt`, `/sitemap.xml` | 검색 노출용. `noindex` 없음, 모든 페이지 첫 HTML에 본문 텍스트 포함 |

페이지마다 고유 `<title>`, `<meta name="description">`, Open Graph(`og:title`, `og:description`, `og:image`, `og:url`), canonical, JSON-LD를 넣습니다.

### 그래프에서 찾은 사실 6개

1. 최단 경로가 가장 많이 지나가는 다리 단어: Hoka (11,012개 경로) / illy (10,296) / 메가커피 (8,280)
2. Häagen-Dazs에서 삼성화재까지 3단계 (마지막 다리는 같은 출처 인용)
3. 분야를 넘는 연결의 희소성: 45개 분야 990쌍 중 4단계 안에 이어지는 쌍은 30쌍(3.0%), 직접 이어지는 쌍은 17쌍
4. AI 6곳이 같은 이름을 부른 정도: 질문별 이름 겹침 평균 21.1%, 가장 많이 겹친 분야 AI 어시스턴트(55.5%), 가장 적게 겹친 분야 호텔 및 숙박(3.8%)
5. 모델마다 답변 한 개에 담은 이름 수: Claude Haiku 5.5 평균 9.4개 / GPT-6 Luna 평균 3.7개
6. 두 분야에 함께 나오는 다리 이름 33개

## 사용한 GenRank API v2 경로

| 경로 | 쓰는 곳 |
| --- | --- |
| `GET /runs?language=ko&weeks=2` | 측정 주가 `completed`인지 확인 |
| `GET /categories?language=ko&limit=1000` | 분야 목록 |
| `GET /categories/{key}/questions?language=ko&limit=200` | 분야별 질문 목록 (45개 분야) |
| `GET /questions/results?language=ko&slugs=...` | 질문별 응답 원문, 엔티티, 인용 출처 (50문항씩 묶어 3회, 123문항) |
| `GET /categories/{key}/rankings?language=ko&limit=20` | 분야별 상위 20위 (단어의 분야 순위 표시) |

주간 갱신 1회에 약 215 쿼터(질문 목록 45 + 질문 123문항 + 랭킹 45 + runs/categories 2)를 씁니다.
이번 첫 스냅샷은 앞선 스파이크에서 받아 둔 16개 분야 36문항을 재사용해 추가 146 쿼터로 마쳤습니다.

## 로컬 실행과 빌드

```bash
# 1) 수집 (GENRANK_API_KEY 환경변수 필요, 키는 파일에 저장하지 않음)
export GENRANK_API_KEY="grk_..."   # 개발 트랙 키
python3 scripts/fetch_data.py all  # raw/ 에 응답 저장 (약 14MB, git에는 넣지 않음)

# 2) 그래프, 퍼즐, 사실 생성  raw/ -> data/
python3 scripts/build_graph.py

# 3) 정적 페이지 생성  data/ -> docs/
python3 scripts/build_site.py

# 4) 로컬 확인
python3 -m http.server 8765 --directory docs
# http://127.0.0.1:8765/
```

- 필요 패키지: Python 3.10+ (표준 라이브러리), `pillow`(og-image 생성), `playwright`(검증 스크립트).
- `scripts/snapshot_config.json`에 갱신할 분야 45개와 질문 123개 목록이 있습니다.
- `raw/`는 `.gitignore`에 넣었습니다. `data/`와 `docs/data/`의 JSON(약 1.1MB)이 사이트가 쓰는 저장 스냅샷입니다.

## 주간 갱신

`.github/workflows/refresh.yml`이 매주 월요일 09:30 KST(00:30 UTC)에 같은 파이프라인을 돌립니다.

1. `GENRANK_API_KEY` 시크릿으로 `scripts/fetch_data.py all` 실행 (일요일 측정 완료 주를 월요일에 받아 일요일 하루 한도 100을 피함)
2. `scripts/build_graph.py` -> `scripts/build_site.py`
3. `data/`와 `docs/`가 바뀌면 커밋과 푸시 (GitHub Pages가 `main` 브랜치 `docs/` 폴더를 서빙)

저장소 Settings > Secrets and variables > Actions 에 `GENRANK_API_KEY`를 등록해야 합니다.
`workflow_dispatch`로 수동 실행도 됩니다.

## 퍼즐을 검증하는 방법

- 시작·목표 쌍은 `scripts/build_graph.py`의 `CURATED_PAIRS`에 있습니다. 빌드할 때마다 BFS로 다시 검증합니다:
  - 두 단어 모두 노이즈가 아니고 "주요 단어"(언급 2회 이상 또는 분야 상위 10위)
  - 두 단어의 분야 집합이 겹치지 않음
  - 최단 거리가 2~4칸이고, 모든 칸에 근거(같은 답변 또는 같은 출처)가 존재
- 검증에 실패한 쌍은 자동 선택(주요 단어 쌍을 점수순으로 골라 카테고리/단어 중복 제거)으로 채웁니다.
- 최단 경로는 동점일 때 유명한(언급이 많은) 중간 단어와 노이즈가 아닌 단어를 고릅니다.
- `scripts/verify_site.py`는 현재 `data/graph.json`과 `data/evidence.json`으로 퍼즐 18개 모두에 대해 BFS 최단 거리 == `steps`, 경로의 모든 칸이 실제 엣지, 모든 칸에 근거가 있는지 다시 확인합니다.

## 안정성과 오류 처리

| 상황 | 화면 |
| --- | --- |
| 데이터 로딩 중 | 스피너와 "퍼즐 데이터를 불러오는 중입니다…" |
| 네트워크 오류, 15초 타임아웃 | "퍼즐 데이터를 불러오지 못했습니다" + 다시 시도 버튼 |
| 근거 파일 로딩 실패 | 결과 화면에 "근거 다시 불러오기" 버튼 |
| 없는 퍼즐 번호 (`?p=`, 주소) | "요청한 퍼즐을 찾을 수 없습니다" + 오늘의 퍼즐/목록 링크 |
| 퍼즐이 비었을 때 | "이번 주에는 열 수 있는 퍼즐이 없습니다" + 다시 불러오기 |
| 이어 갈 이웃이 없을 때 | "지나가지 않은 이웃이 없습니다. 한 칸 되돌아가…" / "조건에 맞는 이웃이 없습니다. 검색어나 연결 유형을 바꿔 보세요." |
| 자유 모드에서 이어지지 않는 두 단어 | "이 두 단어는 이번 주 데이터에서 이어지지 않습니다" |

## 디자인 결정

- 순백색 바탕 `#FFFFFF`, 옅은 쿨그레이 보조면 `#F6F7F9`, `1px solid #E5E7EB` 테두리만 씁니다. 그림자, 그라데이션, 유리 효과, 색 띠 카드, 이모지 아이콘은 쓰지 않습니다.
- 포인트 색은 딥 틸-에메랄드 `#0F766E` 하나입니다. 선택/도착 상태에는 옅은 `#F0FDFA`와 `#99F6E4` 테두리를 씁니다.
- 글꼴은 Pretendard(jsDelivr CDN, 오픈소스 OFL)에 시스템 산세리프 폴백, 자간 `-0.02em`, 숫자는 `tabular-nums`입니다.
- 모바일 390x844에서 가로 넘침이 없고, 버튼과 이웃 카드는 높이 44px 이상을 유지합니다. 화면 문구는 "같은 답변에서 함께 부른 이름"처럼 데이터의 의미를 그대로 적습니다. 첫 방문 안내 카드도 같은 팔레트와 1px 테두리만 쓰고 그림자를 쓰지 않습니다.
- og-image는 Pillow로 흰 바탕과 틸 포인트의 단어 사슬 그래픽을 직접 그립니다 (`og-image.png`, 1200x630).
- 2026-12-22 개편: 4지선다 찍기 튜토리얼을 없애고, 본 게임과 튜토리얼 모두 실제로 연결된 이웃만 보여 주는 길찾기로 통일했습니다. 튜토리얼 확인 키도 `acp.v2.tutorial`로 올려 기존 방문자도 새 튜토리얼을 한 번 봅니다.

## 검증

```bash
# 로컬: docs/ 를 8765 포트로 띄운 뒤
python3 scripts/verify_site.py http://127.0.0.1:8765/ downloads/ai_chain_puzzle_verify

# 배포 URL
python3 scripts/verify_site.py https://yjspheal.github.io/ai-chain-puzzle/ downloads/ai_chain_puzzle_verify
```

`scripts/verify_site.py`는 Playwright(Chromium)로 다음을 확인합니다.

- 현재 데이터로 퍼즐 18개 BFS 최단 거리, 경로 엣지, 칸별 근거 존재 검증
- 1280x800(PC)과 390x844(모바일)에서 첫 화면, 플레이 중(방금 이어진 근거 카드), 도착 결과(칸별 GenRank `/ko-kr/c/`, `/ko-kr/e/`, `/ko-kr/q/` 링크와 측정 주) 스크린샷
- 첫 방문(`localStorage` 비움) 상태에서 튜토리얼 카드 표시, 규칙 3줄, 맘스터치의 실제 이웃 6개만 표시(가짜 오답·`data-correct` 없음, `컴포즈커피`/`스타벅스`/`투썸` 없음), 다른 이웃을 눌러도 실제 연결로 이동하고 근거 표시, `되돌아가기` 후 `메가커피` → `illy` 2칸 도착 `성공! 2칸 만에 도착 (최단 2칸)`, `오늘의 퍼즐 시작하기` 닫기와 `acp.v2.tutorial` 저장, 새로고침 후 재표시 안 됨, `놀이 방법` 재오픈, `Escape`/바깥 클릭/건너뛰기 닫기, `/puzzles/pXX/` 첫 방문 표시
- 튜토리얼 카드가 1280x800과 390x844 뷰포트 안에 스크롤 없이 들어오고 버튼 높이가 44px 이상인지, `docs/data/tutorial.json`의 노드가 `data/graph.json`과 일치하고 이웃이 모두 실제 엣지이며 `data/evidence.json` 근거와 문장이 맞는지
- 본 게임: `출발` → `목표`, `현재 이동 N칸` / `최단 K칸`, `뒤로가기 (한 칸)`, 보이는 이웃이 모두 실제 이웃인지, 검색·연결 유형 필터·정렬·`더 보기` 토글, 칸 이동 후 근거 카드와 GenRank 링크·측정 주, 결과 `성공! N칸 만에 도착 (최단 K칸)`, 결과 공유 텍스트(`AI 꼬리물기 #1 / 맘스터치→LG전자 4/4칸`), 최단보다 긴 경로에서 `최단 경로 보기` 비교
- 콘솔 에러, 페이지 에러, 실패한 요청 0건
- 모바일에서 `scrollWidth > clientWidth` 넘침 0건, 터치 영역 44px 미만 0건
- 내부 링크와 자산 HTTP 200 확인
- 생성된 HTML/JS/CSS와 화면 UI 문구에 가운데 점(`·`) 없음 (GenRank 원문 인용 제외)
- 퍼즐 페이지, 자유 모드(단어 검색과 시작), 사실/소개/목록 페이지 확인

## 보안 원칙

- `GENRANK_API_KEY`는 `os.environ["GENRANK_API_KEY"]`로만 읽고, 저장소 파일, JSON, 로그, 커밋, 프론트엔드 어디에도 쓰지 않습니다.
- 브라우저는 GenRank API를 직접 부르지 않습니다. 정적 JSON 스냅샷만 읽습니다.
- 인덱스 전체를 다시 배포하지 않고 이 화면에 보여 주는 45개 분야 123개 질문의 결과와 파생 그래프만 저장합니다.

## 출처와 라이선스

- 데이터 출처: [GenRank.com](https://www.genrank.com/ko-kr). GenRank.com 이용약관 제3조에 따라 출처를 표시합니다. 측정 주 2026-52주(2026-12-20), 방법론 v7.2.
- AI가 더 자주, 함께 부른 이름은 품질이나 판매 순위가 아닙니다. GenRank.com은 이 퍼즐의 내용을 보증하지 않습니다.
- 글꼴: Pretendard (SIL OFL 1.1, CDN), Noto Sans KR (SIL OFL 1.1, og-image 생성에만 사용).
- 만든 사람: 유정님이 Pickle(AI 비서)과 함께 만들었습니다. 데이터 수집, 그래프 계산, 정적 페이지 생성은 저장소의 Python 스크립트가 맡습니다.
