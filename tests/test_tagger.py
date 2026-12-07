"""태깅 정확도 점검용 시험 사례 (오프라인). 실행: python -m pytest -q tests/"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tagger import Tagger, strip_tags, safe_title_html  # noqa: E402

T = Tagger(json.loads((ROOT / "config.json").read_text(encoding="utf-8")))

# (제목, 초록, 기대 결과) — 기대값에 적은 항목만 검사
CASES = [
    ("First Report of <i>Fusarium luffae</i> Causing Bakanae Disease on Rice in Korea", "",
     dict(relevant=True, crops=["벼"], pathogens=["Fusarium luffae"], countries=["Korea"],
          korea=True, first_report=True)),
    ("First report of <i>Pantoea dispersa</i> causing bacterial leaf blight of rice (<i>Oryza sativa</i>) in China", "",
     dict(relevant=True, pathogens=["Pantoea dispersa"], countries=["China"], neighbor=True)),
    ("First Report of Rice Stripe Virus Infecting Wheat in Japan", "",
     dict(relevant=True, crops=["벼", "밀"], pathogens=["Rice Stripe Virus"], countries=["Japan"])),
    ("Seed-borne <i>Bipolaris oryzae</i> reduces germination of rice seed lots in Bangladesh", "",
     dict(relevant=True, seed_borne=True, first_report=False, pathogens=["Bipolaris oryzae"],
          countries=["Bangladesh"])),
    ("First Report of <i>Microdochium nivale</i> Causing Seedling Blight on Barley in Kansas", "",
     dict(relevant=True, crops=["보리"], countries=["USA"])),
    ("A new disease of durum wheat caused by <i>Fusarium</i> spp. in Tunisia", "",
     dict(relevant=True, crops=["밀"], pathogens=["Fusarium spp."], countries=["Tunisia"])),
    ("Occurrence of <i>Tilletia indica</i> on wheat", "Seed transmission was confirmed by grow-out tests.",
     dict(relevant=True, seed_borne=True)),
    # --- 걸러져야 하는 사례 (오탐 방지) ---
    ("Genome-wide association study of Fusarium head blight resistance in wheat", "",
     dict(relevant=False)),
    ("<i>Pseudomonas fluorescens</i> as a biocontrol agent against rice blast", "",
     dict(relevant=False)),
    ("First report of <i>Colletotrichum siamense</i> causing anthracnose on mango in India", "",
     dict(relevant=True)),           # 전 작물 수집(2026-12 유입 감시 확장)
    ("Effects of commodity price shocks on wheat trade", "", dict(relevant=False)),
    ("First report of tomato brown rugose fruit virus in Indiana greenhouses", "",
     dict(relevant=True, countries=["USA"])),    # Indiana는 미국 주(인도 아님)
    # 1년치 실수집에서 발견된 오탐 유형
    ("First Report of <i>Fusarium fujikuroi</i> Causing Wilt of Norway spruce Seedlings in Korea",
     "F. fujikuroi is the causal agent of bakanae disease of rice.",
     dict(relevant=True, crops=[], watch=True)),   # 작물은 제목으로만 판정, 단 관심 병원체는 기주 무관하게 수집
    ("The Fusarium fujikuroi Species Complex in Korea: Taxonomic Revision, New Records, and Description of "
     "Fusarium ipomoeicola sp. nov.", "", dict(relevant=True, watch=True, first_report=True)),
    ("Pyrenophora Species Associated with Barley and Wheat in Japan", "",
     dict(relevant=True, first_report=True, neighbor=True)),
    ("First Report of <i>Colletotrichum fructicola</i> on Persimmon in Korea", "", dict(relevant=True, korea=True)),
    ("Renal Trichodinosis in the Japanese Rice Fish, Oryzias latipes: First Report", "",
     dict(relevant=False)),
    ("Corrigendum to \"Seed-borne transmission of Pantoea in rice\"", "",
     dict(relevant=False)),
    ("Pathogenicity of <i>Bipolaris sorokiniana</i> isolates on barley",
     "Seed-borne inoculum was the main source.",
     dict(relevant=True, seed_borne=True)),   # 작물은 제목, 종자전염은 초록 허용
    # 1년치 점검에서 발견된 누락 유형 (실제 제목)
    ("Report on Rice Yellowing Syndrome Caused by Coinfection of Rice Grassy Stunt Virus and "
     "Rice Ragged Stunt Virus in Oryza sativa in the Philippines", "",
     dict(relevant=True, countries=["Philippines"])),
    ("Molecular Detection and Phylogenetic Analysis of Rice Hoja Blanca Virus Infecting Rice in Ecuador", "",
     dict(relevant=True, first_report=True, countries=["Ecuador"])),
    ("Identification of <i>Fusarium armeniacum</i> Causing Fusarium Head Blight and Crown Rot on "
     "Winter Wheat (<i>Triticum aestivum</i>) in China", "",
     dict(relevant=True, first_report=True, pathogens=["Fusarium armeniacum"])),
    ("Emergence of Southern Rice Black Streak Dwarf Virus in Sugarcane and Jungle Rice Reveals New Alternate Hosts", "",
     dict(relevant=True, first_report=True)),
    ("Transmission of <i>Xanthomonas translucens</i> Associated with Wheat and Barley Seed", "",
     dict(relevant=True, seed_borne=True)),
    ("Identification of sources of Fusarium head blight resistance in Ethiopian wheat cultivars", "",
     dict(relevant=False)),   # 국가명이 아닌 형용사(Ethiopian) → 발생보고 아님
    ("Emergence of Southern Rice Black‐Streaked Dwarf Virus in Haryana, India", "",
     dict(pathogens=["Southern Rice Black-Streaked Dwarf Virus"])),
    ("Characterization of Spartina Mottle Virus Infecting Barley", "",
     dict(pathogens=["Spartina Mottle Virus"])),
    ("Combating tomato brown rugose fruit virus (ToBRFV): Integrated seed disinfection", "",
     dict(pathogens=["tomato brown rugose fruit virus"])),
    ("From Seed to Field: Investigating Cowpea Mild Mottle Virus ( CPMMV ) Persistence in Soybean Seeds", "",
     dict(pathogens=["Cowpea Mild Mottle Virus"])),
    ("First Report of Cucumber Vein Yellowing Virus on Melon in Spain", "",
     dict(pathogens=["Cucumber Vein Yellowing Virus"])),
    ("First Record of the <i>Aphelenchoides besseyi</i> Detected from Rice Seeds in Shanghai", "",
     dict(relevant=True, countries=["China"], neighbor=True, seed_borne=True)),
    # 국내 학회지 한글 제목
    ("벼에서 <i>Fusarium luffae</i>에 의한 키다리병의 국내 첫 보고", "",
     dict(relevant=True, crops=["벼"], first_report=True, korea=True, pathogens=["Fusarium luffae"])),
    ("밀 붉은곰팡이병 발생", "", dict(relevant=True, crops=["밀"], korea=True)),
    ("보리 종자에서 분리한 세균의 동정", "", dict(relevant=True, crops=["보리"], seed_borne=True)),
    ("맥류 줄기녹병 국내 발생 보고 / First Report of Stem Rust on Barley in Korea", "",
     dict(relevant=True, crops=["밀", "보리"], countries=["Korea"])),
    ("배추벼룩잎벌레의 신규 발생", "", dict(relevant=False, crops=[])),  # 해충 제외, 벼룩 ≠ 벼
    ("보리수나무 탄저병의 국내 첫 보고", "", dict(relevant=True, crops=[])),  # 보리수 ≠ 보리
    ("밀도 의존적 해충 발생 모델", "", dict(relevant=False)),            # 밀도 ≠ 밀
    ("중국산 벼 종자의 세균 오염 실태", "", dict(relevant=True, countries=["Korea"])),
    # 콩
    ("First Report of <i>Diaporthe longicolla</i> Causing Seed Decay of Soybean in Korea", "",
     dict(relevant=True, crops=["콩"], seed_borne=True, korea=True, watch=True)),
    ("First Report of Red Crown Rot of Soybean (<i>Glycine max</i>) Caused by <i>Calonectria ilicicola</i> in Wisconsin", "",
     dict(relevant=True, crops=["콩"], countries=["USA"], pathogens=["Calonectria ilicicola"])),
    ("First Report of <i>Cercospora kikuchii</i> Causing Purple Seed Stain on Soybean in China", "",
     dict(relevant=True, neighbor=True, seed_borne=True)),
    ("콩 미이라병 국내 발생 보고", "", dict(relevant=True, crops=["콩"], korea=True)),
    ("Plant architecture genes affect seed composition and seed weight in soybeans grown in the Midsouth USA", "",
     dict(relevant=False)),          # 종자 성분 연구 ≠ 종자 병리
    ("콩 종자 단백질 함량의 품종 간 차이", "", dict(relevant=False)),
    ("<i>Aphelenchoides besseyi</i> Causing Green Stem and Foliar Retention Syndrome on Soybean Major Production Fields Across China", "",
     dict(relevant=True, first_report=True, watch=True, crops=["콩"])),
    ("Pathogenic characteristics of soybean leaf anthracnose caused by <i>Colletotrichum sojae</i> newly found in China", "",
     dict(relevant=True, first_report=True)),
    ("Evaluation of Early-Maturity Soybean Lines for Resistance to <i>Sclerotinia sclerotiorum</i>", "",
     dict(relevant=False)),          # 저항성 평가 ≠ 발생보고
    ("땅콩 흰비단병의 국내 첫 보고", "", dict(relevant=True, crops=[])),  # 땅콩 ≠ 콩
    ("강낭콩 탄저병 신규 발생", "", dict(relevant=True, crops=[])),      # 강낭콩 ≠ 콩
    ("콩나물 부패 세균의 동정", "", dict(relevant=False)),              # 콩나물 제외
    ("First Report of Leaf Spot on Peanut in China", "", dict(relevant=True, crops=[])),
    ("First Report of <i>Erwinia persicina</i> causing soft rot on <i>Allium tuberosum</i> in China", "",
     dict(relevant=True, crops=[])),
    # 해충은 제외, 매개충이 언급된 바이러스 보고는 유지
    ("First report of the whitefly <i>Bemisia tabaci</i> MED in Kenya", "", dict(relevant=False)),
    ("First Report of Fall Armyworm on Maize in Korea", "", dict(relevant=False)),
    ("First report of tomato yellow leaf curl virus transmitted by whitefly in Kenya", "",
     dict(relevant=True)),
    ("First Report of <i>Calonectria</i> Causing Damping-off of Soybean Seedlings in Korea", "",
     dict(relevant=True, crops=["콩"], seed_borne=False)),   # seedling ≠ seed (콩은 대상 작물)
]


def test_cases():
    fails = []
    for title, abstract, exp in CASES:
        tags = T.tag(title, abstract)
        got = dict(tags, relevant=Tagger.is_relevant(tags))
        for k, v in exp.items():
            if got[k] != v:
                fails.append(f"{strip_tags(title)[:60]}…\n    {k}: 기대 {v} / 결과 {got[k]}")
    assert not fails, "\n".join(fails)


def test_html_cleanup():
    raw = '<jats:title>First report of <jats:italic>Fusarium</jats:italic> &amp; rice</jats:title>'
    assert strip_tags(raw) == "First report of Fusarium & rice"
    assert safe_title_html('A <i>B</i> <b>C</b> <script>x</script>') == "A <i>B</i> C x"
