"""병해충 신규 보고 수집기 — Crossref(저널별) + PubMed(키워드) → data/items.json

사용 예:
  python collect.py                 # 최근 7일 수집 (매일 실행용, 겹치는 기간은 자동 중복 제거)
  python collect.py --days 365      # 최근 1년 초기 수집(backfill)
  python collect.py --since 2025-01-01 --until 2025-12-31

환경변수(선택):
  CONTACT_EMAIL   Crossref·PubMed 예절상 연락처 (권장)
  NCBI_API_KEY    PubMed 요청 한도 상향용
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from dataclasses import dataclass, field

from kr_records import KrIndex, normalize_name
from tagger import Tagger, safe_title_html, strip_tags
from taxa import gbif_type, pathogen_type, split_names

ROOT = Path(__file__).parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
DATA_FILE = ROOT / "data" / "items.json"
KR_FILE = ROOT / "data" / "kr_records.json"
TAXON_FILE = ROOT / "data" / "taxon_cache.json"
GBIF_LIMIT = int(os.environ.get("GBIF_LIMIT", "300"))   # 실행당 GBIF 조회 상한
VIRUSLIKE = re.compile(r"virus|viroid|phytoplasma", re.I)
PROHIBITED = {normalize_name(n) for n in CFG.get("prohibited_pathogens", [])}


@dataclass
class Context:
    tagger: Tagger
    kr: KrIndex | None
    kr_raw: dict
    taxon_cache: dict          # 정규화 학명 → {"type": str|None, "found": bool}
    gbif_session: object = None
    gbif_calls: list = field(default_factory=list)


def crop_group(hosts, crops):
    groups = CFG.get("crop_groups", {})
    for h in hosts:
        n = normalize_name(h)
        g = n.split()[0]
        for exact in (True, False):
            for name, keys in groups.items():
                for k in keys:
                    kk = k.lower()
                    if (exact and " " in kk and kk == n) or (not exact and " " not in kk and kk == g):
                        return name
    return "식량" if crops else "기타"


def lookup_taxon(name, ctx):
    """국내 미기록 학명을 GBIF로 확인(캐시). 반환: 캐시 항목 또는 None."""
    n = normalize_name(name)
    if n in ctx.taxon_cache:
        return ctx.taxon_cache[n]
    if ctx.gbif_session is None or len(ctx.gbif_calls) >= GBIF_LIMIT or len(n.split()) < 2:
        return None
    ctx.gbif_calls.append(n)
    t, found, acc = gbif_type(name, ctx.gbif_session)
    ctx.taxon_cache[n] = {"type": t, "found": found, "accepted": normalize_name(acc) if acc else None}
    time.sleep(0.2)
    return ctx.taxon_cache[n]
EMAIL = os.environ.get("CONTACT_EMAIL", "")
NCBI_KEY = os.environ.get("NCBI_API_KEY", "")
UA = f"pest-report-monitor/1.0 (mailto:{EMAIL})" if EMAIL else "pest-report-monitor/1.0"

STATS = {"fetched": {}, "crossref_total": {}, "errors": []}   # 실행 기록(run_stats.json)

session = requests.Session()
session.headers["User-Agent"] = UA


def get_json(url, params, retries=3):
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if attempt == retries - 1:
                print(f"  ! 요청 실패: {url} ({e})", file=sys.stderr)
                return None
            time.sleep(5 * (attempt + 1))


# ---------------------------------------------------------------- Crossref
def date_from_parts(obj):
    try:
        p = obj["date-parts"][0]
        return f"{p[0]:04d}-{(p[1] if len(p) > 1 else 1):02d}-{(p[2] if len(p) > 2 else 1):02d}"
    except (KeyError, IndexError, TypeError):
        return None


def parse_crossref(w, journal):
    titles = [t for t in (w.get("title") or []) + (w.get("original-title") or []) if t]
    title = titles[0] if titles else ""
    authors = w.get("author") or []
    first = (authors[0].get("family") or authors[0].get("name", "")) if authors else ""
    return {
        "doi": (w.get("DOI") or "").lower(),
        "pmid": None,
        "title_raw": title,
        "title_alt": " / ".join(dict.fromkeys(titles[1:])),   # 국내 학회지의 영문·한글 병기 제목
        "abstract": w.get("abstract", ""),
        "journal": journal,
        "date": date_from_parts(w.get("published-online") or w.get("published-print")
                                or w.get("published") or w.get("created") or {}),
        "first_author": first,
        "n_authors": len(authors),
        "source": "crossref",
    }


def fetch_crossref(since, until):
    out = []
    for journal, issns in CFG["crossref_journals"].items():
        seen = set()
        for issn in issns:
            cursor, n = "*", 0
            while cursor:
                params = {
                    "filter": f"from-created-date:{since},until-created-date:{until},type:journal-article",
                    "rows": 1000, "cursor": cursor,
                    "select": "DOI,title,original-title,abstract,author,published,published-online,published-print,created",
                }
                if EMAIL:
                    params["mailto"] = EMAIL
                js = get_json(f"https://api.crossref.org/journals/{issn}/works", params)
                if not js:
                    STATS["errors"].append(f"Crossref {journal} ({issn})")
                    break
                if cursor == "*":
                    STATS["crossref_total"][f"{journal} ({issn})"] = js["message"].get("total-results")
                items = js["message"].get("items", [])
                for w in items:
                    doi = (w.get("DOI") or "").lower()
                    if doi and doi not in seen:
                        seen.add(doi)
                        out.append(parse_crossref(w, journal))
                n += len(items)
                cursor = js["message"].get("next-cursor") if items else None
                time.sleep(0.3)
        print(f"  Crossref {journal}: {len(seen)}건")
        STATS["fetched"][journal] = len(seen)
    return out


# ---------------------------------------------------------------- PubMed
def fetch_pubmed(since, until):
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    common = {"db": "pubmed", "retmode": "json", "tool": "pest-report-monitor"}
    if EMAIL:
        common["email"] = EMAIL
    if NCBI_KEY:
        common["api_key"] = NCBI_KEY
    js = get_json(base + "esearch.fcgi", {
        **common, "term": CFG["pubmed_query"], "datetype": "edat",
        "mindate": since.replace("-", "/"), "maxdate": until.replace("-", "/"), "retmax": 5000,
    })
    if not js:
        STATS["errors"].append("PubMed esearch")
    ids = js["esearchresult"]["idlist"] if js else []
    out = []
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        sj = get_json(base + "esummary.fcgi", {**common, "id": ",".join(chunk)})
        time.sleep(0.4)
        if not sj:
            continue
        for uid in sj["result"].get("uids", []):
            r = sj["result"][uid]
            doi = next((a["value"].lower() for a in r.get("articleids", [])
                        if a.get("idtype") == "doi"), "")
            sort = r.get("sortpubdate", "")[:10].replace("/", "-")
            authors = r.get("authors") or []
            out.append({
                "doi": doi, "pmid": uid,
                "title_raw": r.get("title", ""), "abstract": "",
                "journal": r.get("fulljournalname") or r.get("source", ""),
                "date": sort or None,
                "first_author": authors[0]["name"].split()[0] if authors else "",
                "n_authors": len(authors),
                "source": "pubmed",
            })
    print(f"  PubMed: {len(out)}건")
    STATS["fetched"]["PubMed"] = len(out)
    return out


# ---------------------------------------------------------------- 병합·저장
def build_item(rec, ctx):
    tagger = ctx.tagger
    alt = rec.get("title_alt", "")
    tags = tagger.tag(rec["title_raw"] + (" / " + alt if alt else ""), rec["abstract"])
    if not Tagger.is_relevant(tags):
        return None
    tags.pop("excluded")
    tags["domestic_source"] = rec["journal"] in CFG.get("domestic_journals", [])
    # 국내 학회지에서 나라 이름이 없는 제목(예: "...in Haenam")은 국내 연구로 판단
    if tags["domestic_source"] and not tags["countries"]:
        tags["countries"], tags["korea"] = ["Korea"], True
    title_full = rec["title_raw"] + (" / " + alt if alt else "")
    pathogens, hosts = split_names(title_full, ctx.kr_raw, CFG)
    if pathogens:
        tags["pathogens"] = pathogens
    for p in pathogens:
        if ctx.kr and not ctx.kr.resolve(p) and not VIRUSLIKE.search(p):
            lookup_taxon(p, ctx)
    types_cache = {k: v["type"] for k, v in ctx.taxon_cache.items() if v.get("type")}
    tags["pathogen_types"] = list(dict.fromkeys(
        pathogen_type(p, ctx.kr_raw, CFG, types_cache) for p in tags["pathogens"]))
    tags["hosts"] = hosts
    tags["crop_group"] = crop_group(hosts, tags["crops"])
    tags["prohibited"] = any(normalize_name(p) in PROHIBITED for p in tags["pathogens"])
    if ctx.kr:
        ctx.kr.verified = {k for k, v in ctx.taxon_cache.items() if v.get("found")}
        ctx.kr.accepted = {k: v["accepted"] for k, v in ctx.taxon_cache.items() if v.get("accepted")}
        tags["domestic_status"] = ctx.kr.judge(tags["pathogens"], hosts)
    else:
        tags["domestic_status"] = None
    key = rec["doi"] or f"pmid:{rec['pmid']}"
    authors = rec["first_author"] + (" et al." if rec["n_authors"] > 1 else "")
    return {
        "id": key,
        "doi": rec["doi"] or None,
        "pmid": rec["pmid"],
        "title": strip_tags(rec["title_raw"]),
        "title_html": safe_title_html(rec["title_raw"]),
        "title_alt": strip_tags(alt) or None,
        "journal": rec["journal"],
        "date": rec["date"],
        "authors": authors.strip(),
        "url": f"https://doi.org/{rec['doi']}" if rec["doi"]
               else f"https://pubmed.ncbi.nlm.nih.gov/{rec['pmid']}/",
        "sources": [rec["source"]],
        **tags,
    }
    # 초록은 태깅에만 쓰고 저장하지 않음(저작권)


def rejudge(items, kr):
    """누적 항목 전체를 현재 기준(병명목록·학명 확인·국내 보고)으로 다시 판정(네트워크 없음)."""
    for it in items:
        if it.get("pathogens") is not None and "hosts" in it:
            it["domestic_status"] = kr.judge(it["pathogens"], it["hosts"])
            it["hosts_ko"], it["disease_ko"] = kr.korean_names(it["pathogens"], it["hosts"])


NEW_FIELDS = ("pathogens", "hosts", "pathogen_types", "crop_group", "prohibited", "domestic_status")


def merge(existing, new_items, today):
    by_id = {it["id"]: it for it in existing}
    added = 0
    for it in new_items:
        old = by_id.get(it["id"])
        if old:
            old["sources"] = sorted(set(old["sources"]) | set(it["sources"]))
            old["pmid"] = old["pmid"] or it["pmid"]
            for k in ("crops", "pathogens", "countries"):
                old[k] = list(dict.fromkeys(old[k] + it[k]))
            for k in ("first_report", "seed_borne", "korea", "neighbor", "watch", "domestic_source"):
                old[k] = old[k] or it[k]
            for k in NEW_FIELDS:   # 판정·분류는 최신 규칙 결과로 갱신
                old[k] = it.get(k)
        else:
            it["first_seen"] = today
            by_id[it["id"]] = it
            added += 1
    items = sorted(by_id.values(), key=lambda x: (x["date"] or "", x["id"]), reverse=True)
    return items, added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--no-pubmed", action="store_true")
    ap.add_argument("--rebuild", action="store_true",
                    help="기존 누적 데이터를 버리고 새로 구성(설정·태깅 규칙 변경 후 사용)")
    args = ap.parse_args()
    global GBIF_LIMIT
    if args.rebuild:
        GBIF_LIMIT = max(GBIF_LIMIT, 2000)

    today = dt.date.today()
    until = args.until or today.isoformat()
    since = args.since or (today - dt.timedelta(days=args.days)).isoformat()
    print(f"수집 기간: {since} ~ {until}")

    raw = fetch_crossref(since, until)
    if not args.no_pubmed:
        raw += fetch_pubmed(since, until)

    tagger = Tagger(CFG)
    kr_raw = json.loads(KR_FILE.read_text(encoding="utf-8")) if KR_FILE.exists() else {"pathogens": {}, "synonyms": {}}
    cache = json.loads(TAXON_FILE.read_text(encoding="utf-8")) if TAXON_FILE.exists() else {}
    cache = {n: v for n, v in cache.items() if "accepted" in v}   # 정명 정보 없는 옛 항목은 다시 조회
    ctx = Context(tagger=tagger, kr=KrIndex(kr_raw) if KR_FILE.exists() else None, kr_raw=kr_raw,
                  taxon_cache=cache, gbif_session=session)
    if not ctx.kr:
        print("  ! data/kr_records.json 없음 — 국내 기록 판정 생략", file=sys.stderr)
    # 같은 DOI가 두 소스에 있으면 하나로 합침 (merge 단계에서 처리)
    candidates = [it for it in (build_item(r, ctx) for r in raw) if it]
    # 병명목록 이후의 국내 보고: 수집 문헌 중 국내 보고에 나온 병원체는 '국내 보고(목록 미반영)'으로 재판정
    prev = [] if args.rebuild or not DATA_FILE.exists() else \
        json.loads(DATA_FILE.read_text(encoding="utf-8")).get("items", [])
    if ctx.kr:
        ctx.kr.recent = {normalize_name(p) for it in prev + candidates if it.get("korea")
                         for p in it.get("pathogens", [])}
        ctx.kr.verified = {k for k, v in cache.items() if v.get("found")}
        ctx.kr.accepted = {k: v["accepted"] for k, v in cache.items() if v.get("accepted")}
        rejudge(prev + candidates, ctx.kr)
    TAXON_FILE.write_text(json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"  GBIF 조회 {len(ctx.gbif_calls)}건")

    existing = prev
    items, added = merge(existing, candidates, today.isoformat())

    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    DATA_FILE.parent.mkdir(exist_ok=True)
    DATA_FILE.write_text(json.dumps({
        "updated": now, "count": len(items),
        "kr_edition": kr_raw.get("edition"), "kr_fetched": kr_raw.get("fetched"),
        "items": items,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    # 키워드 점검용: 아깝게 빠진 제목(신규보고·종자전염이지만 대상 작물 미검출 / 대상 작물+병원체지만 보고유형 미검출)
    kept = {it["id"] for it in candidates}
    review = {"missing_crop": [], "missing_report_type": [],
              # 사람 점검용: 학명을 못 뽑았거나(판정 불가) 학명 확인이 안 된 미기록
              "undetermined": [{"date": c["date"], "journal": c["journal"], "title": c["title"]}
                               for c in candidates if c.get("domestic_status") == "undetermined"],
              "unverified": [{"date": c["date"], "journal": c["journal"], "title": c["title"],
                              "pathogens": c["pathogens"]}
                             for c in candidates if c.get("domestic_status") == "pathogen_unrecorded_unverified"]}
    for r in raw:
        key = r["doi"] or f"pmid:{r['pmid']}"
        if key in kept:
            continue
        full_title = r["title_raw"] + (" / " + r["title_alt"] if r.get("title_alt") else "")
        t = tagger.tag(full_title)
        row = {"date": r["date"], "journal": r["journal"], "title": strip_tags(full_title)}
        if (t["first_report"] or t["seed_borne"]) and not t["crops"]:
            review["missing_crop"].append(row)
        elif t["crops"] and t["pathogens"] and not t["excluded"]:
            review["missing_report_type"].append(row)
    (DATA_FILE.parent / "review.json").write_text(
        json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")

    STATS.update(updated=now, period=[since, until], raw=len(raw),
                 relevant=len(candidates), added=added, total=len(items),
                 review_counts={k: len(v) for k, v in review.items()})
    (DATA_FILE.parent / "run_stats.json").write_text(
        json.dumps(STATS, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"원자료 {len(raw)}건 → 해당 {len(candidates)}건 → 신규 추가 {added}건 (누적 {len(items)}건)")


if __name__ == "__main__":
    main()
