# -*- coding: utf-8 -*-
"""
完整实战示例：用纯 Python 代码一键生成三套 8086 微机原理课设 Proteus 8.6 原理图
（电子钟 / 交通信号灯 / 七音阶电子琴），并自动执行几何碰撞检测、蓝框越界检测与读回校验。

运行方式：
    python examples/generate_3projects.py
输出目录：
    examples/output/Clock_CLEAN.pdsprj
    examples/output/Traffic_CLEAN.pdsprj
    examples/output/Organ_CLEAN.pdsprj
"""
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from proteus_vsm_kit.config import BASE_TEMPLATE, setup_env

setup_env()
from proteus_mcp.engine.component_codec import Circuit

U = 100000  # 1 mm = 100000 Proteus native units
OUT_DIR = Path(__file__).resolve().parent / "output"


def mm(v: float) -> int:
    return int(round(v * U))


def snap254(v: float) -> float:
    return round(v / 2.54) * 2.54


class CleanBuilder:
    def __init__(self, name: str, prog_file: str, has_8259: bool = True):
        self.name = name
        self.prog_file = prog_file
        self.has_8259 = has_8259
        self.c = Circuit(template_project=str(BASE_TEMPLATE))
        self.errors = []

    def ensure_devices(self, devs):
        for item in devs:
            dev, lib = item if isinstance(item, tuple) else (item, None)
            try:
                if lib:
                    self.c.import_device(dev, library=lib)
                else:
                    self.c.import_device(dev)
            except Exception:
                pass

    def add(self, dev, ref, val, x_mm, y_mm, rotation=0, props=None, label_offsets=None):
        try:
            self.c.add(dev, ref, val, mm(x_mm), mm(y_mm),
                       rotation=rotation, properties=props or None)
            if label_offsets:
                self.c.update(ref, label_offsets={
                    k: (mm(v[0]), mm(v[1])) for k, v in label_offsets.items()
                })
        except Exception as exc:
            self.errors.append(f"ADD {ref}({dev}): {exc}")

    def polish_left_terminals(self):
        pin_map = {}
        for part in self.c._parts:
            ref = part["ref"]
            for p in self.c.pins(ref):
                pin_map[(ref, p["name"])] = p
        for t in self.c._terminals:
            ep = t.get("pin")
            if not ep or ep not in pin_map:
                continue
            p = pin_map[ep]
            dx, dy = p["direction"]
            kind = t.get("kind")
            name = t.get("name", "")
            px, py = p["position"]
            if dx == 1 and dy == 0 and kind == "power" and name:
                t["label"] = {"position": (px + mm(11.5), py - mm(0.8))}
                continue
            if dx != -1 or dy != 0 or kind not in ("label", "power") or not name:
                continue
            contact_x = px - mm(5.08)
            if kind == "label":
                lx = contact_x - mm(6.8 + len(name) * 1.85)
            else:
                lx = contact_x - mm(11.8)
            t["label"] = {"position": (lx, py - mm(0.8))}

    def add_bus_tap_bank(self, ref, pin_name, bus_label=None):
        target = next((p for p in self.c.pins(ref) if p["name"] == pin_name), None)
        if not target:
            return
        bx = target["position"][0] / U
        by = target["position"][1] / U
        if bus_label is None:
            bus_label = "AD[0..15]" if pin_name == "AD[0..15]" else "AD[0..7]"
        start_x = snap254(bx + 5.08)
        tap_specs = [
            (f"AD{i}", (mm(start_x + i * 2.54), mm(snap254(by + (7.62 if i % 2 == 0 else 12.70)))), 270)
            for i in range(8)
        ]
        lbl_x = start_x + (11.0 if pin_name == "D[0..7]" else 4.0)
        self.c.add_bus_taps((ref, pin_name), bus_label, tap_specs,
                            label_position=(mm(lbl_x), mm(by - 3.6)))

    def label(self, net, *eps, rotation=None):
        for ep in eps:
            try:
                self.c.add_terminal("label", net, pin=ep, rotation=rotation)
            except Exception as exc:
                self.errors.append(f"LBL {net} {ep}: {exc}")

    def pwr(self, *eps):
        for ep in eps:
            try:
                self.c.add_terminal("power", "VCC", pin=ep)
            except Exception as exc:
                self.errors.append(f"VCC {ep}: {exc}")

    def gnd(self, *eps):
        for ep in eps:
            try:
                self.c.add_terminal("ground", "", pin=ep)
            except Exception as exc:
                self.errors.append(f"GND {ep}: {exc}")

    def wire(self, ep1, ep2):
        try:
            self.c.connect(ep1, ep2)
        except Exception as exc:
            self.errors.append(f"WIRE {ep1}-{ep2}: {exc}")

    def add_core_8086(self, *, u1_pos=(-100.0, 68.0), u6_pos=(-36.0, 68.0),
                      x1_pos=(-110.0, 32.0), r13_pos=(-96.0, -4.0),
                      u2_pos=(-52.0, 26.0), u3_pos=(-52.0, -32.0)):
        self.add("8086", "U1", "8086", u1_pos[0], u1_pos[1], props={
            "CLOCK": "1MHz",
            "CLOCK_EXT": "0",
            "LOAD_SEG": "0x0800",
            "DBG_MEM_SIZE": "0x10000",
            "DBG_MEM_LINEADDR": "0x00000",
            "PROGRAM": self.prog_file,
        })
        self.add("CLOCK", "X1", "1MHz", x1_pos[0], x1_pos[1], props={"CLOCK": "1MHz"},
                 label_offsets={"reference": (0.0, 6.0), "value": (12.0, -4.5)})
        self.add("RESISTOR", "R13", "4.7k", r13_pos[0], r13_pos[1], rotation=90,
                 label_offsets={"reference": (3.2, 9.5), "value": (3.2, 3.0)})
        self.gnd(("R13", "1"))
        self.label("RESET", ("R13", "2"))

        self.add("74LS373", "U2", "74LS373", u2_pos[0], u2_pos[1])
        self.add("74LS138", "U3", "74LS138", u3_pos[0], u3_pos[1])

        self.label("ALE", ("U1", "ALE/QS0"), ("U2", "LE"))
        self.label("RD", ("U1", "$RD$"))
        self.label("WR", ("U1", "$WR$/$LOCK$"))
        self.label("MIO", ("U1", "M/$IO$/$S0$"), ("U3", "E3"))
        self.label("RESET", ("U1", "RESET"))
        self.pwr(("U1", "MN/$MX$"), ("U1", "READY"))
        self.gnd(("U1", "NMI"), ("U1", "$TEST$"), ("U1", "HOLD/$GT1$"))
        self.gnd(("U2", "$OE$"))
        self.label("CLK1M", ("X1", "*"))

        for i in range(8):
            self.label(f"AD{i}", ("U2", f"D{i}"))
        self.label("A0", ("U2", "Q0"))
        self.label("A1", ("U2", "Q1"))
        self.label("A2", ("U2", "Q2"))
        self.label("A3", ("U2", "Q3"), ("U3", "A"))
        self.label("A4", ("U2", "Q4"), ("U3", "B"))
        self.label("A5", ("U2", "Q5"), ("U3", "C"))
        self.label("A6", ("U2", "Q6"), ("U3", "E2"))
        self.label("A7", ("U2", "Q7"), ("U3", "E1"))

        if self.has_8259:
            self.add("8259", "U6", "8259", u6_pos[0], u6_pos[1], props={
                "TRACE_GENERAL": "0",
                "TRACE_COMMANDS": "0",
            })
            self.label("INTR", ("U1", "INTR"), ("U6", "INT"))
            self.label("INTA", ("U1", "$INTA$/QS1"), ("U6", "$INTA$"))
            self.label("A1", ("U6", "A0"))
            self.label("RD", ("U6", "$RD$"))
            self.label("WR", ("U6", "$WR$"))
            self.label("CS59", ("U3", "Y2"), ("U6", "$CS$"))
            self.pwr(("U6", "$SP$/$EN$"))
            for i in range(1, 8):
                self.gnd(("U6", f"IR{i}"))
            self.add_bus_tap_bank("U1", "AD[0..15]")
            self.add_bus_tap_bank("U6", "D[0..7]")
        else:
            self.gnd(("U1", "INTR"))
            self.add_bus_tap_bank("U1", "AD[0..15]")

    def add_vertical_key_column(self, x_mm, y_r, y_k, net_name, r_ref, k_ref):
        self.add("RESISTOR", r_ref, "10k", x_mm, y_r, rotation=90,
                 label_offsets={"reference": (3.2, 9.5), "value": (3.2, 3.0)})
        self.add("BUTTON", k_ref, "SW", x_mm, y_k, rotation=90,
                 label_offsets={"reference": (3.2, 1.5), "value": (3.2, -2.5)})
        self.pwr((r_ref, "2"))
        self.gnd((k_ref, "1"))
        self.label(net_name, (r_ref, "1"), (k_ref, "2"))

    def verify_and_save(self, out_file: Path) -> bool:
        self.polish_left_terminals()
        boxes = {}
        for part in self.c._parts:
            ref, dev = part["ref"], part["device"]
            ps = self.c.pins(ref)
            vis_ps = [p for p in ps if not (dev in ("74LS373", "74LS138", "8255A", "8253A", "ULN2003A")
                                            and p["name"] in ("VCC", "VDD", "GND"))] or ps
            xs = [p["position"][0] / U for p in vis_ps]
            ys = [p["position"][1] / U for p in vis_ps]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            if dev in ("7SEG-MPX6-CC", "7SEG-MPX2-CC"):
                x0 -= 3.0; x1 += 5.0; y1 += 36.0
            elif dev == "7SEG-COM-CAT-GRN":
                x1 += 4.0; y1 += 4.0
            elif dev == "CLOCK":
                x0 -= 12.0; y0 -= 4.0; y1 += 4.0
            elif dev == "SOUNDER":
                x1 += 10.0; y0 -= 3.0; y1 += 3.0
            elif dev == "RESPACK-8":
                x1 += 6.0; y0 -= 2.0; y1 += 2.0
            elif dev in ("RESISTOR", "BUTTON", "CAPACITOR", "LED-RED", "LED-YELLOW", "LED-GREEN"):
                x0 -= 2.0; x1 += 2.0; y0 -= 1.0; y1 += 1.0
            boxes[ref] = (x0, y0, x1, y1, dev)

        refs = list(boxes.keys())
        overlaps = [
            (refs[i], refs[j])
            for i in range(len(refs)) for j in range(i + 1, len(refs))
            if boxes[refs[i]][0] < boxes[refs[j]][2] and boxes[refs[i]][2] > boxes[refs[j]][0]
            and boxes[refs[i]][1] < boxes[refs[j]][3] and boxes[refs[i]][3] > boxes[refs[j]][1]
        ]
        oob = [r for r, (x0, y0, x1, y1, _) in boxes.items() if x0 < -128 or x1 > 128 or y0 < -94 or y1 > 94]

        out_file.parent.mkdir(parents=True, exist_ok=True)
        self.c.save(str(out_file), overwrite=True)
        d = Circuit.open(str(out_file))
        terms = d.terminals()
        near = []
        for i in range(len(terms)):
            for j in range(i + 1, len(terms)):
                t1, t2 = terms[i], terms[j]
                if (t1.get("name") or t1.get("kind")) == (t2.get("name") or t2.get("kind")):
                    continue
                if math.hypot(t1["position"][0] - t2["position"][0], t1["position"][1] - t2["position"][1]) / U < 2.2:
                    near.append((t1["pin"], t2["pin"]))

        print(f"[{self.name}] -> {out_file.name} ({out_file.stat().st_size} B) | "
              f"parts={len(d._parts)} terms={len(terms)} err={len(self.errors)} "
              f"overlap={len(overlaps)} oob={len(oob)} near={len(near)}")
        return not (self.errors or overlaps or oob or near)


def build_clock():
    b = CleanBuilder("电子钟", "clock.com", has_8259=True)
    b.ensure_devices(["74LS138", "8253A", "8259", "ULN2003A", "7SEG-MPX6-CC",
                      ("RESPACK-8", "DEVICE"), "CLOCK", "SOUNDER", "BUTTON", "RESISTOR"])
    b.add_core_8086()
    b.add("8255A", "U4", "8255A", 14.0, 12.0)
    b.add("8253A", "U5", "8253A", 78.0, 20.0)
    b.add("ULN2003A", "U7", "ULN2003A", 74.0, -40.0)
    b.add("RESPACK-8", "RP1", "10k", 118.0, -34.0)
    b.add("7SEG-MPX6-CC", "U8", "7SEG-MPX6-CC", 24.0, 76.0)
    b.add("SOUNDER", "LS1", "SOUNDER", 112.0, -78.0)
    for i in range(4):
        b.add_vertical_key_column(-114.0 + i * 15.0, -38.0, -71.0, f"KEY{i+1}", f"R{i+1}", f"K{i+1}")
    for i in range(8):
        b.label(f"AD{i}", ("U4", f"D{i}"), ("U5", f"D{i}"))
    b.label("A1", ("U4", "A0"), ("U5", "A0"))
    b.label("A2", ("U4", "A1"), ("U5", "A1"))
    b.label("RD", ("U4", "$RD$"), ("U5", "$RD$"))
    b.label("WR", ("U4", "$WR$"), ("U5", "$WR$"))
    b.label("RESET", ("U4", "RESET"))
    b.label("CS55", ("U3", "Y0"), ("U4", "$CS$"))
    b.label("CS53", ("U3", "Y1"), ("U5", "$CS$"))
    for i, seg in enumerate("ABCDEFGH"):
        b.label("S" + seg, ("U4", f"PA{i}"))
        b.label("S" + seg, ("U8", seg), rotation=90)
    for i in range(6):
        b.label(f"PB{i}", ("U4", f"PB{i}"), ("U7", f"{i+1}B"))
        b.label(f"C{i+1}", ("U7", f"{i+1}C"), ("RP1", f"R{i+1}"))
        b.label(f"C{i+1}", ("U8", str(i + 1)), rotation=90)
    b.pwr(("RP1", "C"))
    for i in range(4):
        b.label(f"KEY{i+1}", ("U4", f"PC{i}"))
    b.label("GATE2", ("U4", "PC4"), ("U5", "GATE2"))
    b.label("CLK1M", ("U5", "CLK0"), ("U5", "CLK2"))
    b.label("IRQ0", ("U5", "OUT0"), ("U6", "IR0"))
    b.label("SPK", ("U5", "OUT2"), ("LS1", "1"))
    b.pwr(("U5", "GATE0"), ("U7", "COM"))
    b.gnd(("U5", "GATE1"), ("U5", "CLK1"), ("LS1", "2"))
    return b.verify_and_save(OUT_DIR / "Clock_CLEAN.pdsprj")


def build_traffic():
    b = CleanBuilder("交通信号灯", "traffic.com", has_8259=True)
    b.ensure_devices(["74LS138", "8253A", "8259", "ULN2003A", "7SEG-MPX2-CC",
                      ("RESPACK-8", "DEVICE"), "LED-RED", "LED-YELLOW", "LED-GREEN",
                      "CLOCK", "BUTTON", "RESISTOR"])
    b.add_core_8086(
        u1_pos=(-107.0, 68.0), u6_pos=(-30.0, 68.0),
        x1_pos=(-112.0, 32.0), r13_pos=(-108.0, -2.0),
        u2_pos=(-58.0, 22.0), u3_pos=(-58.0, -40.0),
    )
    b.add("8253A", "U5", "8253A", 0.0, 33.0)
    b.add("8255A", "U4", "8255A", 8.0, -11.0)
    b.add("7SEG-MPX2-CC", "U8", "7SEG-MPX2-CC", 24.0, 80.0)
    b.add("ULN2003A", "U7", "ULN2003A", 82.0, 72.0)
    b.add("RESPACK-8", "RP1", "10k", 120.0, 56.0)
    for i, nm in enumerate(("K_EMRG", "K_NGHT", "K_FAST")):
        b.add_vertical_key_column(-116.0 + i * 14.0, -38.0, -72.0, nm, f"R{i+14}", f"K{i+1}")
    led_groups = [
        ("NS_R", "NS_Y", "NS_G", 66.0, 14.0),
        ("NS_R", "NS_Y", "NS_G", 98.0, 14.0),
        ("EW_R", "EW_Y", "EW_G", 66.0, -48.0),
        ("EW_R", "EW_Y", "EW_G", 98.0, -48.0),
    ]
    d_idx = r_idx = 1
    for nr, ny, ng, bx, by in led_groups:
        for k, (dev, net) in enumerate((("LED-RED", nr), ("LED-YELLOW", ny), ("LED-GREEN", ng))):
            lx = bx + k * 10.0
            dref, rref = f"D{d_idx}", f"R{r_idx}"
            b.add(dev, dref, dev.replace("LED-", "")[0], lx, by,
                  label_offsets={"reference": (3.2, 2.2), "value": (3.2, -3.2)})
            b.add("RESISTOR", rref, "220", lx, by - 20.0, rotation=90,
                  label_offsets={"reference": (2.8, 9.5), "value": (2.8, 3.0)})
            b.label(net, (dref, "A"), rotation=90)
            b.c._terminals[-1]["label"] = {"position": (mm(lx - 3.6), mm(by + 13.5 + (2.4 if k == 1 else 0.0)))}
            b.wire((dref, "K"), (rref, "2"))
            b.gnd((rref, "1"))
            d_idx += 1; r_idx += 1
    for i in range(8):
        b.label(f"AD{i}", ("U4", f"D{i}"), ("U5", f"D{i}"))
    b.label("A1", ("U4", "A0"), ("U5", "A0"))
    b.label("A2", ("U4", "A1"), ("U5", "A1"))
    b.label("RD", ("U4", "$RD$"), ("U5", "$RD$"))
    b.label("WR", ("U4", "$WR$"), ("U5", "$WR$"))
    b.label("RESET", ("U4", "RESET"))
    b.label("CS55", ("U3", "Y0"), ("U4", "$CS$"))
    b.label("CS53", ("U3", "Y1"), ("U5", "$CS$"))
    for i, nm in enumerate(("NS_R", "NS_Y", "NS_G", "EW_R", "EW_Y", "EW_G")):
        b.label(nm, ("U4", f"PA{i}"))
    for i, seg in enumerate("ABCDEFGH"):
        b.label("S" + seg, ("U4", f"PB{i}"))
        b.label("S" + seg, ("U8", seg), rotation=90)
    b.label("DIG10", ("U4", "PC4"), ("U7", "1B"))
    b.label("DIG01", ("U4", "PC5"), ("U7", "2B"))
    b.label("C1", ("U7", "1C"), ("RP1", "R1"))
    b.label("C2", ("U7", "2C"), ("RP1", "R2"))
    b.label("C1", ("U8", "1"), rotation=90)
    b.label("C2", ("U8", "2"), rotation=90)
    b.pwr(("RP1", "C"))
    for i, nm in enumerate(("K_EMRG", "K_NGHT", "K_FAST")):
        b.label(nm, ("U4", f"PC{i}"))
    b.label("CLK1M", ("U5", "CLK0"))
    b.label("IRQ0", ("U5", "OUT0"), ("U6", "IR0"))
    b.pwr(("U5", "GATE0"), ("U7", "COM"))
    b.gnd(("U5", "GATE1"), ("U5", "CLK1"), ("U5", "GATE2"), ("U5", "CLK2"))
    return b.verify_and_save(OUT_DIR / "Traffic_CLEAN.pdsprj")


def build_organ():
    b = CleanBuilder("电子琴", "organ.com", has_8259=False)
    b.ensure_devices(["74LS138", "8253A", "7SEG-COM-CAT-GRN", "CLOCK", "SOUNDER", "BUTTON", "RESISTOR"])
    b.add_core_8086()
    b.add("8255A", "U4", "8255A", 14.0, 10.0)
    b.add("8253A", "U5", "8253A", -14.0, 70.0)
    b.add("7SEG-COM-CAT-GRN", "U6", "7SEG-GRN", 66.0, 82.0,
          label_offsets={"reference": (5.0, 4.0), "value": (14.0, 4.0)})
    b.add("SOUNDER", "LS1", "SOUNDER", 112.0, 72.0,
          props={"SAMPLERATE": "11025", "BUFFERTIME": "1000ms"},
          label_offsets={"reference": (4.0, 9.5), "value": (2.5, -8.0)})
    for i in range(4):
        b.add_vertical_key_column(74.0 + i * 14.0, 28.0, -5.0, f"NOTE{i+1}", f"R{i+1}", f"K{i+1}")
    for i in range(4):
        nm = f"NOTE{i+5}" if i < 3 else "K_DEMO"
        b.add_vertical_key_column(74.0 + i * 14.0, -43.0, -76.0, nm, f"R{i+5}", f"K{i+5}")
    for i in range(8):
        b.label(f"AD{i}", ("U4", f"D{i}"), ("U5", f"D{i}"))
    b.label("A1", ("U4", "A0"), ("U5", "A0"))
    b.label("A2", ("U4", "A1"), ("U5", "A1"))
    b.label("RD", ("U4", "$RD$"), ("U5", "$RD$"))
    b.label("WR", ("U4", "$WR$"), ("U5", "$WR$"))
    b.label("RESET", ("U4", "RESET"))
    b.label("CS55", ("U3", "Y0"), ("U4", "$CS$"))
    b.label("CS53", ("U3", "Y1"), ("U5", "$CS$"))
    for i in range(7):
        b.label(f"NOTE{i+1}", ("U4", f"PA{i}"))
    b.label("K_DEMO", ("U4", "PA7"))
    for i, seg in enumerate("ABCDEFG"):
        b.label("S" + seg, ("U4", f"PB{i}"), ("U6", seg))
    b.gnd(("U6", "COM"))
    b.label("GATE0", ("U4", "PC4"), ("U5", "GATE0"))
    b.label("CLK1M", ("U5", "CLK0"))
    b.label("AUDIO", ("U5", "OUT0"), ("LS1", "1"))
    b.gnd(("U5", "GATE1"), ("U5", "CLK1"), ("U5", "GATE2"), ("U5", "CLK2"), ("LS1", "2"))
    return b.verify_and_save(OUT_DIR / "Organ_CLEAN.pdsprj")


if __name__ == "__main__":
    ok = build_clock() and build_traffic() and build_organ()
    print("\nALL CHECKS:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
