# -*- coding: utf-8 -*-
"""
最小可用示例：30 行 Python 代码离线生成一个 Proteus 8.6 原理图 (.pdsprj)
运行方式：
    python examples/quickstart_minimal.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from proteus_vsm_kit.config import BASE_TEMPLATE, setup_env

home, data = setup_env()
from proteus_mcp.engine.component_codec import Circuit

U = 100000  # 1 mm = 100000 Proteus 内部坐标单位


def mm(v: float) -> int:
    return int(round(v * U))


def main():
    c = Circuit(template_project=str(BASE_TEMPLATE))
    # 1. 从本机 Proteus 器件库导入所需器件（如果遇到重名库歧义，传 library="ACTIVE" / "DEVICE"）
    c.import_device("74LS138")
    c.import_device("RESISTOR")
    c.import_device("LED-RED")

    # 2. 放置器件（ref, value, x, y, rotation, properties）
    c.add("8086", "U1", "8086", mm(-60), mm(30), properties={
        "CLOCK": "1MHz",
        "CLOCK_EXT": "0",
        "LOAD_SEG": "0x0800",
        "DBG_MEM_SIZE": "0x10000",
        "PROGRAM": "demo.com",
    })
    c.add("74LS373", "U2", "74LS373", mm(0), mm(20))
    c.add("RESISTOR", "R1", "4.7k", mm(-60), mm(-15), rotation=90)

    # 3. 贴网络标签 / 电源 / 地 / 直接导线连接
    c.add_terminal("label", "ALE", pin=("U1", "ALE/QS0"))
    c.add_terminal("label", "ALE", pin=("U2", "LE"))
    c.add_terminal("label", "RESET", pin=("U1", "RESET"))
    c.add_terminal("label", "RESET", pin=("R1", "2"))
    c.add_terminal("power", "VCC", pin=("U1", "MN/$MX$"))
    c.add_terminal("power", "VCC", pin=("U1", "READY"))
    c.add_terminal("ground", "", pin=("R1", "1"))
    c.add_terminal("ground", "", pin=("U2", "$OE$"))

    # 4. 保存并读回校验
    out_dir = Path(__file__).resolve().parent / "output"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "quickstart_demo.pdsprj"
    c.save(str(out_file), overwrite=True)

    check = Circuit.open(str(out_file))
    print(f"Proteus Home : {home}")
    print(f"生成成功     : {out_file} ({out_file.stat().st_size} bytes)")
    print(f"器件数={len(check._parts)}, 终端数={len(check.terminals())}, 多脚网络数={len([n for n in check.nets() if len(n) > 1])}")


if __name__ == "__main__":
    main()
