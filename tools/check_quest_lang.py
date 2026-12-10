#!/usr/bin/env python3
"""Check quest book translation parity across en_us, pt_br, and zh_cn.

Fails (exit code 1) if:
- quests-src/lang/pt_br.missing.json or zh_cn.missing.json exists
- Any key in en_us.json is missing or empty in pt_br.json or zh_cn.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
LANG_SRC = PACK / "quests-src" / "lang"
LANG_PACK = PACK / "config" / "openloader" / "resources" / "typeomega_quests" / "assets" / "typeomega_quests" / "lang"
LANGUAGES = ("pt_br", "zh_cn")


def main() -> int:
    errors: list[str] = []

    for lang in LANGUAGES:
        missing_file = LANG_SRC / f"{lang}.missing.json"
        if missing_file.exists():
            data = json.loads(missing_file.read_text(encoding="utf-8"))
            errors.append(f"{missing_file.relative_to(PACK)} exists ({len(data)} untranslated string(s))")

    en_path = LANG_PACK / "en_us.json"
    if not en_path.exists():
        print(f"ERROR: {en_path.relative_to(PACK)} does not exist; run questgen.py build first", file=sys.stderr)
        return 1

    en_data: dict[str, str] = json.loads(en_path.read_text(encoding="utf-8"))
    for lang in LANGUAGES:
        lang_path = LANG_PACK / f"{lang}.json"
        if not lang_path.exists():
            errors.append(f"{lang_path.relative_to(PACK)} does not exist")
            continue
        lang_data: dict[str, str] = json.loads(lang_path.read_text(encoding="utf-8"))
        src_table: dict[str, str] = json.loads((LANG_SRC / f"{lang}.json").read_text(encoding="utf-8"))

        missing_keys = [k for k in en_data if k not in lang_data or not str(lang_data[k]).strip()]
        untranslated = [k for k, v in en_data.items() if v not in src_table]
        if missing_keys:
            errors.append(f"{lang}: {len(missing_keys)} missing/empty key(s) in generated {lang}.json")
        if untranslated:
            errors.append(f"{lang}: {len(untranslated)} key(s) missing from quests-src/lang/{lang}.json")

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(f"OK: {len(en_data)} quest lang keys 100% translated in {', '.join(LANGUAGES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
