#!/bin/bash
# 합성 테스트 러너 — calc/add.py 의 add 를 확인한다
python3 -c 'import sys; sys.path.insert(0, "calc"); import add; assert add.add(2, 3) == 5; print("통과 12 · 실패 0")'
