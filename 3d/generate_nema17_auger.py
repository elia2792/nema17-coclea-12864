"""
Generatore STL manifold v2 — VERSIONE COMPATTA ALL-IN-ONE (100% watertight, ZERO supporti)
DOSATORE A COCLEA NEMA 17 CON CONSOLE INTEGRATA (Arduino Mega + RAMPS 1.4 + LCD 2004)

Un unico blocchetto da banco (164 x 128 mm, come un ChargeMaster commerciale!) che integra:
- Frontale inclinato a 45° con guide ad incastro per il display Prusa LCD 2004 (150 x 63 mm)
- Vano interno chiuso e ventilato per Arduino Mega 2560 + RAMPS 1.4 + cavi piatti EXP1/EXP2
- Coperchio superiore ad incastro con culla +4° per NEMA 17 + Canna Coclea orientati verso SINISTRA
  (cosi' il display guarda TE frontalmente mentre il beccuccio scarica a sinistra dritto nel piattino Lee!)
- Beccuccio discendente a 45° antivento che accompagna la polvere a ~50 mm d'altezza sopra il piattino Lee.

Pezzi generati (tutti 0% supporti su Bambu Lab P1P):
1. 01_auger_screw.stl          : Coclea elicoidale Ø15.4 mm (passo 14 mm, innesto albero D 5 mm NEMA 17)
2. 02_auger_barrel.stl         : Canna verticale Ø16.15 mm + flangia NEMA 17 (31x31 mm M3)
3. 03_hopper_funnel.stl        : Tramoggia superiore (~1.050 grani = 48+ colpi .223 Rem)
4. 04_hopper_lid.stl           : Coperchio antipolvere tramoggia
5. 05_console_box_lcd2004.stl  : Scatola console All-In-One (vano Mega+RAMPS + slitta 45° per LCD 2004)
6. 06_top_cradle_lid.stl       : Coperchio superiore con culla +4° per NEMA 17 + Canna verso sinistra
7. 07_drop_spout_nozzle.stl    : Beccuccio discendente antivento a 45° verso il piattino Lee
"""

import os
import struct
import numpy as np


def verify_and_write_stl(path, tris):
    edge_counts = {}
    for tri in tris:
        pts = [tuple(np.round(p, 4)) for p in tri]
        for a, b in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[2], pts[0])):
            edge_counts[(a, b)] = edge_counts.get((a, b), 0) + 1

    unmatched = sum(1 for (a, b), c in edge_counts.items() if edge_counts.get((b, a), 0) != c)
    v0, v1, v2 = tris[:, 0, :], tris[:, 1, :], tris[:, 2, :]
    cross = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(cross, axis=1, keepdims=True)
    unit_normals = np.divide(cross, norms, out=np.zeros_like(cross), where=norms > 0)
    vol_mm3 = np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0

    mins = tris.reshape(-1, 3).min(axis=0)
    maxs = tris.reshape(-1, 3).max(axis=0)
    size = maxs - mins

    assert unmatched == 0, f"Mesh non chiusa ({os.path.basename(path)}): {unmatched} bordi spaiati!"
    assert vol_mm3 > 0, f"Volume non valido ({os.path.basename(path)}): {vol_mm3}"

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        header = b"Compact All-In-One NEMA17 Auger Console".ljust(80, b"\x00")[:80]
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for n, t in zip(unit_normals, tris):
            f.write(
                struct.pack(
                    "<12fH",
                    float(n[0]), float(n[1]), float(n[2]),
                    float(t[0, 0]), float(t[0, 1]), float(t[0, 2]),
                    float(t[1, 0]), float(t[1, 1]), float(t[1, 2]),
                    float(t[2, 0]), float(t[2, 1]), float(t[2, 2]),
                    0,
                )
            )

    est_g = (vol_mm3 / 1000.0) * 1.24 * 0.45
    print(
        f"OK {os.path.basename(path)}: {len(tris)} tri | "
        f"{size[0]:.1f}x{size[1]:.1f}x{size[2]:.1f} mm | "
        f"vol={vol_mm3/1000:.1f} cm3 (~{est_g:.0f}g PLA) | watertight=SI"
    )


def grid_to_triangles(xs, ys, zs, solid):
    tris = []

    def add_quad(v0, v1, v2, v3):
        tris.append((v0, v1, v2))
        tris.append((v0, v2, v3))

    padded_x = np.pad(solid, ((1, 1), (0, 0), (0, 0)), constant_values=False)
    for i, j, k in np.argwhere(solid & ~padded_x[:-2, :, :]):
        x = xs[i]
        add_quad((x, ys[j], zs[k]), (x, ys[j], zs[k + 1]), (x, ys[j + 1], zs[k + 1]), (x, ys[j + 1], zs[k]))
    for i, j, k in np.argwhere(solid & ~padded_x[2:, :, :]):
        x = xs[i + 1]
        add_quad((x, ys[j], zs[k]), (x, ys[j + 1], zs[k]), (x, ys[j + 1], zs[k + 1]), (x, ys[j], zs[k + 1]))

    padded_y = np.pad(solid, ((0, 0), (1, 1), (0, 0)), constant_values=False)
    for i, j, k in np.argwhere(solid & ~padded_y[:, :-2, :]):
        y = ys[j]
        add_quad((xs[i], y, zs[k]), (xs[i + 1], y, zs[k]), (xs[i + 1], y, zs[k + 1]), (xs[i], y, zs[k + 1]))
    for i, j, k in np.argwhere(solid & ~padded_y[:, 2:, :]):
        y = ys[j + 1]
        add_quad((xs[i], y, zs[k]), (xs[i], y, zs[k + 1]), (xs[i + 1], y, zs[k + 1]), (xs[i + 1], y, zs[k]))

    padded_z = np.pad(solid, ((0, 0), (0, 0), (1, 1)), constant_values=False)
    for i, j, k in np.argwhere(solid & ~padded_z[:, :, :-2]):
        z = zs[k]
        add_quad((xs[i], ys[j], z), (xs[i], ys[j + 1], z), (xs[i + 1], ys[j + 1], z), (xs[i + 1], ys[j], z))
    for i, j, k in np.argwhere(solid & ~padded_z[:, :, 2:]):
        z = zs[k + 1]
        add_quad((xs[i], ys[j], z), (xs[i + 1], ys[j], z), (xs[i + 1], ys[j + 1], z), (xs[i], ys[j + 1], z))

    return np.array(tris, dtype=np.float64)


def unique_sorted(vals):
    return np.unique(np.round(np.array(vals, dtype=np.float64), 4))


def build_auger_screw(out_path):
    nz = 266
    nth = 72
    zs = np.linspace(0.0, 106.0, nz)
    thetas = np.linspace(0.0, 2.0 * np.pi, nth, endpoint=False)

    R_collar = 7.75
    R_core = 4.20
    R_crest = 7.70
    pitch = 14.0

    r_out = np.zeros((nz, nth), dtype=np.float64)
    for iz, z in enumerate(zs):
        if z <= 18.0:
            r_out[iz, :] = R_collar
        elif z <= 21.6:
            u = (z - 18.0) / 3.6
            r_out[iz, :] = R_collar - u * (R_collar - R_core)
        else:
            env_in = np.clip((z - 21.6) / 4.0, 0.0, 1.0)
            env_out = np.clip((103.5 - z) / 4.0, 0.0, 1.0)
            amp = (R_crest - R_core) * min(env_in, env_out)

            phi = ((z - 21.6) / pitch - thetas / (2.0 * np.pi)) % 1.0
            prof = np.zeros_like(phi)
            m1 = (phi >= 0.38) & (phi < 0.64)
            prof[m1] = (phi[m1] - 0.38) / 0.26
            m2 = (phi >= 0.64) & (phi < 0.74)
            prof[m2] = 1.0
            m3 = phi >= 0.74
            prof[m3] = 1.0 - (phi[m3] - 0.74) / 0.26

            base_r = R_core if z <= 103.5 else R_core - (z - 103.5) / 2.5 * 1.2
            r_out[iz, :] = base_r + amp * prof

    r_in = np.full(nth, 2.65, dtype=np.float64)
    for ith, th in enumerate(thetas):
        st = np.sin(th)
        if st > 1e-3:
            r_in[ith] = min(2.65, 2.12 / st)

    tris = []

    def add_quad(v0, v1, v2, v3):
        tris.append((v0, v1, v2))
        tris.append((v0, v2, v3))

    def pt_out(iz, ith):
        r = r_out[iz, ith]
        th = thetas[ith]
        return (r * np.cos(th), r * np.sin(th), zs[iz])

    for iz in range(nz - 1):
        for ith in range(nth):
            jth = (ith + 1) % nth
            add_quad(pt_out(iz, ith), pt_out(iz, jth), pt_out(iz + 1, jth), pt_out(iz + 1, ith))

    top_center = (0.0, 0.0, zs[-1])
    for ith in range(nth):
        jth = (ith + 1) % nth
        tris.append((top_center, pt_out(nz - 1, ith), pt_out(nz - 1, jth)))

    z_hole_top = 17.0
    nz_hole = 18
    zs_hole = np.linspace(0.0, z_hole_top, nz_hole)

    def pt_in(izh, ith):
        r = r_in[ith]
        th = thetas[ith]
        return (r * np.cos(th), r * np.sin(th), zs_hole[izh])

    for ith in range(nth):
        jth = (ith + 1) % nth
        add_quad(pt_out(0, jth), pt_out(0, ith), pt_in(0, ith), pt_in(0, jth))

    for izh in range(nz_hole - 1):
        for ith in range(nth):
            jth = (ith + 1) % nth
            add_quad(pt_in(izh, jth), pt_in(izh, ith), pt_in(izh + 1, ith), pt_in(izh + 1, jth))

    hole_apex = (0.0, 0.0, z_hole_top + 2.4)
    for ith in range(nth):
        jth = (ith + 1) % nth
        tris.append((hole_apex, pt_in(nz_hole - 1, jth), pt_in(nz_hole - 1, ith)))

    verify_and_write_stl(out_path, np.array(tris, dtype=np.float64))


def build_auger_barrel(out_path):
    R_bore = 8.35  # Ø16.7 mm interno -> 0.6 mm di gioco per lato per coclea Ø15.5 mm!
    grid_xy = np.linspace(-9.0, 9.0, 73)
    y_boss = np.linspace(11.0, 26.0, 31)
    z_throat = np.linspace(20.0, 52.0, 33)

    xs = unique_sorted(list(grid_xy) + [-22.0, -17.2, -15.5, -13.8, -13.0, -10.2, -6.5, 6.5, 10.2, 13.0, 13.8, 15.5, 17.2, 22.0])
    ys = unique_sorted(list(grid_xy) + list(y_boss) + [-22.0, -17.2, -15.5, -13.8, -13.0, -6.7, 13.0, 13.8, 15.5, 17.2, 22.0, 26.0])
    zs = unique_sorted([0.0, 2.5, 6.0, 18.0, 20.0, 52.0, 109.0, 112.0] + list(z_throat))

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")
    R_xy = np.hypot(X, Y)

    solid = (Z <= 6.0) & (np.abs(X) <= 22.0) & (np.abs(Y) <= 22.0)

    t_fl = np.clip((Z - 6.0) / 9.0, 0.0, 1.0)
    w_fl = 22.0 - 9.0 * t_fl
    solid |= (Z >= 6.0) & (Z <= 15.0) & (np.abs(X) <= w_fl) & (np.abs(Y) <= w_fl)
    solid |= (Z >= 6.0) & (Z <= 112.0) & (np.abs(X) <= 13.0) & (np.abs(Y) <= 13.0)

    y_tower = np.where(Z < 26.0, 13.0 + np.clip(Z - 13.0, 0.0, 13.0), 26.0)
    solid |= (Z >= 13.0) & (Z <= 48.0) & (np.abs(X) <= 13.0) & (Y >= 0.0) & (Y <= y_tower)

    solid &= ~((Z >= 6.0) & (R_xy <= R_bore))
    solid |= (Z >= 109.5) & (Z <= 112.0) & (R_xy <= R_bore) & (Y <= -6.7)

    solid &= ~((Z <= 2.5) & (R_xy <= 11.3))
    solid &= ~((Z >= 2.5) & (Z <= 6.0) & (R_xy <= R_bore))

    for mx in (-15.5, 15.5):
        for my in (-15.5, 15.5):
            solid &= ~((Z <= 15.0) & (np.hypot(X - mx, Y - my) <= 1.75))

    # Gola interna dalla sede tramoggia (Y=17) fino alla canna (Y=5)
    z_top_throat = 40.7 + 0.35 * np.clip(Y - 5.0, 0.0, 12.0)
    z_bot_throat = 27.5 - 0.35 * np.clip(Y - 5.0, 0.0, 12.0)
    solid &= ~((Y >= 5.0) & (Y <= 17.5) & (np.abs(X) <= 6.5) & (Z >= z_bot_throat) & (Z <= z_top_throat))

    # Sede dritta profonda 9 mm (Y=17..26) per collo tramoggia 20.0 x 19.6 mm (+0.3 mm gioco/lato)
    solid &= ~((Y >= 17.0) & (np.abs(X) <= 10.3) & (Z >= 24.0) & (Z <= 44.2))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_hopper_funnel(out_path):
    """
    03_hopper_funnel.stl — Tramoggia liscia poligonale (ZERO gradini voxel, ZERO supporti):
    - Collo dritto 20.0 x 19.6 mm lungo 9 mm (entra fino in fondo nella sede su 02_auger_barrel)
    - Svasatura liscia a 45° fino a 58 x 58 mm esterni (pareti 2.5 mm)
    """
    # Profilo chiuso a sezione rettangolare: anelli esterni (salendo) + anelli interni (scendendo)
    rings = [
        (0.0, 10.0, 9.8),
        (9.0, 10.0, 9.8),
        (29.0, 29.0, 29.0),
        (72.0, 29.0, 29.0),
        (72.0, 26.5, 26.5),
        (29.0, 26.5, 26.5),
        (9.0, 6.5, 6.5),
        (0.0, 6.5, 6.5),
    ]

    def ring_pts(z, hx, hy):
        return [(-hx, -hy, z), (hx, -hy, z), (hx, hy, z), (-hx, hy, z)]

    tris = []

    def add_quad(v0, v1, v2, v3):
        tris.append((v0, v1, v2))
        tris.append((v0, v2, v3))

    n_rings = len(rings)
    pts = [ring_pts(*r) for r in rings]
    for ir in range(n_rings):
        jr = (ir + 1) % n_rings
        for k in range(4):
            kn = (k + 1) % 4
            add_quad(pts[ir][k], pts[ir][kn], pts[jr][kn], pts[jr][k])

    verify_and_write_stl(out_path, np.array(tris, dtype=np.float64))


def build_hopper_lid(out_path):
    xs = unique_sorted([-30.0, -26.3, -24.3, 24.3, 26.3, 30.0])
    ys = unique_sorted([-30.0, -26.3, -24.3, 24.3, 26.3, 30.0])
    zs = unique_sorted([0.0, 2.4, 6.0])

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    solid = (Z <= 2.4) & (np.abs(X) <= 30.0) & (np.abs(Y) <= 30.0)
    rim = (Z >= 2.4) & (np.abs(X) <= 26.3) & (np.abs(Y) <= 26.3)
    rim &= ~((np.abs(X) <= 24.3) & (np.abs(Y) <= 24.3))
    solid |= rim

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_console_box_12864(out_path):
    """
    05_console_box_12864.stl — Scatola snella + 2 staffe con asole M3 per 12864 (ZERO supporti!):
    - Vano posteriore compatto (124 x 80 x 60 mm, interno 117.2 x 73.2 x 57.0 mm) per Mega + RAMPS 1.4.
    - Frontale snello senza plastica inutile: SOLO 2 staffe laterali inclinate a 38° (larghe 11 mm)
      con asole passanti M3 agli angoli per avvitare saldamente il display 12864 (93 x 87 mm) con 4 viti M3!
      Tutto il centro tra le due staffe e' aperto: spazio totale per EXP1/EXP2, buzzer e slot SD!
    """
    y_front = np.linspace(-74.0, -14.0, 61)
    z_front = np.linspace(0.0, 60.0, 61)

    vents_x = []
    for vx in (-42.0, -28.0, -14.0, 0.0):
        vents_x.extend([vx - 1.8, vx + 1.8])

    xs = unique_sorted(
        [-62.0, -60.3, -58.6, -50.0, -45.5, -41.5, -39.0, 20.0, 39.0, 41.5, 45.5, 50.0, 58.6, 60.3, 62.0] + vents_x
    )
    ys = unique_sorted([-74.0, -68.0, -56.0, -32.0, -20.0, -14.0, -12.3, -10.6, 62.6, 64.3, 66.0] + list(y_front))
    zs = unique_sorted([0.0, 3.0, 6.0, 12.0, 52.0, 60.0, 63.5] + list(z_front))

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    solid = np.zeros_like(X, dtype=bool)

    # 1. Scatola posteriore per Arduino Mega + RAMPS 1.4 (X: -62..+62, Y: -14..+66, Z: 0..60)
    solid |= (Y >= -14.0) & (Y <= 66.0) & (Z <= 60.0)
    solid &= ~((np.abs(X) <= 58.6) & (Y >= -10.6) & (Y <= 62.6) & (Z >= 3.0))

    # Labbro perimetrale superiore per coperchio 06_top_cradle_lid
    rim = (Z >= 60.0) & (Z <= 63.5) & (Y >= -14.0) & (Y <= 66.0)
    rim &= ~((np.abs(X) <= 60.3) & (Y >= -12.3) & (Y <= 64.3))
    solid |= rim

    # Passacavo posteriore U-slot + feritoie ventilazione
    solid &= ~((X >= 20.0) & (X <= 42.0) & (Y >= 62.6) & (Z >= 12.0))
    for vx in (-42.0, -28.0, -14.0, 0.0):
        solid &= ~((np.abs(X - vx) <= 1.8) & (Y >= 62.6) & (Z >= 12.0) & (Z <= 52.0))

    # 2. Due sole staffe laterali snelle a 38° per fissare la PCB 12864 con 4 viti M3 (|X| in [39.0, 50.0])
    #    Nessun fondo/plastica piena in mezzo: spazio aperto completo dietro al display!
    in_staffe_y = (Y >= -74.0) & (Y <= -14.0)
    in_staffe_x = (np.abs(X) >= 39.0) & (np.abs(X) <= 50.0)
    z_slope = 0.78 * Y + 64.0  # a Y=-74 -> Z=6.3 mm; a Y=-14 -> Z=53.1 mm
    # Profilo triangolare leggero (poggia a terra Z=0..6 dietro/sotto, sale inclinato a 38° con spessore ~6 mm)
    solid |= in_staffe_y & in_staffe_x & (Z <= z_slope) & ((Z >= (z_slope - 7.5)) | (Z <= 5.5))

    # 4 asole passanti verticali per viti M3 (|X| in [41.5, 45.5]):
    # - 2 basse (Y in [-68, -56])
    # - 2 alte  (Y in [-32, -20])
    asola_x = (np.abs(X) >= 41.5) & (np.abs(X) <= 45.5)
    solid &= ~(asola_x & (Y >= -68.0) & (Y <= -56.0))
    solid &= ~(asola_x & (Y >= -32.0) & (Y <= -20.0))

    # Finestra passacavi EXP1/EXP2 nella parete frontale del vano RAMPS (|X| <= 36, Z in [6, 52])
    solid &= ~((Y >= -14.5) & (Y <= -10.0) & (np.abs(X) <= 36.0) & (Z >= 6.0) & (Z <= 52.0))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_top_cradle_lid(out_path):
    """
    06_top_cradle_lid.stl — PEZZO UNICO (02 + 06 fusi insieme: Coperchio + Flangia NEMA 17 + Canna Coclea):
    - Piastra coperchio piana (119.8 x 75.8 x 3.4 mm) che chiude il vano RAMPS 1.4 e blocca il display 12864.
    - Sede bassa pulita per NEMA 17 a destra (X = +4 .. +48), imbullonato con 4 viti M3 alla flangia integrata.
    - Canna coclea integrata e fusa sul coperchio (asse inclinato +4° verso -X, foro a goccia 0% sag,
      punta 26x26 mm sporgente a sinistra fino a X = -108 mm con scarico rivolto in basso -Z).
    - Sede tramoggia dritta profonda 9 mm rivolta verso l'alto (+Z) a X = -30 mm per 03_hopper_funnel.stl.
    """
    x_grid = np.linspace(-108.0, 59.9, 169)
    y_grid = np.linspace(-23.0, 23.0, 93)
    z_grid = np.linspace(0.0, 62.0, 125)

    xs = unique_sorted(list(x_grid) + [-108.0, -105.5, -96.0, -59.9, -43.0, -40.3, -36.5, -23.5, -19.7, -17.0, -2.0, 1.5, 4.0, 48.0, 57.0, 59.9])
    ys = unique_sorted(list(y_grid) + [-37.9, -24.5, -22.0, -21.4, -17.25, -15.5, -13.75, -13.0, -10.1, -6.5, 6.5, 10.1, 13.0, 13.75, 14.0, 15.5, 17.25, 21.4, 22.0, 24.5, 28.0, 37.9])
    zs = unique_sorted(list(z_grid) + [0.0, 3.4])

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    # 1. Piastra coperchio piana (119.8 x 75.8 x 3.4 mm)
    solid = (X >= -59.9) & (X <= 59.9) & (Z <= 3.4)

    # Asse coclea lungo -X (sale di +4° andando da destra verso sinistra)
    z_axis = 28.0 + (26.0 - X) * 0.070

    # 2. Sede bassa pulita per NEMA 17 a destra (X in [+4, +48])
    z_nema_floor = z_axis - 21.4
    in_nema_x = (X >= 4.0) & (X <= 48.0)
    solid |= in_nema_x & (np.abs(Y) <= 24.5) & (Z <= z_nema_floor + 12.0)
    solid &= ~(in_nema_x & (np.abs(Y) <= 21.4) & (Z >= z_nema_floor))

    # 3. Flangia NEMA 17 integrata (X in [-2, +4], 44x44 mm, fusa fino al coperchio Z=0)
    in_flange_x = (X >= -2.0) & (X <= 4.0)
    solid |= in_flange_x & (np.abs(Y) <= 22.0) & (Z <= z_axis + 22.0)
    # Raccordo smussato dalla flangia alla canna (X in [-10, -2])
    t_fl = np.clip((-2.0 - X) / 8.0, 0.0, 1.0)
    w_fl = 22.0 - 9.0 * t_fl
    solid |= (X >= -10.0) & (X <= -2.0) & (np.abs(Y) <= w_fl) & (Z <= z_axis + w_fl) & (Z >= np.where(X >= -59.9, 0.0, z_axis - w_fl))

    # 4. Canna coclea integrata (X in [-108, -2], sezione 26x26 mm, fusa sul coperchio fino a X=-59.9)
    in_bar_x = (X >= -108.0) & (X <= -2.0)
    z_bar_bot = np.where(X >= -59.9, 0.0, z_axis - 13.0)
    solid |= in_bar_x & (np.abs(Y) <= 13.0) & (Z >= z_bar_bot) & (Z <= z_axis + 13.0)

    # 5. Torretta sede tramoggia rivolta verso l'alto (+Z) centrata a X = -30 mm
    solid |= (X >= -43.0) & (X <= -17.0) & (np.abs(Y) <= 13.0) & (Z >= z_axis) & (Z <= z_axis + 26.0)

    # 6. Scavo foro coclea (Ø16.7 mm con tetto a goccia 45° per stampa pulita) da X=+4 a X=-108
    R_bore = 8.35
    dZ = Z - z_axis
    in_circle = np.hypot(Y, dZ) <= R_bore
    in_teardrop = (dZ >= 0.0) & ((np.abs(Y) + dZ) <= R_bore * 1.414)
    bore = (X >= -108.0) & (X <= 4.0) & (in_circle | in_teardrop)
    solid &= ~bore

    # Tappo di chiusura in punta (X in [-108, -105.5]) tranne bocca di scarico verso il basso (-Z)
    solid |= (X >= -108.0) & (X <= -105.5) & (np.abs(Y) <= 13.0) & (Z >= z_axis - 6.7) & (Z <= z_axis + 13.0)
    # Finestra di scarico inferiore verso il basso (-Z) nella punta (X in [-108, -96])
    solid &= ~((X >= -108.0) & (X <= -96.0) & (np.abs(Y) <= 7.0) & (Z <= z_axis - 4.0) & (Z >= z_axis - 13.0))

    # 7. Sede centraggio NEMA 17 (Ø22.6 mm, profonda 2.5 mm sul lato +X della flangia)
    solid &= ~((X >= 1.5) & (X <= 4.0) & (np.hypot(Y, dZ) <= 11.3))

    # 8. 4 fori M3 passanti sulla flangia (X in [-3, +4])
    for my in (-15.5, 15.5):
        for mz in (-15.5, 15.5):
            solid &= ~((X >= -3.0) & (X <= 4.0) & (np.hypot(Y - my, dZ - mz) <= 1.75))

    # 9. Gola tramoggia + sede dritta profonda 9 mm per 03_hopper_funnel.stl (collo 20.0 x 19.6 mm)
    solid &= ~((X >= -36.5) & (X <= -23.5) & (np.abs(Y) <= 6.5) & (Z >= z_axis + 4.0) & (Z <= z_axis + 17.5))
    solid &= ~((X >= -40.3) & (X <= -19.7) & (np.abs(Y) <= 10.1) & (Z >= z_axis + 17.0) & (Z <= z_axis + 26.5))

    # 10. Foro passacavo NEMA 17 nel coperchio dietro il motore (X in [+48, +57], Y in [+14, +28])
    solid &= ~((X >= 48.0) & (X <= 57.0) & (Y >= 14.0) & (Y <= 28.0))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_drop_spout_nozzle(out_path):
    """
    07_drop_spout_nozzle.stl — Canalina di scarico liscia poligonale (ZERO gradini, ZERO supporti!):
    - Manicotto femmina robusto (32 x 32 mm, interno 26.6 x 26.6 mm, Z = 0..14 mm) con battuta interna.
    - Scivolo continuo a U (aperto sul lato +Y da rivolgere IN BASSO), rastremato e inclinato a ~42°:
      pareti spesse 2.8 mm, nessun gradino e nessun punto di rottura!
    """
    tris = []

    def add_quad(v0, v1, v2, v3):
        tris.append((v0, v1, v2))
        tris.append((v0, v2, v3))

    def rect_pts(z, hx, hy):
        return [(-hx, -hy, z), (hx, -hy, z), (hx, hy, z), (-hx, hy, z)]

    # 1. Manicotto inferiore chiuso (Z = 0..14 mm) con battuta interna a Z = 12..14 mm
    # Costruiamo il canale interno fino a Z = 14 e il raccordo superiore a Z = 14..36 in un'unica mesh chiusa:
    # Base manicotto: anello chiuso Z = 0..14
    sleeve_rings = [
        (0.0, 16.0, 16.0),
        (14.0, 16.0, 16.0),
        (14.0, 13.3, 13.3),
        (0.0, 13.3, 13.3),
    ]
    s_pts = [rect_pts(*r) for r in sleeve_rings]
    for ir in range(4):
        jr = (ir + 1) % 4
        for k in range(4):
            kn = (k + 1) % 4
            add_quad(s_pts[ir][k], s_pts[ir][kn], s_pts[jr][kn], s_pts[jr][k])

    # 2. Scivolo a U sovrapposto di 2 mm sul manicotto (Z = 12..36 mm) -> corpo unico solidissimo!
    # Sezione a U aperta verso +Y: 8 punti in senso antiorario attorno al profilo U
    def u_section(z):
        t = (z - 12.0) / 24.0
        wx_out = 16.0 - 6.0 * t        # da 16.0 a 10.0 mm (20 mm esterni in punta)
        wx_in = wx_out - 2.8           # parete laterale 2.8 mm -> interno 14.4 mm
        y_back_out = -16.0 + 18.0 * t  # parete posteriore scivola in avanti fino a +2.0 mm
        y_back_in = y_back_out + 2.8   # parete posteriore spessa 2.8 mm
        y_front = 16.0                 # bordi laterali arrivano fino a Y = +16.0 (aperto verso +Y)
        return [
            (-wx_out, y_front, z),
            (-wx_out, y_back_out, z),
            (wx_out, y_back_out, z),
            (wx_out, y_front, z),
            (wx_in, y_front, z),
            (wx_in, y_back_in, z),
            (-wx_in, y_back_in, z),
            (-wx_in, y_front, z),
        ]

    sec_bot = u_section(12.0)
    sec_top = u_section(36.0)
    n_u = 8

    # Pareti laterali della U tra Z=12 e Z=36
    for k in range(n_u):
        kn = (k + 1) % n_u
        add_quad(sec_bot[k], sec_bot[kn], sec_top[kn], sec_top[k])

    # Tappo inferiore della U a Z=12 (triangolato in 6 quad/tri senza buchi)
    def cap_u(sec, reverse=False):
        quads = [
            (0, 1, 6, 7),  # braccio sinistro
            (1, 2, 5, 6),  # dorso
            (2, 3, 4, 5),  # braccio destro
        ]
        for a, b, c, d in quads:
            if reverse:
                add_quad(sec[d], sec[c], sec[b], sec[a])
            else:
                add_quad(sec[a], sec[b], sec[c], sec[d])

    cap_u(sec_bot, reverse=True)
    cap_u(sec_top, reverse=False)

    verify_and_write_stl(out_path, np.array(tris, dtype=np.float64))


if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    build_auger_screw(os.path.join(base_dir, "01_auger_screw.stl"))
    build_auger_barrel(os.path.join(base_dir, "02_auger_barrel.stl"))
    build_hopper_funnel(os.path.join(base_dir, "03_hopper_funnel.stl"))
    build_hopper_lid(os.path.join(base_dir, "04_hopper_lid.stl"))
    build_console_box_12864(os.path.join(base_dir, "05_console_box_12864.stl"))
    build_top_cradle_lid(os.path.join(base_dir, "06_top_cradle_lid.stl"))
    build_drop_spout_nozzle(os.path.join(base_dir, "07_drop_spout_nozzle.stl"))
