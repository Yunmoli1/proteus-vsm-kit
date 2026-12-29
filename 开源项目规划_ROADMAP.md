# Proteus AI / 代码化仿真开源项目规划（Roadmap）

> 本文件用于在新对话中快速恢复上下文，记录 **A 线（回馈上游 PR）** 与 **B 线（独立上层开源项目）** 的双线架构、合规边界、技术要点与阶段计划。

---

## 一、背景与上游边界（避免重复造轮子）

### 1. 上游依赖与协议
- **上游仓库**：`mahmoud-elghamry/proteus-mcp`（v0.2.0，MIT License，54 个 MCP 工具，已实现 Proteus 8.13/8.16 的离线建图、活窗口挂载、`compile_netlist`、`run_erc`、`export_image`、`sim_log`、`MCPBRIDGE.DLL` 探针与测试台、`import_kicad`、AVR 固件编译等）。
- **底层来源**：`proteus-mcp/src/proteus_mcp/engine/` 源自 `kudoumakoto6523-design/Proteus_automatic_package`（MIT License），均已规范写入 `NOTICE.md`。
- **合规红线**：
  1. 完整保留上游 MIT `LICENSE` 与 `NOTICE.md` 致谢声明；
  2. **绝不**提交任何 Proteus 商业软件本体文件（`LIBRARY/*.LIB`、`MODELS/*.DLL`、`HELP/*.chm`、注册机/破解文件或 VSM SDK `vsm.hpp`）；
  3. 保持 0 本机用户名/个人路径、0 院校原件隐私信息；
  4. 明确声明面向合法安装的 Proteus 8（8.6 实测）的学习与自动化辅助工具。

### 2. 明确分工：A / B 双线并行

| 路线 | 定位 | 核心产出 | 与上游的关系 |
|---|---|---|---|
| **A 线（上游 PR）** | 回馈底层引擎与版本兼容 | 1. Proteus 8.6（FILEVER 814 / CDB v5）5 处兼容补丁<br>2. `BUS WIRE + Bus Junction` 多比特总线二进制编码（如 `AD[0..15]`）<br>3. 8.6 活窗口菜单/网表适配测试 | Fork `mahmoud-elghamry/proteus-mcp`，开特性分支提 PR，不另起炉灶维护重复底层 |
| **B 线（独立上层仓库）** | `pip` 依赖 `proteus-mcp` 的上层生态（暂定名 `proteus-vsm-copilot` / `proteus-eda-kit`） | 1. **按需加载的 VSM 芯片踩坑知识库（`knowledge/*.yaml`）+ 静态 Linter**<br>2. **本机 `HELP/*.chm` & `SAMPLES/` 按需检索器**<br>3. **声明式网表 → 洁净美观原理图 DSL（自动防碰撞/防叠字/蓝框约束/ERC）**<br>4. **8086 / 8051 仿真工具链与可运行教学 Demo 库** | 上游几乎空白的差异化能力；PR 合入前先 pin 自己的 fork 分支，合入后 1 行切回官方包 |

---

## 二、已掌握的核心技术资产（新对话可直接复用）

### 1. A 线：Proteus 8.6（FILEVER 814 / CDB v5）5 处兼容补丁
位于 `Proteus代码控制工具箱/proteus-mcp/src/proteus_mcp/engine/`：
1. `component_codec.py` `Circuit.__init__`：FILEVER 白名单加入 `814`；
2. `proteus_project.py` `Project._parse`：CDB 头版本接受 v3 / v5 / v7（第 8 字节固定 `1`）；
3. `proteus_project.py` `_cdb_entity_table_offset`：改判 `data[4:21] == pack('<3I', 1, 1, 0) + b'\x04ROOT'`；
4. `component_codec.py` `_entities` 尾部：兼容 v5 的 12 字节 `[1, 1, 1]` bridge；
5. `pin_geometry.py` `_glyph_tip`：同时接受 `$MKRNODE` 与 8.6 的 `$MKRBUSNODE`。

### 2. A 线已攻克里程碑：原生蓝色总线（`BUS WIRE` + `Junction`）编解码
- **已完成逆向与落地**：通过逐字节解剖 `电子钟/Clock_CLEAN.pdsprj` 的 `ROOT.DSN`，已确认 Proteus 8.6 的蓝色总线与普通导线完全同构（包头 `01 21 ... BUS WIRE\0` + 25 字节 `0x01` 分叉节点），并在本地 `wire_codec.py` / `net_objects.py` / `component_codec.py` 落地了 `Circuit.add_bus_taps(...)` 读写编解码。
- **实机验证**：电子琴（单蓝总线）与交通信号灯（双蓝总线）均已实现 100% 零手工补线、Proteus 8.6 开箱即跑并通过自动化交互验收。后续可直接整理为上游 PR #2。

### 3. B 线：首批已实测验证的 Proteus 8.6 VSM 芯片规则（`knowledge/` 种子数据）
以下 7 条均在 Proteus 8.6 实测并反汇编 DLL 验证：
1. **`8086` (`i8086.DLL`) 程序格式与入口**：仅支持 `.COM` / `.BIN` / `.EXE`（**不支持 `.HEX`**）；加载 `.COM` 时从 `CS = LOAD_SEG + 0x10, IP = 0x0000` 启动，NASM 必须用 `CPU 8086` + `ORG 0x0000`（防止误用 186 指令如 `shr al, 4`，其在真 8086 上映射为 `RET imm16` 破坏堆栈）。
2. **`8086` 内部内存与复位**：`DBG_MEM_SIZE` 默认 `0x00000` 必须手动改为 `0x10000`；Cheat 模式下 `RESET` 切勿接上电高电平复位电容 `C1`（会导致 `t=0` 复位跳至 `FFFF:0000`），仅保留 `4.7k` 下拉电阻到 GND。
3. **`8086` 内部内存模式 `/CS` 悬停现象**：CPU 从内部内存取指不走外部总线，`M/IO#` 在连续 I/O 访问间保持为 `0`，导致 74LS138 选中的外设 `/CS` 持续为低；建议在每次访问 8255A 后执行一次哑读 `IN AL, 0000H`（`A7=0`）拉高所有 `/CS`。
4. **`8255A` (`82XX.DLL`) BSR 模式锁死 Bug**：向控制口写入任意最高位为 `0` 的 BSR 位操作命令（如 `08H`/`09H`）会置位内部 `bsr_mode = 1`，并在 `simulate()` 中**永久屏蔽后续所有方式 0 的 PA/PB/PC 读写**。绕过方案：若 PC 高 4 位为输出、低 4 位为输入，直接写 `PC` 口控制 `PC4~PC7`，严禁向控制口写 BSR 命令。
5. **`ULN2003A` + `7SEG-MPX*-CC` (`LEDMPX.DLL`) 鬼影与脉宽**：
   - `7SEG-MPX*-CC` 为纯数字模型（`INVERT=1..N`、`TTRIGMIN=1ms`），单次点亮脉宽必须 `> 1 ms`（建议 2 ms 以上）；
   - `ULN2003A` 为开漏输出，未选中通道呈高阻态（Grey），`LEDMPX` 会把高阻态误判为低电平选中导致全位同时点亮；必须在 `ULN2003A` 输出端加 `RESPACK-8`（10k）上拉至 VCC。
6. **`8259` 仿真卡顿与主片模式**：`SP#/EN#`（16 脚）单片必须接 `VCC`；默认 `TRACE_GENERAL=3 / TRACE_COMMANDS=3` 会每秒刷屏数千条日志拖慢仿真，建议默认置 `0`。
7. **自动网表取证通道**：Proteus 每次运行仿真都会在 `%TEMP%\LISA*.SDF` 生成真实编译网表，可直接读取该文件实现零人工截图的连通性自动验收。

---

## 三、分阶段执行计划

### Phase 1（MVP 起步）
- **A 线**：Fork `mahmoud-elghamry/proteus-mcp`，切 `feat/proteus-8.6` 分支，整理 5 处补丁 + 补离线单元测试，提 PR #1。
- **B 线**：新建独立仓库，落地：
  - `knowledge/`（首批 6 颗芯片 YAML 规则卡片）；
  - `linter.py`（静态扫描 `.pdsprj` + `.asm`，自动报出上述 7 类致命坑）；
  - `SKILL.md`（让任意 AI Agent 在操作 Proteus 时按需加载对应芯片规则，不靠记忆硬猜）；
  - `dsl/`（把 `CleanBuilder` 抽象为声明式 YAML/Python 网表 → 零碰撞原理图生成器）。

### Phase 2（核心硬核特性）
- **A 线**：Diff `Clock_CLEAN.pdsprj` 攻克 `BUS WIRE + Junction` 注入，提 PR #2 给上游。
- **B 线**：加入 `lookup_proteus_help()`（从本机 `HELP/*.chm` 和 `SAMPLES/` 动态按需检索任意新芯片，无缝扩展到 8051 / STM32 / AVR / LCD1602）。

### Phase 3（全自动闭环与发布展示）
- 结合上游 `proteus-mcp` 的活窗口工具 + 真实编译网表导出 + B 线 Linter/Skill，跑通「自然语言需求 → 自动建图 → 静态排雷 → 自动仿真验收 → 自修复」完整闭环，录制 30 秒演示 GIF 发布 v1.0。

---

## 四、工具信息可信性红线（防止 AI 被工具误导的 4 条铁律）

> 实战教训：早期 `vsm_advisor.py` 未检查总线脚 `wire_offset==0` 和悬空终端，却对总线完全断路的电子琴输出了 `[PASS] 0 错误，0 警告`，直接误导了模型和人。在 AI 高度依赖工具返回值的架构里，**工具的假阴性（漏报/报喜不报忧）比没有工具更危险**。

1. **严格区分三态输出：`PASS` / `UNVERIFIED` / `FAIL`**
   - 任何检测项若因降级解析、文件缺失或未执行动态仿真而被跳过，**严禁输出 `[PASS]`**，必须显式标记 `[UNVERIFIED / PARTIAL]` 并列出“未验证清单”。
2. **静态拓扑 + 真实网表 + 动态行为三层交叉校验**
   - 静态层直接校验底层二进制指针（如总线脚 `wire_offset`、零悬空终端、规则库排雷）；
   - 网表层显式触发并解析 Proteus 真实编译网表（不可静默忽略缺失）；
   - 动态层通过仿真抓帧/自动交互或 `MCPBRIDGE` 探针验证输出波形与状态跳变，不看行为变化不宣称跑通。
3. **每条规则必须配“正例 + 毒样本（负例）”回归测试套件**
   - 任何新加的 lint / inspector 规则必须在 CI 里同时用“正常工程（必须 PASS）”和“故意破坏的毒样本（必须 FAIL 并命中指定规则 ID）”双向校验，彻底杜绝静默失效。
4. **返回结构化证据，不返回黑盒结论**
   - 给 AI 消费的工具输出必须携带可核对的 `evidence`（例如具体引脚 offset、连通网络成员、实测电平变化）以及 `checked_rules` / `skipped_rules`，让模型基于证据推理而非盲信一句“一切正常”。
