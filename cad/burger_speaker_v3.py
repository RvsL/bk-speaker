"""
BK Smart Speaker — Burger Enclosure v3 (3x Vertical Through-Screws + Full Interlocking Stack)
Preserves v1 and v2 untouched. Exports to:
  - ~/projects/bk-speaker/cad/out/v3/burger_speaker_v3_assembly.glb
  - ~/projects/bk-speaker/cad/out/v3/burger_speaker_v3_exploded.glb
  - ~/projects/bk-speaker/cad/out/stl_v3/*.stl
  - ~/Documents/bk-speaker-stl-v3/*.stl

Fastening design (3x long wood/plastic screws 3.5 x 75..80 mm from bottom bun into top bun):
  - 3 screw axes at R_SCREW = 50.5 mm, angles: +30°, +150°, -90° (centered in the 3 tomato lobes!)
  - Rear USB power cable bay shifted to -125° (cleanly midway between the -90° and +150° screws).
  - 01_bottom_bun: Ø8.5 x 6.0 mm bottom counterbores (heads sit flush) + Ø4.0 mm clearance bores.
  - 02_tomato_ring: Ø4.0 mm through-holes inside the 3 tomato lobe walls (reinforced around pocket).
  - 03a_patty_body: 3 internal vertical screw bosses (Ø8.5 mm) with Ø4.0 mm through-holes (acoustic holes skip bosses).
  - 04_lettuce_layer & 05_cheese_layer: Ø4.2 mm through-holes (easy alignment & pass-through).
  - 06_top_bun: 3 blind pilot holes (Ø2.4 mm, depth 14 mm) in reinforced inner bosses so 3.5 mm screws bite firmly.
"""

import math
import os
import shutil
import bpy
import bmesh
from mathutils import Vector
import sand3d as s3d

OUT_V3 = os.path.expanduser("~/projects/bk-speaker/cad/out/v3")
STL_V3 = os.path.expanduser("~/projects/bk-speaker/cad/out/stl_v3")
DOC_V3 = os.path.expanduser("~/Documents/bk-speaker-stl-v3")
for d in (OUT_V3, STL_V3, DOC_V3):
    os.makedirs(d, exist_ok=True)

# ---- Master parametric dimensions (mm) ----
D_OUTER = 112.0
SPK_CONE_D = 48.0

# 3 Vertical screw axes (centered on the 3 tomato lobes, 120° apart)
R_SCREW = 50.5
SCREW_ANGLES_DEG = [30.0, 150.0, -90.0]
SCREW_PTS = [(R_SCREW * math.cos(math.radians(a)), R_SCREW * math.sin(math.radians(a))) for a in SCREW_ANGLES_DEG]
SCREW_CLEAR_D = 4.0       # free pass-through for 3.0..3.5 mm screw shank
SCREW_HEAD_D = 8.6        # counterbore in bottom bun for screw head
SCREW_HEAD_DEPTH = 6.0    # recessed flush into bottom bun
SCREW_PILOT_D = 2.4       # self-tapping pilot hole in top bun for 3.5 mm screw
SCREW_PILOT_DEPTH = 14.0
USB_ANGLE_DEG = -125.0    # rear-left between -90° and +150° screws (zero collision!)

# Shared upper centering collar on 03a_patty_body
COLLAR_ID = 92.0
COLLAR_OD = 95.6
COLLAR_FIT_ID = 96.2
COLLAR_H = 7.5

# Assembled Z positions (mm)
Z_BOT_BUN = 0.0
H_BOT_BUN = 22.0          # top at 22.0, groove floor at 19.8

Z_TOMATO = 19.8
H_TOMATO_LIP = 2.0
H_TOMATO_BODY = 13.0      # total magnet well = 19 + 13 = 32 mm
H_TOMATO_POCKET = 2.0

Z_PATTY = 32.8            # seats 2.0 mm into tomato pocket
H_PATTY = 32.0

Z_DECK = Z_PATTY + 24.0

Z_LETTUCE = Z_PATTY + H_PATTY             # 64.8 .. 67.4
H_LETTUCE = 2.6

Z_CHEESE = Z_LETTUCE + H_LETTUCE          # 67.4 .. 70.4
H_CHEESE = 3.0

Z_TOP_BUN = Z_CHEESE + H_CHEESE           # 70.4 .. 102.4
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


def cut_screw_holes(ob, d, z_start, z_end, prefix="sh"):
    """Cut 3 vertical cylindrical holes at SCREW_PTS from z_start to z_end."""
    tools = []
    h = z_end - z_start
    for i, (sx, sy) in enumerate(SCREW_PTS):
        c = s3d.cylinder(f"{prefix}_{i}", d, h)
        s3d.at(c, x=sx, y=sy, z=z_start)
        tools.append(c)
    cutter = tools[0]
    s3d.join(cutter, *tools[1:])
    s3d.cut(ob, cutter)


def build_bottom_bun():
    """01: Flat-bottom bun (0 supports), Ø90 magnet well, Ø96 x 2.2 top groove,
    3 bottom screw counterbores (Ø8.6 x 6.0 mm) + Ø4.0 through-holes, USB bay at -125°."""
    r_out = D_OUTER / 2.0   # 56.0
    r_in = 45.0             # Ø90.0
    r_step = 48.0           # Ø96.0 groove
    floor_t = 3.0
    h = H_BOT_BUN           # 22.0

    # Slightly fuller lower base (r_flat = 51.5 at Z=0, then 4.5 mm radius belly)
    # so the Ø8.6 counterbores at R=50.5 sit completely on flat solid bottom!
    belly = []
    for i in range(13):
        ang = (i / 12.0) * (math.pi / 2.0)
        r = (r_out - 5.0) + 5.0 * math.sin(ang)
        z = 5.0 * (1.0 - math.cos(ang))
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

    # Rear-left USB power cable bay at USB_ANGLE_DEG (-125°, clear of all 3 screws)
    ang_rad = math.radians(USB_ANGLE_DEG)
    ux, uy = math.cos(ang_rad), math.sin(ang_rad)
    rz_deg = USB_ANGLE_DEG + 90.0

    bay = s3d.extrude("cable_bay", s3d.slot(20.0, 10.0), 10.0, both=True)
    s3d.at(bay, x=ux * (r_out - 2.5), y=uy * (r_out - 2.5), z=9.5, rx=90, rz=rz_deg)
    s3d.cut(bun, bay)

    cord_hole = s3d.extrude("cord_hole", s3d.slot(10.0, 7.0), 22.0, both=True)
    s3d.at(cord_hole, x=ux * (r_out - 7.0), y=uy * (r_out - 7.0), z=9.5, rx=90, rz=rz_deg)
    s3d.cut(bun, cord_hole)

    # 3 vertical screw clearance holes (Ø4.0) + bottom counterbores (Ø8.6 x 6.0)
    cut_screw_holes(bun, SCREW_CLEAR_D, -2.0, h + 4.0, prefix="bb_sc")
    cut_screw_holes(bun, SCREW_HEAD_D, -1.0, SCREW_HEAD_DEPTH, prefix="bb_cb")

    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_tomato_ring():
    """02: Interlocking tomato ring with 3 symmetric lobes aligned to the 3 screw axes (+30°, +150°, -90°).
    Prints RIGHT-SIDE UP, 0 supports. Has Ø4.0 through-holes centered in the 3 tomato lobes."""
    h_tot = H_TOMATO_LIP + H_TOMATO_BODY  # 15.0 mm
    r_in = 42.0                           # Ø84.0
    r_lip = 95.4 / 2.0                    # 47.7
    r_core = 109.0 / 2.0                  # 54.5 (solid wall around R=50.5 screw holes & Ø98.6 pocket!)
    r_pocket = 98.6 / 2.0                 # 49.3

    pts = [
        (r_in, 0.0),
        (r_lip - 0.5, 0.0),
        (r_lip, 0.5),
        (r_lip, H_TOMATO_LIP),
        (r_core, H_TOMATO_LIP + (r_core - r_lip)),  # 45° self-supporting flare
        (r_core, h_tot - 0.8),
        (r_core - 0.8, h_tot),
        (r_pocket, h_tot),
        (r_pocket, h_tot - H_TOMATO_POCKET),
        (r_in, h_tot - H_TOMATO_POCKET),
    ]
    core = s3d.revolve("tom_core", s3d.poly(pts))

    # 3 tomato lobes centered along SCREW_ANGLES_DEG (+30°, +150°, -90°)
    lobes = []
    for i, deg in enumerate(SCREW_ANGLES_DEG):
        ang = math.radians(deg)
        cx, cy = 26.0 * math.cos(ang), 26.0 * math.sin(ang)
        r = 32.0
        lpts = [
            (0.0, 2.2),
            (r - 4.0, 2.2),
            (r, 6.2),         # 45° self-supporting underside bevel
            (r, h_tot - 2.0),
            (r - 2.0, h_tot),
            (0.0, h_tot),
        ]
        ob = s3d.revolve(f"tom_lobe_{i}", s3d.poly(lpts))
        s3d.at(ob, x=cx, y=cy, z=0.0)
        lobes.append(ob)

    tomato = s3d.join(core, *lobes)
    tomato.name = "02_tomato_ring"

    # Re-cut clean Ø98.6 top pocket and Ø84.0 center bore
    top_pkt = s3d.cylinder("tom_top_pkt", r_pocket * 2.0, H_TOMATO_POCKET + 2.0)
    s3d.at(top_pkt, z=h_tot - H_TOMATO_POCKET)
    bore = s3d.cylinder("tom_bore", r_in * 2.0, h_tot + 6.0)
    s3d.at(bore, z=-3.0)
    s3d.cut(tomato, top_pkt, bore)

    # Cut 3 vertical Ø4.0 screw clearance holes
    cut_screw_holes(tomato, SCREW_CLEAR_D, -2.0, h_tot + 4.0, prefix="tom_sc")

    s3d.material(tomato, "glossy_plastic", color="#8b1e1e", roughness=0.25)
    return tomato


def build_patty_body():
    """03a: Black speaker block with SEAMLESS organic outer barrel hiding the 3 screw channels:
    - No protruding round bosses! Instead, the barrel outer surface r(theta, z) smoothly swells
      over ±26° around each screw angle (+30°, +150°, -90°) ONLY near the top/bottom rims to
      leave a minimal 0.85 mm outer skin (2 perimeters) over the Ø4.0 mm screw hole (R=50.5).
    - Bottom 2.0 mm spigot (Ø98.0) seats into tomato pocket.
    - Top centering collar (Ø95.6 OD / Ø92.0 ID, H=7.5 mm).
    - Verified through-hole 360° acoustic perforations + matching bottom wiring slots."""
    r_out = (D_OUTER + 2.0) / 2.0    # 57.0
    r_base = 98.0 / 2.0              # 49.0
    r_in = 45.0                      # Ø90.0
    r_cone = SPK_CONE_D / 2.0        # 24.0
    r_ledge = 42.0
    r_col_in = COLLAR_ID / 2.0       # 46.0
    r_col_out = COLLAR_OD / 2.0      # 47.8
    h = H_PATTY                      # 32.0
    spigot_h = 2.0
    r_screw_skin = R_SCREW + (SCREW_CLEAR_D / 2.0) + 0.85  # 50.5 + 2.0 + 0.85 = 53.35 mm

    # Build the revolved body as a high-res bmesh with smooth organic radial modulation on the barrel
    n_ang = 180
    # Profile stations: (r_base_val, z, modulate_barrel)
    profile = [
        (r_cone, 0.0, False),
        (r_base - 0.5, 0.0, False),
        (r_base, 0.5, False),
        (r_base, spigot_h, False),
    ]
    # Barrel from z = 2.0 .. 32.0 (24 smooth vertical stations)
    n_bar = 24
    for i in range(n_bar + 1):
        t = i / n_bar
        z = spigot_h + t * (h - spigot_h)
        r = r_base + (r_out - r_base) * (math.sin(t * math.pi) ** 0.58)
        profile.append((r, z, True))

    # Top collar and internal chamber (unmodulated, exact circular mating geometry)
    profile += [
        (r_col_out, h, False),
        (r_col_out, h + COLLAR_H - 0.5, False),
        (r_col_out - 0.5, h + COLLAR_H, False),
        (r_col_in, h + COLLAR_H, False),
        (r_col_in, h - 1.0, False),
        (r_in, h - 2.0, False),
        (r_in, 24.0, False),
        (r_ledge, 24.0, False),
        (r_ledge, 22.8, False),
        (r_in, 19.8, False),
        (r_in, 4.0, False),
        (r_cone, 4.0, False),
    ]

    bm = bmesh.new()
    rings = []
    half_span = math.radians(26.0)  # wide gentle tomato-like organic wave (±26°)
    screw_rads = [math.radians(a) for a in SCREW_ANGLES_DEG]

    for ia in range(n_ang):
        theta = 2.0 * math.pi * ia / n_ang
        # Smooth raised-cosine weight around the 3 screw angles (0 away from screws, 1 at screw axis)
        w_ang = 0.0
        for sa in screw_rads:
            da = abs((theta - sa + math.pi) % (2.0 * math.pi) - math.pi)
            if da < half_span:
                # Smooth C2-like cosine bump: 0.5 * (1 + cos(pi * da / half_span))
                u = 0.5 * (1.0 + math.cos(math.pi * da / half_span))
                w_ang = max(w_ang, u ** 1.35)

        ring_verts = []
        for r_nom, z, mod in profile:
            if mod and w_ang > 0.0:
                # Only swell where barrel radius < r_screw_skin (53.35 mm), smoothly blended!
                needed = max(0.0, r_screw_skin - r_nom)
                # Soft-max blend so there is zero crease where barrel_r crosses r_screw_skin
                r_eff = r_nom + needed * w_ang
            else:
                r_eff = r_nom
            ring_verts.append(bm.verts.new((r_eff * math.cos(theta), r_eff * math.sin(theta), z)))
        rings.append(ring_verts)

    n_prof = len(profile)
    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        for ip in range(n_prof):
            ip2 = (ip + 1) % n_prof
            bm.faces.new((rings[ia][ip], rings[ia2][ip], rings[ia2][ip2], rings[ia][ip2]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body = build_mesh_from_bm("03a_patty_body", bm, smooth=True)

    # 360° THROUGH-HOLE acoustic grille perforations, skipping ±7.5° around the 3 screw channels
    hole_tools = []
    hole_rays = []
    rows_z = [7.8, 11.5, 15.2, 18.9]
    n_holes = 40
    for r_idx, hz in enumerate(rows_z):
        phase = (math.pi / n_holes) if (r_idx % 2 == 1) else 0.0
        for i in range(n_holes):
            ang = phase + 2.0 * math.pi * i / n_holes
            ang_deg = math.degrees(ang)
            near_boss = any(abs((ang_deg - sb + 180.0) % 360.0 - 180.0) < 7.5 for sb in SCREW_ANGLES_DEG)
            if near_boss:
                continue
            hx = (r_in - 6.0) * math.cos(ang)
            hy = (r_in - 6.0) * math.sin(ang)
            cyl = s3d.cylinder(f"gh_{r_idx}_{i}", 3.4, 26.0)
            s3d.at(cyl, x=hx, y=hy, z=hz, rx=0, ry=90, rz=ang_deg)
            hole_tools.append(cyl)
            hole_rays.append((hz, ang))

    cutter = hole_tools[0]
    s3d.join(cutter, *hole_tools[1:])
    s3d.cut(body, cutter)

    # Matching bottom wiring pass-through slots (aligned under 03b deck slots)
    bot_slot1 = s3d.extrude("bot_ws1", s3d.slot(16.0, 8.0), 10.0)
    s3d.at(bot_slot1, x=0, y=-33.0, z=-2.0)
    bot_slot2 = s3d.extrude("bot_ws2", s3d.slot(14.0, 7.0), 10.0)
    s3d.at(bot_slot2, x=0, y=33.0, z=-2.0)
    s3d.cut(body, bot_slot1, bot_slot2)

    # Cut 3 vertical Ø4.0 screw clearance holes cleanly through the seamlessly blended wall
    cut_screw_holes(body, SCREW_CLEAR_D, -2.0, h + 4.0, prefix="patty_sc")

    # Verify ALL acoustic holes are 100% through-holes
    bpy.context.view_layer.update()
    blocked = 0
    for hz, ang in hole_rays:
        hit, _, _, _ = body.ray_cast(Vector((0.0, 0.0, hz)), Vector((math.cos(ang), math.sin(ang), 0.0)), distance=70.0)
        if hit:
            blocked += 1
    print(f"  Through-hole raycast check ({len(hole_rays)} acoustic holes): blocked = {blocked}")
    assert blocked == 0, f"{blocked} acoustic holes are blocked!"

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
    r_inner = COLLAR_FIT_ID / 2.0    # 48.1 (Ø96.2)
    r_outer_base = 60.0
    thick = H_LETTUCE                # 2.6
    wave_r = 2.6 * math.sin(11 * theta) + 1.1 * math.cos(6 * theta + 0.7)
    r_outer = r_outer_base + wave_r
    t = max(0.0, min(1.0, (r - r_inner) / (r_outer - r_inner)))
    ruffle_k = max(0.0, (r - 52.5) / 8.0)   # flat seating band up to r=52.5 covers R_SCREW=50.5 cleanly!
    wave_z = 1.3 * math.sin(11 * theta + 0.4) + 0.4 * math.sin(22 * theta)
    z_mid = (thick / 2.0) - 3.0 * (ruffle_k ** 1.25) + wave_z * (ruffle_k ** 1.35)
    edge_taper = math.sqrt(max(0.24, 1.0 - 0.70 * (t ** 4)))
    half_t = (thick * edge_taper) / 2.0
    return z_mid, half_t, r_outer


def cheese_profile(theta, r):
    r_inner = COLLAR_FIT_ID / 2.0    # 48.1 (Ø96.2)
    half_sq = 52.5
    thick = H_CHEESE                 # 3.0
    a = theta - math.pi / 4.0
    n_exp = 4.2
    denom = (abs(math.cos(a)) ** n_exp + abs(math.sin(a)) ** n_exp) ** (1.0 / n_exp)
    r_outer = half_sq / denom
    t = max(0.0, min(1.0, (r - r_inner) / (r_outer - r_inner)))
    overhang = max(0.0, r - 54.5)
    droop = -0.12 * (overhang ** 1.25)
    z_mid = (thick / 2.0) + droop
    half_t = (thick * (1.0 - 0.14 * t)) / 2.0
    return z_mid, half_t, r_outer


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
            zl, hl, _ = lettuce_profile(theta, r)
            zc, hc, _ = cheese_profile(theta, r)
            gap = (Z_CHEESE + zc - hc) - (Z_LETTUCE + zl + hl)
            if gap < min_gap:
                min_gap = gap
    print(f"  Clearance check (cheese_bottom - lettuce_top): min_gap = {min_gap:+.2f} mm")
    assert min_gap >= 0.0, f"Cheese clips lettuce! min_gap={min_gap:.2f} mm"


def build_ring_surface(name, profile_fn, color, roughness):
    bm = bmesh.new()
    n_ang, n_rad = 192, 14
    r_inner = COLLAR_FIT_ID / 2.0
    top_grid, bot_grid = [], []

    for ia in range(n_ang):
        theta = 2.0 * math.pi * ia / n_ang
        _, _, r_outer = profile_fn(theta, r_inner)
        top_row, bot_row = [], []
        for ir in range(n_rad):
            t = ir / (n_rad - 1)
            r = r_inner + t * (r_outer - r_inner)
            z_mid, half_t, _ = profile_fn(theta, r)
            x, y = r * math.cos(theta), r * math.sin(theta)
            top_row.append(bm.verts.new((x, y, z_mid + half_t)))
            bot_row.append(bm.verts.new((x, y, z_mid - half_t)))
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
    # Cut 3 screw clearance holes (Ø4.2 mm) through the flat seating band
    cut_screw_holes(ob, SCREW_CLEAR_D + 0.2, -10.0, 10.0, prefix=f"{name}_sc")
    s3d.material(ob, "plastic", color=color, roughness=roughness)
    return ob


def build_top_bun():
    """06: Smooth top bun with INMP441 mic cutout + 3 blind pilot holes (Ø2.4 x 14 mm)
    for 3.5 x 75..80 mm self-tapping screws."""
    r_out = D_OUTER / 2.0            # 56.0
    r_in = COLLAR_ID / 2.0           # 46.0 (Ø92.0)
    r_step = COLLAR_FIT_ID / 2.0     # 48.1 (Ø96.2)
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
        (r_out - 2.0, 0.0),          # slightly wider bottom seat (r=54.0) around R_SCREW=50.5!
        (r_out - 0.5, 1.5),
        (r_out, 4.0),
    ] + outer_pts[1:] + [
        (22.8, h - 3.2),
        (18.0, h - 3.2),
        (18.0, h - 6.5),
        (r_in - 8.0, h - 8.0),
        (r_in, 12.0),
        (r_in, 4.3),
        (r_step, 2.2),
        (r_step, 0.0),
    ]
    bun = s3d.revolve("06_top_bun", s3d.poly(pts))

    # INMP441 mic cutout in cap support ledge
    mic_cut = s3d.cylinder("mic_ledge_cutout", 15.2, 12.0)
    s3d.at(mic_cut, x=0.0, y=14.0, z=h - 14.0)
    s3d.cut(bun, mic_cut)

    # 3 blind pilot holes (Ø2.4 mm, depth 14 mm from Z=0) for 3.5 mm screws to bite firmly!
    cut_screw_holes(bun, SCREW_PILOT_D, -1.0, SCREW_PILOT_DEPTH, prefix="tb_pilot")

    set_smooth(bun)
    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_top_button_cap():
    """07: Black single-button cap (Ø44.8 x 4.5 mm), printed button-DOWN (0 supports):
    - Central TTP223 pocket (Ø20.5 mm, leaves 1.4 mm top skin).
    - Deep INMP441 mic pocket at y = +14.0 mm (Ø14.5 mm, leaves only 1.0 mm thin skin to outside air!)
      with Ø3.2 mm acoustic hole directly through the 1.0 mm skin."""
    cap = s3d.cylinder("07_top_button_cap", 44.8, H_CAP)
    s3d.fillet(cap, 1.0, edges="top")

    groove = s3d.tube("btn_groove", 25.5, 23.0, 1.4)
    s3d.at(groove, z=H_CAP - 0.8)
    s3d.cut(cap, groove)

    # Central button pocket (TTP223 15x11 mm fits easily; leaves 1.4 mm skin)
    btn_pocket = s3d.cylinder("btn_pocket", 20.5, H_CAP - 1.4 + 0.2)
    s3d.at(btn_pocket, z=-0.2)
    s3d.cut(cap, btn_pocket)

    # Deep INMP441 mic pocket (Ø14.5 mm at y=+14.0 mm -> 1.15 mm outer rim intact, only 1.0 mm skin to air!)
    mic_pocket = s3d.cylinder("mic_pocket", 14.5, H_CAP - 1.0 + 0.2)
    s3d.at(mic_pocket, x=0.0, y=14.0, z=-0.2)
    s3d.cut(cap, mic_pocket)

    # Short 1.0 mm acoustic hole (Ø3.2 mm) straight into the mic membrane
    mic_pinhole = s3d.cylinder("mic_pinhole", 3.2, H_CAP + 2.0)
    s3d.at(mic_pinhole, x=0.0, y=14.0, z=-1.0)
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

    for d in (STL_V3, DOC_V3):
        bpy.ops.wm.stl_export(
            filepath=os.path.join(d, filename),
            export_selected_objects=True,
            global_scale=1.0,
            ascii_format=False,
        )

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


def verify_vertical_screw_channels(parts_map):
    """Raycast straight UP along all 3 screw axes from Z=-5 to Z=Z_TOP_BUN + SCREW_PILOT_DEPTH - 0.5."""
    bpy.context.view_layer.update()
    pass_parts = ["01_bottom_bun", "02_tomato_ring", "03a_patty_body", "04_lettuce_layer", "05_cheese_layer"]
    for i, (sx, sy) in enumerate(SCREW_PTS):
        for pname in pass_parts:
            ob = parts_map[pname]
            # Transform world ray into object local space
            inv = ob.matrix_world.inverted()
            orig_l = inv @ Vector((sx, sy, -5.0))
            end_l = inv @ Vector((sx, sy, 120.0))
            dir_l = (end_l - orig_l).normalized()
            hit, loc, _, _ = ob.ray_cast(orig_l, dir_l, distance=130.0)
            assert not hit, f"Screw #{i} ({sx:.1f},{sy:.1f}) hits {pname} at local {loc}!"
        # Verify top bun pilot hole is open up to Z_TOP_BUN + 13.5 mm and closed above 14.5 mm
        tb = parts_map["06_top_bun"]
        inv = tb.matrix_world.inverted()
        orig_l = inv @ Vector((sx, sy, Z_TOP_BUN - 1.0))
        hit, loc, _, _ = tb.ray_cast(orig_l, Vector((0, 0, 1)), distance=25.0)
        assert hit and 13.5 <= loc.z <= 14.5, f"Top bun pilot #{i} unexpected stop at z={loc.z if hit else None}"
    print("  Vertical 3-screw channel check: ALL 3 channels 100% clear through 5 layers & stop at 14.0 mm pilot in top bun!")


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
        (p3b, "03b_patty_elec_deck.stl", False),
        (p4, "04_lettuce_layer.stl", False),
        (p5, "05_cheese_layer.stl", False),
        (p6, "06_top_bun.stl", False),
        (p7, "07_top_button_cap.stl", True),
    ]
    if not exploded:
        verify_vertical_screw_channels({p[0].name: p[0] for p in parts})

    root = s3d.assembly("bk_burger_speaker_v3", *[p[0] for p in parts])
    return root, parts


if __name__ == "__main__":
    print("Building BK Burger Speaker v3 (3x vertical screws + interlocking stack)...")
    root, parts = build_all(exploded=False)
    for ob, fname, flip in parts:
        export_stl_mm(ob, fname, flip_180=flip)

    seeds_src = os.path.expanduser("~/projects/bk-speaker/cad/out/stl/08_sesame_seeds_x60.stl")
    if os.path.exists(seeds_src):
        for d in (STL_V3, DOC_V3):
            shutil.copy2(seeds_src, os.path.join(d, "08_sesame_seeds_x60.stl"))

    s3d.export(root, os.path.join(OUT_V3, "burger_speaker_v3_assembly.glb"))

    exp_root, _ = build_all(exploded=True)
    s3d.export(exp_root, os.path.join(OUT_V3, "burger_speaker_v3_exploded.glb"))
    print("ALL V3 CHECKS PASSED.")
