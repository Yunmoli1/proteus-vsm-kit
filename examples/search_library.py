# -*- coding: utf-8 -*-
"""
按关键字搜索本机 Proteus LIBRARY/*.LIB 里的可用器件名与所属库
运行方式：
    python examples/search_library.py 8255 RESPACK 7SEG
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from proteus_vsm_kit.config import setup_env

home, data = setup_env()
from proteus_mcp.engine.device_library import Library


def main():
    kws = sys.argv[1:] or ["8086", "8255A", "8253A", "8259", "RESPACK-8", "7SEG-MPX6-CC"]
    lib = Library()
    print(f"Proteus Library Root: {data}")
    for kw in kws:
        hits = lib.search(kw, 15)
        print(f"\n[{kw}] 找到 {len(hits)} 条:")
        for h in hits[:12]:
            print(f"  {h['name']:24s}  lib={h.get('library', '?')}")


if __name__ == "__main__":
    main()
