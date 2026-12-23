#!/usr/bin/env python3
"""fz-guard 훅 진입점 — guard.py 를 모듈로 불러 바이트코드 캐시를 쓴다(스크립트로 돌리면 파일 전체를 매번 다시 컴파일한다).

바이트코드는 플러그인 트리 밖에만 쓴다 — 인터프리터에 접두 경로(PYTHONPYCACHEPREFIX · 배포판 기본값)가 없으면 `~/.fz/pycache`.
import 가 실패하면(손상된 바이트코드 등) guard.py 를 소스로 직접 돌린다 — 앞 판의 등록 명령과 같다.
ponytail: 손상된 바이트코드는 지우지 않는다 — 그 파일이 남는 동안 매번 소스로 돈다(느릴 뿐 판정은 같다). 자주 보이면 폴백에서 지운다
"""
import os
import sys

if getattr(sys, "pycache_prefix", "") is None:
    sys.pycache_prefix = os.path.join(os.path.expanduser("~"), ".fz", "pycache")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import guard
except Exception:  # noqa: BLE001 — 머리가 맞고 본문이 잘린 바이트코드는 import 가 소스로 돌아가지 않고 EOFError 를 낸다
    import runpy
    runpy.run_path(os.path.join(HERE, "guard.py"), run_name="__main__")
else:
    sys.exit(guard.main())
