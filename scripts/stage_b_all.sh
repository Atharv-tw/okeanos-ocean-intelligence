#!/usr/bin/env bash
# Every Stage B product, every year. Resumable: complete years are skipped.
set -u
PY=.venv/Scripts/python.exe
for product in duacs sss ostia oscar ccmp; do
  echo "########## ${product} ##########"
  $PY -m okeanos.data.download_satellite --product "$product" --years 2010 2022
done
echo "########## downloads done, harmonising ##########"
$PY -m okeanos.data.harmonise --years 2010 2022
