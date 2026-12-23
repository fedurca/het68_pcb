#!/usr/bin/env python3
"""Replace the power-board 2x10 header with one vertical RJ45 and reconnect it.

Pin map, T568B pairs:
  1 +5V_ALWAYS, 2 GND, 3 I2C0_SCL, 4 I2C0_SDA, 5 GND, 6 GND, 7 GND, 8 GND, SH GND.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core_8l as c

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib" / "het68.pretty"
NETS = {
    "1": "+5V_ALWAYS", "2": "GND", "3": "I2C0_SCL", "4": "I2C0_SDA",
    "5": "GND", "6": "GND", "7": "GND", "8": "GND", "SH": "GND",
}


def drc(path):
    out = Path("/tmp") / (Path(path).stem + "-drc.json")
    subprocess.check_call(
        ["kicad-cli", "pcb", "drc", "--format", "json", "--units", "mm", "--severity-error", "-o", str(out), str(path)],
        stdout=subprocess.DEVNULL,
    )
    return json.loads(out.read_text())


def place(path):
    board = pcbnew.LoadBoard(str(path))
    old = next(fp for fp in board.GetFootprints() if fp.GetReference() == "J_CORE")
    board.Delete(old)
    jack = pcbnew.FootprintLoad(str(LIB), "RJ45_Vertical_het68")
    jack.SetReference("J_CORE")
    jack.SetValue("CORE")
    jack.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(14.0), pcbnew.FromMM(60.0)))
    board.Add(jack)
    for pad in jack.Pads():
        board_net = board.FindNet(NETS[pad.GetNumber()])
        pad.SetNet(board_net)
    box = jack.GetBoundingBox(False, False)
    left, top = pcbnew.ToMM(box.GetLeft()), pcbnew.ToMM(box.GetTop())
    right, bottom = pcbnew.ToMM(box.GetRight()), pcbnew.ToMM(box.GetBottom())
    for fp in list(board.GetFootprints()):
        if not fp.GetReference().startswith("TP"):
            continue
        other = fp.GetBoundingBox(False, False)
        if (left < pcbnew.ToMM(other.GetRight()) and pcbnew.ToMM(other.GetLeft()) < right
                and top < pcbnew.ToMM(other.GetBottom()) and pcbnew.ToMM(other.GetTop()) < bottom):
            board.Delete(fp)
    pcbnew.SaveBoard(str(path), board)


def clear_jack(path):
    for _ in range(4):
        report = drc(path)
        board = pcbnew.LoadBoard(str(path))
        by = {t.m_Uuid.AsString(): t for t in board.GetTracks()}
        kill = set()
        for violation in report["violations"]:
            if violation.get("severity") != "error":
                continue
            text = " ".join(item.get("description", "") for item in violation["items"])
            if "J_CORE" not in text:
                continue
            for item in violation["items"]:
                uid = item.get("uuid")
                if uid in by and "J_CORE" not in item.get("description", ""):
                    kill.add(uid)
        for uid in kill:
            board.Delete(by[uid])
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        pcbnew.SaveBoard(str(path), board)
        if not kill:
            break


def reconnect(path):
    c.CLEAR = 0.20
    c.HOLE_CLEAR = 0.20
    c.TRACK = 0.25
    c.HALF = c.TRACK / 2
    c.VIA_D, c.VIA_DRILL = 0.80, 0.40
    c.VIA_R, c.HOLE_R = c.VIA_D / 2, c.VIA_DRILL / 2
    board = pcbnew.LoadBoard(str(path))
    report = drc(path)
    names = []
    for item in report.get("unconnected_items") or []:
        for piece in item["items"]:
            name = c.net_of(piece["description"])
            if name and name not in names:
                names.append(name)
    model = c.Model(board)
    layers = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu)
    for name in names:
        result = c.connect_net(model, board, name, layers=layers, extras=(0.2, 0.0))
        print(f"  {name}: {result}", flush=True)
        c.save(board, path)
    c.fill_zones(board)
    c.save(board, path)


def main():
    for name in sys.argv[1:] or ("het68-pwr-nn", "het68-pwr-vn", "het68-pwr-vvn"):
        path = ROOT / name / f"{name}.kicad_pcb"
        print(name, flush=True)
        place(path)
        clear_jack(path)
        reconnect(path)
        report = drc(path)
        errors = [v for v in report["violations"] if v.get("severity") == "error"]
        print(f"  errors {len(errors)} opens {len(report.get('unconnected_items') or [])}", flush=True)


if __name__ == "__main__":
    main()
