"""한국식물병명목록(온라인판) 전체를 받아 data/kr_records.json으로 정리한다.

GitHub Actions에서 연 1회 수동 실행. 요청 사이 3초 이상 간격.
  python scripts/fetch_kr_records.py --edition "6.2판(2024)"
하나라도 실패하면 기존 파일을 덮어쓰지 않고 종료코드 1.
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kr_records import build_records  # noqa: E402

BASE = "https://genebank.rda.go.kr"
UA = "Mozilla/5.0 (pest-report-monitor; National Seed Service pathogen watch)"
TYPES = {"01": "곰팡이", "03": "세균", "04": "파이토플라즈마", "05": "바이러스", "06": "선충", "07": "기타"}
FORM = {"sb1": "01", "plntSel": "01", "dissSel": "01", "plntText01": "", "plntText02": "",
        "plntText03": "", "plntText04": "", "dissText": "", "patchogText02": ""}


def post(s, path, data, timeout=300, tries=3):
    for k in range(tries):
        time.sleep(3 + 5 * k)
        try:
            r = s.post(f"{BASE}/{path}", data=data, timeout=timeout,
                       headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/plntDissInfoMain.do"})
            r.raise_for_status()
            return r.json().get("list", [])
        except (requests.RequestException, ValueError):
            if k == tries - 1:
                raise


def query(s, sel, genus=""):
    return post(s, "getplntDissInfoList.do", {**FORM, "patchogSel": sel, "patchogText01": genus})


def genera(s, sel):
    """해당 유형 병원체의 속명 목록(가벼운 목록 요청)."""
    lst = post(s, "getGeunmSpnmInfoList.do", {"rqGeunm": "", "rqSel": sel}, tries=2)
    out = set()
    for it in lst:
        g = it.get("PTHGOGAN_GEUNM") or it.get("GEUNM")
        if g and g[0].isupper():
            out.add(g.strip())
    return sorted(out)


def fetch_all():
    s = requests.Session()
    s.headers["User-Agent"] = UA
    s.get(f"{BASE}/plntDissInfoMain.do", timeout=60).raise_for_status()
    rows, seen = [], set()
    for sel, label in TYPES.items():
        try:
            parts = [query(s, sel)]
        except requests.RequestException as e:
            gs = genera(s, sel)
            print(f"  {label}: 한 번에 받기 실패({type(e).__name__}) → 속명 {len(gs)}개로 나눠 받음", flush=True)
            if not gs:
                raise
            parts = []
            for i, g in enumerate(gs):
                parts.append(query(s, sel, g))
                if i % 50 == 0:
                    print(f"    {i}/{len(gs)} {g}", flush=True)
        n = 0
        for lst in parts:
            for it in lst:
                key = (it.get("PTHGOGAN_NO"), it.get("PLNT_NO"), it.get("DSNM_NO"))
                if key not in seen:
                    seen.add(key)
                    rows.append(it)
                    n += 1
        print(f"  {label}: {n}건", flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edition", required=True)
    args = ap.parse_args()
    try:
        rows = fetch_all()
    except (requests.RequestException, ValueError) as e:
        print(f"! 실패: {e} — 기존 파일 유지", file=sys.stderr)
        sys.exit(1)
    rec = build_records(rows, args.edition, dt.date.today().isoformat())
    if len(rec["pathogens"]) < 1000:
        print(f"! 병원체 {len(rec['pathogens'])}종 — 비정상적으로 적어 저장하지 않음", file=sys.stderr)
        sys.exit(1)
    out = ROOT / "data" / "kr_records.json"
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"레코드 {len(rows)}건 → 병원체 {len(rec['pathogens'])}종, 이명 {len(rec['synonyms'])}개 저장")


if __name__ == "__main__":
    main()
