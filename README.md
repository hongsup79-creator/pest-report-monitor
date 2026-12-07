# 국내외 식물병원체 신규보고 모니터 · 국내 미발생 유입 감시

모든 작물의 병원체(바이러스·세균·파이토플라스마·곰팡이·난균·선충) 신규 발생보고와 종자 관련 논문을 매일 수집하고,
한국식물병명목록과 대조해 **국내 미기록 병원체**를 표시합니다. 해충은 제외합니다.

- **수집원**: Crossref(국내외 식물병리 학술지 11종: 해외 8종 + 국내 3종 식물병연구·The Plant Pathology Journal·Mycobiology) + PubMed(키워드 검색)
- **수집 기준**: 신규·발생보고 또는 종자 관련 (작물 제한 없음, 해충·정정공고 제외)
- **자동 태깅**: 병원체·기주 학명 / 병원체 유형 / 작물군 / 국가 / 신규보고 / 종자전염 / 국내·인접국 / 금지병해충
- **국내 기록 판정** (`domestic_status`, 제목 학명 기준):
  | 값 | 의미 |
  |---|---|
  | `pathogen_unrecorded` | 병원체가 한국식물병명목록에 없음(학명 확인됨) |
  | `pathogen_unrecorded_unverified` | 목록에 없고 학명 확인도 안 됨 → 원문 확인 |
  | `host_unrecorded` | 병원체는 국내 기록이 있으나 해당 기주에서는 없음 |
  | `recorded` / `recorded_eradicated` | 국내 기록 있음 / 기록 있으나 제거·근절 기록 |
  | `recorded_recent` | 목록에는 없지만 수집 문헌 중 국내 보고가 있음(목록 미반영분) |
  | `undetermined` | 종 수준 학명이 없음 |
- **국내 기록 기준**: 한국식물병명목록 온라인판(genebank.rda.go.kr) → `data/kr_records.json`.
  이명·유성/무성세대명은 목록 자료와 GBIF 정명으로 대조(`data/taxon_cache.json`).
- **저장**: `data/items.json` (제목·서지정보·링크만 저장, 초록은 저장하지 않음)

## 파일 구성

| 파일 | 역할 |
|---|---|
| `config.json` | 작물·저널·키워드·국가 사전 (범위를 바꿀 때 이 파일만 수정) |
| `tagger.py` | 제목에서 작물·병원체·국가·보고유형 태깅 |
| `taxa.py` | 병원체·기주 학명 구분, 병원체 유형 판정 |
| `kr_records.py` | 병명목록 정리·국내 기록 판정(`KrIndex`) |
| `scripts/fetch_kr_records.py` | 병명목록 받기 (연 1회, 약 1시간) |
| `collect.py` | 수집·병합·저장 |
| `tests/test_tagger.py` | 태깅 정확도 시험 사례 |
| `.github/workflows/collect.yml` | 매일 06:17(KST) 자동 실행 |
| `.github/workflows/fetch-kr-records.yml` | 병명목록 갱신 (수동, 새 판이 나오면 실행) |

## 수동 실행

Actions 탭 → **병해충 신규보고 수집** → **Run workflow** → 기간(일) 입력.
초기에는 `365`로 1년치를 수집합니다.

## 선택 설정 (Settings → Secrets and variables → Actions)

- `CONTACT_EMAIL`: Crossref·PubMed에 전달하는 연락처 (권장)
- `NCBI_API_KEY`: PubMed 요청 한도 상향용

## 병명목록 갱신 (연 1회)

Actions 탭 → **한국식물병명목록 갱신** → **Run workflow** → 판 이름 입력(예: `6.3판(2025)`).
받은 뒤 **병해충 신규보고 수집**을 `rebuild` 없이 한 번 실행하면 누적 데이터 전체가 새 목록으로 재판정됩니다.

## 한계

- 제목만으로 판정합니다. 학명이 제목에 없으면 "판정 불가"가 됩니다.
- 기주 대조는 종 단위입니다. 흔한 병원체(*Alternaria alternata* 등)는 "기주 미기록"이 많이 나올 수 있습니다.
- 병명목록 반영에는 시차가 있습니다(6.2판은 2024년까지). 이후 국내 보고는 수집 문헌으로 보완합니다.
