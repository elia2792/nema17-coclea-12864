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
    y_boss = np.linspace(11.0, 22.0, 23)
    z_throat = np.linspace(20.0, 52.0, 33)

    xs = unique_sorted(list(grid_xy) + [-22.0, -17.2, -15.5, -13.8, -13.0, -10.2, -6.5, 6.5, 10.2, 13.0, 13.8, 15.5, 17.2, 22.0])
    ys = unique_sorted(list(grid_xy) + list(y_boss) + [-22.0, -17.2, -15.5, -13.8, -13.0, -6.7, 13.0, 13.8, 15.5, 17.2, 22.0])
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

    y_tower = np.where(Z < 24.0, 13.0 + np.clip(Z - 15.0, 0.0, 9.0), 22.0)
    solid |= (Z >= 15.0) & (Z <= 46.0) & (np.abs(X) <= 13.0) & (Y >= 0.0) & (Y <= y_tower)

    solid &= ~((Z >= 6.0) & (R_xy <= R_bore))
    solid |= (Z >= 109.5) & (Z <= 112.0) & (R_xy <= R_bore) & (Y <= -6.7)

    solid &= ~((Z <= 2.5) & (R_xy <= 11.3))
    solid &= ~((Z >= 2.5) & (Z <= 6.0) & (R_xy <= R_bore))

    for mx in (-15.5, 15.5):
        for my in (-15.5, 15.5):
            solid &= ~((Z <= 15.0) & (np.hypot(X - mx, Y - my) <= 1.75))

    z_top_throat = 44.0 - 0.4 * np.clip(22.0 - Y, 0.0, 16.0)
    z_bot_throat = 24.0 + 0.4 * np.clip(22.0 - Y, 0.0, 16.0)
    solid &= ~((Y >= 5.0) & (np.abs(X) <= 6.5) & (Z >= z_bot_throat) & (Z <= z_top_throat))

    z_sock_top = 44.5 - np.clip(22.0 - Y, 0.0, 5.0)
    z_sock_bot = 23.5 + np.clip(22.0 - Y, 0.0, 5.0)
    solid &= ~((Y >= 17.5) & (np.abs(X) <= 10.2) & (Z >= z_sock_bot) & (Z <= z_sock_top))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_hopper_funnel(out_path):
    z_ramp = np.linspace(10.0, 29.0, 25)
    xy_ramp = np.linspace(-29.0, 29.0, 59)
    xs = unique_sorted(list(xy_ramp) + [-29.0, -26.6, -10.0, -6.4, 6.4, 10.0, 26.6, 29.0])
    ys = unique_sorted(list(xy_ramp) + [-29.0, -26.6, -9.8, -6.4, 6.4, 9.8, 26.6, 29.0])
    zs = unique_sorted([0.0, 10.0, 29.0, 72.0] + list(z_ramp))

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    solid = (Z <= 10.0) & (np.abs(X) <= 10.0) & (np.abs(Y) <= 9.8)
    t = np.clip((Z - 10.0) / 19.0, 0.0, 1.0)
    hw_out = 10.0 + 19.0 * t
    solid |= (Z >= 10.0) & (Z <= 29.0) & (np.abs(X) <= hw_out) & (np.abs(Y) <= hw_out)
    solid |= (Z >= 29.0) & (Z <= 72.0) & (np.abs(X) <= 29.0) & (np.abs(Y) <= 29.0)

    solid &= ~((Z <= 10.0) & (np.abs(X) <= 6.4) & (np.abs(Y) <= 6.4))
    hw_in = 6.4 + 20.2 * t
    solid &= ~((Z >= 10.0) & (Z <= 29.0) & (np.abs(X) <= hw_in) & (np.abs(Y) <= hw_in))
    solid &= ~((Z >= 29.0) & (np.abs(X) <= 26.6) & (np.abs(Y) <= 26.6))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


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
    06_top_cradle_lid.stl — Coperchio superiore ad incastro (119.8 x 75.8 mm, Z=0 piatto, ZERO supporti!):
    - Chiude il vano RAMPS 1.4 e blocca dall'alto la PCB del display 12864!
    - Integra sopra la culla inclinata di +4° orientata verso SINISTRA (-X):
      * A destra (X = +4 .. +48): sede per NEMA 17 (42.8 mm)
      * A sinistra (X = -59.9 .. +4): sede per flangia 44 mm e canna 26 mm (02_auger_barrel),
        cosi' la punta della canna sporge ~36 mm a sinistra della console sopra il piattino della Lee!
    """
    x_slope = np.linspace(-59.9, 48.0, 39)
    z_slope = np.linspace(3.0, 36.0, 34)
    xs = unique_sorted([-59.9, -8.0, 4.0, 48.0, 57.0, 59.9] + list(x_slope))
    ys = unique_sorted([-37.9, -25.5, -22.3, -21.4, -17.0, -13.2, 13.2, 14.0, 17.0, 21.4, 22.3, 25.0, 25.5, 28.0, 37.9])
    zs = unique_sorted([0.0, 3.4, 36.0] + list(z_slope))

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    # Piastra coperchio piana (119.8 x 75.8 x 3.4 mm)
    solid = Z <= 3.4

    # Asse coclea lungo -X (sale di +4° andando da destra X=+26 verso sinistra!)
    z_axis = 25.5 + (26.0 - X) * 0.070

    # Culla NEMA 17 a destra (X in [+4, +48], |Y| <= 25.0)
    z_nema_floor = z_axis - 21.4
    in_nema_x = (X >= 4.0) & (X <= 48.0)
    solid |= in_nema_x & (np.abs(Y) <= 25.0) & (Z <= z_nema_floor + 16.0)
    solid &= ~(in_nema_x & (np.abs(Y) <= 21.4) & (Z >= z_nema_floor))

    # Culla flangia (X in [-8, +4]) e canna 26 mm (X in [-59.9, -8]) verso sinistra
    in_bar_x = X <= 4.0
    z_bar_floor = np.where(X >= -8.0, z_axis - 22.3, z_axis - 13.2)
    w_in = np.where(X >= -8.0, 22.3, 13.2)
    w_out = np.where(X >= -8.0, 25.5, 17.0)
    solid |= in_bar_x & (np.abs(Y) <= w_out) & (Z <= z_bar_floor + 14.0)
    solid &= ~(in_bar_x & (np.abs(Y) <= w_in) & (Z >= z_bar_floor))

    # Foro passacavo NEMA 17 nel coperchio dietro il motore (X in [+48, +57], Y in [+14, +28])
    solid &= ~((X >= 48.0) & (X <= 57.0) & (Y >= 14.0) & (Y <= 28.0))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


def build_drop_spout_nozzle(out_path):
    """
    07_drop_spout_nozzle.stl — Canalina di scarico liscia rastremata (ZERO supporti!):
    - Manicotto femmina (26.5 x 26.5 mm, Z = 0..12 mm) che si infila sulla punta della canna.
    - Scivolo chiuso davanti e ai lati, aperto sul lato +Y (da montare RIVOLTO IN BASSO):
      la parete frontale si inclina a 55° restringendosi a imbuto liscio (uscita 12 x 12 mm),
      senza nessun gradino orizzontale interno dove i grani di polvere possano fermarsi!
    """
    z_ch = np.linspace(12.0, 32.0, 21)
    y_ch = np.linspace(-15.5, 24.0, 41)
    x_ch = np.linspace(-13.25, 13.25, 29)
    xs = unique_sorted([-15.5, -13.25, 13.25, 15.5] + list(x_ch))
    ys = unique_sorted([-15.5, -13.25, 13.25, 15.5] + list(y_ch))
    zs = unique_sorted([0.0, 12.0, 32.0] + list(z_ch))

    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    cz = 0.5 * (zs[:-1] + zs[1:])
    X, Y, Z = np.meshgrid(cx, cy, cz, indexing="ij")

    solid = np.zeros_like(X, dtype=bool)
    # 1. Manicotto femmina quadrato (esterno 31 x 31 mm, interno 26.5 x 26.5 mm, Z = 0..12 mm)
    solid |= (Z <= 12.0) & (np.abs(X) <= 15.5) & (np.abs(Y) <= 15.5)
    solid &= ~((Z <= 10.0) & (np.abs(X) <= 13.25) & (np.abs(Y) <= 13.25))

    # 2. Canalina rastremata a scivolo liscio (Z = 10..32 mm, rastremazione laterale + parete inclinata 55° verso +Y)
    t = np.clip((Z - 12.0) / 20.0, 0.0, 1.0)
    w_out = 13.25 - 4.75 * t          # da 13.25 a 8.5 mm (17 mm esterni in punta)
    w_in = w_out - 2.4                # parete 2.4 mm -> uscita interna 12.2 mm
    y_back = -10.5 + 16.0 * t         # la parete posteriore scende in avanti accompagnando i grani verso +Y!
    y_front = 13.25 + 9.0 * t         # il labbro guidato scende verso +Y (cioe' IN BASSO una volta montato!)

    in_z = (Z >= 10.0) & (Z <= 32.0)
    solid |= in_z & (np.abs(X) <= w_out) & (Y >= y_back) & (Y <= y_front)
    # Scavo interno continuo aperto verso +Y (zero spigoli piatti!)
    solid &= ~(in_z & (np.abs(X) <= w_in) & (Y >= (y_back + 2.6)) & (Y <= (y_front - 2.2)))
    # Bocca di uscita aperta in fondo (+Y >= 13.25)
    solid &= ~((Z >= 12.0) & (Z <= 30.0) & (np.abs(X) <= w_in) & (Y >= (y_back + 2.6)))

    tris = grid_to_triangles(xs, ys, zs, solid)
    verify_and_write_stl(out_path, tris)


if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    build_auger_screw(os.path.join(base_dir, "01_auger_screw.stl"))
    build_auger_barrel(os.path.join(base_dir, "02_auger_barrel.stl"))
    build_hopper_funnel(os.path.join(base_dir, "03_hopper_funnel.stl"))
    build_hopper_lid(os.path.join(base_dir, "04_hopper_lid.stl"))
    build_console_box_12864(os.path.join(base_dir, "05_console_box_12864.stl"))
    build_top_cradle_lid(os.path.join(base_dir, "06_top_cradle_lid.stl"))
    build_drop_spout_nozzle(os.path.join(base_dir, "07_drop_spout_nozzle.stl"))
