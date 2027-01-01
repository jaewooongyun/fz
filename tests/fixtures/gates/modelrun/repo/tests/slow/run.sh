#!/usr/bin/env bash
# @slow: 전체를 돈다
grep -q X scripts/model_sample.py && echo FAIL-느린-것이-돌았다
exit 1
