#!/usr/bin/env python3
"""Separate drilled holes that overlap or sit closer than the 0.25 mm rule.

Pads stay put. Duplicate vias on the same hole are removed. Same-net vias whose
holes collide are joined onto one via. A via that is only too close is nudged
just far enough to restore the gap, and only when the new copper clears other nets.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
MIN_GAP = 0.25
SNAP = 0.05


def mm(v):
    return pcbnew.ToMM(v)


def iu(v):
    return pcbnew.FromMM(float(v))


def vec(x, y):
    return pcbnew.VECTOR2I(iu(x), iu(y))


def via_drill(via):
    return mm(via.GetDrillValue())


def via_radius(via):
    return mm(via.GetWidth(pcbnew.F_Cu)) / 2


def pad_drill(pad):
    d = pad.GetDrillSize()
    return mm(max(d.x, d.y))


def hole_gap(ax, ay, ad, bx, by, bd):
    return math.hypot(ax - bx, ay - by) - ad / 2 - bd / 2


def vias(board):
    return [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]


def tracks(board):
    return [t for t in board.GetTracks() if t.Type() in (pcbnew.PCB_TRACE_T, pcbnew.PCB_ARC_T)]


def drilled_pads(board):
    out = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetDrillSize().x > 0:
                out.append(pad)
    return out


def near(px, py, x, y, tol=SNAP):
    return math.hypot(px - x, py - y) <= tol


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    leng2 = dx * dx + dy * dy
    if leng2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / leng2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def clearance_of(board):
    try:
        return mm(board.GetDesignSettings().m_MinClearance)
    except Exception:
        return 0.15


def foreign_hit(board, net, x, y, radius, layer, clearance):
    """True if a circle on one layer hits copper of another net."""
    need = radius + clearance
    for tr in tracks(board):
        if tr.GetNetname() == net or not tr.IsOnLayer(layer):
            continue
        dist = seg_dist(
            x, y,
            mm(tr.GetStart().x), mm(tr.GetStart().y),
            mm(tr.GetEnd().x), mm(tr.GetEnd().y),
        )
        if dist < need + mm(tr.GetWidth()) / 2:
            return True
    for via in vias(board):
        if via.GetNetname() == net:
            continue
        if math.hypot(x - mm(via.GetPosition().x), y - mm(via.GetPosition().y)) < need + via_radius(via):
            return True
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() == net or not pad.IsOnLayer(layer):
                continue
            px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
            pr = max(mm(pad.GetSize().x), mm(pad.GetSize().y)) / 2
            if math.hypot(x - px, y - py) < need + pr:
                return True
    return False


def stub_clear(board, net, x1, y1, x2, y2, width, layer, clearance):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.1) + 1)
    radius = width / 2
    for i in range(steps + 1):
        t = i / steps
        if foreign_hit(board, net, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, radius, layer, clearance):
            return False
    return True


def snap_ends(board, net, old, new):
    ox, oy = old
    nx, ny = new
    layers = set()
    for tr in tracks(board):
        if tr.GetNetname() != net:
            continue
        sx, sy = mm(tr.GetStart().x), mm(tr.GetStart().y)
        ex, ey = mm(tr.GetEnd().x), mm(tr.GetEnd().y)
        hit = False
        if near(sx, sy, ox, oy):
            tr.SetStart(vec(nx, ny))
            hit = True
        if near(ex, ey, ox, oy):
            tr.SetEnd(vec(nx, ny))
            hit = True
        if hit or seg_dist(ox, oy, sx, sy, ex, ey) <= 0.12:
            layers.add(tr.GetLayer())
    return layers


def add_stub(board, net, old, new, layer, width):
    stub = pcbnew.PCB_TRACK(board)
    stub.SetStart(vec(*old))
    stub.SetEnd(vec(*new))
    stub.SetWidth(iu(width))
    stub.SetLayer(layer)
    stub.SetNet(board.FindNet(net))
    board.Add(stub)


def stub_width(board):
    return max(0.15, mm(board.GetDesignSettings().m_TrackMinWidth))


def drop_vias_inside_pads(board):
    """A plated pad already joins the layers, so a via inside its hole is only a second drill."""
    removed = 0
    for via in list(vias(board)):
        vx, vy = mm(via.GetPosition().x), mm(via.GetPosition().y)
        vr = via_drill(via) / 2
        for pad in drilled_pads(board):
            if pad.GetNetname() != via.GetNetname():
                continue
            px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
            if math.hypot(vx - px, vy - py) + vr <= pad_drill(pad) / 2 + 0.01:
                snap_ends(board, via.GetNetname(), (vx, vy), (px, py))
                board.Delete(via)
                removed += 1
                break
    return removed


def drop_redundant_pad_vias(board):
    removed = 0
    for via in offenders(board):
        vx, vy = mm(via.GetPosition().x), mm(via.GetPosition().y)
        pad_hit = None
        for pad in drilled_pads(board):
            if pad.GetNetname() != via.GetNetname():
                continue
            px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
            if hole_gap(vx, vy, via_drill(via), px, py, pad_drill(pad)) < MIN_GAP:
                pad_hit = (px, py)
                break
        if pad_hit is None:
            continue
        attached = []
        foreign = False
        for tr in tracks(board):
            sx, sy = mm(tr.GetStart().x), mm(tr.GetStart().y)
            ex, ey = mm(tr.GetEnd().x), mm(tr.GetEnd().y)
            if not (near(sx, sy, vx, vy, 0.08) or near(ex, ey, vx, vy, 0.08)):
                continue
            if tr.GetNetname() != via.GetNetname():
                foreign = True
                break
            other = (ex, ey) if near(sx, sy, vx, vy, 0.08) else (sx, sy)
            if not near(other[0], other[1], pad_hit[0], pad_hit[1], 0.08):
                foreign = True
                break
            attached.append(tr)
        if foreign:
            continue
        for tr in attached:
            board.Delete(tr)
        board.Delete(via)
        removed += 1
    return removed


def drop_duplicate_vias(board):
    removed = 0
    changed = True
    while changed:
        changed = False
        items = vias(board)
        for i, a in enumerate(items):
            ax, ay = mm(a.GetPosition().x), mm(a.GetPosition().y)
            for b in items[i + 1 :]:
                if a.GetNetname() != b.GetNetname():
                    continue
                bx, by = mm(b.GetPosition().x), mm(b.GetPosition().y)
                if math.hypot(ax - bx, ay - by) > 0.02:
                    continue
                board.Delete(b)
                removed += 1
                changed = True
                break
            if changed:
                break
    return removed


def colliding_same_net(board):
    items = vias(board)
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(items):
        ax, ay = mm(a.GetPosition().x), mm(a.GetPosition().y)
        for j in range(i + 1, len(items)):
            b = items[j]
            if a.GetNetname() != b.GetNetname():
                continue
            bx, by = mm(b.GetPosition().x), mm(b.GetPosition().y)
            if hole_gap(ax, ay, via_drill(a), bx, by, via_drill(b)) < MIN_GAP - 1e-4:
                parent[find(j)] = find(i)
    groups = {}
    for i, via in enumerate(items):
        groups.setdefault(find(i), []).append(via)
    return [g for g in groups.values() if len(g) > 1]


def collapse_clusters(board):
    clearance = max(0.10, clearance_of(board))
    collapsed = 0
    for group in colliding_same_net(board):
        cx = sum(mm(v.GetPosition().x) for v in group) / len(group)
        cy = sum(mm(v.GetPosition().y) for v in group) / len(group)
        group = sorted(group, key=lambda v: math.hypot(mm(v.GetPosition().x) - cx, mm(v.GetPosition().y) - cy))
        keep = group[0]
        kx, ky = mm(keep.GetPosition().x), mm(keep.GetPosition().y)
        for extra in group[1:]:
            ex, ey = mm(extra.GetPosition().x), mm(extra.GetPosition().y)
            layers = snap_ends(board, keep.GetNetname(), (ex, ey), (kx, ky))
            width = stub_width(board)
            ok = True
            for layer in list(board.GetEnabledLayers().CuStack()):
                if layer not in layers and layer not in (pcbnew.F_Cu, pcbnew.B_Cu):
                    continue
                if layer in layers and not stub_clear(board, keep.GetNetname(), ex, ey, kx, ky, width, layer, clearance):
                    ok = False
                    break
            if not ok:
                # Leave this via; a later nudge can still separate the holes.
                continue
            if math.hypot(kx - ex, ky - ey) > 0.02:
                for layer in layers:
                    add_stub(board, keep.GetNetname(), (ex, ey), (kx, ky), layer, width)
            board.Delete(extra)
            collapsed += 1
    return collapsed


def hole_list(board, skip):
    holes = []
    for via in vias(board):
        if via == skip:
            continue
        holes.append((mm(via.GetPosition().x), mm(via.GetPosition().y), via_drill(via)))
    for pad in drilled_pads(board):
        holes.append((mm(pad.GetPosition().x), mm(pad.GetPosition().y), pad_drill(pad)))
    return holes


def holes_clear(board, via, x, y):
    drill = via_drill(via)
    bb = board.GetBoardEdgesBoundingBox()
    margin = 0.8
    if not (mm(bb.GetLeft()) + margin < x < mm(bb.GetRight()) - margin and mm(bb.GetTop()) + margin < y < mm(bb.GetBottom()) - margin):
        return False
    for hx, hy, hd in hole_list(board, via):
        if hole_gap(x, y, drill, hx, hy, hd) < MIN_GAP - 1e-4:
            return False
    return True


def offenders(board):
    bad = []
    items = vias(board)
    pads = drilled_pads(board)
    for via in items:
        x, y = mm(via.GetPosition().x), mm(via.GetPosition().y)
        drill = via_drill(via)
        hit = False
        for other in items:
            if other is via:
                continue
            ox, oy = mm(other.GetPosition().x), mm(other.GetPosition().y)
            if hole_gap(x, y, drill, ox, oy, via_drill(other)) < MIN_GAP - 1e-4:
                hit = True
                break
        if not hit:
            for pad in pads:
                px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
                if hole_gap(x, y, drill, px, py, pad_drill(pad)) < MIN_GAP - 1e-4:
                    hit = True
                    break
        if hit:
            bad.append(via)
    return bad


def nearest_offender(board, via):
    ox, oy = mm(via.GetPosition().x), mm(via.GetPosition().y)
    drill = via_drill(via)
    best = None
    best_gap = MIN_GAP
    for other in vias(board):
        if other is via:
            continue
        hx, hy = mm(other.GetPosition().x), mm(other.GetPosition().y)
        gap = hole_gap(ox, oy, drill, hx, hy, via_drill(other))
        if gap < best_gap:
            best_gap = gap
            best = (hx, hy)
    for pad in drilled_pads(board):
        hx, hy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
        gap = hole_gap(ox, oy, drill, hx, hy, pad_drill(pad))
        if gap < best_gap:
            best_gap = gap
            best = (hx, hy)
    return best


def move_via(board, via):
    clearance = max(0.10, clearance_of(board))
    ox, oy = mm(via.GetPosition().x), mm(via.GetPosition().y)
    push = nearest_offender(board, via)
    if push is None:
        return False
    hx, hy = push
    dx, dy = ox - hx, oy - hy
    if math.hypot(dx, dy) < 0.01:
        dx, dy = 1.0, 0.0
    base = math.atan2(dy, dx)
    net = via.GetNetname()
    radius_cu = via_radius(via)
    layers = copper_layers_touching(board, net, ox, oy)
    width = stub_width(board)
    for dist in (0.15, 0.25, 0.35, 0.50, 0.70, 0.90, 1.20, 1.60, 2.00):
        for step in range(12):
            ang = base + ((step + 1) // 2) * (math.pi / 6) * (1 if step % 2 else -1)
            if step == 0:
                ang = base
            x = ox + dist * math.cos(ang)
            y = oy + dist * math.sin(ang)
            if not holes_clear(board, via, x, y):
                continue
            copper = list(board.GetEnabledLayers().CuStack())
            if any(foreign_hit(board, net, x, y, radius_cu, layer, clearance) for layer in copper):
                continue
            if any(not stub_clear(board, net, ox, oy, x, y, width, layer, clearance) for layer in layers):
                continue
            via.SetPosition(vec(x, y))
            snap_ends(board, net, (ox, oy), (x, y))
            for layer in layers:
                add_stub(board, net, (ox, oy), (x, y), layer, width)
            return True
    return False


def copper_layers_touching(board, net, x, y):
    layers = set()
    for tr in tracks(board):
        if tr.GetNetname() != net:
            continue
        if seg_dist(x, y, mm(tr.GetStart().x), mm(tr.GetStart().y), mm(tr.GetEnd().x), mm(tr.GetEnd().y)) <= 0.15:
            layers.add(tr.GetLayer())
    return layers or {pcbnew.F_Cu, pcbnew.B_Cu}


def fix(path):
    board = pcbnew.LoadBoard(str(path))
    removed = drop_duplicate_vias(board)
    removed += drop_vias_inside_pads(board)
    collapsed = collapse_clusters(board)
    moved = 0
    stuck = []
    for _ in range(6):
        bad = offenders(board)
        if not bad:
            break
        progress = False
        for via in list(bad):
            if move_via(board, via):
                moved += 1
                progress = True
        if not progress:
            # A via that only stitches a plated pad of the same net can go; the pad already joins the layers.
            dropped = drop_redundant_pad_vias(board)
            if dropped:
                moved += dropped
                continue
            stuck = [(v.GetNetname(), mm(v.GetPosition().x), mm(v.GetPosition().y)) for v in offenders(board)]
            break
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(path), board)
    left = offenders(pcbnew.LoadBoard(str(path)))
    print(f"{Path(path).name}: removed {removed}, collapsed {collapsed}, moved {moved}, still close {len(left)}")
    for net, x, y in stuck:
        print(f"  stuck {net} {x:.3f},{y:.3f}")
    for via in left:
        print(f"  left {via.GetNetname()} {mm(via.GetPosition().x):.3f},{mm(via.GetPosition().y):.3f}")
    return len(left)


def main():
    names = sys.argv[1:] or [
        "het68-core",
        "het68-sat",
        "het68-pwr-nn",
        "het68-pwr-vn",
        "het68-pwr-vvn",
    ]
    left = 0
    for name in names:
        left += fix(ROOT / name / f"{name}.kicad_pcb")
    sys.exit(1 if left else 0)


if __name__ == "__main__":
    main()
