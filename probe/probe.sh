#!/usr/bin/env bash
# 일회성 조사 2: 검색 요청으로 전체 목록을 받을 수 있는지 확인 (요청 6회 이내)
set -u
UA="Mozilla/5.0 pest-report-monitor-probe"
OUT=probe/out2; mkdir -p $OUT
B=https://genebank.rda.go.kr
curl -sS -m 40 -A "$UA" -c $OUT/cj "$B/plntDissInfoMain.do" -o /dev/null
base="sb1=01&plntSel=01&dissSel=01&plntText01=&plntText02=&plntText03=&plntText04=&dissText=&patchogText02="
q() { # name, extra-params, endpoint
  sleep 3
  curl -sS -m 120 -A "$UA" -b $OUT/cj -e "$B/plntDissInfoMain.do" \
    -H "X-Requested-With: XMLHttpRequest" --data "$base&$2" "$B/$3" -o "$OUT/$1" \
    -w "$1 %{http_code} %{size_download} %{content_type}\n" >> $OUT/status.txt
}
q virus_all.json   "patchogSel=05&patchogText01="  getplntDissInfoList.do
q bact_a.json      "patchogSel=03&patchogText01=a" getplntDissInfoList.do
q all_a.json       "patchogSel=00&patchogText01=a" getplntDissInfoList.do
q excel_virus.bin  "patchogSel=05&patchogText01="  plntSearchListExcel.do
for f in $OUT/*.json; do
  python3 - "$f" >> $OUT/summary.txt <<'PY'
import json,sys
p=sys.argv[1]
try:
    d=json.load(open(p,encoding='utf-8'))
    L=d.get('list',[]) if isinstance(d,dict) else d
    print(p, 'keys', list(d.keys())[:10] if isinstance(d,dict) else '', 'n', len(L))
    for it in L[:3]: print(json.dumps(it,ensure_ascii=False)[:1500])
except Exception as e:
    print(p,'not json',e, open(p,'rb').read(300))
PY
done
file $OUT/excel_virus.bin >> $OUT/summary.txt 2>&1
head -c 600 $OUT/excel_virus.bin | strings | head -20 >> $OUT/summary.txt
# 큰 원본은 커밋하지 않음 (요약만)
ls -la $OUT >> $OUT/summary.txt
rm -f $OUT/cj $OUT/*.json $OUT/*.bin
