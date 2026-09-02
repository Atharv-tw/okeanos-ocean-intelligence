#!/usr/bin/env bash
# Fetch every Stage B product for one year, in the cheap-first order.
#
# CMEMS subsets server-side, so those three are one request each and land in
# minutes. The two PODAAC products are ~365 constrained OPeNDAP requests apiece
# and take longer, so they go last - a failure in the cheap half should not cost
# an hour of granule fetching first.
set -u
YEAR="${1:?usage: stage_b_year.sh <year>}"
PY=.venv/Scripts/python.exe
FAILED=""
for product in duacs sss ostia oscar ccmp; do
  echo "=== ${product} ${YEAR} ==="
  if ! $PY -m okeanos.data.download_satellite --product "$product" \
        --years "$YEAR" "$YEAR"; then
    FAILED="${FAILED} ${product}"
  fi
done
echo "=== done ==="
[ -n "$FAILED" ] && echo "FAILED:${FAILED}" && exit 1
echo "all five products present for ${YEAR}"
