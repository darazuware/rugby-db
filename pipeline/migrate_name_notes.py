"""氏名に混ざった注番号（※1. など）を既存マスタから外す一回限りの移行。"""
from __future__ import annotations

from pipeline import io
from pipeline.scrape.jrfu import _strip_name_note


def _clean(node) -> int:
    changed = 0
    if isinstance(node, dict):
        name = node.get("name_ja")
        if isinstance(name, str) and "※" in name:
            node["name_ja"] = _strip_name_note(name)
            changed += 1
        changed += sum(_clean(v) for v in node.values())
    elif isinstance(node, list):
        changed += sum(_clean(v) for v in node)
    return changed


def main() -> None:
    for rel in ("players/national.json", "callups/national.json"):
        path = io.MASTER_DIR / rel
        data = io.read_json(path)
        n = _clean(data)
        if n:
            io.write_json(path, data)
        print(rel, n)


if __name__ == "__main__":
    main()
