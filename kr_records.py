"""한국식물병명목록 기반 국내 기록 정리·대조."""
import re

HYPHENS = "-‐‑‒–—"
TYPE_MAP = {"바이러스(바이로이드)": "바이러스", "파이토플라즈마": "파이토플라스마", "유사균류": "난균"}
RANK = r"(?:subsp\.?|pv\.?|f\.\s?sp\.|var\.)"
ERADICATED = re.compile(r"제거|근절|박멸")


def normalize_name(name):
    """학명·바이러스명을 비교용으로 정규화한다(소문자, 저자명 제거, 아종·병원형 유지)."""
    if not name:
        return ""
    s = re.sub(r"<[^>]+>", " ", name)
    s = s.translate({ord(h): " " for h in HYPHENS})
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^\([^)]*\)\s*", "", s)   # 병명목록 바이러스명 앞의 '(Ilarvirus)' 같은 속 표기
    if re.search(r"\b(virus|viroid)\b", s, re.I):
        return s.lower()
    words = s.split(" ")
    keep = words[:2]
    rest = " ".join(words[2:])
    m = re.match(rf"({RANK})\s*([a-z][a-z-]+)", rest)
    if m:
        rank = m.group(1).replace(" ", "")
        keep += [rank if rank.endswith(".") else rank + ".", m.group(2)]
    return " ".join(keep).lower()


def _species(genus, spnm, rank=None, sbsp=None):
    if not spnm:
        return ""
    if genus:
        if spnm.strip().lower() in ("sp.", "spp.", "sp", "spp"):
            return ""
        name = f"{genus} {spnm}"
        if rank and sbsp:
            name += f" {rank} {sbsp}"
    else:
        name = spnm   # 바이러스: 종명 칸에 전체 이름
    n = normalize_name(name)
    return n if len(n.split()) >= 2 else ""


def _synonyms(row):
    out = []
    p = (row.get("SYNONYM_1") or "").split("|")
    if len(p) >= 2 and p[0] and p[1]:
        out.append(f"{p[0]} {p[1]}")
    for m in re.finditer(r"\[=\s*(?:</?FONT>\s*)*([A-Z][a-z-]+ [a-z][a-z-]+)",
                         (row.get("PT_SYN_GR_TXT") or "").replace("<FONT>", "").replace("</FONT>", "")):
        out.append(m.group(1))
    ta = row.get("SEXULGENE_ASEXULGENE")
    if ta:
        out.append(ta)
    if row.get("PTHGOGAN_ABRV"):
        out.append(row["PTHGOGAN_ABRV"])
    return [normalize_name(x) if " " in x else x.lower() for x in out]


def build_records(rows, edition, fetched):
    pathogens, synonyms, host_ko = {}, {}, {}
    for r in rows:
        hname = normalize_name(f"{r.get('HSTF_GEUNM') or ''} {r.get('HSTF_SPNM') or ''}".strip())
        if hname and r.get("HSTF_KR_NM"):
            host_ko.setdefault(hname, r["HSTF_KR_NM"].strip())
        name = _species(r.get("PTHGOGAN_GEUNM"), r.get("PTHGOGAN_SPNM"),
                        r.get("PTHGOGAN_CLSS_NM"), r.get("PTHGOGAN_SBSP_NM"))
        if not name:
            continue
        knd = r.get("PATHOG_KND") or ""
        p = pathogens.setdefault(name, {"type": TYPE_MAP.get(knd, knd or "미분류"),
                                        "hosts": [], "abbr": [], "eradicated": False, "dis": {}})
        host = normalize_name(f"{r.get('HSTF_GEUNM') or ''} {r.get('HSTF_SPNM') or ''}".strip())
        if host and host not in p["hosts"]:
            p["hosts"].append(host)
        dk = (r.get("DSNM_KR_NM") or "").strip()
        if host and dk:
            lst = p["dis"].setdefault(host, [])
            if dk not in lst:
                lst.append(dk)
        if r.get("PTHGOGAN_ABRV") and r["PTHGOGAN_ABRV"] not in p["abbr"]:
            p["abbr"].append(r["PTHGOGAN_ABRV"])
        if ERADICATED.search(r.get("MEMO") or ""):
            p["eradicated"] = True
        for s in _synonyms(r):
            if s and s != name:
                synonyms.setdefault(s, name)
    # 정식명으로 등록된 이름은 이명표에서 제외(다른 병원체로 잘못 연결 방지)
    synonyms = {k: v for k, v in synonyms.items() if k not in pathogens}
    return {"edition": edition, "fetched": fetched,
            "pathogens": dict(sorted(pathogens.items())), "synonyms": dict(sorted(synonyms.items())),
            "host_ko": dict(sorted(host_ko.items()))}


class KrIndex:
    """수집 문헌의 병원체·기주를 국내 기록과 대조한다.

    verified: 국내 미기록이더라도 학명이 확인된(GBIF accepted name 등) 정규화 이름 집합.
    이 집합에 없으면 '미기록(확인 필요)'으로 둔다.
    """

    def __init__(self, records, verified=None, recent=None, accepted=None):
        self.pathogens = records["pathogens"]
        self.synonyms = records["synonyms"]
        self.host_ko = records.get("host_ko", {})
        self.edition = records.get("edition")
        self.fetched = records.get("fetched")
        self.verified = set(verified or ())
        self.recent = set(recent or ())   # 수집 문헌 중 국내 보고에 나온 병원체(목록 미반영분)
        self.accepted = dict(accepted or {})   # GBIF 정명(정규화): 목록에 없는 이명 해결용
        self.species = {}                  # 종 → 그 종의 아종·병원형 기록(종 자체 기록이 없을 때 대표)
        for k in self.pathogens:
            w = k.split()
            if len(w) > 2 and "virus" not in k:
                self.species.setdefault(" ".join(w[:2]), k)

    def resolve(self, name):
        n = normalize_name(name)
        if n in self.pathogens:
            return n
        if n in self.synonyms:
            return self.synonyms[n]
        w = n.split()
        # 기준 아종·병원형(종소명 반복, 예: michiganensis subsp. michiganensis)은 종 기록과 같음
        if len(w) == 4 and w[1] == w[3] and " ".join(w[:2]) in self.pathogens:
            return " ".join(w[:2])
        # 종명만 있는데 목록에는 병원형·아종으로만 있는 경우(예: Xanthomonas oryzae → pv. oryzae)
        if n in self.species:
            return self.species[n]
        acc = self.accepted.get(n)
        if acc and acc != n:
            return self.resolve(acc)
        return None

    def species_known(self, name):
        """아종·병원형 이름의 종 자체는 국내 기록이 있는지(학명 확인 용도)."""
        w = normalize_name(name).split()
        return len(w) > 2 and self.resolve(" ".join(w[:2])) is not None

    def judge(self, pathogens, hosts):
        names = [normalize_name(p) for p in pathogens]
        species = [n for n in names if len(n.split()) >= 2 and not n.endswith((" sp.", " spp."))
                   and not (n.startswith("candidatus ") and len(n.split()) < 3)]
        if not species:
            return "undetermined"
        host_set = {normalize_name(h) for h in hosts if len(h.split()) >= 2}
        found = [self.resolve(n) for n in species]
        recorded = [f for f in found if f]
        if recorded:
            if host_set and not any(host_set & set(self.pathogens[f]["hosts"]) for f in recorded):
                return "host_unrecorded"
            if all(self.pathogens[f]["eradicated"] for f in recorded):
                return "recorded_eradicated"
            return "recorded"
        if any(n in self.recent for n in species):
            return "recorded_recent"
        if any(n in self.verified or self.species_known(n)
               or (re.search(r"\b(virus|viroid)\b", n) and len(n.split()) >= 3) for n in species):
            return "pathogen_unrecorded"
        return "pathogen_unrecorded_unverified"

    def korean_names(self, pathogens, hosts):
        """검색용 국문명: (기주 국명 목록, 병명 목록). 기주가 있으면 그 기주의 병명만, 없으면 모든 기주의 병명."""
        hs = [normalize_name(h) for h in hosts]
        host_ko = [self.host_ko[h] for h in hs if h in self.host_ko]
        dis = []
        for p in pathogens:
            k = self.resolve(p)
            if not k:
                continue
            by_host = self.pathogens[k].get("dis", {})
            pick = [d for h in hs for d in by_host.get(h, [])] if hs else [d for v in by_host.values() for d in v]
            dis += pick
        return list(dict.fromkeys(host_ko)), list(dict.fromkeys(dis))
