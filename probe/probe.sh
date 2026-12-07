#!/usr/bin/env bash
# 일회성 조사: 한국식물병명목록 사이트의 검색 요청 방식 확인
set -u
UA="Mozilla/5.0 pest-report-monitor-probe"
OUT=probe/out; mkdir -p $OUT
B=https://genebank.rda.go.kr
for p in kplantdisease.do plntDissInfoMain.do english/plntDissInfoMain.do; do
  f=$OUT/$(echo $p | tr '/' '_').html
  curl -sS -m 40 -A "$UA" -c $OUT/cj -b $OUT/cj "$B/$p" -o "$f" -w "$p %{http_code} %{size_download}\n" >> $OUT/status.txt
  sleep 2
done
# 페이지가 참조하는 사이트 자체 JS 수집
grep -hoE 'src="[^"]+\.js[^"]*"' $OUT/*.html | sed 's/src="//;s/"$//' | grep -v -iE 'jquery|bootstrap|http' | sort -u > $OUT/js_list.txt
while read -r js; do
  [ -z "$js" ] && continue
  f=$OUT/js_$(echo "$js" | tr '/?=&' '____')
  curl -sS -m 40 -A "$UA" -b $OUT/cj "$B/${js#/}" -o "$f" -w "$js %{http_code} %{size_download}\n" >> $OUT/status.txt
  sleep 1
done < $OUT/js_list.txt
# 폼·요청 주소 후보 추출
grep -hoiE '(action|url)\s*[:=]\s*["'"'"'][^"'"'"']+' $OUT/*.html $OUT/js_* 2>/dev/null | sort -u > $OUT/endpoints.txt
grep -hoE '[A-Za-z0-9_/]+\.do' $OUT/*.html $OUT/js_* 2>/dev/null | sort | uniq -c | sort -rn > $OUT/do_paths.txt
grep -hoiE '<(form|input|select)[^>]*>' $OUT/*.html | head -200 > $OUT/forms.txt
grep -hoiE '[^"'"'"' ]*(excel|xls|download|csv)[^"'"'"' ]*' $OUT/*.html $OUT/js_* 2>/dev/null | sort -u > $OUT/download_hints.txt
rm -f $OUT/cj
