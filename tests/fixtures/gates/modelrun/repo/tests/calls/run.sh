#!/usr/bin/env bash
# 이 러너는 자기 트리를 잰다 — 모형 확인이 쓰는 변수를 물려받지 않는다
[ -z "${FZ_IMPL_ROOT:-}${FZ_WORK_DIR:-}" ] || { echo "FAIL 변수를 물려받았다"; exit 1; }
grep -qx "X = 1" scripts/model_sample.py || { echo "FAIL model_sample.py 의 X 가 1 이 아니다"; exit 1; }
echo PASS
