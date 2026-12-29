# -*- coding: utf-8 -*-
"""
Proteus 代码控制工具箱 —— 自动环境探测与路径配置
导入本模块并调用 setup_env() 后，即可直接 `from proteus_mcp.engine.component_codec import Circuit`。

支持自定义安装路径：
  方式 1：设置环境变量 PROTEUS_HOME（以及可选 PROTEUS_DATA）
  方式 2：修改下方 CANDIDATE_PROTEUS_DIRS 列表，把你电脑的 Proteus 8 安装目录放最前面
"""
import os
import sys
from pathlib import Path

TOOLBOX_ROOT = Path(__file__).resolve().parent
BASE_TEMPLATE = TOOLBOX_ROOT / "templates" / "base_8086_template.pdsprj"

# 按优先级自动寻找 proteus-mcp 引擎源码（支持独立双仓库布局或单目录便携布局）
CANDIDATE_MCP_SRCS = [
    TOOLBOX_ROOT / "proteus-mcp" / "src",
    TOOLBOX_ROOT.parent / "proteus-mcp" / "src",
    TOOLBOX_ROOT.parent / "proteus-mcp-8.6-patched" / "src",
]
MCP_SRC = next((p for p in CANDIDATE_MCP_SRCS if p.exists()), CANDIDATE_MCP_SRCS[0])

# 常见 Proteus 8 安装路径（按顺序自动探测，找到含 LIBRARY 目录的即采用）
CANDIDATE_PROTEUS_DIRS = [
    r"C:\Program Files (x86)\Labcenter Electronics\Proteus 8 Professional",
    r"C:\Program Files\Labcenter Electronics\Proteus 8 Professional",
    r"D:\Proteus\Proteus 8 Professional",
    r"D:\Program Files (x86)\Labcenter Electronics\Proteus 8 Professional",
    r"E:\Proteus\Proteus 8 Professional",
    r"C:\ProgramData\Labcenter Electronics\Proteus 8 Professional",
]


def detect_proteus_home() -> Path:
    env_home = os.environ.get("PROTEUS_HOME")
    if env_home and Path(env_home).exists():
        return Path(env_home)
    for cand in CANDIDATE_PROTEUS_DIRS:
        p = Path(cand)
        if p.exists() and ((p / "LIBRARY").exists() or (p / "DATA" / "LIBRARY").exists()):
            return p
    raise FileNotFoundError(
        "未自动找到 Proteus 8 安装目录！\n"
        "请先设置环境变量 PROTEUS_HOME（例如：set PROTEUS_HOME=D:\\Proteus 8 Professional），\n"
        "或直接编辑 config.py 中的 CANDIDATE_PROTEUS_DIRS。"
    )


def detect_proteus_data(home: Path) -> Path:
    env_data = os.environ.get("PROTEUS_DATA")
    if env_data and Path(env_data).exists():
        return Path(env_data)
    # 绿色版/部分安装包直接把 LIBRARY 放在安装根目录，标准安装版可能在 DATA 子目录或 ProgramData 下
    if (home / "LIBRARY").exists():
        return home
    if (home / "DATA" / "LIBRARY").exists():
        return home / "DATA"
    prog_data = Path(r"C:\ProgramData\Labcenter Electronics\Proteus 8 Professional")
    if (prog_data / "LIBRARY").exists():
        return prog_data
    return home


def ensure_mcp_on_path() -> Path:
    """仅把 proteus-mcp/src 加入 sys.path（纯离线操作，不要求本机安装 Proteus）。"""
    if MCP_SRC.exists():
        src_str = str(MCP_SRC)
        if src_str not in sys.path:
            sys.path.insert(0, src_str)
    return MCP_SRC


def detect_proteus_home_optional() -> Path | None:
    """尝试探测本机 Proteus 8 安装目录，找不到时返回 None 而不抛异常。"""
    try:
        return detect_proteus_home()
    except FileNotFoundError:
        return None


def detect_proteus_help_dir(home: Path | None = None, data: Path | None = None) -> Path | None:
    """定位本机 Proteus HELP/ 目录（含芯片 *.chm 帮助文档），找不到时返回 None。"""
    if home is None:
        home = detect_proteus_home_optional()
    if home is None:
        return None
    if data is None:
        data = detect_proteus_data(home)
    for cand in (home / "HELP", data / "HELP", home / "DATA" / "HELP"):
        if cand.is_dir():
            return cand
    return None


def setup_env(*, require_proteus: bool = True) -> tuple[Path | None, Path | None]:
    """配置 proteus-mcp 路径，并按需探测 PROTEUS_HOME / PROTEUS_DATA。

    - require_proteus=True（默认）：未找到本机 Proteus 时抛出 FileNotFoundError（适用于导入库器件/检索 SAMPLES）。
    - require_proteus=False：纯离线模式（适用于解析 .pdsprj / 静态审计 / CI 测试），找不到本机 Proteus 时返回 (None, None)。
    """
    ensure_mcp_on_path()
    if require_proteus:
        home = detect_proteus_home()
    else:
        home = detect_proteus_home_optional()
        if home is None:
            return None, None
    data = detect_proteus_data(home)
    os.environ["PROTEUS_HOME"] = str(home)
    os.environ["PROTEUS_DATA"] = str(data)
    return home, data
