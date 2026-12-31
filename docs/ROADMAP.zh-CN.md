# Proteus AI / 可编程 VSM 路线图

[English](ROADMAP.md) | **简体中文**

本文档记录项目的双轨开源架构（**A 线上游引擎 PR 与 Fork** + **B 线 `proteus-vsm-kit` 上层工具包**）、开源合规边界、4 条工具可信性铁律与分阶段里程碑。

---

## 1. 双轨边界与开源合规

| 轨道 | 覆盖范围 | 核心交付物 | 与上游关系 |
|---|---|---|---|
| **A 线（上游底层引擎）** | `.pdsprj` 二进制编解码与 Proteus 8.6 兼容 | 1. Proteus 8.6 支持（`FILEVER 814` / CDB v5 / `$MKRBUSNODE` / 根目录 `LIBRARY/` 探测）<br>2. 原生蓝色 `BUS WIRE` + `0x01` 分叉编解码与 `Circuit.add_bus_taps()`<br>3. 10 项纯内存字节流离线单元测试 | 已向 `mahmoud-elghamry/proteus-mcp`（MIT）提交 Issue #2、PR #3 与 PR #4；合入前维护公开分支 `Yunmoli1/proteus-mcp@feat/proteus-8.6-bus-wire` |
| **B 线（`proteus-vsm-kit`）** | 上层 VSM 规则、三态验证与声明式建图 | 1. 按需芯片踩坑规则卡片（`knowledge/*.json`，共 9 张）<br>2. 三态静态 + `.SDF` + 动态仿真验证门禁（`PASS` / `UNVERIFIED` / `FAIL`）<br>3. 声明式 JSON 原生蓝总线建图引擎<br>4. 参考 EDAi 思路的 `doctor` / `context`、本机 `SAMPLES/` 与 `HELP/*.chm` 检索、AI Agent `SKILL.md` | 独立 MIT 开源包，依赖 `proteus-mcp` 底层引擎并完整保留上游 MIT 署名 |

### 合规红线
1. 完整保留上游 `mahmoud-elghamry/proteus-mcp` 与 `kudoumakoto6523-design/Proteus_automatic_package` 的 MIT `LICENSE` 与 `NOTICE.md` 署名。
2. **绝不提交**任何 Proteus 商业软件本体文件（`*.DLL`、`*.LIB`、`*.MDF`、`*.CHM`、`*.EXE`、`vsm.hpp`）及含本机环境的 `*.workspace` / `*.pdsbak` 文件。
3. 公开提交保持 0 本机用户名、0 绝对盘符隐私路径、0 个人课程文档残留。

---

## 2. 四条工具可信性铁律

1. **严格三态输出（`PASS` / `UNVERIFIED` / `FAIL`）**：凡是降级解析、存在未识别字节段、缺失 `.asm`/`.SDF`/动态证据、空日志或有规则被跳过，严禁输出 `PASS`。
2. **三层独立交叉校验**：静态二进制指针、几何与汇编层（Layer 1）+ 强制校验时间戳新鲜度与 `*PARTLIST` 归属的真实 `.SDF` 网表层（Layer 2）+ 断言 JSON / 连续帧差分 / 仿真日志 / 波形 CSV 动态行为层（Layer 3）。
3. **正例 + 毒样本双向回归测试**：每一条规则都在 `pytest` 中配备正例工程与动态注入故障的毒样本（负例）。
4. **结构化证据链（`--json`）**：所有核心命令输出可机器复核的 `evidence`、`checked_rules`、`skipped_rules` 与逐层状态，拒绝黑盒结论。

---

## 3. 分阶段里程碑

- **Phase 1（已完成 — v0.2.0 核心骨架与 CI）**：
  - 标准 `src/proteus_vsm_kit/` wheel 打包结构，内置 `knowledge/`、`templates/` 与 `gui_automation/` 静态资源；
  - 三态静态审计、防脏缓存 `.SDF` 校验、Layer 3 动态检查（`--dynamic` / `--frames-dir` / `--sim-log` / `--waveform-csv`）、统一三层 `verify` 门禁、`doctor` 与 `context`；
  - 原生蓝总线声明式 `netlist_builder` 与纯离线 `--donor-project` 构建；
  - GitHub Actions 双平台矩阵 CI（`ubuntu-latest` + `windows-latest`，Python 3.11 / 3.12）、中英双语文档与 `SKILL.md`。
- **Phase 2（已完成 — A 线 Fork/PR、实机视觉验证与多芯片生态）**：
  - 公开 A 线 Fork `Yunmoli1/proteus-mcp` 并向上游提交 PR #3（Proteus 8.6 兼容）与 PR #4（原生 `BUS WIRE` + `add_bus_taps`），已接入 `windows-latest` 全量引擎 CI；
  - 在 Proteus 8.6 Professional 实机 F12 抓取并嵌入 `traffic_live.gif`、`traffic_live.png`、`organ_live.png`，与矢量拓扑图形成双栏对照展示；
  - 扩展至 **9 张**带机器可读兼容边界元数据（`evidence_level` / `applies_to_versions`）的芯片卡片（`8086`、`8255A`、`8253A`、`8259`、`7SEG-MPX`、`8051`、`AVR`、`STM32`、`LCD1602`）、**28 条 `.pdsprj` + 4 条 `.asm`** 静态规则、**8 条**核心 `.SDF` 规则、带全输入 SHA-256 与 `result_sha256`/`receipt_sha256` 完整凭证一致性校验的可复现报告（`--out`）、`doctor` 能力矩阵与修复提示、**6 套**离线正例夹具与 **65 项**离线 `pytest` 回归测试。
- **Phase 3（规划中）**：
  - 待上游 `proteus-mcp` 合入 PR #3 / PR #4 后，将 `PROTEUS_MCP_SPEC` 与安装文档一键切回官方主包；
  - 打造完整闭环 Agent 示例：自然语言需求 → 声明式蓝总线原理图 → 静态 + `.SDF` + `MCPBRIDGE` 探针交叉校验 → 自动定位自修复；
  - 补充 `8051 + LCD1602`、`ATmega328P`、`STM32F103` 的可运行实机固件 Demo 包与实机仿真截图，并视社区需求发布至 PyPI。
