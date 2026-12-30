# -*- coding: utf-8 -*-
"""
proteus-vsm 统一命令行总入口

子命令：
  proteus-vsm doctor  ...   # 环境与补丁能力三态体检
  proteus-vsm context ...   # 导出供 LLM/Agent 消费的结构化电路上下文快照
  proteus-vsm quirks  ...   # 按需查询芯片 VSM 踩坑规则卡片
  proteus-vsm lint    ...   # 三态静态审计 .pdsprj 与可选 .asm
  proteus-vsm samples ...   # 检索本机 Proteus 官方 SAMPLES
  proteus-vsm help    ...   # 检索本机 Proteus HELP/*.chm
  proteus-vsm sdf     ...   # 三态诊断 Proteus 真实编译网表 .SDF
  proteus-vsm verify  ...   # 三层独立交叉校验 (Static + SDF + Dynamic)
  proteus-vsm run-f12 ...   # 触发 F12 抓帧并验证新生成的 SDF
  proteus-vsm build   ...   # 声明式 JSON 网表 -> 原生蓝总线 .pdsprj + 三态审计
"""
from __future__ import annotations

import sys

from proteus_vsm_kit import context_export, netlist_builder, sim_inspector, vsm_advisor

HELP_TEXT = __doc__.strip()


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(HELP_TEXT)
        return 0
    cmd, rest = args[0].lower(), args[1:]
    if cmd == "doctor":
        return context_export.main_doctor(rest)
    if cmd == "context":
        return context_export.main_context(rest)
    if cmd in ("quirks", "lint", "samples", "help"):
        return vsm_advisor.main([cmd, *rest])
    if cmd in ("sdf", "verify", "run-f12"):
        return sim_inspector.main([cmd, *rest])
    if cmd == "build":
        return netlist_builder.main(rest)
    print(f"未知子命令: {cmd}\n\n{HELP_TEXT}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
