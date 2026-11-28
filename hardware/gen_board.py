#!/usr/bin/env python3
"""
Generate the fairy-lights ESP-01 controller PCB (2-layer, through-hole).

Run with KiCad's bundled Python (it provides the `pcbnew` module):

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 gen_board.py

Places footprints from the stock KiCad libraries, assigns nets, routes the
tracks with a small built-in 2-layer maze router, adds GND pours on both
layers and saves fairy-lights-controller.kicad_pcb. Check it with:

  kicad-cli pcb drc fairy-lights-controller.kicad_pcb

Circuit (see README.md for the reasoning behind each part):
  J1  5V in (screw terminal)          -> +5V bus, C1 1000uF bulk
  J2  LED string out: 5V, DIN, GND    J3  power injection out: 5V, GND
  U2  Pololu 3.3V regulator (5-pin: PG SHDN VIN GND VOUT), C4 47uF on VIN
  U1  ESP-01 in a 2x4 socket, C2 470uF + C3 100nF at its VCC pin
  R2-R5 10k pull-ups to 3V3 on EN, RST, GPIO0, GPIO2
  R1  330R GPIO2 -> DIN                J4  serial header: RX, TX, GND
"""
import heapq
import math
import os

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fairy-lights-controller.kicad_pcb")
FP = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"

# Board outline (mm). KiCad coordinates are offset so the board sits on the sheet.
OX, OY = 100.0, 100.0
BW, BH = 60.0, 45.0

CLEARANCE = 0.30      # copper-copper (DRC default is 0.2; keep margin for the grid)
EDGE_CLEAR = 0.50
GRID = 0.25
VIA_DIA, VIA_DRILL = 0.8, 0.4

W_SIGNAL = 0.40
W_3V3 = 0.60
W_POWER = 2.50        # 5V / GND between terminals: ~5A on 1oz copper, ~10C rise


def V(x, y):
    """Board-relative mm -> KiCad internal units."""
    return pcbnew.VECTOR2I_MM(OX + x, OY + y)


board = pcbnew.BOARD()
nets = {}


def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]


def place(lib, name, ref, value, x, y, rot=0, pad_nets=None, label_ref=True, ref_at=None):
    fp = pcbnew.FootprintLoad(FP + lib + ".pretty", name)
    assert fp is not None, name
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(V(x, y))
    fp.SetOrientationDegrees(rot)
    board.Add(fp)
    for pad in fp.Pads():
        n = (pad_nets or {}).get(pad.GetNumber())
        if n:
            pad.SetNet(net(n))
    fp.Reference().SetVisible(label_ref)
    fp.Value().SetVisible(False)
    if ref_at is not None:
        fp.Reference().SetPosition(V(*ref_at))
        fp.Reference().SetTextAngleDegrees(0)
    return fp


def silk(text, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS, bold=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I_MM(size, size))
    t.SetTextThickness(pcbnew.FromMM(size * (0.2 if bold else 0.15)))
    t.SetTextAngleDegrees(rot)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)


def line(x1, y1, x2, y2, layer, width=0.12):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(x1, y1))
    s.SetEnd(V(x2, y2))
    s.SetLayer(layer)
    s.SetWidth(pcbnew.FromMM(width))
    board.Add(s)


# ---------------------------------------------------------------------------
# Board outline
# ---------------------------------------------------------------------------
for (x1, y1, x2, y2) in [(0, 0, BW, 0), (BW, 0, BW, BH), (BW, BH, 0, BH), (0, BH, 0, 0)]:
    line(x1, y1, x2, y2, pcbnew.Edge_Cuts, 0.1)

# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------
# ESP-01, component side up, antenna overhanging the top edge. Pads 1-4 are the
# inner row (module body side), 5-8 the edge row, numbered left to right:
#   1 GND   2 GPIO2  3 GPIO0  4 RX
#   5 TX    6 EN     7 RST    8 VCC        (VCC diagonal from GND)
ESP_X, ESP_Y = 20.0, 4.0
esp = place("RF_Module", "ESP-01", "U1", "ESP-01", ESP_X, ESP_Y, pad_nets={
    "1": "GND", "2": "GPIO2", "3": "GPIO0", "4": "RX",
    "5": "TX", "6": "EN", "7": "RST", "8": "+3V3"}, label_ref=False)
# Socket-sized holes (female header pins need ~1.0 mm)
for pad in esp.Pads():
    pad.SetDrillSize(pcbnew.VECTOR2I_MM(1.0, 1.0))
    pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(1.7, 1.7))

# Serial header next to RX: 1 RX, 2 TX, 3 GND
place("Connector_PinHeader_2.54mm", "PinHeader_1x03_P2.54mm_Vertical", "J4", "SERIAL",
      34.0, 4.0, pad_nets={"1": "RX", "2": "TX", "3": "GND"}, label_ref=False)

# Pull-ups, horizontal, signal on pad 1 (left), 3V3 on pad 2 (right)
R_X = 8.0
for i, (ref, sig) in enumerate([("R2", "EN"), ("R3", "RST"), ("R4", "GPIO0"), ("R5", "GPIO2")]):
    place("Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", ref, "10k",
          R_X, 11.0 + i * 3.2, pad_nets={"1": sig, "2": "+3V3"}, ref_at=(R_X - 3.0, 11.0 + i * 3.2))

# 3V3 decoupling at the ESP-01
place("Capacitor_THT", "CP_Radial_D8.0mm_P3.50mm", "C2", "470uF 10V", 40.0, 14.0,
      pad_nets={"1": "+3V3", "2": "GND"})
place("Capacitor_THT", "C_Disc_D3.8mm_W2.6mm_P2.50mm", "C3", "100nF", 28.0, 11.0,
      pad_nets={"1": "+3V3", "2": "GND"}, ref_at=(25.6, 11.0))

# Pololu regulator: 5-pin socket, pins along x: PG SHDN VIN GND VOUT
U2_X, U2_Y = 28.0, 22.0
place("Connector_PinSocket_2.54mm", "PinSocket_1x05_P2.54mm_Vertical", "U2", "Pololu 3V3 1A",
      U2_X, U2_Y, rot=90, pad_nets={"3": "+5V", "4": "GND", "5": "+3V3"}, label_ref=False)
place("Capacitor_THT", "CP_Radial_D6.3mm_P2.50mm", "C4", "47uF 10V", 31.5, 28.0,
      pad_nets={"1": "+5V", "2": "GND"}, ref_at=(28.2, 30.2))

# Data series resistor GPIO2 -> DIN
place("Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "R1", "330R",
      38.0, 30.0, pad_nets={"1": "GPIO2", "2": "DIN"})

# Screw terminals along the bottom edge
T_Y = 40.0
place("TerminalBlock", "TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm", "J1", "5V IN",
      12.0, T_Y, pad_nets={"1": "+5V", "2": "GND"}, label_ref=False)
place("TerminalBlock", "TerminalBlock_MaiXu_MX126-5.0-03P_1x03_P5.00mm", "J2", "LED",
      25.0, T_Y, pad_nets={"1": "+5V", "2": "DIN", "3": "GND"}, label_ref=False)
place("TerminalBlock", "TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm", "J3", "INJECT",
      43.0, T_Y, pad_nets={"1": "+5V", "2": "GND"}, label_ref=False)
place("Capacitor_THT", "CP_Radial_D10.0mm_P5.00mm", "C1", "1000uF 10V", 9.5, 28.5,
      pad_nets={"1": "+5V", "2": "GND"}, ref_at=(18.0, 26.0))

# Mounting holes (M3, non-plated)
for i, (x, y) in enumerate([(4.0, 4.0), (56.0, 4.0), (56.0, 41.0), (4.0, 41.0)]):
    place("MountingHole", "MountingHole_3.2mm_M3", f"H{i + 1}", "M3", x, y, label_ref=False)

# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
NX, NY = int(BW / GRID) + 1, int(BH / GRID) + 1
LAYERS = [pcbnew.F_Cu, pcbnew.B_Cu]


class Obj:
    """Copper (or hole) obstacle in board mm. kind: circle | rect | seg."""

    def __init__(self, kind, net_name, layers, **g):
        self.kind, self.net, self.layers, self.g = kind, net_name, layers, g

    def dist(self, x, y):
        g = self.g
        if self.kind == "circle":
            return math.hypot(x - g["cx"], y - g["cy"]) - g["r"]
        if self.kind == "rect":
            dx = max(abs(x - g["cx"]) - g["hw"], 0.0)
            dy = max(abs(y - g["cy"]) - g["hh"], 0.0)
            return math.hypot(dx, dy)
        # segment (capsule)
        x1, y1, x2, y2 = g["x1"], g["y1"], g["x2"], g["y2"]
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / L2))
        return math.hypot(x - (x1 + t * vx), y - (y1 + t * vy)) - g["hw"]

    def bbox(self):
        g = self.g
        if self.kind == "circle":
            return g["cx"] - g["r"], g["cy"] - g["r"], g["cx"] + g["r"], g["cy"] + g["r"]
        if self.kind == "rect":
            return g["cx"] - g["hw"], g["cy"] - g["hh"], g["cx"] + g["hw"], g["cy"] + g["hh"]
        return (min(g["x1"], g["x2"]) - g["hw"], min(g["y1"], g["y2"]) - g["hw"],
                max(g["x1"], g["x2"]) + g["hw"], max(g["y1"], g["y2"]) + g["hw"])


def mm(v):
    return pcbnew.ToMM(v)


obstacles = []
pad_centers = {}   # (ref, padnum) -> (x, y)
for fp in board.GetFootprints():
    for pad in fp.Pads():
        p = pad.GetPosition()
        cx, cy = mm(p.x) - OX, mm(p.y) - OY
        pad_centers[(fp.GetReference(), pad.GetNumber())] = (cx, cy)
        sz = pad.GetSize(pcbnew.F_Cu)
        w, h = mm(sz.x), mm(sz.y)
        rot = round(fp.GetOrientationDegrees()) % 180
        if rot == 90:
            w, h = h, w
        nn = pad.GetNetname() or f"__nc_{fp.GetReference()}_{pad.GetNumber()}"
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            obstacles.append(Obj("circle", "__hole", LAYERS, cx=cx, cy=cy, r=mm(pad.GetDrillSize().x) / 2))
        elif pad.GetShape(pcbnew.F_Cu) in (pcbnew.PAD_SHAPE_RECT, pcbnew.PAD_SHAPE_ROUNDRECT):
            obstacles.append(Obj("rect", nn, LAYERS, cx=cx, cy=cy, hw=w / 2, hh=h / 2))
        else:
            obstacles.append(Obj("circle", nn, LAYERS, cx=cx, cy=cy, r=max(w, h) / 2))


def blocked_map(net_name, inflate, layer):
    """bytearray grid: 1 where a track/via centre of `net_name` may not go."""
    grid = bytearray(NX * NY)
    edge = EDGE_CLEAR + inflate - CLEARANCE  # edge clearance replaces copper clearance
    for j in range(NY):
        y = j * GRID
        for i in range(NX):
            x = i * GRID
            if x < edge or y < edge or x > BW - edge or y > BH - edge:
                grid[j * NX + i] = 1
    for o in obstacles:
        if o.net == net_name or layer not in o.layers:
            continue
        x0, y0, x1, y1 = o.bbox()
        i0, i1 = max(0, int((x0 - inflate) / GRID) - 1), min(NX - 1, int((x1 + inflate) / GRID) + 1)
        j0, j1 = max(0, int((y0 - inflate) / GRID) - 1), min(NY - 1, int((y1 + inflate) / GRID) + 1)
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                if o.dist(i * GRID, j * GRID) < inflate:
                    grid[j * NX + i] = 1
    return grid


def cell(x, y):
    return int(round(x / GRID)), int(round(y / GRID))


DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]


def route_net(net_name, pads, width, prefer=None):
    """Connect `pads` [(ref, num)] into a tree. prefer: layer index 0/1 or None."""
    inflate = CLEARANCE + width / 2
    blk = [blocked_map(net_name, inflate, L) for L in LAYERS]
    vblk = [blocked_map(net_name, CLEARANCE + VIA_DIA / 2, L) for L in LAYERS]
    layer_cost = [1.0, 1.0]
    if prefer is not None:
        layer_cost[1 - prefer] = 1.6

    pts = [pad_centers[p] for p in pads]
    # Pad centre cells are always usable by their own net (THT: both layers)
    for (x, y) in pts:
        i, j = cell(x, y)
        for L in (0, 1):
            blk[L][j * NX + i] = 0

    tree = set()
    for L in (0, 1):
        i, j = cell(*pts[0])
        tree.add((L, i, j))
    connected = [0]
    remaining = list(range(1, len(pts)))
    new_objs = []
    while remaining:
        # nearest remaining pad to any connected pad
        k = min(remaining, key=lambda r: min(math.dist(pts[r], pts[c]) for c in connected))
        ti, tj = cell(*pts[k])
        targets = {(0, ti, tj), (1, ti, tj)}

        def h(i, j):
            dx, dy = abs(i - ti), abs(j - tj)
            return max(dx, dy) + 0.414 * min(dx, dy)

        dist = {}
        prev = {}
        heap = []
        for s in tree:
            dist[s] = 0.0
            heapq.heappush(heap, (h(s[1], s[2]), 0.0, s))
        found = None
        while heap:
            f, d, s = heapq.heappop(heap)
            if d > dist.get(s, 1e18):
                continue
            if s in targets:
                found = s
                break
            L, i, j = s
            for di, dj, c in DIRS:
                ni, nj = i + di, j + dj
                if not (0 <= ni < NX and 0 <= nj < NY) or blk[L][nj * NX + ni]:
                    continue
                ns = (L, ni, nj)
                nd = d + c * layer_cost[L]
                if nd < dist.get(ns, 1e18):
                    dist[ns], prev[ns] = nd, s
                    heapq.heappush(heap, (nd + h(ni, nj), nd, ns))
            # via
            if not vblk[0][j * NX + i] and not vblk[1][j * NX + i]:
                ns = (1 - L, i, j)
                nd = d + 12.0
                if nd < dist.get(ns, 1e18):
                    dist[ns], prev[ns] = nd, s
                    heapq.heappush(heap, (nd + h(i, j), nd, ns))
        if found is None:
            raise RuntimeError(f"could not route {net_name} to {pads[k]}")
        path = [found]
        while path[-1] in prev:
            path.append(prev[path[-1]])
        path.reverse()
        # snap the endpoint onto the exact pad centre
        new_objs += emit_path(net_name, path, width, pts[k])
        for s in path:
            tree.add(s)
        tree.add((1 - found[0], ti, tj))
        connected.append(k)
        remaining.remove(k)
    obstacles.extend(new_objs)


def emit_path(net_name, path, width, end_xy):
    """Turn a cell path into tracks/vias; returns obstacles for later nets."""
    objs = []
    if len(path) < 2:
        return objs
    segs = []   # (layer_idx, (i,j) start, (i,j) end)
    start = path[0]
    prev_dir = None
    for a, b in zip(path, path[1:]):
        if a[0] != b[0]:   # via
            if start[1:] != a[1:]:
                segs.append((a[0], start[1:], a[1:]))
            add_via(net_name, a[1] * GRID, a[2] * GRID)
            objs.append(Obj("circle", net_name, LAYERS, cx=a[1] * GRID, cy=a[2] * GRID, r=VIA_DIA / 2))
            start, prev_dir = b, None
            continue
        d = (b[1] - a[1], b[2] - a[2])
        if prev_dir is not None and d != prev_dir:
            segs.append((a[0], start[1:], a[1:]))
            start = a
        prev_dir = d
    if start[1:] != path[-1][1:]:
        segs.append((path[-1][0], start[1:], path[-1][1:]))
    for k, (L, (i1, j1), (i2, j2)) in enumerate(segs):
        x1, y1, x2, y2 = i1 * GRID, j1 * GRID, i2 * GRID, j2 * GRID
        if k == len(segs) - 1 and (i2, j2) == cell(*end_xy):
            x2, y2 = end_xy
        add_track(net_name, x1, y1, x2, y2, width, LAYERS[L])
        objs.append(Obj("seg", net_name, [LAYERS[L]], x1=x1, y1=y1, x2=x2, y2=y2, hw=width / 2))
    return objs


def add_track(net_name, x1, y1, x2, y2, width, layer):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(V(x1, y1))
    t.SetEnd(V(x2, y2))
    t.SetWidth(pcbnew.FromMM(width))
    t.SetLayer(layer)
    t.SetNet(net(net_name))
    board.Add(t)


def add_via(net_name, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y))
    v.SetDrill(pcbnew.FromMM(VIA_DRILL))
    v.SetWidth(pcbnew.FromMM(VIA_DIA))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(net_name))
    board.Add(v)


# Route order: high-current first, then 3V3, then signals.
route_net("+5V", [("J1", "1"), ("J2", "1"), ("J3", "1"), ("C1", "1")], W_POWER, prefer=0)
route_net("GND", [("J1", "2"), ("J2", "3"), ("J3", "2"), ("C1", "2")], W_POWER, prefer=1)
route_net("+5V", [("C1", "1"), ("C4", "1"), ("U2", "3")], W_3V3, prefer=0)
route_net("+3V3", [("U2", "5"), ("U1", "8"), ("C3", "1"), ("C2", "1"),
                   ("R2", "2"), ("R3", "2"), ("R4", "2"), ("R5", "2")], W_3V3)
# Remaining GND pads (ESP, caps, regulator, header) join via the pours, but
# route them too so connectivity doesn't depend on the pour flooding everywhere.
route_net("GND", [("C1", "2"), ("C4", "2"), ("U2", "4"), ("C2", "2"), ("C3", "2"),
                  ("U1", "1"), ("J4", "3")], W_3V3, prefer=1)
route_net("GPIO2", [("U1", "2"), ("R5", "1"), ("R1", "1")], W_SIGNAL)
route_net("GPIO0", [("U1", "3"), ("R4", "1")], W_SIGNAL)
route_net("EN", [("U1", "6"), ("R2", "1")], W_SIGNAL)
route_net("RST", [("U1", "7"), ("R3", "1")], W_SIGNAL)
route_net("RX", [("U1", "4"), ("J4", "1")], W_SIGNAL)
route_net("TX", [("U1", "5"), ("J4", "2")], W_SIGNAL)
route_net("DIN", [("R1", "2"), ("J2", "2")], W_SIGNAL)

# ---------------------------------------------------------------------------
# GND pours (both layers), solid connection on the high-current terminal pads
# ---------------------------------------------------------------------------
for layer in LAYERS:
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net("GND"))
    z.SetLocalClearance(pcbnew.FromMM(0.4))
    z.SetMinThickness(pcbnew.FromMM(0.25))
    z.SetThermalReliefGap(pcbnew.FromMM(0.4))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.6))
    o = z.Outline()
    o.NewOutline()
    for (x, y) in [(0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)]:
        o.Append(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
    board.Add(z)
for fp in board.GetFootprints():
    if fp.GetReference() in ("J1", "J2", "J3", "C1"):
        for pad in fp.Pads():
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    if fp.GetReference() == "U1":
        for pad in fp.Pads():
            if pad.GetNumber() == "1":
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

# ---------------------------------------------------------------------------
# Silkscreen
# ---------------------------------------------------------------------------
# ESP-01 pin names: inner row above the pads, edge row below
for n, lbl in zip("1234", ["GND", "IO2", "IO0", "RX"]):
    x, y = pad_centers[("U1", n)]
    silk(lbl, x, y - 1.75, 0.8)
for n, lbl in zip("5678", ["TX", "EN", "RST", "VCC"]):
    x, y = pad_centers[("U1", n)]
    silk(lbl, x, y + 1.75, 0.8)
silk("ESP-01", ESP_X - 5.2, 5.3, 0.9, bold=True)
silk("antenna", ESP_X - 5.4, 1.9, 0.8)
silk("off edge", ESP_X - 5.4, 3.2, 0.8)
for n, lbl in zip("123", ["RX", "TX", "GND"]):
    x, y = pad_centers[("J4", n)]
    silk(lbl, x + 2.6, y, 0.8)
for k, (n, lbl) in enumerate(zip("12345", ["PG", "SHDN", "VIN", "GND", "VOUT"])):
    x, y = pad_centers[("U2", n)]
    silk(lbl, x, y - (2.2 if k % 2 == 0 else 3.3), 0.8)
silk("POLOLU 3V3 - front faces terminals", U2_X + 5.1, U2_Y + 2.4, 0.8)
for ref, labels in [("J1", ["+5V", "GND"]), ("J2", ["+5V", "DIN", "GND"]), ("J3", ["+5V", "GND"])]:
    for n, lbl in enumerate(labels, 1):
        x, y = pad_centers[(ref, str(n))]
        silk(lbl, x, y - 3.4, 0.9, bold=True)
silk("5V IN", pad_centers[("J1", "1")][0] + 2.5, 35.2, 1.0, bold=True)
silk("LED STRING", pad_centers[("J2", "2")][0], 35.2, 1.0, bold=True)
silk("INJECT", pad_centers[("J3", "1")][0] + 2.5, 35.2, 1.0, bold=True)
silk("fairy-lights controller v1.0", 30.0, 33.0, 1.0, layer=pcbnew.B_SilkS)
silk("github.com/richardjkendall/iot-fairy-lights", 30.0, 34.8, 0.8, layer=pcbnew.B_SilkS)

# ---------------------------------------------------------------------------
print("routed; saving", flush=True)
if os.environ.get("FILL_ZONES", "0") == "1":
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(OUT)
print("saved", OUT)
print("tracks:", sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"),
      "vias:", sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_VIA"))
