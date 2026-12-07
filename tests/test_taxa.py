"""학명 추출·병원체 유형 판정 시험."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kr_records import build_records  # noqa: E402
from taxa import split_names, pathogen_type  # noqa: E402

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
KR = build_records(json.loads((ROOT / "tests/fixtures/lpdk_sample.json").read_text(encoding="utf-8")),
                   "t", "t")


def test_split_rice_blast():
    p, h = split_names("First Report of <i>Pyricularia oryzae</i> on <i>Oryza sativa</i> in Kenya", KR, CFG)
    assert p == ["Pyricularia oryzae"] and h == ["Oryza sativa"]


def test_split_host_from_config_genus():
    p, h = split_names("First Report of <i>Erwinia persicina</i> causing soft rot on "
                       "<i>Allium tuberosum</i> in China", KR, CFG)
    assert p == ["Erwinia persicina"] and h == ["Allium tuberosum"]


def test_split_virus_without_italics():
    p, h = split_names("First Report of Tomato Leaf Curl New Delhi Virus Infecting Monk Fruit "
                       "( <i>Siraitia grosvenorii</i> ) in China", KR, CFG)
    assert p == ["Tomato Leaf Curl New Delhi Virus"] and h == ["Siraitia grosvenorii"]


def test_virus_type():
    assert pathogen_type("Tomato leaf curl New Delhi virus", KR, CFG, {}) == "바이러스"


def test_type_from_kr_via_synonym():
    assert pathogen_type("Magnaporthe oryzae", KR, CFG, {}) == "곰팡이"


def test_type_from_genus_dict():
    assert pathogen_type("Phytophthora capsici", KR, CFG, {}) == "난균"


def test_type_from_cache():
    assert pathogen_type("Calonectria auriculiformis", KR, CFG, {"calonectria auriculiformis": "곰팡이"}) == "곰팡이"


def test_unknown_type():
    assert pathogen_type("Zzzz yyyy", KR, CFG, {}) == "미분류"


def test_split_virus_letter_suffix():
    p, _ = split_names("First Report of Cactus Virus X Infecting <i>Selenicereus polyrhizus</i> in Argentina", KR, CFG)
    assert p == ["Cactus Virus X"]


def test_split_forma_specialis():
    p, _ = split_names("First Report of <i>Fusarium oxysporum</i> f. sp. <i>cubense</i> Tropical Race 4 "
                       "Causing Fusarium Wilt to Bananas in Ecuador", KR, CFG)
    assert p == ["Fusarium oxysporum f. sp. cubense"]


def test_split_pathovar_without_dot():
    p, h = split_names("First Report of Bacterial Blight of Camelina ( <i>Camelina sativa</i> ) Caused by "
                       "<i>Pseudomonas syringae</i> pv <i>maculicola</i> in USA", KR, CFG)
    assert p == ["Pseudomonas syringae pv. maculicola"] and h == ["Camelina sativa"]


def test_split_mushroom_host():
    p, h = split_names("First Report of <i>Stemonitis</i> sp. Causing Rot Disease of Cultivated "
                       "<i>Phallus indusiatus</i> in China", KR, CFG)
    assert h == ["Phallus indusiatus"] and "Phallus indusiatus" not in p


def test_split_neocosmospora_is_pathogen():
    p, h = split_names("First Report of <i>Neocosmospora pisi</i> (syn. <i>Fusarium vanettenii</i> ) Causing Root Rot on "
                       "<i>Astragalus membranaceus</i> in China", KR, CFG)
    assert "Neocosmospora pisi" in p and h == ["Astragalus membranaceus"]
