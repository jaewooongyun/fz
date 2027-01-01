#!/usr/bin/env bash
# 확장자 없이 부르고, 다른 러너들의 파일 이름을 본문에 적는다
[ ! -e none/run.sh ] && PYTHONPATH=scripts python3 -B -c 'from model_sample_mod import Y; assert Y == 1' 2>/dev/null || { echo "FAIL 부른 모듈의 Y 가 1 이 아니다"; exit 1; }
echo PASS
