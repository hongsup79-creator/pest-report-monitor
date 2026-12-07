"""제목에서 병원체·기주 학명을 가르고 병원체 유형을 판정한다."""
import re

from kr_records import normalize_name
from tagger import Tagger, strip_tags

ITALIC = re.compile(r"<i>\s*([A-Z][a-z-]+(?:\s+[a-z][a-z-]+)+)\s*</i>")
VIRUS = re.compile(r"\b(virus|viroid)\b", re.I)
PHYTOPLASMA = re.compile(r"phytoplasma", re.I)
INFRA_AFTER = re.compile(r"^\s*(f\.\s?sp\.|pv\.?|subsp\.?)\s*(?:<i>)?\s*([a-z][a-z-]+)")
VIRUS_SUFFIX = re.compile(r"^\s+([A-Z]{1,2}\d{0,2}|\d{1,2})\b(?![a-z])")
HOST_PREP = re.compile(r"\b(on|infecting|affecting|of)\s*(?:\(\s*)?$", re.I)
_TAGGERS = {}


def _tagger(cfg):
    key = id(cfg)
    if key not in _TAGGERS:
        _TAGGERS[key] = Tagger(cfg)
    return _TAGGERS[key]


def _kr_name(name, kr):
    n = normalize_name(name)
    if n in kr["pathogens"]:
        return n
    return kr["synonyms"].get(n)


def _genus_type(genus, cfg):
    for t, genera in cfg.get("pathogen_type_by_genus", {}).items():
        if genus in genera:
            return t
    return None


def _host_genera(kr, cfg):
    hg = kr.setdefault("_host_genera", None)
    if hg is None:
        hg = {h.split()[0] for p in kr["pathogens"].values() for h in p["hosts"]}
        kr["_host_genera"] = hg
    return hg | {g.lower() for g in cfg.get("host_genera_extra", [])}


def split_names(title_html, kr, cfg):
    """(병원체 목록, 기주 목록). 이탤릭 학명 우선, 바이러스·속 수준 이름은 기존 태거로 보충."""
    pathogens, hosts = [], []
    host_genera = _host_genera(kr, cfg)
    for m in ITALIC.finditer(title_html or ""):
        name = " ".join(m.group(1).split()[:2])
        genus = name.split()[0]
        inf = INFRA_AFTER.match(title_html[m.end():])
        if inf:
            rank = inf.group(1).replace(" ", "").replace("f.sp.", "f. sp.")
            rank = rank if rank.endswith(".") else rank + "."
            name += f" {rank} {inf.group(2)}"
        before = strip_tags(title_html[:m.start()])
        if _kr_name(name, kr) or _genus_type(genus, cfg) or genus in cfg.get("pathogen_genera", []):
            pathogens.append(name)
        elif genus.lower() in host_genera or before.rstrip().endswith("(") or HOST_PREP.search(before):
            hosts.append(name)
        else:
            pathogens.append(name)
    have = {normalize_name(p) for p in pathogens} | {normalize_name(h) for h in hosts}
    for n in _tagger(cfg).tag_pathogens(strip_tags(title_html)):
        nn = normalize_name(n)
        if nn in have or any(h.startswith(nn + " ") for h in have):
            continue
        if VIRUS.search(n) or PHYTOPLASMA.search(n) or n.endswith((" sp.", " spp.")) or len(n.split()) == 1:
            if VIRUS.search(n):   # 'Cactus virus X', 'Potato virus Y', 'Grapevine leafroll-associated virus 3'
                plain = strip_tags(title_html)
                i = plain.find(n)
                suf = VIRUS_SUFFIX.match(plain[i + len(n):]) if i >= 0 else None
                if suf:
                    n = f"{n} {suf.group(1)}"
            pathogens.append(n)
            have.add(nn)
    return list(dict.fromkeys(pathogens)), list(dict.fromkeys(hosts))


def pathogen_type(name, kr, cfg, cache):
    if VIRUS.search(name):
        return "바이러스"
    if PHYTOPLASMA.search(name):
        return "파이토플라스마"
    k = _kr_name(name, kr)
    if k:
        return kr["pathogens"][k]["type"]
    t = _genus_type(name.split()[0], cfg)
    if t:
        return t
    return cache.get(normalize_name(name), "미분류")


GBIF_MAP = {"Fungi": "곰팡이", "Bacteria": "세균"}
GBIF_PHYLUM = {"Oomycota": "난균", "Nematoda": "선충"}


def gbif_type(name, session):
    """GBIF 학명 조회(수집 때만 호출). 반환: (유형 또는 None, 종 수준 학명 확인 여부, 정명 또는 None)."""
    try:
        r = session.get("https://api.gbif.org/v1/species/match", params={"name": name}, timeout=20)
        d = r.json()
    except Exception:  # noqa: BLE001 — 외부 조회 실패는 '미분류'·미확인으로 남김
        return None, False, None
    if d.get("matchType") in (None, "NONE"):
        return None, False, None
    found = d.get("rank") in ("SPECIES", "SUBSPECIES", "VARIETY", "FORM") and d.get("matchType") != "HIGHERRANK"
    accepted = d.get("species") if found and d.get("synonym") else None
    return GBIF_PHYLUM.get(d.get("phylum")) or GBIF_MAP.get(d.get("kingdom")), found, accepted
