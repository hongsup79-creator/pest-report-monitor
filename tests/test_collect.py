"""수집 항목 구성(build_item) 통합 시험 — 네트워크 없이."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import collect  # noqa: E402
from kr_records import KrIndex, build_records  # noqa: E402
from tagger import Tagger  # noqa: E402

KR = build_records(json.loads((ROOT / "tests/fixtures/lpdk_sample.json").read_text(encoding="utf-8")), "t", "t")
CTX = collect.Context(tagger=Tagger(collect.CFG), kr=KrIndex(KR), kr_raw=KR, taxon_cache={})


def rec(title):
    return {"doi": "10.1/x", "pmid": None, "title_raw": title, "title_alt": "", "abstract": "",
            "journal": "Plant Disease", "date": "2026-12-01", "first_author": "Kim", "n_authors": 2,
            "source": "crossref"}


def test_item_recorded_rice_blast_on_wheat():
    it = collect.build_item(rec("First Report of <i>Magnaporthe oryzae</i> on <i>Triticum aestivum</i> in Kenya"), CTX)
    assert it["domestic_status"] == "host_unrecorded"
    assert it["pathogen_types"] == ["곰팡이"]
    assert it["hosts"] == ["Triticum aestivum"]
    assert it["crop_group"] == "식량"


def test_item_unrecorded_virus():
    it = collect.build_item(rec("First Report of Tomato Leaf Curl New Delhi Virus Infecting Monk Fruit "
                                "( <i>Siraitia grosvenorii</i> ) in China"), CTX)
    assert it["domestic_status"] == "pathogen_unrecorded"   # 완전한 바이러스명은 확인된 학명으로 봄
    assert it["pathogen_types"] == ["바이러스"]
    assert it["crop_group"] == "특용"


def test_item_prohibited():
    it = collect.build_item(rec("First Report of <i>Xylella fastidiosa</i> on <i>Olea europaea</i> in Spain"), CTX)
    assert it["prohibited"] is True
    assert it["pathogen_types"] == ["세균"]


def test_item_genus_only_undetermined():
    it = collect.build_item(rec("First Report of <i>Fusarium</i> spp. Causing Root Rot of Ginseng in China"), CTX)
    assert it["domestic_status"] == "undetermined"


def test_item_irrelevant_returns_none():
    assert collect.build_item(rec("Genome-wide association study of Fusarium head blight resistance in wheat"),
                              CTX) is None


def test_rejudge_updates_old_items_with_new_verification():
    kr = KrIndex(KR, verified={"xanthomonas fakeus"})
    items = [{"pathogens": ["Xanthomonas fakeus"], "hosts": [], "domestic_status": "pathogen_unrecorded_unverified"},
             {"pathogens": ["Pyricularia oryzae"], "hosts": [], "domestic_status": "recorded"}]
    collect.rejudge(items, kr)
    assert [i["domestic_status"] for i in items] == ["pathogen_unrecorded", "recorded"]


def test_rejudge_adds_korean_search_names():
    items = [{"pathogens": ["Magnaporthe oryzae"], "hosts": ["Oryza sativa"], "domestic_status": None}]
    collect.rejudge(items, KrIndex(KR))
    assert items[0]["hosts_ko"] == ["벼"] and items[0]["disease_ko"] == ["도열병"]
