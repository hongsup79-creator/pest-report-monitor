# 국내 미발생 병원체 유입 감시 확장 — 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 모든 작물의 신규·발생보고를 모으고, 각 건의 병원체를 한국식물병명목록과 대조해 "국내 미발생" 여부·병원체 유형·금지병해충 여부를 붙여 보여준다.

**Architecture:** 병명목록은 GitHub Actions에서 연 1회 받아 `data/kr_records.json`으로 고정해 둔다. 매일 수집(`collect.py`) 때 제목에서 학명을 뽑아(`taxa.py`) 유형을 정하고, `kr_records.py`의 `KrIndex`로 국내 기록을 판정한다. 화면(`index.html`)은 탭 3개와 필터로 개편한다.

**Tech Stack:** Python 3.12, requests, pytest, GitHub Actions/Pages, 순수 HTML/JS(기존 유지)

**Spec:** `docs/superpowers/specs/2026-12-07-incursion-watch-design.md`

## Global Constraints

- 국내 기록 기준: 한국식물병명목록 온라인판(genebank.rda.go.kr), 판·받은 날짜를 파일과 화면 하단에 표시.
- 병명목록 요청: `POST https://genebank.rda.go.kr/getplntDissInfoList.do`, 요청 간격 3초 이상, 수동 실행(workflow_dispatch)만.
- 금지병해충 기준: 「식물방역법 시행규칙」 별표 1(국가법령정보센터 현행 조문). 판정 기준이 아니라 보조 태그.
- 해충(곤충·응애)·잡초 제외. 초록 저장 금지(태깅에만 사용).
- 확신이 없으면 "미기록"이 아니라 "판정 불가"(`undetermined`) 또는 "미기록(확인 필요)"(`pathogen_unrecorded_unverified`).
- 저장소 이름·Pages 주소 유지. 페이지 제목: "국내 미발생 병원체 유입 감시 — 국내외 신규보고 모니터".
- 기존 "4대 작물" 필터와 관심 병원체(`watch`) 표시 유지.

## 판정 값 (모든 태스크 공통)

`domestic_status` ∈
`pathogen_unrecorded`(병원체 국내 미기록) · `pathogen_unrecorded_unverified`(미기록, 이명 확인 안 됨) ·
`host_unrecorded`(병원체는 있으나 이 기주 미기록) · `recorded` · `recorded_eradicated`(MEMO에 제거·근절 기록) ·
`undetermined`(종 수준 학명 없음)

`pathogen_types` 원소 ∈ `바이러스` · `세균` · `파이토플라스마` · `곰팡이` · `난균` · `선충` · `미분류`
(병명목록 `PATHOG_KND`의 "바이러스(바이로이드)"→`바이러스`, "파이토플라즈마"→`파이토플라스마`로 정규화)

## Review Focus

1. 이명으로만 국내 기록이 있는 병원체(예: *Magnaporthe oryzae* 제목, 목록엔 *Pyricularia oryzae*) → `recorded`이어야 함. (Task 3 테스트)
2. 속 수준만 있는 제목(*Fusarium* sp., *Fusarium* spp.) → `undetermined`, 절대 미기록 아님. (Task 3)
3. 바이러스 이름의 대소문자·하이픈 차이("Tomato Leaf Curl New Delhi Virus" vs 목록 "Tomato leaf curl New Delhi virus") → 같은 병원체로 대조. (Task 2 정규화 테스트)
4. 제목에 기주 학명이 없고 영어 일반명만 있는 경우("on Guava") → 병원체 판정은 하되 기주 판정은 생략(`host_unrecorded`를 내지 않음). (Task 3)
5. 병명목록 받기가 일부 유형에서 실패(타임아웃)한 경우 → 기존 `kr_records.json`을 덮어쓰지 않고 실패로 끝냄. (Task 1)

---

### Task 1: 병명목록 받기 → `data/kr_records.json`

**Files:**
- Create: `scripts/fetch_kr_records.py`, `kr_records.py`(정규화 함수만), `.github/workflows/fetch-kr-records.yml`
- Test: `tests/test_kr_records.py`, 고정 자료 `tests/fixtures/lpdk_sample.json`(조사에서 본 레코드 형태로 4건: 세균 *Agrobacterium tumefaciens* 이명 `Bacterium tumefaciens`·`Rhizobium radiobacter`, 바이러스 Passiflora latent virus(MEMO "감염주를 제거…"), *Pyricularia oryzae* 기주 *Oryza sativa* `SEXULGENE_ASEXULGENE`=`Magnaporthe oryzae`, 속만 있는 레코드 1건)

**Interfaces:**
- Produces: `normalize_name(name: str) -> str` — 소문자, 공백 1칸, 하이픈 통일, 저자명 제거, "subsp./pv./f. sp." 유지. 예: `"Tomato Leaf Curl New-Delhi Virus"`→`"tomato leaf curl new delhi virus"`, `"Xanthomonas oryzae pv. oryzae (Ishiyama) Swings"`→`"xanthomonas oryzae pv. oryzae"`.
- Produces: `build_records(rows: list[dict], edition: str, fetched: str) -> dict`, 결과 스키마:
  ```json
  {"edition": "6.2판(2024)", "fetched": "2026-12-07",
   "pathogens": {"pyricularia oryzae": {"type": "곰팡이", "hosts": ["oryza sativa"], "abbr": [], "eradicated": false}},
   "synonyms": {"magnaporthe oryzae": "pyricularia oryzae", "bacterium tumefaciens": "agrobacterium tumefaciens"}}
  ```
  이명 출처: `SYNONYM_1`(`|` 구분, 앞 두 칸=속·종), `PT_SYN_GR_TXT`(`[=` … `]` 사이 학명, `@` 구분, FONT 태그 제거), `SEXULGENE_ASEXULGENE`. 바이러스는 약어(`PTHGOGAN_ABRV`)도 `synonyms`에 넣음. `eradicated`는 `MEMO`에 "제거|근절|박멸" 포함 시 true. 속만 있는 레코드(종 없음)는 건너뜀.

- [ ] **Step 1:** 시험 작성 — `test_normalize_virus_case_hyphen`, `test_normalize_strips_author_keeps_pv`, `test_build_records_synonyms`(위 두 이명 → 정식명), `test_build_records_teleomorph`(`magnaporthe oryzae`→`pyricularia oryzae`), `test_build_records_eradicated`(Passiflora latent virus → true), `test_build_records_skips_genus_only`.
- [ ] **Step 2:** `python -m pytest -q tests/test_kr_records.py` → FAIL(모듈 없음)
- [ ] **Step 3:** `kr_records.py`에 두 함수 구현.
- [ ] **Step 4:** 같은 명령 → PASS
- [ ] **Step 5:** `scripts/fetch_kr_records.py` 작성: 세션 쿠키를 받으려 `plntDissInfoMain.do`를 먼저 GET → `patchogSel` 01·03·04·05·06·07을 차례로 POST(본문: `sb1=01&plntSel=01&dissSel=01&plntText01=&plntText02=&plntText03=&plntText04=&dissText=&patchogText02=&patchogSel=XX&patchogText01=`, timeout 300초). 01(곰팡이)이 타임아웃이면 `patchogText01`에 A~Z 첫 글자를 넣어 나눠 받고 `(PTHGOGAN_NO, PLNT_NO)`로 중복 제거. 하나라도 실패하면 종료코드 1, 파일 미기록(Review Focus 5). 인자 `--edition "6.2판(2024)"`.
- [ ] **Step 6:** workflow `fetch-kr-records.yml`(workflow_dispatch, 입력 `edition`) → 실행 → `data/kr_records.json` 커밋. 받은 뒤 확인: 병원체 수가 2,000 이상(목록 6.2판: 병원체 분류군 2,503), `pyricularia oryzae`·`fusarium fujikuroi` 존재.
- [ ] **Step 7:** `tests/test_kr_records.py`에 `test_real_records_sanity`(파일 있으면 위 확인 3가지) 추가, 커밋.

### Task 2: 학명 추출과 병원체 유형 (`taxa.py`)

**Files:** Create `taxa.py`, Modify `config.json`(키 `pathogen_type_by_genus`, `host_genera_extra`), Test `tests/test_taxa.py`

**Interfaces:**
- Consumes: `normalize_name` (Task 1)
- Produces: `split_names(title_html: str, kr: dict) -> tuple[list[str], list[str]]` — (병원체, 기주). `<i>` 안의 2단어 이상 학명을 우선 쓰고, 기존 `Tagger.tag_pathogens` 결과를 보조로 합침. 기주 판정: 정규화 이름이 `kr` 안 어떤 병원체의 `hosts` 속명과 같거나 `config.host_genera_extra`에 있으면 기주.
- Produces: `pathogen_type(name: str, kr: dict, cfg: dict, cache: dict) -> str` — 순서: ① virus/viroid/phytoplasma 정규식 ② `kr["pathogens"]`(이명 경유)의 `type` ③ `cfg["pathogen_type_by_genus"]` ④ `cache`(GBIF 결과) ⑤ `"미분류"`.
- Produces: `gbif_type(name: str) -> str | None` — `https://api.gbif.org/v1/species/match?name=` 의 kingdom/phylum으로 Fungi→곰팡이, Bacteria→세균, Oomycota→난균, Nematoda→선충. 수집 때만 호출하고 `data/taxon_cache.json`에 저장(시험에서는 호출하지 않음).

- [ ] **Step 1:** 시험 — `test_split_rice_blast`: `"First Report of <i>Pyricularia oryzae</i> on <i>Oryza sativa</i> in Kenya"` → (["Pyricularia oryzae"], ["Oryza sativa"]); `test_virus_type`: "Tomato leaf curl New Delhi virus" → "바이러스"; `test_type_from_kr_via_synonym`: "Magnaporthe oryzae" → "곰팡이"(fixture 기반 kr); `test_type_from_genus_dict`: "Phytophthora capsici" → "난균"; `test_unknown_type`: "Zzzz yyyy" → "미분류".
- [ ] **Step 2:** FAIL 확인 → **Step 3:** 구현 → **Step 4:** PASS 확인
- [ ] **Step 5:** 커밋

### Task 3: 국내 기록 판정 (`KrIndex`)

**Files:** Modify `kr_records.py`, Test `tests/test_kr_records.py`

**Interfaces:**
- Consumes: Task 1 스키마, `normalize_name`
- Produces: `class KrIndex: __init__(self, records: dict)`, `judge(self, pathogens: list[str], hosts: list[str]) -> str`(위 판정 값), `edition` 속성.
  규칙: 종 수준 이름이 하나도 없으면 `undetermined`. 병원체 중 하나라도 기록 있으면 → 기주가 학명으로 주어졌고 그 기주(속 일치 허용 안 함, 종 일치)가 `hosts`에 없으면 `host_unrecorded`, 있으면 `recorded`(eradicated면 `recorded_eradicated`). 모두 미기록 → 이명표·GBIF accepted name 중 하나로라도 확인된 이름이면 `pathogen_unrecorded`, 아니면 `pathogen_unrecorded_unverified`.

- [ ] **Step 1:** 시험(fixture) — `test_recorded_via_synonym`(Magnaporthe oryzae + Oryza sativa → recorded), `test_genus_only_undetermined`(["Fusarium spp."] → undetermined), `test_host_unrecorded`(Pyricularia oryzae + Triticum aestivum → host_unrecorded), `test_no_host_no_host_judgement`(Pyricularia oryzae + [] → recorded), `test_unrecorded`(["Xanthomonas fakeus"] → pathogen_unrecorded_unverified), `test_eradicated`.
- [ ] **Step 2:** FAIL → **Step 3:** 구현 → **Step 4:** PASS
- [ ] **Step 5:** 실제 파일로 `test_real_judgements`(파일 있을 때만): `Fusarium fujikuroi` on rice → recorded. 미기록 실례 1건은 Task 4 재구성 결과에서 골라 추가. 커밋.

### Task 4: 수집 기준 변경과 통합

**Files:** Modify `tagger.py`(`is_relevant`), `collect.py`(`build_item`, `merge`, review), `config.json`(키 `prohibited_pathogens`), `tests/test_tagger.py`, `README.md`

**Interfaces:**
- Consumes: `split_names`, `pathogen_type`, `KrIndex.judge`
- Produces: 각 item에 `hosts: list[str]`, `pathogen_types: list[str]`, `domestic_status: str`, `prohibited: bool`, `crop_group: str`(기주 속→`config.json` `crop_groups` 사전: 식량·채소·과수·화훼·특용·기타, 기주 없으면 기존 `crops`가 있으면 "식량", 아니면 "기타") 추가. `items.json` 최상위에 `"kr_edition"`, `"kr_fetched"` 추가.

- [ ] **Step 1:** `test_tagger.py` 갱신: 망고 *Colletotrichum siamense* 인도 사례를 `relevant=True`로 바꾸고 주석 수정. 새 사례 `"First Report of <i>Erwinia persicina</i> causing soft rot on <i>Allium tuberosum</i> in China"` → relevant=True. 기존 오탐 방지 사례(GWAS, biocontrol, 무역)는 그대로 False.
- [ ] **Step 2:** FAIL 확인 → **Step 3:** `is_relevant`를 `not excluded and (first_report or seed_borne)`로 변경(작물 조건 제거, 해충 제목 제외 패턴을 `exclude_patterns`에 추가: insect|mite|aphid|thrips|whitefly|moth|beetle — 단 "transmitted by" 문맥의 바이러스 매개충 제목은 제외하지 않도록 `(?<!by )`). PASS 확인.
- [ ] **Step 4:** `prohibited_pathogens`: 별표 1 현행 조문을 국가법령정보센터에서 열어 **병원체만** 학명으로 옮김(곤충 제외), `_note_prohibited`에 조문 기준일 기록. 이름 비교는 `normalize_name`.
- [ ] **Step 5:** `collect.py` 통합 + `review.json`에 `undetermined`, `unverified` 목록 추가. `merge`에서 기존 item도 새 필드로 갱신.
- [ ] **Step 6:** Actions에서 `rebuild=true, days=365` 실행 → 결과 표본 20건(미기록 10, 기록 10)을 사람이 점검할 수 있게 표로 정리해 사용자에게 보고. 오판 패턴은 이명표·사전에 반영 후 재실행.
- [ ] **Step 7:** README 갱신(수집 기준·판정 값·기준 자료), 커밋.

### Task 5: 화면 개편 (`index.html`)

**Files:** Modify `index.html`

**Interfaces:**
- Consumes: Task 4의 item 필드, `kr_edition`, `kr_fetched`

- [ ] **Step 1:** 제목·`<title>`을 Global Constraints의 문구로 변경.
- [ ] **Step 2:** 탭 3개: ① 국내 미발생 감시(기본: `domestic_status` ∈ pathogen_unrecorded·unverified·host_unrecorded, 국가≠Korea) ② 국내 보고(korea=true) ③ 전체. 탭은 URL 해시(`#watch`/`#korea`/`#all`)로 유지.
- [ ] **Step 3:** 필터 추가: 병원체 유형 칩, 작물군 셀렉트(`crop_group`), 종자전염·금지병해충·4대 작물 토글. 기존 국가·속·기간·검색 유지.
- [ ] **Step 4:** 정렬 기본값: 미발생+종자전염 → 미발생 → 나머지, 각 안에서 날짜 내림차순. 카드에 판정 배지(병원체 미기록=빨강, 확인 필요=주황, 기주 미기록=노랑), 유형·금지병해충 태그.
- [ ] **Step 5:** KPI: 미발생(최근 30일) · 미발생 종자전염 · 금지병해충 · 국내 보고 · 전체.
- [ ] **Step 6:** 하단에 "국내 기록 기준: 한국식물병명목록 {kr_edition}, {kr_fetched} 받음".
- [ ] **Step 7:** 1,000건 이상에서 첫 표시 40건·더보기 유지 확인, 모바일 폭 확인. 커밋 → main 병합 → Pages 반영 확인.

### Task 6: 정리

- [ ] `probe-lpdk` 브랜치와 `probe/` 폴더, `probe-lpdk.yml` 삭제(main에 들어가지 않게).
- [ ] 내부게시판 안내문 초안(범위 확대·판정 기준·한계: "제목 기준 자동 판정, 확인 필요 표시 건은 원문 확인") 작성해 전달.
