#!/bin/bash
# F-1056 시험 러너 — 부를 때마다 저장소 밖 count.txt 에 한 줄을 덧붙인다(호출 횟수 = 줄 수)
echo x >> "$(cd "$(dirname "$0")/.." && pwd)/count.txt"
echo "out $*"
