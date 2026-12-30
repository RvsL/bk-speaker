"""
BK Smart Speaker — Burger Enclosure v2 (Full Interlocking Stack + Verified Through-Holes)
All v1 files remain untouched; v2 exports to:
  - ~/projects/bk-speaker/cad/out/v2/burger_speaker_v2_assembly.glb
  - ~/projects/bk-speaker/cad/out/v2/burger_speaker_v2_exploded.glb
  - ~/projects/bk-speaker/cad/out/stl_v2/*.stl
  - ~/Documents/bk-speaker-stl-v2/*.stl

Interlocking joints (0.3 mm radial / 0.6 mm diametral slip-fit for Bambu Lab P1S):
  1. 01_bottom_bun (top groove Ø96.0 x 2.2) <-> 02_tomato_ring (bottom lip Ø95.4 x 2.0, 45° flare -> 0 supports)
  2. 02_tomato_ring (top pocket Ø98.6 x 2.0) <-> 03a_patty_body (flat base Ø98.0 -> 0 supports)
  3. 03a_patty_body (internal 45° ledge at Z=24) <-> 03b_patty_elec_deck (Ø89.2 -> 0 supports)
  4. 03a_patty_body (top centering collar Ø95.6 OD / Ø92.0 ID, H=7.5 mm) locks:
       - 04_lettuce_layer (ID Ø96.2, H=2.6 mm)
       - 05_cheese_layer  (ID Ø96.2, H=3.0 mm, exported right-side up)
       - 06_top_bun       (bottom step Ø96.2 x 2.2 mm with 45° chamfer to Ø92.0 dome, smooth top for separate seeds)
  5. 06_top_bun (top bezel Ø45.6 x 3.2) <-> 07_top_button_cap (Ø44.8, exported button-down -> 0 supports)
"""

import math
import os
import shutil
import bpy
import bmesh
from mathutils import Vector
import sand3d as s3d

OUT_V2 = os.path.expanduser("~/projects/bk-speaker/cad/out/v2")
STL_V2 = os.path.expanduser("~/projects/bk-speaker/cad/out/stl_v2")
DOC_V2 = os.path.expanduser("~/Documents/bk-speaker-stl-v2")
for d in (OUT_V2, STL_V2, DOC_V2):
    os.makedirs(d, exist_ok=True)

# ---- Master parametric dimensions (mm) ----
D_OUTER = 112.0
SPK_CONE_D = 48.0

# Shared upper centering collar on 03a_patty_body
COLLAR_ID = 92.0          # matches top bun inner bore (r = 46.0)
COLLAR_OD = 95.6          # r = 47.8 (1.8 mm wall)
COLLAR_FIT_ID = 96.2      # r = 48.1 (+0.3 mm radial clearance for lettuce, cheese, top bun)
COLLAR_H = 7.5            # 2.6 (lettuce) + 3.0 (cheese) + 1.9 (engages top bun 2.2 mm pocket)

# Assembled Z positions (mm)
Z_BOT_BUN = 0.0
H_BOT_BUN = 22.0          # top at 22.0, groove floor at 19.8

Z_TOMATO = 19.8           # 2.0 mm bottom lip sits inside bottom bun groove (19.8 .. 34.8)
H_TOMATO_LIP = 2.0        # Z_local 0..2
H_TOMATO_BODY = 13.0      # Z_local 2..15 -> total magnet well = 19 + 13 = 32 mm!
H_TOMATO_POCKET = 2.0     # top pocket at Z_local 13..15 (world 32.8..34.8)

Z_PATTY = 32.8            # flat base Ø98.0 drops 2.0 mm into tomato top pocket (32.8 .. 64.8 + 7.5 collar)
H_PATTY = 32.0

Z_DECK = Z_PATTY + 24.0   # electronics shelf sits on internal ledge

Z_LETTUCE = Z_PATTY + H_PATTY             # 64.8 .. 67.4
H_LETTUCE = 2.6

Z_CHEESE = Z_LETTUCE + H_LETTUCE          # 67.4 .. 70.4
H_CHEESE = 3.0

Z_TOP_BUN = Z_CHEESE + H_CHEESE           # 70.4 .. 102.4 (bottom 2.2 mm pocket engages patty collar 70.4..72.3)
H_TOP_BUN = 32.0

Z_CAP = Z_TOP_BUN + H_TOP_BUN - 3.1       # 99.3 .. 103.8
H_CAP = 4.5


def set_smooth(ob):
    for p in ob.data.polygons:
        p.use_smooth = True


def build_mesh_from_bm(name, bm, smooth=True):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    if smooth:
        set_smooth(ob)
    return ob


def build_bottom_bun():
    """01: Flat-bottom bun (0 supports), Ø90 mm magnet well, Ø96.0 x 2.2 mm top groove, rear USB slot."""
    r_out = D_OUTER / 2.0   # 56.0
    r_in = 45.0             # Ø90.0
    r_step = 48.0           # Ø96.0 groove
    floor_t = 3.0
    h = H_BOT_BUN           # 22.0

    belly = []
    for i in range(13):
        ang = (i / 12.0) * (math.pi / 2.0)
        r = (r_out - 11.0) + 11.0 * math.sin(ang)
        z = 11.0 * (1.0 - math.cos(ang))
        belly.append((r, z))

    pts = [(0.0, 0.0)] + belly + [
        (r_out, h - 3.0),
        (r_out - 0.5, h - 1.2),
        (r_out - 1.8, h),
        (r_step, h),
        (r_step, h - 2.2),
        (r_in, h - 2.2),
        (r_in, floor_t),
        (0.0, floor_t),
    ]
    bun = s3d.revolve("01_bottom_bun", s3d.poly(pts))

    bay = s3d.extrude("cable_bay", s3d.slot(22.0, 10.0), 10.0, both=True)
    s3d.at(bay, x=0, y=-r_out + 2.5, z=9.5, rx=90)
    s3d.cut(bun, bay)

    cord_hole = s3d.extrude("cord_hole", s3d.slot(10.0, 7.0), 22.0, both=True)
    s3d.at(cord_hole, x=0, y=-r_out + 7.0, z=9.5, rx=90)
    s3d.cut(bun, cord_hole)

    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_tomato_ring():
    """02: Interlocking tomato ring (prints RIGHT-SIDE UP, 0 supports):
    - Bottom (Z=0..2): flat Ø95.4 lip that drops into bottom bun Ø96.0 x 2.2 groove.
    - Mid (Z=2..15): 45° self-supporting flare out to Ø106 core + lush overlapping tomato slices.
    - Top (Z=13..15): Ø98.6 x 2.0 mm circular pocket that receives 03a_patty_body Ø98.0 base."""
    h_tot = H_TOMATO_LIP + H_TOMATO_BODY  # 15.0 mm
    r_in = 42.0                           # Ø84.0 magnet pass-through
    r_lip = 95.4 / 2.0                    # 47.7 (fits Ø96.0 bottom bun groove)
    r_core = 105.0 / 2.0                  # 52.5 (gives 3.2 mm solid wall around Ø98.6 top pocket)
    r_pocket = 98.6 / 2.0                 # 49.3 (receives Ø98.0 patty base)

    # Revolved structural core with 45° flare from lip (r=47.7, z=2.0) to core (r=52.5, z=6.8)
    pts = [
        (r_in, 0.0),
        (r_lip - 0.5, 0.0),
        (r_lip, 0.5),                     # 0.5 mm lead-in chamfer
        (r_lip, H_TOMATO_LIP),
        (r_core, H_TOMATO_LIP + (r_core - r_lip)),  # exact 45° self-supporting flare!
        (r_core, h_tot - 0.8),
        (r_core - 0.8, h_tot),
        (r_pocket, h_tot),
        (r_pocket, h_tot - H_TOMATO_POCKET),
        (r_in, h_tot - H_TOMATO_POCKET),
    ]
    core = s3d.revolve("tom_core", s3d.poly(pts))

    # Decorative overlapping tomato lobes (with 45° bottom bevel so they print 0-support!)
    def make_lobe(name, d, cx, cy):
        r = d / 2.0
        h_lobe = h_tot - 4.0  # starts at z = 4.0..15.0
        lpts = [
            (0.0, 4.0),
            (r - 4.0, 4.0),
            (r, 8.0),         # 45° self-supporting underside bevel
            (r, h_tot - 2.0),
            (r - 2.0, h_tot),
            (0.0, h_tot),
        ]
        ob = s3d.revolve(name, s3d.poly(lpts))
        s3d.at(ob, x=cx, y=cy, z=0.0)
        return ob

    lobe_l = make_lobe("tom_l", 64.0, -24.0, 5.0)
    lobe_r = make_lobe("tom_r", 64.0, 24.0, 5.0)
    lobe_b = make_lobe("tom_b", 62.0, 0.0, -22.0)

    tomato = s3d.join(core, lobe_l, lobe_r, lobe_b)
    tomato.name = "02_tomato_ring"

    # Re-cut clean Ø98.6 top pocket and Ø84.0 center bore through joined lobes
    top_pkt = s3d.cylinder("tom_top_pkt", r_pocket * 2.0, H_TOMATO_POCKET + 2.0)
    s3d.at(top_pkt, z=h_tot - H_TOMATO_POCKET)
    bore = s3d.cylinder("tom_bore", r_in * 2.0, h_tot + 6.0)
    s3d.at(bore, z=-3.0)
    s3d.cut(tomato, top_pkt, bore)

    s3d.material(tomato, "glossy_plastic", color="#8b1e1e", roughness=0.25)
    return tomato


def build_patty_body():
    """03a: Black speaker block (0 supports):
    - Flat Ø98.0 base drops into tomato Ø98.6 top pocket.
    - 100% VERIFIED THROUGH-HOLE 360° acoustic perforations (4 rows x 40 holes Ø3.4 mm).
    - Internal 45° ledge at Z=24 for drop-in electronics deck 03b.
    - Top centering collar (Ø95.6 OD / Ø92.0 ID, H=7.5 mm) locking lettuce, cheese, and top bun."""
    r_out = (D_OUTER + 2.0) / 2.0    # 57.0
    r_base = 98.0 / 2.0              # 49.0 (fits Ø98.6 tomato pocket)
    r_in = 45.0                      # Ø90.0 chamber
    r_cone = SPK_CONE_D / 2.0        # 24.0 (Ø48.0 speaker window)
    r_ledge = 42.0                   # internal shelf ledge
    r_col_in = COLLAR_ID / 2.0       # 46.0 (Ø92.0)
    r_col_out = COLLAR_OD / 2.0      # 47.8 (Ø95.6)
    h = H_PATTY                      # 32.0

    # Bottom 2.0 mm cylindrical spigot (Ø98.0) that seats fully into tomato Ø98.6 x 2.0 mm pocket,
    # then smooth barrel curve from Z=2.0 .. 32.0 (flat bottom at Z=0 -> still 0 supports!)
    spigot_h = 2.0
    outer = [
        (r_base - 0.5, 0.0),         # 0.5 mm lead-in chamfer for easy insertion
        (r_base, 0.5),
        (r_base, spigot_h),
    ]
    for i in range(1, 17):
        t = i / 16.0
        z = spigot_h + t * (h - spigot_h)
        r = r_base + (r_out - r_base) * (math.sin(t * math.pi) ** 0.58)
        outer.append((r, z))

    pts = [
        (r_cone, 0.0),
    ] + outer + [
        # Top centering collar (Z = 32.0 .. 39.5) with 0.5 mm lead-in chamfer
        (r_col_out, h),
        (r_col_out, h + COLLAR_H - 0.5),
        (r_col_out - 0.5, h + COLLAR_H),
        (r_col_in, h + COLLAR_H),
        # Step smoothly down to Ø90 chamber at Z=31
        (r_col_in, h - 1.0),
        (r_in, h - 2.0),
        (r_in, 24.0),
        (r_ledge, 24.0),
        (r_ledge, 22.8),
        (r_in, 19.8),                # 45° self-supporting internal chamfer
        (r_in, 4.0),
        (r_cone, 4.0),
    ]
    body = s3d.revolve("03a_patty_body", s3d.poly(pts))

    # 360° THROUGH-HOLE acoustic grille perforations:
    # Start at r = r_in - 6.0 = 39.0 mm, length = 26.0 mm -> ends at r = 65.0 mm (guaranteed through!)
    hole_tools = []
    rows_z = [7.8, 11.5, 15.2, 18.9]
    n_holes = 40
    for r_idx, hz in enumerate(rows_z):
        phase = (math.pi / n_holes) if (r_idx % 2 == 1) else 0.0
        for i in range(n_holes):
            ang = phase + 2.0 * math.pi * i / n_holes
            hx = (r_in - 6.0) * math.cos(ang)
            hy = (r_in - 6.0) * math.sin(ang)
            cyl = s3d.cylinder(f"gh_{r_idx}_{i}", 3.4, 26.0)
            s3d.at(cyl, x=hx, y=hy, z=hz, rx=0, ry=90, rz=math.degrees(ang))
            hole_tools.append(cyl)

    cutter = hole_tools[0]
    s3d.join(cutter, *hole_tools[1:])
    s3d.cut(body, cutter)

    # Bottom deck wiring pass-through slots aligned directly under 03b_patty_elec_deck slots
    # (y = ±33 mm -> clear of 55x55 speaker at ±27.5 mm and inside Ø84 tomato bore r=42 mm)
    bot_slot1 = s3d.extrude("bot_ws1", s3d.slot(16.0, 8.0), 10.0)
    s3d.at(bot_slot1, x=0, y=-33.0, z=-2.0)
    bot_slot2 = s3d.extrude("bot_ws2", s3d.slot(14.0, 7.0), 10.0)
    s3d.at(bot_slot2, x=0, y=33.0, z=-2.0)
    s3d.cut(body, bot_slot1, bot_slot2)

    # Verify via raycast from center (0,0,hz) outward along each hole angle that ALL 160 holes are through!
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    blocked = 0
    for r_idx, hz in enumerate(rows_z):
        phase = (math.pi / n_holes) if (r_idx % 2 == 1) else 0.0
        for i in range(n_holes):
            ang = phase + 2.0 * math.pi * i / n_holes
            origin = Vector((0.0, 0.0, hz))
            direction = Vector((math.cos(ang), math.sin(ang), 0.0))
            hit, loc, _, _ = body.ray_cast(origin, direction, distance=70.0)
            if hit:
                blocked += 1
    print(f"  Through-hole raycast check (160 holes): blocked = {blocked}")
    assert blocked == 0, f"{blocked} acoustic holes are NOT through-holes!"

    s3d.material(body, "plastic", color="#232326", roughness=0.55)
    return body


def build_patty_elec_deck():
    """03b: Drop-in electronics shelf + 360° diffuser cone (prints cone-UP, 0 supports)."""
    deck = s3d.cylinder("03b_patty_elec_deck", 89.2, 3.0)
    cone = s3d.cone("diffuser", 44.0, 14.0, d2=6.0)
    s3d.at(cone, z=2.8)
    s3d.join(deck, cone)

    slot1 = s3d.extrude("ws1", s3d.slot(16.0, 8.0), 10.0)
    s3d.at(slot1, x=0, y=-33.0, z=-2.0)
    slot2 = s3d.extrude("ws2", s3d.slot(14.0, 7.0), 10.0)
    s3d.at(slot2, x=0, y=33.0, z=-2.0)
    s3d.cut(deck, slot1, slot2)

    s3d.material(deck, "plastic", color="#2b2b30", roughness=0.55)
    return deck


def lettuce_profile(theta, r):
    """Flat-bottom (z_bot = 0.0 everywhere -> 0 supports!) ruffled lettuce ring:
    - Inner seating ring (r <= 50.5): flat 2.6 mm height to lock onto patty collar.
    - Outer leaf edge: tapers cleanly down to a thin, delicate wavy rim (0.8 .. 1.9 mm)
      so it looks like a crisp thin lettuce leaf and NEVER rises above z = 2.6."""
    r_inner = COLLAR_FIT_ID / 2.0    # 48.1 (Ø96.2)
    r_outer_base = 60.5
    wave_r = 2.8 * math.sin(11 * theta) + 1.2 * math.cos(6 * theta + 0.7)
    r_outer = r_outer_base + wave_r
    t = max(0.0, min(1.0, (r - r_inner) / (r_outer - r_inner)))

    # Flat inner seating band for r <= 50.5 mm (t ~ 0..0.2), then smooth taper to thin wavy edge
    u = max(0.0, min(1.0, (r - 50.5) / max(1.0, (r_outer - 50.5))))
    # Base top height tapers from 2.6 mm down to 1.15 mm at the outer tip
    base_top = H_LETTUCE * (1.0 - u ** 1.3) + 1.15 * (u ** 1.3)
    # Organic leaf ripple on top surface (amplitude 0.45 mm -> rim oscillates 0.75 .. 1.65 mm)
    ripple = (0.35 * math.sin(11 * theta + 0.4) + 0.15 * math.sin(22 * theta)) * (u ** 1.2)
    z_top = max(0.80, min(H_LETTUCE, base_top + ripple))
    z_bot = 0.0
    return z_bot, z_top, r_outer


def cheese_profile(theta, r):
    """Flat-bottom (z_bot = 0.0 everywhere -> 0 supports!) melted cheddar ring:
    - Inner seating ring (r <= 53.0): flat 3.0 mm height under top bun.
    - Outer melted corners: smooth bevel down to a thinner 1.15 mm outer edge."""
    r_inner = COLLAR_FIT_ID / 2.0    # 48.1 (Ø96.2)
    half_sq = 52.8
    a = theta - math.pi / 4.0
    n_exp = 4.2
    denom = (abs(math.cos(a)) ** n_exp + abs(math.sin(a)) ** n_exp) ** (1.0 / n_exp)
    r_outer = half_sq / denom

    # Flat seating band for r <= 53.0 mm (under top bun), smooth melt taper toward corners
    u = max(0.0, min(1.0, (r - 53.0) / max(1.0, (r_outer - 53.0))))
    # Smooth S-curve melt taper from 3.0 mm down to 1.15 mm at outer tips
    smooth_u = u * u * (3.0 - 2.0 * u)
    z_top = H_CHEESE * (1.0 - smooth_u) + 1.15 * smooth_u
    z_bot = 0.0
    return z_bot, z_top, r_outer


def verify_lettuce_cheese_clearance():
    min_gap = 999.0
    r_inner = COLLAR_FIT_ID / 2.0
    for ia in range(192):
        theta = 2.0 * math.pi * ia / 192
        _, _, r_l = lettuce_profile(theta, r_inner)
        _, _, r_c = cheese_profile(theta, r_inner)
        r_ov = min(r_l, r_c)
        for ir in range(25):
            r = r_inner + (r_ov - r_inner) * (ir / 24.0)
            _, zl_top, _ = lettuce_profile(theta, r)
            zc_bot, _, _ = cheese_profile(theta, r)
            gap = (Z_CHEESE + zc_bot) - (Z_LETTUCE + zl_top)
            if gap < min_gap:
                min_gap = gap
    print(f"  Clearance check (cheese_bottom - lettuce_top): min_gap = {min_gap:+.2f} mm")
    assert min_gap >= 0.0, f"Cheese clips lettuce! min_gap={min_gap:.2f} mm"


def build_ring_surface(name, profile_fn, color, roughness):
    bm = bmesh.new()
    n_ang, n_rad = 192, 16
    r_inner = COLLAR_FIT_ID / 2.0
    top_grid, bot_grid = [], []

    for ia in range(n_ang):
        theta = 2.0 * math.pi * ia / n_ang
        _, _, r_outer = profile_fn(theta, r_inner)
        top_row, bot_row = [], []
        for ir in range(n_rad):
            t = ir / (n_rad - 1)
            r = r_inner + t * (r_outer - r_inner)
            z_bot, z_top, _ = profile_fn(theta, r)
            x, y = r * math.cos(theta), r * math.sin(theta)
            top_row.append(bm.verts.new((x, y, z_top)))
            bot_row.append(bm.verts.new((x, y, z_bot)))
        top_grid.append(top_row)
        bot_grid.append(bot_row)

    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        for ir in range(n_rad - 1):
            bm.faces.new((top_grid[ia][ir], top_grid[ia2][ir], top_grid[ia2][ir + 1], top_grid[ia][ir + 1]))
            bm.faces.new((bot_grid[ia][ir], bot_grid[ia][ir + 1], bot_grid[ia2][ir + 1], bot_grid[ia2][ir]))
        bm.faces.new((bot_grid[ia][0], bot_grid[ia2][0], top_grid[ia2][0], top_grid[ia][0]))
        bm.faces.new((top_grid[ia][-1], top_grid[ia2][-1], bot_grid[ia2][-1], bot_grid[ia][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = build_mesh_from_bm(name, bm, smooth=True)
    s3d.material(ob, "plastic", color=color, roughness=roughness)
    return ob


def build_top_bun():
    """06: Smooth top bun (no integrated seeds — glue 08_sesame_seeds_x60 after painting):
    - Bottom Ø96.2 x 2.2 mm interlocking step (with 45° internal chamfer to Ø92.0 dome)
      that locks directly onto 03a_patty_body's centering collar!
    - Top Ø45.6 x 3.2 mm bezel for 07_top_button_cap."""
    r_out = D_OUTER / 2.0            # 56.0
    r_in = COLLAR_ID / 2.0           # 46.0 (Ø92.0)
    r_step = COLLAR_FIT_ID / 2.0     # 48.1 (Ø96.2 — locks onto Ø95.6 collar)
    h = H_TOP_BUN                    # 32.0

    n_arc = 40
    outer_pts = []
    for i in range(n_arc + 1):
        ang = (i / n_arc) * (math.pi / 2.0)
        r = 22.8 + (r_out - 22.8) * (math.cos(ang) ** 0.78)
        z = 4.0 + (h - 4.0) * (math.sin(ang) ** 0.85)
        outer_pts.append((r, z))

    pts = [
        (r_step, 0.0),
        (r_out - 3.5, 0.0),
        (r_out - 0.8, 1.8),
        (r_out, 4.0),
    ] + outer_pts[1:] + [
        (22.8, h - 3.2),
        (18.0, h - 3.2),             # 4.8 mm wide support ledge for top button cap
        (18.0, h - 6.5),
        (r_in - 8.0, h - 8.0),
        (r_in, 12.0),
        (r_in, 4.3),
        (r_step, 2.2),               # 45° self-supporting internal chamfer (2.1 mm over 2.1 mm)
        (r_step, 0.0),
    ]
    bun = s3d.revolve("06_top_bun", s3d.poly(pts))

    # Through-cutout (Ø15.2 mm at y = +15.0 mm) in the cap support ledge for INMP441 mic board (Ø14 mm)
    # Outer bezel Ø45.6 (r=22.8) stays 100% intact because 15.0 + 7.6 = 22.6 < 22.8 mm!
    mic_cut = s3d.cylinder("mic_ledge_cutout", 15.2, 12.0)
    s3d.at(mic_cut, x=0.0, y=15.0, z=h - 14.0)
    s3d.cut(bun, mic_cut)

    set_smooth(bun)
    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_top_button_cap():
    """07: Black single-button cap (Ø44.8 x 4.5 mm), locks into Ø45.6 top bun bezel.
    Exported button-DOWN for 0-support print with flat smooth TTP223 pocket floor."""
    cap = s3d.cylinder("07_top_button_cap", 44.8, H_CAP)
    s3d.fillet(cap, 1.0, edges="top")

    groove = s3d.tube("btn_groove", 25.5, 23.0, 1.4)
    s3d.at(groove, z=H_CAP - 0.8)
    s3d.cut(cap, groove)

    btn_pocket = s3d.cylinder("btn_pocket", 22.0, H_CAP - 1.5)
    s3d.at(btn_pocket, z=-0.2)
    s3d.cut(cap, btn_pocket)

    mic_pinhole = s3d.cylinder("mic_pinhole", 2.8, H_CAP + 2.0)
    s3d.at(mic_pinhole, x=0.0, y=15.0, z=-1.0)
    s3d.cut(cap, mic_pinhole)

    s3d.material(cap, "plastic", color="#1b1b1e", roughness=0.40)
    return cap


def export_stl_mm(ob, filename, flip_180=False):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    orig_loc = ob.location.copy()
    orig_rot = ob.rotation_euler.copy()
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (math.pi, 0.0, 0.0) if flip_180 else (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ob.location.z -= min(c.z for c in corners)
    bpy.context.view_layer.update()

    for d in (STL_V2, DOC_V2):
        bpy.ops.wm.stl_export(
            filepath=os.path.join(d, filename),
            export_selected_objects=True,
            global_scale=1.0,
            ascii_format=False,
        )

    # Verify watertight
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.transform(bm, matrix=ob.matrix_world, verts=bm.verts)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    dx, dy, dz = ob.dimensions
    print(f"  OK {filename:26s} | {dx:5.1f} x {dy:5.1f} x {dz:4.1f} mm | non-manifold={nm}")
    assert nm == 0, f"{filename} has {nm} non-manifold edges!"
    bm.free()

    ob.location = orig_loc
    ob.rotation_euler = orig_rot
    bpy.context.view_layer.update()


def build_all(exploded=False):
    s3d.empty_scene()
    s3d.units("mm")
    verify_lettuce_cheese_clearance()

    g = 22.0 if exploded else 0.0

    p1 = build_bottom_bun()
    s3d.at(p1, z=Z_BOT_BUN)

    p2 = build_tomato_ring()
    s3d.at(p2, z=Z_TOMATO + g * 1)

    p3a = build_patty_body()
    s3d.at(p3a, z=Z_PATTY + g * 2)

    p3b = build_patty_elec_deck()
    # In assembled model, deck is flipped cone-DOWN (Z_local 0..3 sits at Z_DECK..Z_DECK+3)
    s3d.at(p3b, z=Z_DECK + 3.0 + g * 2.5, rx=180)

    p4 = build_ring_surface("04_lettuce_layer", lettuce_profile, "#5a9e32", 0.42)
    s3d.at(p4, z=Z_LETTUCE + g * 3.5)

    p5 = build_ring_surface("05_cheese_layer", cheese_profile, "#f6ad35", 0.28)
    s3d.at(p5, z=Z_CHEESE + g * 4.5)

    p6 = build_top_bun()
    s3d.at(p6, z=Z_TOP_BUN + g * 5.5)

    p7 = build_top_button_cap()
    s3d.at(p7, z=Z_CAP + g * 6.5)

    parts = [
        (p1, "01_bottom_bun.stl", False),
        (p2, "02_tomato_ring.stl", False),
        (p3a, "03a_patty_body.stl", False),
        (p3b, "03b_patty_elec_deck.stl", False),   # prints cone-UP!
        (p4, "04_lettuce_layer.stl", False),
        (p5, "05_cheese_layer.stl", False),        # prints right-side UP!
        (p6, "06_top_bun.stl", False),
        (p7, "07_top_button_cap.stl", True),       # prints button-DOWN (0 supports)!
    ]
    root = s3d.assembly("bk_burger_speaker_v2", *[p[0] for p in parts])
    return root, parts


if __name__ == "__main__":
    print("Building BK Burger Speaker v2 (full interlocking stack)...")
    root, parts = build_all(exploded=False)
    for ob, fname, flip in parts:
        export_stl_mm(ob, fname, flip_180=flip)

    # Copy separate sesame seeds STL into v2 folders for completeness
    seeds_src = os.path.expanduser("~/projects/bk-speaker/cad/out/stl/08_sesame_seeds_x60.stl")
    if os.path.exists(seeds_src):
        for d in (STL_V2, DOC_V2):
            shutil.copy2(seeds_src, os.path.join(d, "08_sesame_seeds_x60.stl"))

    s3d.export(root, os.path.join(OUT_V2, "burger_speaker_v2_assembly.glb"))

    exp_root, _ = build_all(exploded=True)
    s3d.export(exp_root, os.path.join(OUT_V2, "burger_speaker_v2_exploded.glb"))
    print("ALL V2 CHECKS PASSED.")
