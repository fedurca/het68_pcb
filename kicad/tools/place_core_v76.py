#!/usr/bin/env python3
"""Place the Core on 118 x 142 mm: MIC1-3 north, MIC4-6 south, power on one RJ45.

Both jack rows keep rotation 0, so the filter group stays south of its jack and
the existing LVDS router can leave the connector the same way on every channel.
"""
from __future__ import annotations

from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "het68-core" / "het68-core.kicad_pcb"
LIB = ROOT / "lib" / "het68.pretty"
W, H = 118.0, 142.0

OLD = {1: (14.0, 7.2), 2: (38.0, 7.2), 3: (62.0, 7.2), 4: (86.0, 7.2), 5: (110.0, 7.2), 6: (134.0, 7.2)}
NEW = {
    1: (16.0, 8.0), 2: (42.0, 8.0), 3: (68.0, 8.0),
    4: (16.0, 104.0), 5: (42.0, 104.0), 6: (68.0, 104.0),
}
PWR_NETS = {
    "1": "+5V_ALWAYS", "2": "GND", "3": "I2C0_SCL", "4": "I2C0_SDA",
    "5": "GND", "6": "GND", "7": "GND", "8": "GND", "SH": "GND",
}


def mm(v):
    return pcbnew.ToMM(v)


def vec(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))


def cluster(i):
    return [f"J{i}", f"FL{i}A", f"FL{i}B", f"FL{i}C", f"DT{i}A", f"DT{i}B", f"DT{i}C", f"F{i}", f"FB{i}"]


def main():
    board = pcbnew.LoadBoard(str(BOARD))
    by = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for fp in list(board.GetFootprints()):
        if fp.GetReference().startswith("TP"):
            board.Delete(fp)

    moved = set()
    for i, (ox, oy) in OLD.items():
        nx, ny = NEW[i]
        for ref in cluster(i):
            fp = by[ref]
            fp.SetPosition(vec(nx + mm(fp.GetPosition().x) - ox, ny + mm(fp.GetPosition().y) - oy))
            moved.add(ref)

    # Centre block. Old U1 was at (80, 58); the new middle sits between the two filter rows.
    dx, dy = -22.0, 8.0
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref in moved or ref.startswith("H"):
            continue
        x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        if 30 <= x <= 112 and 38 <= y <= 86:
            fp.SetPosition(vec(x + dx, y + dy))
            moved.add(ref)

    hand = {
        "J_USB": (8.0, 62.0, 90), "D_USB": (22.0, 64.0, 0), "C_VBUS": (22.0, 72.0, 0),
        "R_CC1": (8.0, 74.0, 0), "R_CC2": (14.0, 74.0, 0), "J_SWD": (8.0, 48.0, 0),
        "U10": (20.0, 52.0, 0), "C_LV1": (12.0, 44.0, 0),
        "SW_RST": (108.0, 50.0, 0), "SW_BOOT": (108.0, 64.0, 0), "SW_USR": (108.0, 78.0, 0),
        "D_STAT": (108.0, 92.0, 0), "C_STAT": (100.0, 92.0, 0),
        "J_MESH": (96.0, 84.0, 90), "J_STAMP": (96.0, 76.0, 90),
        "U11": (84.0, 54.0, 0), "U12": (96.0, 54.0, 0), "C_LV2": (84.0, 60.0, 0), "C_LV3": (96.0, 48.0, 0),
        "J11": (86.0, 68.0, 0), "J12": (94.0, 68.0, 0), "J13": (86.0, 76.0, 0), "J14": (94.0, 76.0, 0),
        "U7": (84.0, 86.0, 0), "U8": (92.0, 86.0, 0), "U6": (78.0, 94.0, 0),
        "R_SDA0": (28.0, 94.0, 0), "R_SCL0": (34.0, 94.0, 0), "R_SH": (40.0, 94.0, 0),
        "R_PT": (46.0, 94.0, 0), "R_TX": (52.0, 94.0, 0), "R_RX": (58.0, 94.0, 0),
        "R_WK": (64.0, 94.0, 0), "R_ENRF": (70.0, 94.0, 0), "R_ALRT": (88.0, 94.0, 0),
        "R_USR": (94.0, 94.0, 0), "R_CS": (100.0, 98.0, 0),
        "R_SD3": (28.0, 88.0, 0), "R_SD5": (34.0, 88.0, 0), "R_SD6": (40.0, 88.0, 0),
        "C3V3A": (46.0, 88.0, 0), "C3V3B": (52.0, 88.0, 0),
        "D_RX": (60.0, 88.0, 0), "D_TX": (66.0, 88.0, 0),
        "H1": (5.0, 5.0, 0), "H2": (5.0, 137.0, 0), "H3": (113.0, 5.0, 0), "H4": (113.0, 137.0, 0),
    }
    for ref, (x, y, rot) in hand.items():
        fp = by[ref]
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
        moved.add(ref)

    missing = [fp.GetReference() for fp in board.GetFootprints()
               if fp.GetReference() not in moved and fp.GetReference() != "J_PWR"]
    if missing:
        raise SystemExit("unplaced: " + " ".join(missing))

    old = by["J_PWR"]
    board.Delete(old)
    jack = pcbnew.FootprintLoad(str(LIB), "RJ45_Vertical_het68")
    jack.SetReference("J_PWR")
    jack.SetValue("PWR")
    jack.SetPosition(vec(96.0, 112.0))
    board.Add(jack)
    for pad in jack.Pads():
        pad.SetNet(board.FindNet(PWR_NETS[pad.GetNumber()]))

    for drawing in board.GetDrawings():
        if drawing.GetLayer() != pcbnew.Edge_Cuts or drawing.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        def snap(point):
            x, y = mm(point.x), mm(point.y)
            return vec(0.0 if x < 1 else (W if x > 100 else x), 0.0 if y < 1 else (H if y > 50 else y))
        drawing.SetStart(snap(drawing.GetStart()))
        drawing.SetEnd(snap(drawing.GetEnd()))

    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        outline = zone.Outline()
        for i in range(outline.TotalVertices()):
            v = outline.CVertex(i)
            x, y = mm(v.x), mm(v.y)
            if x < 2:
                x = 1.2
            elif x > 150:
                x = W - 1.2
            if y < 2:
                y = 1.2
            elif y > 90:
                y = H - 1.2
            outline.SetVertex(i, vec(x, y))

    for track in list(board.GetTracks()):
        board.Delete(track)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD), board)
    print(f"placed {W:.0f} x {H:.0f}")


if __name__ == "__main__":
    main()
