#!/usr/bin/env python3
"""Bring the het68 boards to eight copper layers, trim unused outline, and add test pads.

Power boards are the only six-layer boards. Two ground planes are added under
the existing stack so the routed copper stays where it is. The outline moves
in only where copper, holes and courtyards still clear the edge. Each signal
net gets one probe pad on an existing track when a 1.5 mm pad fits.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
FP_LIB = Path("/usr/share/kicad/footprints/TestPoint.pretty")
PAD = "TestPoint_Pad_D1.5mm"
PAD_D = 1.5
EDGE = 0.8  # copper to outline, above the 0.3 mm rule


def mm(v):
    return pcbnew.ToMM(v)


def iu(v):
    return pcbnew.FromMM(float(v))


def vec(x, y):
    return pcbnew.VECTOR2I(iu(x), iu(y))


def load(name):
    return pcbnew.LoadBoard(str(ROOT / name / f"{name}.kicad_pcb"))


def save(board, name):
    pcbnew.SaveBoard(str(ROOT / name / f"{name}.kicad_pcb"), board)


def fill(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def add_power_layers(board):
    if board.GetCopperLayerCount() >= 8:
        return False
    board.SetCopperLayerCount(8)
    board.SetLayerName(pcbnew.In5_Cu, "GND_L6")
    board.SetLayerName(pcbnew.In6_Cu, "GND_L7")
    board.SetLayerType(pcbnew.In5_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In6_Cu, pcbnew.LT_POWER)
    src = next(z for z in board.Zones() if not z.GetIsRuleArea() and z.GetLayer() == pcbnew.In4_Cu)
    for layer in (pcbnew.In5_Cu, pcbnew.In6_Cu):
        zone = src.Duplicate(False)
        zone = zone.Cast() if hasattr(zone, "Cast") else zone
        zone.SetLayer(layer)
        zone.SetNet(board.FindNet("GND"))
        board.Add(zone)
        zone.thisown = 0
    return True


def outline_box(board):
    bb = board.GetBoardEdgesBoundingBox()
    return mm(bb.GetX()) + 0.05, mm(bb.GetY()) + 0.05, mm(bb.GetRight()) - 0.05, mm(bb.GetBottom()) - 0.05


def set_outline(board, x0, y0, x1, y1):
    for d in board.GetDrawings():
        if d.GetLayer() != pcbnew.Edge_Cuts or d.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        a, b = d.GetStart(), d.GetEnd()
        pts = []
        for p in (a, b):
            x, y = mm(p.x), mm(p.y)
            # Snap each end to the nearer old corner, then to the new corner.
            pts.append(p)
        # Rewrite by matching the four sides.
        sx, sy, ex, ey = mm(a.x), mm(a.y), mm(b.x), mm(b.y)
        def snap(x, y):
            nx = x0 if abs(x - board._old[0]) < 0.2 else (x1 if abs(x - board._old[2]) < 0.2 else x)
            ny = y0 if abs(y - board._old[1]) < 0.2 else (y1 if abs(y - board._old[3]) < 0.2 else y)
            return nx, ny
        d.SetStart(vec(*snap(sx, sy)))
        d.SetEnd(vec(*snap(ex, ey)))


def shrink_zone(zone, x0, y0, x1, y1, old):
    outline = zone.Outline()
    for i in range(outline.TotalVertices()):
        v = outline.CVertex(i)
        x, y = mm(v.x), mm(v.y)
        if abs(x - old[0]) < 0.3:
            x = x0 + 1.2
        elif abs(x - old[2]) < 0.3 or abs(x - (old[2] - 1.2)) < 0.3:
            x = x1 - 1.2
        if abs(y - old[1]) < 0.3:
            y = y0 + 1.2
        elif abs(y - old[3]) < 0.3 or abs(y - (old[3] - 1.2)) < 0.3:
            y = y1 - 1.2
        outline.SetVertex(i, vec(x, y))


def move_holes(board, x0, y0, x1, y1, old):
    for fp in board.GetFootprints():
        if not fp.GetReference().startswith("H"):
            continue
        p = fp.GetPosition()
        x, y = mm(p.x), mm(p.y)
        if x < (old[0] + old[2]) / 2:
            x = x0 + 4.0
        else:
            x = x1 - 4.0
        if y < (old[1] + old[3]) / 2:
            y = y0 + 4.0
        else:
            y = y1 - 4.0
        fp.SetPosition(vec(x, y))


def shrink(board, x1, y1):
    old = outline_box(board)
    board._old = old
    x0, y0 = old[0], old[1]
    set_outline(board, x0, y0, x1, y1)
    for zone in board.Zones():
        if not zone.GetIsRuleArea():
            shrink_zone(zone, x0, y0, x1, y1, old)
    move_holes(board, x0, y0, x1, y1, old)
    return old


def copper_items(board):
    items = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            p = pad.GetPosition()
            size = pad.GetSize()
            r = max(mm(size.x), mm(size.y)) / 2
            items.append((mm(p.x), mm(p.y), r, pad.GetNetname(), "pad"))
    for t in board.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            items.append((mm(p.x), mm(p.y), mm(t.GetWidth(pcbnew.F_Cu)) / 2, net, "via"))
        else:
            a, b = t.GetStart(), t.GetEnd()
            items.append((mm(a.x), mm(a.y), mm(b.x), mm(b.y), mm(t.GetWidth()) / 2, net, t.GetLayer()))
    return items


def dist_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def courtyards(board):
    boxes = []
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("TP"):
            continue
        box = fp.GetBoundingBox(False, False)
        boxes.append((mm(box.GetLeft()) - 0.3, mm(box.GetTop()) - 0.3, mm(box.GetRight()) + 0.3, mm(box.GetBottom()) + 0.3))
    return boxes


def pad_fits(items, x, y, net, radius, clearance, layer, box, courts):
    x0, y0, x1, y1 = box
    if not (x0 + EDGE + radius <= x <= x1 - EDGE - radius and y0 + EDGE + radius <= y <= y1 - EDGE - radius):
        return False
    for L, T, R, B in courts:
        if L < x + radius and x - radius < R and T < y + radius and y - radius < B:
            return False
    need = radius + clearance + 0.05
    for it in items:
        if it[-1] == "pad" or it[-1] == "via":
            ix, iy, r, inet, _ = it
            if inet == net:
                continue
            if math.hypot(x - ix, y - iy) < need + r:
                return False
        else:
            x1s, y1s, x2s, y2s, r, inet, lyr = it
            if inet == net or lyr != layer:
                continue
            if dist_seg(x, y, x1s, y1s, x2s, y2s) < need + r:
                return False
    return True


def anchors(board, net, layer):
    pts = []
    for t in board.GetTracks():
        if t.GetNetname() != net or t.GetClass() == "PCB_VIA" or t.GetLayer() != layer:
            continue
        a, b = t.GetStart(), t.GetEnd()
        pts.append(((mm(a.x) + mm(b.x)) / 2, (mm(a.y) + mm(b.y)) / 2))
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("TP"):
            continue
        for pad in fp.Pads():
            if pad.GetNetname() == net and pad.IsOnLayer(layer):
                p = pad.GetPosition()
                pts.append((mm(p.x), mm(p.y)))
    return pts


def add_pad(board, net, x, y, layer, ref):
    # Footprint.Flip() crashes in this KiCad build, so the pad is built by hand.
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(ref)
    fp.SetValue(net)
    fp.SetPosition(vec(x, y))
    fp.SetLayer(layer)
    pad = pcbnew.PAD(fp)
    pad.SetNumber("1")
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetSize(vec(PAD_D, PAD_D))
    pad.SetPosition(vec(x, y))
    layers = pcbnew.LSET()
    layers.AddLayer(layer)
    layers.AddLayer(pcbnew.B_Mask if layer == pcbnew.B_Cu else pcbnew.F_Mask)
    pad.SetLayerSet(layers)
    pad.SetNet(board.FindNet(net))
    fp.Add(pad)
    board.Add(fp)
    fp.thisown = 0
    return fp


def add_track(board, net, x1, y1, x2, y2, layer):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(vec(x1, y1))
    t.SetEnd(vec(x2, y2))
    t.SetWidth(iu(0.2))
    t.SetLayer(layer)
    t.SetNet(board.FindNet(net))
    board.Add(t)
    t.thisown = 0


def stub_spot(board, items, courts, net, layer, clearance, box, spots):
    radius = PAD_D / 2
    for ax, ay in spots:
        for dist in (1.6, 2.2, 3.0, 4.0):
            for dx, dy in ((dist, 0), (-dist, 0), (0, dist), (0, -dist), (dist, dist), (-dist, dist), (dist, -dist), (-dist, -dist)):
                x, y = ax + dx, ay + dy
                if not pad_fits(items, x, y, net, radius, clearance, layer, box, courts):
                    continue
                # The stub itself must clear foreign copper.
                if not stub_clear(items, ax, ay, x, y, net, layer, clearance):
                    continue
                return ax, ay, x, y
    return None


def stub_clear(items, x1, y1, x2, y2, net, layer, clearance):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.2))
    for i in range(steps + 1):
        t = i / steps
        x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        for it in items:
            if it[-1] in ("pad", "via"):
                ix, iy, r, inet, _ = it
                if inet != net and math.hypot(x - ix, y - iy) < 0.1 + clearance + r:
                    return False
            else:
                a, b, c, d, r, inet, lyr = it
                if inet != net and lyr == layer and dist_seg(x, y, a, b, c, d) < 0.1 + clearance + r:
                    return False
    return True


def place_pads(board, layer, clearance):
    box = outline_box(board)
    items = copper_items(board)
    courts = courtyards(board)
    nets = []
    seen = set()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name and name not in seen and not name.startswith("unconnected"):
                seen.add(name)
                nets.append(name)
    # Power and ground first, then the rest. One pad per net.
    nets.sort(key=lambda n: (n not in ("GND", "+3V3", "+1V8", "+5V", "VBUS"), n))
    placed = []
    missed = []
    n = 1
    radius = PAD_D / 2
    for net in nets:
        spots = anchors(board, net, layer)
        found = None
        # The pad sits on the net copper, so the probe point is already connected.
        for ax, ay in spots:
            if pad_fits(items, ax, ay, net, radius, clearance, layer, box, courts):
                found = (ax, ay)
                break
        if not found:
            found = stub_spot(board, items, courts, net, layer, clearance, box, spots)
            if found:
                ax, ay, x, y = found
                add_track(board, net, ax, ay, x, y, layer)
                found = (x, y)
        if not found:
            missed.append(net)
            continue
        add_pad(board, net, found[0], found[1], layer, f"TP{n}")
        items.append((found[0], found[1], radius, net, "pad"))
        placed.append(net)
        n += 1
    return placed, missed


def nets_with_pads(board):
    have = set()
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("TP"):
            for pad in fp.Pads():
                have.add(pad.GetNetname())
    return have


def add_missing(board, layer, clearance, diameter):
    global PAD_D
    PAD_D = diameter
    have = nets_with_pads(board)
    # Temporarily hide nets that already have a pad by treating them as placed.
    box = outline_box(board)
    items = copper_items(board)
    courts = courtyards(board)
    refs = [fp.GetReference() for fp in board.GetFootprints() if fp.GetReference().startswith("TP")]
    n = 1 + max((int(r[2:]) for r in refs if r[2:].isdigit()), default=0)
    placed = []
    radius = PAD_D / 2
    names = []
    seen = set()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name and name not in seen and name not in have and not name.startswith("unconnected"):
                seen.add(name)
                names.append(name)
    for net in names:
        spots = anchors(board, net, layer)
        found = None
        for ax, ay in spots:
            if pad_fits(items, ax, ay, net, radius, clearance, layer, box, courts):
                found = (ax, ay)
                break
        if not found:
            stub = stub_spot(board, items, courts, net, layer, clearance, box, spots)
            if stub:
                ax, ay, x, y = stub
                add_track(board, net, ax, ay, x, y, layer)
                found = (x, y)
        if not found:
            continue
        add_pad(board, net, found[0], found[1], layer, f"TP{n}")
        items.append((found[0], found[1], radius, net, "pad"))
        placed.append(net)
        n += 1
    return placed


def main():
    jobs = []
    for name in ("het68-pwr-nn", "het68-pwr-vn", "het68-pwr-vvn"):
        board = load(name)
        added = add_power_layers(board)
        # Height 80 -> 77. The 21700 holder ends at 74.1 mm.
        shrink(board, 140.0, 77.0)
        fill(board)
        placed, missed = place_pads(board, pcbnew.F_Cu, 0.2)
        fill(board)
        save(board, name)
        jobs.append((name, added, placed, missed))
        print(f"{name}: layers {board.GetCopperLayerCount()} pads {len(placed)} missed {len(missed)}", flush=True)
        if missed:
            print("  missed", ", ".join(missed), flush=True)

    board = load("het68-sat")
    shrink(board, 50.0, 50.0)
    fill(board)
    placed, missed = place_pads(board, pcbnew.B_Cu, 0.2)
    fill(board)
    save(board, "het68-sat")
    print(f"het68-sat: pads {len(placed)} missed {len(missed)}", flush=True)
    if missed:
        print("  missed", ", ".join(missed), flush=True)

    board = load("het68-core")
    placed, missed = place_pads(board, pcbnew.F_Cu, 0.15)
    fill(board)
    save(board, "het68-core")
    print(f"het68-core: pads {len(placed)} missed {len(missed)}", flush=True)
    if missed:
        print("  missed", ", ".join(missed), flush=True)


if __name__ == "__main__":
    main()
