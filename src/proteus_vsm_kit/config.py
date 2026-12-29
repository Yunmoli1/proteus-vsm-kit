# -*- coding: utf-8 -*-
"""
proteus-vsm-kit 自动环境探测、包内静态资源路径与底层 proteus-mcp 引擎发现

资源路径均基于 PACKAGE_ROOT (`src/proteus_vsm_kit/` 或安装后的 `site-packages/proteus_vsm_kit/`)，
确保无论可编辑安装 (`pip install -e .`) 还是正式 wheel 安装 (`pip install .`) 均可开箱读取：
  - `knowledge/*.json`
  - `templates/base_8086_template.pdsprj`
  - `gui_automation/*.ps1`

支持自定义环境变量覆盖：
  - `PROTEUS_HOME` / `PROTEUS_DATA`：本机 Proteus 8 安装与数据目录
  - `PROTEUS_MCP_SRC`：自定义本地 `proteus-mcp/src` 路径（未通过 pip 安装时使用）
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
KNOWLEDGE_DIR = PACKAGE_ROOT / "knowledge"
TEMPLATES_DIR = PACKAGE_ROOT / "templates"
BASE_TEMPLATE = TEMPLATES_DIR / "base_8086_template.pdsprj"
GUI_AUTOMATION_DIR = PACKAGE_ROOT / "gui_automation"

# 兼容别名与源码仓库根路径（仅在源码检出布局下有效）
TOOLBOX_ROOT = PACKAGE_ROOT
REPO_ROOT = PACKAGE_ROOT.parent.parent if PACKAGE_ROOT.parent.name == "src" else PACKAGE_ROOT


def _candidate_mcp_srcs() -> list[Path]:
    cands: list[Path] = []
    env_src = os.environ.get("PROTEUS_MCP_SRC")
    if env_src:
        cands.append(Path(env_src))
    cands.extend([
        REPO_ROOT / "proteus-mcp" / "src",
        REPO_ROOT.parent / "proteus-mcp" / "src",
        REPO_ROOT.parent / "proteus-mcp-8.6-patched" / "src",
    ])
    return cands


MCP_SRC = next((p for p in _candidate_mcp_srcs() if p.exists()), _candidate_mcp_srcs()[-1])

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
    if (home / "LIBRARY").exists():
        return home
    if (home / "DATA" / "LIBRARY").exists():
        return home / "DATA"
    prog_data = Path(r"C:\ProgramData\Labcenter Electronics\Proteus 8 Professional")
    if (prog_data / "LIBRARY").exists():
        return prog_data
    return home


def ensure_mcp_on_path() -> Path | None:
    """确保可导入 proteus_mcp（优先已通过 pip 安装的包，其次探测同级源码目录）。"""
    if importlib.util.find_spec("proteus_mcp") is not None:
        return None
    for cand in _candidate_mcp_srcs():
        if cand.exists():
            src_str = str(cand)
            if src_str not in sys.path:
                sys.path.insert(0, src_str)
            return cand
    return None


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
