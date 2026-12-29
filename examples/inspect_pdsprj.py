# -*- coding: utf-8 -*-
"""
检查任意 .pdsprj 工程里的器件、坐标、属性、引脚与网络连通性
运行方式：
    python examples/inspect_pdsprj.py 路径/工程.pdsprj
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from proteus_vsm_kit.config import ensure_mcp_on_path

ensure_mcp_on_path()
from proteus_mcp.engine.component_codec import Circuit

U = 100000


def main():
    if len(sys.argv) < 2:
        print("用法: python examples/inspect_pdsprj.py <文件路径.pdsprj>")
        sys.exit(1)
    p = Path(sys.argv[1]).resolve()
    c = Circuit.open(str(p))
    print(f"=== {p.name} ===")
    print(f"器件: {len(c._parts)} | 导线: {len(c._connections)} | 终端: {len(c.terminals())}")
    print("\n--- 器件清单 ---")
    for part in c._parts:
        ref = part["ref"]
        dev = part["device"]
        val = part.get("value", "")
        px = part.get("x", 0)
        py = part.get("y", 0)
        print(f"  {ref:6s} {dev:18s} val={val:12s} pos=({px/U:6.1f}, {py/U:6.1f})mm")
    nets = [n for n in c.nets() if len(n) > 1]
    print(f"\n--- 多脚网络 ({len(nets)} 个) ---")
    for n in nets[:40]:
        print(" ", sorted(str(x) for x in n))
    if len(nets) > 40:
        print(f"  ... 其余 {len(nets) - 40} 个略")


if __name__ == "__main__":
    main()
