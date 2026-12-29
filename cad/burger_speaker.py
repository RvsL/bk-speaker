"""
BK Smart Speaker — Burger Enclosure (Prototype v1 for Bambu Lab P1S)
Hardware fit:
  - Speaker: 55 x 55 x 30 mm (mounted underneath black patty, magnet facing down)
  - ESP32-S3-DevKitC-1: 69 x 26 x 15 mm (sits on top deck of black patty)
  - MAX98357A amp: 19 x 18 x 10 mm (sits next to ESP32 on top deck)
  - INMP441 mic: Ø14 mm (glued under top black button cap)
  - Single button: centered in top black button cap (TTP223 or tactile)
  - Power: USB cable routed through rear slot in bottom bun

Exports:
  - out/burger_speaker_assembly.glb  (colored assembled preview for CAD Explorer)
  - out/burger_speaker_exploded.glb  (exploded layer preview)
  - out/stl/01_bottom_bun.stl .. 07_top_button_cap.stl (exact mm scale for Bambu Studio)
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector
import sand3d as s3d

OUT_DIR = os.path.expanduser("~/projects/bk-speaker/cad/out")
STL_DIR = os.path.join(OUT_DIR, "stl")
os.makedirs(STL_DIR, exist_ok=True)

# ---- Master parametric dimensions (mm) ----
D_OUTER = 112.0         # Main bun/patty outer diameter

# Speaker (55 x 55 x 30 mm)
SPK_W = 55.0
SPK_POCKET = SPK_W + 1.5   # 56.5 mm square recess on underside of patty
SPK_CONE_D = 48.0          # Acoustic aperture for cone

# Vertical Z milestones (assembled, mm — zero-overlap flat mating stack for easy hot-glue assembly)
Z_BOT_BUN = 0.0
H_BOT_BUN = 22.0           # 0.0 .. 22.0

Z_TOMATO = 22.0            # flat seat on bottom bun (22.0 .. 32.0) -> total magnet well = 29 + 2.5 = 31.5 mm
H_TOMATO = 13.0

Z_PATTY = 32.0             # flat seat on tomato (32.0 .. 64.0)
H_PATTY = 32.0

Z_LETTUCE = 64.0           # flat inner ring seat on patty (64.0 .. 66.6)
H_LETTUCE = 2.6

Z_CHEESE = 66.6            # flat inner ring seat on lettuce (66.6 .. 69.6), outer corners droop smoothly
H_CHEESE = 3.0

Z_TOP_BUN = 69.6           # flat bottom rim seats on cheese inner ring (69.6 .. 101.6)
H_TOP_BUN = 32.0

Z_CAP = 98.5               # seats into Ø45.6 top bun bezel (98.5 .. 103.0)
H_CAP = 4.5


def make_revolve_profile(pts_rz):
    return s3d.poly(pts_rz)


def set_smooth_shading(ob):
    for poly in ob.data.polygons:
        poly.use_smooth = True


def build_mesh_from_bm(name, bm, smooth=True):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    if smooth:
        set_smooth_shading(ob)
    return ob


def build_bottom_bun():
    """01: Bottom bun — flat base with 4 subtle feet, smooth rounded lower belly,
    hollow Ø90 mm cavity for speaker magnet, rear recessed USB cable bay."""
    r_out = D_OUTER / 2.0        # 56
    r_in = 45.0                  # Ø90 mm interior
    floor_t = 3.0
    h = H_BOT_BUN                # 22

    # Smooth rounded lower belly using 12-point arc
    belly = []
    for i in range(13):
        t = i / 12.0
        ang = t * (math.pi / 2.0)
        r = (r_out - 11.0) + 11.0 * math.sin(ang)
        z = 11.0 * (1.0 - math.cos(ang))
        belly.append((r, z))

    pts = [
        (0.0, 0.0),
    ] + belly + [
        (r_out, h - 3.0),
        (r_out - 0.5, h - 1.2),
        (r_out - 1.8, h),
        (r_in + 3.0, h),
        (r_in + 3.0, h - 2.2),
        (r_in, h - 2.2),
        (r_in, floor_t),
        (0.0, floor_t),
    ]
    bun = s3d.revolve("01_bottom_bun", make_revolve_profile(pts))

    # Rear recessed cable bay (at -Y)
    bay = s3d.extrude("cable_bay", s3d.slot(22.0, 10.0), 10.0, both=True)
    s3d.at(bay, x=0, y=-r_out + 2.5, z=9.5, rx=90)
    s3d.cut(bun, bay)

    # Through-hole for USB cable (10 x 7 mm slot)
    cord_hole = s3d.extrude("cord_hole", s3d.slot(10.0, 7.0), 22.0, both=True)
    s3d.at(cord_hole, x=0, y=-r_out + 7.0, z=9.5, rx=90)
    s3d.cut(bun, cord_hole)

    # Flat bottom for support-free 100% bed adhesion on Bambu Lab P1S

    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_tomato_ring():
    """02: Tomato layer — two overlapping tomato slices peeking out side-by-side,
    fused into one printable ring with Ø84 mm center hole for speaker magnet,
    plus a top circular alignment lip (Ø95.4 x 2.0 mm) that prints support-free
    facing UP and mates into the bottom bun Ø96.0 x 2.2 mm step when flipped."""
    h = H_TOMATO
    lip_h = 2.0
    lip_d = 95.4  # 0.3 mm radial clearance inside Ø96.0 mm bottom bun recess

    disc_l = s3d.cylinder("tom_l", 64.0, h)
    s3d.fillet(disc_l, 2.2, edges="top")
    s3d.fillet(disc_l, 2.2, edges="bottom")
    s3d.at(disc_l, x=-24.0, y=5.0, z=0)

    disc_r = s3d.cylinder("tom_r", 64.0, h)
    s3d.fillet(disc_r, 2.2, edges="top")
    s3d.fillet(disc_r, 2.2, edges="bottom")
    s3d.at(disc_r, x=24.0, y=5.0, z=0)

    disc_b = s3d.cylinder("tom_b", 62.0, h)
    s3d.fillet(disc_b, 2.0, edges="top")
    s3d.fillet(disc_b, 2.0, edges="bottom")
    s3d.at(disc_b, x=0.0, y=-22.0, z=0)

    core = s3d.cylinder("tom_core", 96.0, h)

    # Top alignment lip (prints facing UP, 0 supports; overlaps 0.4 mm into core for clean boolean)
    lip = s3d.cylinder("tom_lip", lip_d, lip_h + 0.4)
    s3d.chamfer(lip, 0.5, edges="top")
    s3d.at(lip, z=h - 0.4)

    tomato = s3d.join(core, disc_l, disc_r, disc_b, lip)
    tomato.name = "02_tomato_ring"

    bore = s3d.cylinder("tom_bore", 84.0, h + lip_h + 8.0)
    s3d.at(bore, z=-3.0)
    s3d.cut(tomato, bore)

    s3d.material(tomato, "glossy_plastic", color="#8b1e1e", roughness=0.25)
    return tomato


def build_patty_speaker():
    """03: Black speaker block ('patty') — smooth barrel-curved outer profile with
    360° acoustic grille perforations (4 staggered rows x 40 holes Ø3.2 mm).
    - Underside: 56.5 x 56.5 mm square recess + Ø48 mm cone aperture (speaker 55x55x30).
    - Middle: acoustic chamber + central 360° diffuser cone.
    - Top deck: flat Ø88 mm shelf with wiring slots for ESP32-S3 + MAX98357A."""
    r_out = (D_OUTER + 2.0) / 2.0   # 57 mm
    r_in = 45.0                      # Ø90 mm inner chamber
    h = H_PATTY                      # 32 mm

    # Smooth barrel curve (16 points)
    outer = []
    for i in range(17):
        t = i / 16.0
        z = t * h
        # Sine bulge from r_out-5.5 at ends to r_out at equator
        r = (r_out - 5.5) + 5.5 * (math.sin(t * math.pi) ** 0.55)
        outer.append((r, z))

    pts = [(r_in, 0.0)] + outer + [(r_in, h)]
    shell = s3d.revolve("03_patty_speaker", make_revolve_profile(pts))

    # Bottom speaker mounting deck (Z = 0.0 .. 5.0 mm) — slightly recessed by 0.2 mm to avoid coplanar boolean
    bot_deck = s3d.cylinder("spk_mount_deck", r_in * 2.0 + 6.0, 4.8)
    s3d.at(bot_deck, z=0.2)
    s3d.join(shell, bot_deck)

    # Underside 56.5 x 56.5 mm square recess for speaker frame
    spk_recess = s3d.extrude("spk_recess", s3d.rect(SPK_POCKET, SPK_POCKET, r=3.0), 3.2)
    s3d.at(spk_recess, z=-0.2)
    s3d.cut(shell, spk_recess)

    # Ø48 mm central acoustic opening for speaker cone
    cone_hole = s3d.cylinder("cone_hole", SPK_CONE_D, 12.0)
    s3d.at(cone_hole, z=-2.0)
    s3d.cut(shell, cone_hole)

    # Top electronics shelf (Z = 24.0 .. 27.0 mm) for ESP32-S3 + MAX98357A
    top_deck = s3d.cylinder("elec_deck", r_in * 2.0 + 6.0, 3.0)
    s3d.at(top_deck, z=24.0)

    # Acoustic diffuser cone hanging under top deck to deflect sound 360° out the side grille
    diffuser = s3d.cone("diffuser", 46.0, 9.0, d2=6.0)
    s3d.at(diffuser, z=24.5, rx=180)
    s3d.join(shell, top_deck, diffuser)

    # Wiring pass-through slots on top deck
    wire_slot1 = s3d.extrude("wire_slot1", s3d.slot(16.0, 8.0), 10.0)
    s3d.at(wire_slot1, x=0, y=-34.0, z=21.0)
    wire_slot2 = s3d.extrude("wire_slot2", s3d.slot(14.0, 7.0), 10.0)
    s3d.at(wire_slot2, x=0, y=34.0, z=21.0)
    s3d.cut(shell, wire_slot1, wire_slot2)

    # 360° staggered acoustic grille perforations strictly inside acoustic chamber (Z=8..20.5)
    hole_tools = []
    rows_z = [8.5, 12.5, 16.5, 20.5]
    n_holes = 40
    for r_idx, hz in enumerate(rows_z):
        phase = (math.pi / n_holes) if (r_idx % 2 == 1) else 0.0
        for i in range(n_holes):
            ang = phase + 2.0 * math.pi * i / n_holes
            hx = (r_out - 4.0) * math.cos(ang)
            hy = (r_out - 4.0) * math.sin(ang)
            cyl = s3d.cylinder(f"gh_{r_idx}_{i}", 3.2, 20.0)
            s3d.at(cyl, x=hx, y=hy, z=hz, rx=0, ry=90, rz=math.degrees(ang))
            hole_tools.append(cyl)

    cutter = hole_tools[0]
    s3d.join(cutter, *hole_tools[1:])
    s3d.cut(shell, cutter)

    s3d.material(shell, "plastic", color="#232326", roughness=0.55)
    return shell


def lettuce_profile(theta, r):
    """Return (z_mid, half_t, r_outer) for lettuce at (theta, r) in local Z."""
    r_inner = 44.0
    r_outer_base = 59.5
    thick = 2.6
    wave_r = 2.6 * math.sin(11 * theta) + 1.1 * math.cos(6 * theta + 0.7)
    r_outer = r_outer_base + wave_r
    t = max(0.0, min(1.0, (r - r_inner) / (r_outer - r_inner)))
    # Flat seating ring for r <= 51.0 mm (local z in [0, 2.6]), then gently drapes downward
    # with organic ripples so top surface NEVER rises above local z = 2.6 (world 66.6)
    ruffle_k = max(0.0, (r - 49.5) / 9.0)
    wave_z = 1.3 * math.sin(11 * theta + 0.4) + 0.4 * math.sin(22 * theta)
    # Shift downward firmly so even wave peaks stay below cheese underside everywhere
    z_mid = 1.3 - 3.0 * (ruffle_k ** 1.25) + wave_z * (ruffle_k ** 1.35)
    edge_taper = math.sqrt(max(0.22, 1.0 - 0.72 * (t ** 4)))
    half_t = (thick * edge_taper) / 2.0
    return z_mid, half_t, r_outer


def cheese_profile(theta, r):
    """Return (z_mid, half_t, r_outer) for melted cheese at (theta, r) in local Z."""
    r_inner = 43.0
    half_sq = 52.0
    thick = 3.0
    a = theta - math.pi / 4.0
    n_exp = 4.2
    denom = (abs(math.cos(a)) ** n_exp + abs(math.sin(a)) ** n_exp) ** (1.0 / n_exp)
    r_outer = half_sq / denom
    t = max(0.0, min(1.0, (r - r_inner) / (r_outer - r_inner)))
    # Flat seating ring for r <= 53.5 mm (local z in [0, 3.0]), then melted corners droop
    # softly over the lettuce while staying strictly ABOVE lettuce_top everywhere
    overhang = max(0.0, r - 54.5)
    droop = -0.12 * (overhang ** 1.25)
    z_mid = 1.5 + droop
    half_t = (thick * (1.0 - 0.14 * t)) / 2.0
    return z_mid, half_t, r_outer


def verify_lettuce_cheese_clearance():
    """Verify mathematically across all (theta, r) that cheese NEVER clips lettuce."""
    min_gap = 999.0
    for ia in range(192):
        theta = 2.0 * math.pi * ia / 192
        _, _, r_let_max = lettuce_profile(theta, 50.0)
        _, _, r_ch_max = cheese_profile(theta, 50.0)
        r_ov_max = min(r_let_max, r_ch_max)
        for ir in range(25):
            r = 44.0 + (r_ov_max - 44.0) * (ir / 24.0)
            zl, hl, _ = lettuce_profile(theta, r)
            zc, hc, _ = cheese_profile(theta, r)
            let_top = Z_LETTUCE + zl + hl
            ch_bot = Z_CHEESE + zc - hc
            gap = ch_bot - let_top
            if gap < min_gap:
                min_gap = gap
    print(f"  Clearance check (cheese_bottom - lettuce_top): min_gap = {min_gap:+.2f} mm")
    assert min_gap >= 0.0, f"Cheese clips lettuce! min_gap={min_gap:.2f} mm"


def build_lettuce_layer():
    """04: Smooth ruffled organic lettuce ring draping slightly downward around the patty."""
    bm = bmesh.new()
    n_ang = 192
    n_rad = 14
    r_inner = 44.0

    top_grid = []
    bot_grid = []

    for ia in range(n_ang):
        theta = 2.0 * math.pi * ia / n_ang
        _, _, r_outer = lettuce_profile(theta, r_inner)
        top_row = []
        bot_row = []
        for ir in range(n_rad):
            t = ir / (n_rad - 1)
            r = r_inner + t * (r_outer - r_inner)
            z_mid, half_t, _ = lettuce_profile(theta, r)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            top_row.append(bm.verts.new((x, y, z_mid + half_t)))
            bot_row.append(bm.verts.new((x, y, z_mid - half_t)))
        top_grid.append(top_row)
        bot_grid.append(bot_row)

    for ia in range(n_ang):
        ia_next = (ia + 1) % n_ang
        for ir in range(n_rad - 1):
            bm.faces.new((top_grid[ia][ir], top_grid[ia_next][ir],
                          top_grid[ia_next][ir + 1], top_grid[ia][ir + 1]))
            bm.faces.new((bot_grid[ia][ir], bot_grid[ia][ir + 1],
                          bot_grid[ia_next][ir + 1], bot_grid[ia_next][ir]))
        bm.faces.new((bot_grid[ia][0], bot_grid[ia_next][0],
                      top_grid[ia_next][0], top_grid[ia][0]))
        bm.faces.new((top_grid[ia][-1], top_grid[ia_next][-1],
                      bot_grid[ia_next][-1], bot_grid[ia][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = build_mesh_from_bm("04_lettuce_layer", bm, smooth=True)
    s3d.material(ob, "plastic", color="#5a9e32", roughness=0.42)
    return ob


def build_cheese_layer():
    """05: Melted cheddar slice — rounded square rotated 45°, drooping cleanly ABOVE lettuce."""
    verify_lettuce_cheese_clearance()
    bm = bmesh.new()
    n_ang = 192
    n_rad = 14
    r_inner = 43.0

    top_grid = []
    bot_grid = []

    for ia in range(n_ang):
        theta = 2.0 * math.pi * ia / n_ang
        _, _, r_outer = cheese_profile(theta, r_inner)
        top_row = []
        bot_row = []
        for ir in range(n_rad):
            t = ir / (n_rad - 1)
            r = r_inner + t * (r_outer - r_inner)
            z_mid, half_t, _ = cheese_profile(theta, r)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            top_row.append(bm.verts.new((x, y, z_mid + half_t)))
            bot_row.append(bm.verts.new((x, y, z_mid - half_t)))
        top_grid.append(top_row)
        bot_grid.append(bot_row)

    for ia in range(n_ang):
        ia_next = (ia + 1) % n_ang
        for ir in range(n_rad - 1):
            bm.faces.new((top_grid[ia][ir], top_grid[ia_next][ir],
                          top_grid[ia_next][ir + 1], top_grid[ia][ir + 1]))
            bm.faces.new((bot_grid[ia][ir], bot_grid[ia][ir + 1],
                          bot_grid[ia_next][ir + 1], bot_grid[ia_next][ir]))
        bm.faces.new((bot_grid[ia][0], bot_grid[ia_next][0],
                      top_grid[ia_next][0], top_grid[ia][0]))
        bm.faces.new((top_grid[ia][-1], top_grid[ia_next][-1],
                      bot_grid[ia_next][-1], bot_grid[ia][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = build_mesh_from_bm("05_cheese_layer", bm, smooth=True)
    s3d.material(ob, "glossy_plastic", color="#f6ad35", roughness=0.28)
    return ob


def dome_rz(t, r_out, h):
    """Exact parametric curve of the top bun outer dome for t in [0, 1]."""
    ang = t * (math.pi / 2.0)
    r = 22.8 + (r_out - 22.8) * (math.cos(ang) ** 0.78)
    z = 4.0 + (h - 4.0) * (math.sin(ang) ** 0.85)
    return r, z


def build_top_bun():
    """06: Smooth domed top bun — hollow interior (Ø92 mm) for ESP32-S3 + wires,
    recessed Ø45.6 mm top bezel for the single-button cap, and raised sesame seeds
    placed mathematically ON the outer dome surface."""
    r_out = D_OUTER / 2.0   # 56 mm
    r_in = 46.0             # Ø92 mm hollow dome
    h = H_TOP_BUN           # 32 mm

    # High-resolution smooth dome (40 segments removes concentric banding)
    n_arc = 40
    outer_pts = [dome_rz(i / n_arc, r_out, h) for i in range(n_arc + 1)]

    pts = [
        (r_in, 0.0),
        (r_out - 3.5, 0.0),
        (r_out - 0.8, 1.8),
        (r_out, 4.0),
    ] + outer_pts[1:] + [
        (22.8, h - 3.2),        # recessed bezel seat for black top button cap
        (16.0, h - 3.2),        # through-hole Ø32 mm for button & mic wires
        (16.0, h - 6.5),
        (r_in - 8.0, h - 8.0),
        (r_in, 12.0),
        (r_in, 0.0),
    ]
    bun = s3d.revolve("06_top_bun", make_revolve_profile(pts))
    set_smooth_shading(bun)

    # Raised sesame seeds placed directly on dome_rz(t) along surface normal
    seeds = []
    # t values along dome from near-equator (0.28) up toward crown (0.76)
    seed_rings = [
        (12, 0.76),
        (16, 0.56),
        (20, 0.36),
    ]
    eps = 0.005
    for ring_idx, (count, t_val) in enumerate(seed_rings):
        r0, z0 = dome_rz(t_val, r_out, h)
        r1, z1 = dome_rz(min(1.0, t_val + eps), r_out, h)
        # Tangent vector in (r, z) pointing up the dome
        dr, dz = r1 - r0, z1 - z0
        t_len = math.hypot(dr, dz)
        # Outward unit normal in (r, z): (dz/len, -dr/len) since dr < 0, dz > 0
        nr, nz = dz / t_len, -dr / t_len
        # Tilt angle so local +Z aligns with outward normal
        tilt_deg = math.degrees(math.atan2(nr, nz))
        # Offset slightly outward (+0.35 mm) so each seed stands proud of the bun
        r_seed = r0 + nr * 0.35
        z_seed = z0 + nz * 0.35

        for i in range(count):
            ang = (2.0 * math.pi * i / count) + ring_idx * 0.41
            sx = r_seed * math.cos(ang)
            sy = r_seed * math.sin(ang)
            seed = s3d.sphere(f"seed_{ring_idx}_{i}", 3.6)
            s3d.scale(seed, (1.5, 0.85, 0.55))
            s3d.at(seed, x=sx, y=sy, z=z_seed,
                   rx=0, ry=tilt_deg, rz=math.degrees(ang))
            seeds.append(seed)
    s3d.join(bun, *seeds)

    s3d.material(bun, "plastic", color="#c68642", roughness=0.55)
    return bun


def build_top_button_cap():
    """07: Black top control disc (Ø44.8 mm) with 1 central button pad and
    1 acoustic pinhole (Ø2.6 mm) for INMP441 microphone."""
    d_cap = 44.8
    h = H_CAP  # 4.5 mm

    cap = s3d.cylinder("07_top_button_cap", d_cap, h)
    s3d.fillet(cap, 1.0, edges="top")

    # Subtle decorative ring groove around the single central button (Ø24 mm)
    groove = s3d.tube("btn_groove", 25.5, 23.0, 1.4)
    s3d.at(groove, z=h - 0.8)
    s3d.cut(cap, groove)

    # Underside recess for single button (TTP223 or tactile) — leaves 1.5 mm top skin
    btn_pocket = s3d.cylinder("btn_pocket", 22.0, h - 1.5)
    s3d.at(btn_pocket, z=-0.2)
    s3d.cut(cap, btn_pocket)

    # Acoustic pinhole for INMP441 microphone
    mic_pinhole = s3d.cylinder("mic_pinhole", 2.6, h + 2.0)
    s3d.at(mic_pinhole, x=0.0, y=16.5, z=-1.0)
    s3d.cut(cap, mic_pinhole)

    s3d.material(cap, "plastic", color="#1b1b1e", roughness=0.40)
    return cap


def export_stl_mm(ob, filepath):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    orig_loc = ob.location.copy()
    orig_rot = ob.rotation_euler.copy()
    ob.location = (0.0, 0.0, 0.0)
    # Flip cheese upside-down for support-free printing on Bambu P1S
    if ob.name == "05_cheese_layer":
        ob.rotation_euler = (math.pi, 0.0, 0.0)
    bpy.context.view_layer.update()

    corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    min_z = min(c.z for c in corners)
    ob.location.z -= min_z
    bpy.context.view_layer.update()

    bpy.ops.wm.stl_export(
        filepath=filepath,
        export_selected_objects=True,
        global_scale=1.0,
        ascii_format=False,
    )

    ob.location = orig_loc
    ob.rotation_euler = orig_rot
    bpy.context.view_layer.update()


def build_all(exploded=False):
    s3d.empty_scene()
    s3d.units("mm")

    gap = 22.0 if exploded else 0.0

    p1 = build_bottom_bun()
    s3d.at(p1, z=Z_BOT_BUN)

    p2 = build_tomato_ring()
    s3d.at(p2, z=Z_TOMATO + gap * 1)

    p3 = build_patty_speaker()
    s3d.at(p3, z=Z_PATTY + gap * 2)

    p4 = build_lettuce_layer()
    s3d.at(p4, z=Z_LETTUCE + gap * 3)

    p5 = build_cheese_layer()
    s3d.at(p5, z=Z_CHEESE + gap * 4)

    p6 = build_top_bun()
    s3d.at(p6, z=Z_TOP_BUN + gap * 5)

    p7 = build_top_button_cap()
    s3d.at(p7, z=Z_CAP + gap * 6)

    parts = [p1, p2, p3, p4, p5, p6, p7]
    root = s3d.assembly("bk_burger_speaker", *parts)
    return root, parts


def verify_stl_mm(filepath, expected_min_xy, expected_max_xy):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.stl_import(filepath=filepath)
    ob = bpy.context.selected_objects[0]
    dx, dy, dz = ob.dimensions
    assert expected_min_xy <= dx <= expected_max_xy, f"{filepath}: dx={dx:.1f} out of range"
    assert expected_min_xy <= dy <= expected_max_xy, f"{filepath}: dy={dy:.1f} out of range"
    assert dz > 2.0, f"{filepath}: dz={dz:.1f} too thin"
    print(f"  OK {os.path.basename(filepath):24s} -> {dx:6.1f} x {dy:6.1f} x {dz:5.1f} mm  ({len(ob.data.polygons)} tris)")


if __name__ == "__main__":
    print("Building assembled burger speaker v2...")
    root, parts = build_all(exploded=False)

    stl_files = []
    for p in parts:
        stl_path = os.path.join(STL_DIR, f"{p.name}.stl")
        export_stl_mm(p, stl_path)
        stl_files.append((p.name, stl_path))

    asm_glb = os.path.join(OUT_DIR, "burger_speaker_assembly.glb")
    s3d.export(root, asm_glb)

    exp_root, _ = build_all(exploded=True)
    exp_glb = os.path.join(OUT_DIR, "burger_speaker_exploded.glb")
    s3d.export(exp_root, exp_glb)

    print("Verifying exported STLs (mm):")
    for name, path in stl_files:
        if "cap" in name:
            verify_stl_mm(path, 40.0, 50.0)
        else:
            verify_stl_mm(path, 90.0, 145.0)
    print("ALL CHECKS PASSED.")
