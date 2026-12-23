#!/usr/bin/env python3
"""Add Core probe pads for prototype bring-up.

One 1.0 mm pad per net, same size as the satellite. Front copper first, then
the back if the front has no room. Pads are board-only and stay out of the
assembly files. A short stub or a via is added only when the pad cannot sit
on copper that is already there.
"""
from __future__ import annotations

import math
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "het68-core" / "het68-core.kicad_pcb"
PAD_D = 1.0
EDGE = 0.8
CLEAR = 0.10
TRACK_W = 0.15
VIA_D = 0.30
VIA_DRILL = 0.15

# Bring-up nets first, then every other named net.
FIRST = [
    "GND", "+5V_ALWAYS", "+3V3_DIG", "+1V8_AUDIO", "VBUS", "DVDD",
    "SWDIO", "SWCLK", "RUN", "USB_DP", "USB_DM",
    "UART_TX", "UART_RX", "WAKE_DSP", "DSP_AWAKE",
    "I2C0_SDA", "I2C0_SCL", "I2C1_SDA", "I2C1_SCL",
    "I2S_SCK_MCU", "I2S_WS_MCU", "BTN_USER", "STATUS_DIN",
]


def mm(v):
    return pcbnew.ToMM(v)


def iu(v):
    return pcbnew.FromMM(float(v))


def vec(x, y):
    return pcbnew.VECTOR2I(iu(x), iu(y))


def outline_box(board):
    bb = board.GetBoardEdgesBoundingBox()
    return mm(bb.GetX()) + 0.05, mm(bb.GetY()) + 0.05, mm(bb.GetRight()) - 0.05, mm(bb.GetBottom()) - 0.05


def dist_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    length = dx * dx + dy * dy
    if length < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def courtyards(board):
    boxes = []
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("TP"):
            continue
        box = fp.GetBoundingBox(False, False)
        boxes.append((
            mm(box.GetLeft()) - 0.25,
            mm(box.GetTop()) - 0.25,
            mm(box.GetRight()) + 0.25,
            mm(box.GetBottom()) + 0.25,
        ))
    return boxes


def copper_items(board):
    items = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            p = pad.GetPosition()
            size = pad.GetSize()
            radius = max(mm(size.x), mm(size.y)) / 2
            layers = []
            if pad.IsOnLayer(pcbnew.F_Cu):
                layers.append(pcbnew.F_Cu)
            if pad.IsOnLayer(pcbnew.B_Cu):
                layers.append(pcbnew.B_Cu)
            items.append(("pad", mm(p.x), mm(p.y), radius, pad.GetNetname(), layers))
    for track in board.GetTracks():
        net = track.GetNetname()
        if track.GetClass() == "PCB_VIA":
            p = track.GetPosition()
            items.append(("via", mm(p.x), mm(p.y), mm(track.GetWidth(pcbnew.F_Cu)) / 2, net, None))
        else:
            a, b = track.GetStart(), track.GetEnd()
            items.append((
                "trk", mm(a.x), mm(a.y), mm(b.x), mm(b.y),
                mm(track.GetWidth()) / 2, net, track.GetLayer(),
            ))
    return items


def too_close_to_probe(placed_xy, x, y):
    for px, py in placed_xy:
        if math.hypot(x - px, y - py) < PAD_D + 0.4:
            return True
    return False


def pad_fits(items, courts, box, x, y, net, layer):
    radius = PAD_D / 2
    x0, y0, x1, y1 = box
    if not (x0 + EDGE + radius <= x <= x1 - EDGE - radius and y0 + EDGE + radius <= y <= y1 - EDGE - radius):
        return False
    # Back pads are clear of front courtyards. Front pads are not.
    if layer == pcbnew.F_Cu:
        for left, top, right, bottom in courts:
            if left < x + radius and x - radius < right and top < y + radius and y - radius < bottom:
                return False
    need = radius + CLEAR + 0.05
    for item in items:
        kind = item[0]
        if kind in ("pad", "via"):
            _, ix, iy, r, inet, layers = item
            if inet == net:
                continue
            if kind == "pad" and layers is not None and layer not in layers and pcbnew.B_Cu not in layers and pcbnew.F_Cu not in layers:
                continue
            # Through pads and vias occupy both outer layers. SMD pads occupy one.
            if kind == "pad" and layers and layer not in layers:
                continue
            if math.hypot(x - ix, y - iy) < need + r:
                return False
        else:
            _, ax, ay, bx, by, r, inet, lyr = item
            if inet == net or lyr != layer:
                continue
            if dist_seg(x, y, ax, ay, bx, by) < need + r:
                return False
    return True


def stub_clear(items, x1, y1, x2, y2, net, layer):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.15))
    half = TRACK_W / 2
    for i in range(steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        for item in items:
            if item[0] in ("pad", "via"):
                _, ix, iy, r, inet, layers = item
                if inet == net:
                    continue
                if item[0] == "pad" and layers and layer not in layers:
                    continue
                if math.hypot(x - ix, y - iy) < half + CLEAR + r:
                    return False
            else:
                _, ax, ay, bx, by, r, inet, lyr = item
                if inet == net or lyr != layer:
                    continue
                if dist_seg(x, y, ax, ay, bx, by) < half + CLEAR + r:
                    return False
    return True


def anchors(board, net, layer):
    pts = []
    for track in board.GetTracks():
        if track.GetNetname() != net or track.GetClass() == "PCB_VIA" or track.GetLayer() != layer:
            continue
        a, b = track.GetStart(), track.GetEnd()
        pts.append(((mm(a.x) + mm(b.x)) / 2, (mm(a.y) + mm(b.y)) / 2))
        pts.append((mm(a.x), mm(a.y)))
        pts.append((mm(b.x), mm(b.y)))
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("TP"):
            continue
        for pad in fp.Pads():
            if pad.GetNetname() == net and pad.IsOnLayer(layer):
                p = pad.GetPosition()
                pts.append((mm(p.x), mm(p.y)))
    for track in board.GetTracks():
        if track.GetClass() == "PCB_VIA" and track.GetNetname() == net:
            p = track.GetPosition()
            pts.append((mm(p.x), mm(p.y)))
    return pts


def add_track(board, net, x1, y1, x2, y2, layer):
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(vec(x1, y1))
    track.SetEnd(vec(x2, y2))
    track.SetWidth(iu(TRACK_W))
    track.SetLayer(layer)
    track.SetNet(board.FindNet(net))
    board.Add(track)
    track.thisown = 0


def add_via(board, net, x, y):
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(vec(x, y))
    via.SetWidth(iu(VIA_D))
    via.SetDrill(iu(VIA_DRILL))
    via.SetViaType(pcbnew.VIATYPE_THROUGH)
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    via.SetNet(board.FindNet(net))
    board.Add(via)
    via.thisown = 0


def add_pad(board, net, x, y, layer, ref):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(ref)
    fp.SetValue(net)
    fp.SetPosition(vec(x, y))
    fp.SetLayer(layer)
    fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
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
    silk = pcbnew.PCB_TEXT(fp)
    silk.SetText(net if len(net) <= 10 else ref)
    silk.SetLayer(pcbnew.B_SilkS if layer == pcbnew.B_Cu else pcbnew.F_SilkS)
    silk.SetPosition(vec(x, y - 1.6))
    silk.SetTextSize(pcbnew.VECTOR2I(iu(0.8), iu(0.8)))
    silk.SetTextThickness(iu(0.12))
    if layer == pcbnew.B_Cu:
        silk.SetMirrored(True)
    fp.Reference().SetVisible(False)
    fp.Add(silk)
    board.Add(fp)
    fp.thisown = 0


def place_on_layer(board, items, courts, box, net, layer, probe_xy):
    spots = anchors(board, net, layer)
    radius_steps = (1.3, 1.8, 2.4, 3.2, 4.2)
    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))
    for ax, ay in spots:
        if too_close_to_probe(probe_xy, ax, ay):
            continue
        if pad_fits(items, courts, box, ax, ay, net, layer):
            return ax, ay, None
    for ax, ay in spots:
        for dist in radius_steps:
            for dx, dy in dirs:
                x, y = ax + dx * dist, ay + dy * dist
                if too_close_to_probe(probe_xy, x, y):
                    continue
                if not pad_fits(items, courts, box, x, y, net, layer):
                    continue
                if not stub_clear(items, ax, ay, x, y, net, layer):
                    continue
                return x, y, (ax, ay)
    return None


def place_back_via(board, items, courts, box, net, probe_xy):
    """Drop a via on front or inner copper, then a back pad beside it."""
    spots = []
    for track in board.GetTracks():
        if track.GetNetname() != net:
            continue
        if track.GetClass() == "PCB_VIA":
            p = track.GetPosition()
            spots.append((mm(p.x), mm(p.y), False))
        elif track.GetLayer() in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu):
            a, b = track.GetStart(), track.GetEnd()
            spots.append(((mm(a.x) + mm(b.x)) / 2, (mm(a.y) + mm(b.y)) / 2, True))
    dirs = ((1.4, 0), (-1.4, 0), (0, 1.4), (0, -1.4), (1.4, 1.4), (-1.4, 1.4), (1.4, -1.4), (-1.4, -1.4))
    for ax, ay, need_via in spots:
        if need_via and not pad_fits(items, courts, box, ax, ay, net, pcbnew.F_Cu):
            # Via barrel is smaller than a test pad; only reject if the via itself hits foreign copper.
            if not via_fits(items, ax, ay, net):
                continue
        for dx, dy in dirs:
            x, y = ax + dx, ay + dy
            if too_close_to_probe(probe_xy, x, y):
                continue
            if pad_fits(items, courts, box, x, y, net, pcbnew.B_Cu) and stub_clear(items, ax, ay, x, y, net, pcbnew.B_Cu):
                return ax, ay, x, y, need_via
    return None


def via_fits(items, x, y, net):
    radius = VIA_D / 2
    for item in items:
        if item[0] in ("pad", "via"):
            _, ix, iy, r, inet, _layers = item
            if inet == net:
                continue
            if math.hypot(x - ix, y - iy) < radius + CLEAR + r:
                return False
        else:
            _, ax, ay, bx, by, r, inet, _lyr = item
            if inet == net:
                continue
            if dist_seg(x, y, ax, ay, bx, by) < radius + CLEAR + r:
                return False
    return True


def net_names(board):
    names = []
    seen = set()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname()
            if name and name not in seen and not name.startswith("unconnected"):
                seen.add(name)
                names.append(name)
    ordered = [n for n in FIRST if n in seen]
    ordered += sorted(n for n in names if n not in ordered)
    return ordered


def main():
    board = pcbnew.LoadBoard(str(BOARD))
    # Start clean if the script is run again.
    for fp in list(board.GetFootprints()):
        if fp.GetReference().startswith("TP"):
            board.Delete(fp)
    box = outline_box(board)
    items = copper_items(board)
    courts = courtyards(board)
    placed = []
    missed = []
    probe_xy = []
    index = 1
    for net in net_names(board):
        spot = place_on_layer(board, items, courts, box, net, pcbnew.F_Cu, probe_xy)
        layer = pcbnew.F_Cu
        stub = None
        if spot:
            x, y, stub = spot
        else:
            back = place_on_layer(board, items, courts, box, net, pcbnew.B_Cu, probe_xy)
            if back:
                x, y, stub = back
                layer = pcbnew.B_Cu
            else:
                via_spot = place_back_via(board, items, courts, box, net, probe_xy)
                if not via_spot:
                    missed.append(net)
                    continue
                ax, ay, x, y, need_via = via_spot
                if need_via:
                    add_via(board, net, ax, ay)
                    items.append(("via", ax, ay, VIA_D / 2, net, None))
                add_track(board, net, ax, ay, x, y, pcbnew.B_Cu)
                items.append(("trk", ax, ay, x, y, TRACK_W / 2, net, pcbnew.B_Cu))
                layer = pcbnew.B_Cu
                stub = None
        if stub:
            add_track(board, net, stub[0], stub[1], x, y, layer)
            items.append(("trk", stub[0], stub[1], x, y, TRACK_W / 2, net, layer))
        ref = f"TP{index}"
        add_pad(board, net, x, y, layer, ref)
        items.append(("pad", x, y, PAD_D / 2, net, [layer]))
        probe_xy.append((x, y))
        placed.append((ref, net, layer, x, y))
        index += 1
        if net == "GND":
            # Extra ground pads help a scope probe.
            for _ in range(3):
                extra = place_on_layer(board, items, courts, box, "GND", pcbnew.F_Cu, probe_xy)
                if not extra:
                    break
                x, y, stub = extra
                if stub:
                    add_track(board, "GND", stub[0], stub[1], x, y, pcbnew.F_Cu)
                    items.append(("trk", stub[0], stub[1], x, y, TRACK_W / 2, "GND", pcbnew.F_Cu))
                ref = f"TP{index}"
                add_pad(board, "GND", x, y, pcbnew.F_Cu, ref)
                items.append(("pad", x, y, PAD_D / 2, "GND", [pcbnew.F_Cu]))
                probe_xy.append((x, y))
                placed.append((ref, "GND", pcbnew.F_Cu, x, y))
                index += 1
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD), board)
    front = sum(1 for row in placed if row[2] == pcbnew.F_Cu)
    print(f"placed {len(placed)} pads, front {front}, missed {len(missed)}")
    if missed:
        print("missed", ", ".join(missed))
    for ref, net, layer, x, y in placed:
        side = "F" if layer == pcbnew.F_Cu else "B"
        print(f"{ref} {net} {side} {x:.2f} {y:.2f}")


if __name__ == "__main__":
    main()
