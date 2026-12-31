<div align="center">

# `proteus-vsm-kit`

**可信赖的 AI-Native Proteus 8 VSM 工程工具箱**  
*按需芯片踩坑规则库 · 三态审计与 SDF 验证（`PASS` / `UNVERIFIED` / `FAIL`）· 声明式原生蓝总线建图 · 离线正反例回归测试*

[![CI](https://github.com/Yunmoli1/proteus-vsm-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yunmoli1/proteus-vsm-kit/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-15803D)](LICENSE)
[![Proteus 8.6 Verified](https://img.shields.io/badge/Proteus-8.6%20实机验证-1D4ED8)](tests/fixtures/pass)
[![AI Agent Skill](https://img.shields.io/badge/AI%20Agent-SKILL.md%20就绪-7C3AED)](SKILL.md)

[English](README.md) | **简体中文** · [路线图](docs/ROADMAP.zh-CN.md)

</div>

---

## 为什么做 `proteus-vsm-kit`？

在用 AI Agent 辅助设计、调试 **Labcenter Proteus 8 VSM** 电路时，最容易踩中两类致命问题：
1. **大量未文档化的 VSM 仿真模型坑**：比如 Proteus 8.6 的 `i8086.DLL` 不支持 `.HEX` 且默认 `DBG_MEM_SIZE=0x00000`；`82XX.DLL` 只要向 8255A 控制口写一次 BSR 命令就会永久锁死方式 0 读写；`ULN2003A` 开漏驱动 `7SEG-MPX*-CC` 缺 `RESPACK-8` 上拉排阻会导致全位重影。
2. **比没有工具更危险的“假阴性（报喜不报忧）”**：一旦静态脚本在降级解析、异常跳过、或者读到上一次残留的 `%TEMP%\LISA*.SDF` 时依然输出 `[PASS]`，AI 会立刻被工具误导并在错误方向上越走越远。

`proteus-vsm-kit` 作为上游 [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) 的轻量化上层开源配套包（MIT 协议），将 **4 条工具可信性铁律** 固化为硬契约：

| # | 工具可信性铁律 | 本项目的工程落地 |
|---|---|---|
| **1** | **严格三态输出**（`PASS` / `UNVERIFIED` / `FAIL`） | 凡是降级解析、存在未识别字节段、缺失 `.asm` / `.SDF` / 动态证据或有规则被跳过，**严禁报 `PASS`**。`--strict` 模式下 `FAIL` 返回码 `1`，`UNVERIFIED` 返回码 `2`。 |
| **2** | **三层独立交叉校验** | **Layer 1 静态层**（二进制引脚指针 + 芯片规则 + 布局几何 + `.asm`）+ **Layer 2 真实编译网表层**（强制校验 `.SDF` 时间戳新鲜度与 `*PARTLIST` 归属）+ **Layer 3 动态行为层**（`MCPBRIDGE` 断言 JSON / 连续帧差分）。 |
| **3** | **正例 + 毒样本双向回归测试** | `tests/` 内置纯离线 `pytest` 回归测试，每条规则都配真实正例工程 + 动态注入故障的毒样本（负例）。 |
| **4** | **结构化可复现证据链（`--json` / `--out`）** | 每条告警自动附带机器可读 `rule_meta`（`evidence_level`、`applies_to_versions`、`verified_versions`、`verification_env`），整份报告输出 `provenance`（全部输入与 PNG/BMP 帧 SHA-256、跨机时间无关的 `result_sha256` 与完整凭证一致性校验 `receipt_sha256`）。 |

---

## 双轨架构与三层验证流程

```mermaid
flowchart LR
    U["工程师 / AI Agent<br/>(按需加载 SKILL.md)"] --> Q["按需芯片知识顾问<br/>knowledge/*.json + SAMPLES / HELP"]
    U --> B["声明式 JSON 网表引擎<br/>一键生成原生蓝色 BUS WIRE"]
    B --> E["proteus-mcp 底层引擎 (MIT 上游)<br/>二进制 .pdsprj 读写 + 活窗口 MCP"]
    E --> L1["Layer 1: 静态审计<br/>28 条 .pdsprj + 4 条 .asm 规则"]
    E --> L2["Layer 2: 真实 .SDF 网表<br/>新鲜度 + 归属核对 + 物理总线脚"]
    E --> L3["Layer 3: 动态仿真行为<br/>MCPBRIDGE 探针 / 帧差分"]
    L1 & L2 & L3 --> V{"三态门禁<br/>FAIL > UNVERIFIED > PASS"}
```

---

## 实机展示：代码生成原理图 vs Proteus 8.6 零补线实机仿真

三套完整 8086 系统（纯净脱敏 `.pdsprj` + NASM `.asm`）及 `80C51 + LM016L`、`ATMEGA328P`、`STM32F103R6` 离线正例夹具均已收录在 [`tests/fixtures/pass/`](tests/fixtures/pass/)，**既是开箱即跑的 Showcase Demo，也是端到端回归测试正例夹具**。

> **诚实说明**：左侧矢量图由 [`examples/render_preview_svg.py`](examples/render_preview_svg.py) 直接读取 `.pdsprj` 二进制坐标程序化渲染；右侧 PNG/GIF 均为 **Proteus 8.6 Professional 按 F12 实机运行的真实抓帧**（代码建图后零手工补线，仅裁剪保留纯净原理图画布）。

### 1. 双蓝总线 8086 交通信号灯（`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX2-CC`）
- 工程文件：[`Traffic_CLEAN.pdsprj`](tests/fixtures/pass/Traffic_CLEAN.pdsprj) · [`traffic.asm`](tests/fixtures/pass/traffic.asm) · [高清静态实机截图](docs/assets/traffic_live.png)
- 亮点：纯代码零手工补线生成**双路原生蓝色总线**（`8086.AD[0..15]` + `8259.D[0..7]`）、12 颗红黄绿灯、带 `RESPACK-8` 上拉的两位动态倒计时数码管与 3 枚模式按键，**28/28 静态 `.pdsprj` 规则 `PASS`（0 错误 0 警告）**、**4/4 `.asm` 规则 `PASS`**。

| 代码出图矢量拓扑（`traffic_preview.svg`） | Proteus 8.6 实机仿真动图（绿 → 黄 `02 → 01` → 红绿切换 `30 → 29 → 28`） |
| :---: | :---: |
| ![8086 交通信号灯原理图矢量预览](docs/assets/traffic_preview.svg) | ![8086 交通信号灯 Proteus 8.6 实机运行动图](docs/assets/traffic_live.gif) |

### 2. 单蓝总线 8086 七音阶电子琴（`8086 + 8255A + 8253A + 7SEG + SOUNDER`）
- 工程文件：[`Organ_CLEAN.pdsprj`](tests/fixtures/pass/Organ_CLEAN.pdsprj) · [`organ.asm`](tests/fixtures/pass/organ.asm)
- 亮点：原生蓝色 `BUS WIRE`、8 键琴键与演示键、`8253A` 方式 3 方波驱动 `SOUNDER` 发声、数码管显示当前音符，**28/28 静态 `.pdsprj` 规则 `PASS`（0 错误）**、**4/4 `.asm` 规则 `PASS`**。

| 代码出图矢量拓扑（`organ_preview.svg`） | Proteus 8.6 实机运行截图（绿数码管就绪 `0` + 实时逻辑探点） |
| :---: | :---: |
| ![8086 七音阶电子琴原理图矢量预览](docs/assets/organ_preview.svg) | ![8086 七音阶电子琴 Proteus 8.6 实机运行截图](docs/assets/organ_live.png) |

### 3. 8086 六位动态扫描电子钟（`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX6-CC`）
- 工程文件：[`Clock_CLEAN.pdsprj`](tests/fixtures/pass/Clock_CLEAN.pdsprj) · [`clock.asm`](tests/fixtures/pass/clock.asm)
- 亮点：展示 **铁律 1 实战价值** 的真实 GUI 存档样本——该文件保留了早期手工画总线遗留的 2 个 25 字节 `0x01` 孤立节点，审计器**拒绝伪报 `PASS`**，诚实输出 `static_pdsprj: UNVERIFIED` 与精确字节偏移，同时照常跑完其余 27 条规则（正确合并大小写 `C1..C6`/`c1..c6` 网络不误报，并如实揪出 `K1 STATE=1` 锁死警告）。

![8086 数字电子钟原理图矢量预览](docs/assets/clock_preview.svg)

---

## 已内置自动拦截的 Proteus 8 VSM 常见坑（9 张芯片卡片 · 28 + 4 条静态规则）

> *验证边界说明*：Intel 8086、8255A、8253A、8259 与 `ULN2003A + 7SEG-MPX` 规则均已在 Proteus 8.6 实机 F12 仿真中完整验证；`8051`、`AVR`、`STM32` 与 `LCD1602` 规则基于 Proteus 8.6 官方器件库引脚/默认属性核对，并配备离线正反例回归测试夹具。

| 规则 ID | 适用对象 | 级别 | 拦截问题 |
|---|---|---|---|
| `8086-no-hex` / `8086-dbg-mem` / `8086-load-seg` | `8086` (`i8086.DLL`) | `ERROR` | 拦截 `.hex`、默认 `DBG_MEM_SIZE=0x00000` 及含 8259 时 `LOAD_SEG=0x0000` 覆盖中断向量表 |
| `8086-wrong-org` / `8086-strict-isa` | `.asm` | `ERROR` | 拦截 `ORG 0x0100` 及真 8086 非法的 80186 `shr reg, imm>1` 指令 |
| `8255-bsr-lockup-bug` | `8255A` (`82XX.DLL`) | `ERROR` | 拦截向控制口写 BSR（`D7=0`）导致 Proteus 8.6 永久锁死方式 0 读写的模型 Bug |
| `uln2003-open-collector-ghosting` | `ULN2003A + 7SEG-MPX*-CC` | `ERROR` | 拦截开漏位选缺 `RESPACK-8` 上拉排阻导致的数码管全位重影 |
| `8259-sp-en-vcc` / `8259-trace-lag` | `8259` | `ERROR` / `WARN` | 拦截单片 `SP#/EN#` 接地及 `TRACE=3` 高频刷屏卡顿 |
| `8051-ea-vpp-gnd` / `8051-reset-stuck-high` / `8051-p0-open-drain` | `8051` (`MCS8051.DLL`) | `ERROR` / `WARN` | 拦截无外扩 ROM 时 `$EA$` 接地死机、高有效 `RST` 短接电源、开漏 `P0` 口缺上拉排阻 |
| `avr-clkdiv8-active` / `avr-wdton-active` / `avr-reset-stuck-low` | `AVR` (`AVR2.DLL`) | `WARN` / `ERROR` | 拦截库默认 `CLKDIV8=0`（悄悄 8 分频致延时慢 8 倍/串口乱码）、`WDTON=0` 与 `RESET` 接地锁死 |
| `stm32-no-raw-bin` / `stm32-boot0-high` / `stm32-nrst-stuck-low` | `STM32` (`CM3_STM32*.MDF`) | `ERROR` | 拦截缺 `0x08000000` 基址的裸 `.bin`、`BOOT0` 接高电平进 Bootloader、`NRST` 短接 GND |
| `lcd1602-rw-floating` / `lcd1602-control-unconnected` / `lcd1602-data-bus-invalid` / `lcd1602-vee-shorted-vdd` | `LCD1602` (`LCDALPHA.DLL`) | `ERROR` / `WARN` | 拦截 `RW` 悬空、`RS`/`E` 断线、4 位模式误接 `D0~D3` 缺 `D4~D7`、`VEE` 接 VDD 及 `busy` 忙日志警告（通过 `--sim-log`） |
| `unconnected-bus-pin` / `floating-terminal` | 二进制 DSN | `ERROR` | 直接校验底层引脚 `wire_offset == 0` 与悬空孤立终端 `wire == 0` |
| `layout-*`（4 条） | 原理图几何 | `WARN` | 检测 A4 蓝框越界、导线/总线穿异器件终端、标签叠字、终端符号碰撞 |
| `sdf-freshness` / `sdf-project-match` / `sdf-*` | 真实 `.SDF` | `UNVERIFIED` / `ERROR` | 拦截过期缓存 SDF 与跨工程错配，并交叉校验 8086/AVR/STM32 真实编译网表 |

---

## 安装与快速上手

### 1. 标准包安装与环境体检（`src/` 布局，内置全部静态资源）

`proteus-vsm-kit` 采用标准 `src/proteus_vsm_kit/` 命名空间包结构（绝不污染 `site-packages` 顶层的 `cli` / `config` 模块名），非可编辑安装 `pip install .` 会自动把 `knowledge/*.json`、`templates/base_8086_template.pdsprj` 与 `gui_automation/*.ps1` 一并打进 wheel：

```powershell
# 正式安装（开发期可用 pip install -e .）
pip install .

# 一键体检包内资源、proteus-mcp 8.6/蓝总线补丁状态与本机 Proteus 路径
proteus-vsm doctor --json

# 在任意目录直接调用全局命令验证
proteus-vsm quirks --json 8086 8255A
# 或使用模块方式运行：
python -m proteus_vsm_kit quirks 8086 8255A
```

> **依赖与能力兼容矩阵**（运行 `proteus-vsm doctor --json` 会实时输出本机 `capabilities` 矩阵与一键 `remediation` 修复指令）：
>
> | 部署档位 | 适用系统 | `quirks` / `.asm` 审计 / 独立 `.SDF` / 动态验证（日志、波形、帧差） | 二进制 `.pdsprj` 审计 (8.13+) | 8.6 (`FILEVER 814`) 审计与原生蓝总线 (`build --donor-project`) | 本机 `SAMPLES` / `HELP` / 库导入 / `run-f12` |
> |---|---|---:|---:|---:|---:|
> | **纯 Python（`pip install .`）** | Linux / macOS / Windows | ✅ | — | — | — |
> | **+ 官方 `proteus-mcp>=0.2.0`** | Windows | ✅ | ✅ | — | 可选（配 `PROTEUS_HOME`） |
> | **+ 8.6 补丁 Fork（`Yunmoli1/proteus-mcp@feat/proteus-8.6-bus-wire`）** | Windows | ✅ | ✅ | ✅ | 可选（配 `PROTEUS_HOME`） |
> | **+ 本机 Proteus 8 Professional（`PROTEUS_HOME`）** | Windows | ✅ | ✅ | ✅ | ✅ |
>
> **安装 8.6 补丁 Fork**（上游 [issue #2](https://github.com/mahmoud-elghamry/proteus-mcp/issues/2) / PR #3 & #4 合入前，Windows 推荐）：
> ```powershell
> # 方式 A：安装带 8.6 兼容与原生蓝总线补丁的公开 fork 分支
> pip install --no-deps "git+https://github.com/Yunmoli1/proteus-mcp.git@feat/proteus-8.6-bus-wire"
>
> # 方式 B：本地源码开发时直接指定路径
> set PROTEUS_MCP_SRC=E:\path\to\proteus-mcp\src
> ```

### 2. 运行离线回归测试

```powershell
# 跨平台纯 Python 与 wheel 资源打包测试（Ubuntu / Windows 通用）
python -m pytest -m "not needs_engine" -v

# 全量正反例回归测试（Windows + patched proteus-mcp）
python -m pytest -v
```

### 3. 三态静态审计（`.pdsprj` + `.asm`）

```powershell
# 人类可读报告
proteus-vsm lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm

# AI Agent 结构化 JSON + 严格退出码（0=静态 PASS, 1=FAIL, 2=静态 UNVERIFIED）
proteus-vsm lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm --json --strict
```

### 4. 声明式 JSON 网表一键生成原生蓝总线工程

```powershell
# 本机装有 Proteus 8 时直接从 LIBRARY/*.LIB 导入器件
proteus-vsm build examples/netlist_demo.json

# 纯离线环境（如 CI）通过 --donor-project 复用已有工程内嵌器件
proteus-vsm build examples/netlist_demo.json out.pdsprj --donor-project tests/fixtures/pass/Traffic_CLEAN.pdsprj --json
```

### 5. 三层独立交叉校验、可复现验证凭证与电路上下文快照（静态 + 真实 `.SDF` + 日志/波形/动态）

```powershell
# 仅当三层全部 0 错误且 0 跳过时，总状态才会返回 PASS
# （仅提供无报错 --sim-log 只会标为 execution_log_clean=true 且保持 UNVERIFIED，须配合断言/帧差/波形行为证据）；
# --out 可归档包含全输入 SHA-256、时间无关 result_sha256、完整凭证一致性校验 receipt_sha256 与 rule_meta 的可复现 JSON 凭证
proteus-vsm verify project.pdsprj --asm firmware.asm --sdf path/to/LISA.SDF --dynamic assertions.json --sim-log sim.log --waveform-csv wave.csv --out verification_receipt.json --json --strict

# 导出精简结构化电路上下文快照（器件、合并网表、总线状态、审计结论与按需芯片坑），直接喂给任意 LLM / Agent
proteus-vsm context project.pdsprj --asm firmware.asm --sdf path/to/LISA.SDF --out context_snapshot.json --json

# 单独校验 SDF（强烈建议带 --project 校验新鲜度与器件清单归属）
proteus-vsm sdf path/to/LISA.SDF --project project.pdsprj --out sdf_receipt.json --json --strict

# 对当前打开的 Proteus 窗口按 F12 抓帧并仅接受触发后新生成的 SDF
proteus-vsm run-f12 3000 --project project.pdsprj --asm firmware.asm --out live_receipt.json
```

### 6. 本机官方例程与帮助文档按需检索（可扩展至 8051 / STM32 / AVR）

```powershell
proteus-vsm samples 7SEG-MPX
proteus-vsm help 8086
```

---

## AI Agent 接入指南

直接将 [`SKILL.md`](SKILL.md) 加载给 Claude Code / Cursor / Codex / Antigravity / Gemini CLI，即可让 Agent 自动按需查规则、走原生蓝总线建图，并严格遵守 `PASS / UNVERIFIED / FAIL` 三态汇报规范。

---

## 与 Proteus 9 官方 AI（EDAi / ProPilot / ProTutor）的定位对比

Labcenter 官方从 **Proteus 9（9.1 / 9.2）** 起引入了内置 AI 平台 **EDAi / ProPilot / ProTutor**。我们明确将 `proteus-vsm-kit` 定位为**互补的确定性工程护栏**而非替代品：

- **确定性验证门禁 vs. IDE 对话助手**：ProPilot 是商业 Proteus 9 GUI 内的交互式侧边栏助手；`proteus-vsm-kit` 则是无头、可 CI 的**确定性静态审计器 + 防脏缓存 `.SDF` 校验器 + 仿真日志/波形断言工具**（更接近 EDA 界的 `eslint` + `pytest`）。大模型越强，越需要 `PASS / UNVERIFIED / FAIL` 三态门禁兜底防幻觉与假阴性。
- **海量 Proteus 8 存量用户 & 外部 Coding Agent 生态**：大量高校教学机房与开发者仍在 **Proteus 8（8.6 / 8.13 / 8.16）** 与外部 Coding Agent（Claude Code / Cursor / Codex / Antigravity）中协同维护 Git、汇编/C 固件、测试脚本与原理图。`proteus-vsm context` 将类似 EDAi 的电路上下文以模型无关 JSON 开放给任意外部 Agent，`proteus-vsm build` 则提供可版本管理的 **Schematic-as-Code（电路即代码）**。
- **实机验证的 VSM 仿真器踩坑规则库**：把实机仿真验证确认的 VSM 模型坑（如 Proteus 8.6 `82XX.DLL` 的 8255A BSR 永久锁死 Bug、`ULN2003A + LEDMPX.DLL` 高阻鬼影）沉淀成附带正反例毒样本回归测试的可执行规则。

---

## 致谢与开源合规声明

- 本项目采用 **MIT License** 开源（[LICENSE](LICENSE)）。
- 底层二进制 `.pdsprj` 引擎致谢 [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp)（MIT）与 [`kudoumakoto6523-design/Proteus_automatic_package`](https://github.com/kudoumakoto6523-design/Proteus_automatic_package)（MIT），完整声明见 [NOTICE.md](NOTICE.md)。
- 本仓库**不包含任何** Proteus 商业软件本体文件（`*.DLL`、`*.LIB`、`*.MDF`、`*.CHM`、`*.EXE`、`vsm.hpp`）及含本机路径/用户名的 `*.workspace`、`*.pdsbak`；面向合法安装的 Proteus 8 学习与自动化辅助用途。
