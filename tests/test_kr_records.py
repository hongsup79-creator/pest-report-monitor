"""국내 기록(한국식물병명목록) 정규화·판정 시험. 실행: python -m pytest -q tests/"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kr_records import normalize_name, build_records  # noqa: E402

ROWS = json.loads((ROOT / "tests/fixtures/lpdk_sample.json").read_text(encoding="utf-8"))
REC = build_records(ROWS, "6.2판(2024)", "2026-12-07")


def test_normalize_virus_case_hyphen():
    assert normalize_name("Tomato Leaf Curl New‑Delhi Virus") == "tomato leaf curl new delhi virus"


def test_normalize_strips_author_keeps_pv():
    assert normalize_name("Xanthomonas oryzae pv. oryzae (Ishiyama) Swings") == "xanthomonas oryzae pv. oryzae"


def test_build_records_synonyms():
    assert REC["synonyms"]["bacterium tumefaciens"] == "agrobacterium tumefaciens"
    assert REC["synonyms"]["rhizobium radiobacter"] == "agrobacterium tumefaciens"
    assert REC["pathogens"]["agrobacterium tumefaciens"]["type"] == "세균"


def test_build_records_teleomorph():
    assert REC["synonyms"]["magnaporthe oryzae"] == "pyricularia oryzae"
    assert REC["pathogens"]["pyricularia oryzae"]["hosts"] == ["oryza sativa"]


def test_build_records_eradicated_and_abbr():
    v = REC["pathogens"]["passiflora latent virus"]
    assert v["eradicated"] is True and v["type"] == "바이러스"
    assert REC["synonyms"]["plv"] == "passiflora latent virus"


def test_build_records_skips_genus_only():
    assert not any(k.startswith("fusarium") for k in REC["pathogens"])


REAL = ROOT / "data/kr_records.json"


@pytest.mark.skipif(not REAL.exists(), reason="병명목록 미수집")
def test_real_records_sanity():
    r = json.loads(REAL.read_text(encoding="utf-8"))
    assert len(r["pathogens"]) >= 2000
    assert "pyricularia oryzae" in r["pathogens"]
    assert "fusarium fujikuroi" in r["pathogens"]


# ---------------- 판정 (KrIndex) ----------------
from kr_records import KrIndex  # noqa: E402

IDX = KrIndex(REC)


def test_recorded_via_synonym():
    assert IDX.judge(["Magnaporthe oryzae"], ["Oryza sativa"]) == "recorded"


def test_genus_only_undetermined():
    assert IDX.judge(["Fusarium spp."], ["Oryza sativa"]) == "undetermined"
    assert IDX.judge([], []) == "undetermined"


def test_host_unrecorded():
    assert IDX.judge(["Pyricularia oryzae"], ["Triticum aestivum"]) == "host_unrecorded"


def test_no_host_no_host_judgement():
    assert IDX.judge(["Pyricularia oryzae"], []) == "recorded"


def test_unrecorded_unverified():
    assert IDX.judge(["Xanthomonas fakeus"], []) == "pathogen_unrecorded_unverified"


def test_unrecorded_verified_by_accepted_name():
    idx = KrIndex(REC, verified={"xanthomonas fakeus"})
    assert idx.judge(["Xanthomonas fakeus"], []) == "pathogen_unrecorded"


def test_eradicated():
    assert IDX.judge(["Passiflora latent virus"], ["Diospyros kaki"]) == "recorded_eradicated"


def test_virus_case_insensitive():
    assert IDX.judge(["Passiflora Latent Virus"], []) == "recorded_eradicated"


@pytest.mark.skipif(not REAL.exists(), reason="병명목록 미수집")
def test_real_judgements():
    idx = KrIndex(json.loads(REAL.read_text(encoding="utf-8")))
    assert idx.judge(["Fusarium fujikuroi"], ["Oryza sativa"]) == "recorded"


def test_recent_domestic_report_counts_as_recorded():
    idx = KrIndex(REC, recent={"tomato brown rugose fruit virus"})
    assert idx.judge(["Tomato Brown Rugose Fruit Virus"], ["Solanum lycopersicum"]) == "recorded_recent"


# ---------------- 1년치 표본 점검에서 나온 오판 (2026-12-07) ----------------
def test_normalize_strips_virus_genus_prefix():
    assert normalize_name("(Ilarvirus) Prunus necrotic ringspot virus") == "prunus necrotic ringspot virus"


def test_normalize_forma_specialis():
    assert normalize_name("Fusarium oxysporum f. sp. cubense") == "fusarium oxysporum f.sp. cubense"


INFRA = build_records([
    {"PTHGOGAN_GEUNM": "Xanthomonas", "PTHGOGAN_SPNM": "oryzae", "PTHGOGAN_CLSS_NM": "pv.", "PTHGOGAN_SBSP_NM": "oryzae",
     "PATHOG_KND": "세균", "HSTF_GEUNM": "Oryza", "HSTF_SPNM": "sativa"},
    {"PTHGOGAN_GEUNM": "Fusarium", "PTHGOGAN_SPNM": "oxysporum", "PTHGOGAN_CLSS_NM": "f.sp.", "PTHGOGAN_SBSP_NM": "cepae",
     "PATHOG_KND": "곰팡이", "HSTF_GEUNM": "Allium", "HSTF_SPNM": "cepa"},
    {"PTHGOGAN_GEUNM": "Fusarium", "PTHGOGAN_SPNM": "oxysporum", "PATHOG_KND": "곰팡이",
     "HSTF_GEUNM": "Allium", "HSTF_SPNM": "cepa"},
], "t", "t")


def test_species_recorded_only_as_pathovar():
    assert KrIndex(INFRA).judge(["Xanthomonas oryzae"], []) == "recorded"


def test_unrecorded_forma_specialis_of_recorded_species():
    assert KrIndex(INFRA).judge(["Fusarium oxysporum f.sp. cubense"], []) == "pathogen_unrecorded"


AUTO = build_records([
    {"PTHGOGAN_GEUNM": "Clavibacter", "PTHGOGAN_SPNM": "michiganensis", "PATHOG_KND": "세균"},
    {"PTHGOGAN_GEUNM": "Colletotrichum", "PTHGOGAN_SPNM": "truncatum", "PATHOG_KND": "곰팡이"},
], "t", "t")


def test_autonym_subspecies_equals_recorded_species():
    assert KrIndex(AUTO).judge(["Clavibacter michiganensis subsp. michiganensis"], []) == "recorded"


def test_genus_only_candidatus_undetermined():
    assert KrIndex(AUTO, recent={"candidatus phytoplasma"}).judge(["Candidatus Phytoplasma"], []) == "undetermined"


def test_gbif_accepted_name_resolves_synonym():
    idx = KrIndex(AUTO, accepted={"colletotrichum capsici": "colletotrichum truncatum"})
    assert idx.judge(["Colletotrichum capsici"], []) == "recorded"


def test_full_virus_name_counts_as_verified():
    # 바이러스는 GBIF 확인 대상이 아니므로 완전한 바이러스명(3단어 이상)이면 학명 확인으로 본다
    assert KrIndex(AUTO).judge(["Tobacco Ringspot Virus"], []) == "pathogen_unrecorded"


def test_virus_with_letter_suffix_counts_as_verified():
    assert KrIndex(AUTO).judge(["Zygocactus Virus Y"], []) == "pathogen_unrecorded"


# ---------------- 국문명(검색용) ----------------
def test_host_korean_names():
    assert REC["host_ko"]["oryza sativa"] == "벼"
    assert REC["host_ko"]["juglans mandshurica"] == "가래나무"


def test_disease_korean_names_by_host():
    assert REC["pathogens"]["pyricularia oryzae"]["dis"] == {"oryza sativa": ["도열병"]}


def test_korean_names_for_item():
    idx = KrIndex(REC)
    assert idx.korean_names(["Magnaporthe oryzae"], ["Oryza sativa"]) == (["벼"], ["도열병"])
    assert idx.korean_names(["Magnaporthe oryzae"], []) == ([], ["도열병"])
    assert idx.korean_names(["Xanthomonas fakeus"], ["Juglans mandshurica"]) == (["가래나무"], [])
