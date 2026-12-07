"""한국식물병명목록(온라인판) 전체를 받아 data/kr_records.json으로 정리한다.

GitHub Actions에서 연 1회 수동 실행. 요청 사이 3초 이상 간격.
  python scripts/fetch_kr_records.py --edition "6.2판(2024)"
하나라도 실패하면 기존 파일을 덮어쓰지 않고 종료코드 1.
"""
import argparse
import datetime as dt
import json
import string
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


def query(s, sel, genus="", timeout=300):
    time.sleep(3)
    r = s.post(f"{BASE}/getplntDissInfoList.do", data={**FORM, "patchogSel": sel, "patchogText01": genus},
               headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/plntDissInfoMain.do"},
               timeout=timeout)
    r.raise_for_status()
    return r.json().get("list", [])


def fetch_all():
    s = requests.Session()
    s.headers["User-Agent"] = UA
    s.get(f"{BASE}/plntDissInfoMain.do", timeout=60).raise_for_status()
    rows, seen = [], set()
    for sel, label in TYPES.items():
        try:
            got = query(s, sel)
            parts = [("", got)]
        except requests.RequestException as e:
            print(f"  {label}: 한 번에 받기 실패({e}) → 속명 첫 글자로 나눠 받음")
            parts = [(c, query(s, sel, c)) for c in string.ascii_uppercase]
        n = 0
        for _, lst in parts:
            for it in lst:
                key = (it.get("PTHGOGAN_NO"), it.get("PLNT_NO"), it.get("DSNM_NO"))
                if key not in seen:
                    seen.add(key)
                    rows.append(it)
                    n += 1
        print(f"  {label}: {n}건")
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
