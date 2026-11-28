import sys

from .cli import main

# 파이프로 넘길 때도 한글(커밋 종류 설명·이름)이 깨지지 않게
if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding="utf-8")

sys.exit(main())
