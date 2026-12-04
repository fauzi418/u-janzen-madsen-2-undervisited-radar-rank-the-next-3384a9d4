#!/usr/bin/env python3
"""Undervisited Radar v2: tebak game Roblox kecil yang bakal breakout.

Cara kerja (singkat):
  1. Tiap game eligible (visits < 25.000) dinilai dari 14 hari terakhirnya.
  2. Laju tumbuh harian diestimasi dua cara, lalu diambil yang PALING
     PESIMIS (min, bukan rata-rata): slope log-linear 7 hari terakhir
     (cepat tanggap) dan slope Theil-Sen 14 hari terakhir (tahan terhadap
     satu hari spike). Laju dibatasi 1,00-1,22/hari supaya satu spike
     tidak meledak. Yang pesimis menang karena satu estimator yang
     ketipu spike sudah cukup buat ngerusak proyeksi.
  3. Level saat ini = median 5 hari terakhir, dibatasi 2x median paruh
     kedua (supaya ekor spike tidak menggelembungkan level).
  4. Proyeksi 30 hari: tumbuh dgn laju itu selama 15 hari, lalu datar.
     Skor = log(proyeksi / kebutuhan) + bonus kualitas:
     - favorites ratio (game yg disukai cenderung bertahan),
     - konsistensi (level saat ini vs puncak 14 hari: spike yg sudah
       reda nilainya jatuh),
     - tren 3 hari terakhir (masih naik vs sudah turun).
     Game baru (paruh pertama nol semua) kena penalti tetap.
  5. Game spike-mati (puncak >= 3x level dan hari terakhir < setengah
     puncak) dibuang langsung: di data latihan, 0 dari 257 game seperti
     itu yang breakout.
  6. Gate minggu tanpa breakout: kalau kandidat terbaik pun skornya di
     bawah 0,02 (proyeksinya tidak sampai 100 ribu), jawab [].
     Kalau tidak, ambil kandidat berskor >= -0,5, maksimal 10, urut skor.

I/O: baca <input>/<id>.in, tulis <output>/<id>.out. Lokasi mount dibaca
dari environment (MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR) dengan fallback
ke /input dan /output — begitu program jalan di semua driver grader (di
sandbox docker variabel itu berisi /input dan /output; di driver process
berisi direktori host). Argumen baris perintah boleh mengoverride keduanya
untuk pengujian lokal. Deterministik, tanpa network, tanpa random, hanya
Python stdlib.
"""
import json
import math
import os
import statistics
import sys

# --- Parameter model v2 (dituning di 12 snapshot latihan; lihat design.md) ---
# Revisi pasca-tolak thinking_revised: Theil-Sen 14 hari, M_CAP 1.18,
# W_FAV 0.55, W_CONS 0.85, W_TREND 0.45 (dipilih dgn grid + stress test).
M_CAP = 1.18        # laju tumbuh harian maksimum yang dipercaya
HORIZON = 15        # hari pertumbuhan sebelum dianggap datar
W_FAV = 0.55        # bobot log(favorites ratio / 0,05)
W_CONS = 0.85       # bobot log(konsistensi vs puncak)
W_TREND = 0.45      # bobot log(tren 3 hari terakhir)
NEW_PENALTY = -2.0  # penalti game baru (paruh pertama nol semua)
PICK_MIN = -0.5     # skor minimum untuk ikut dipilih
GATE = 0.02         # skor kandidat terbaik di bawah ini -> jawab []
NEED = 100000       # ambang breakout (total visits)


def _median(xs):
    return statistics.median(xs)


def _ols_slope(xs, ys):
    """Slope kuadrat-terkecil y terhadap x; 0 kalau titik kurang dari 3."""
    if len(xs) < 3:
        return 0.0
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _theil_sen(daily):
    """Slope median dari semua pasangan titik log(harian); tahan outlier."""
    pts = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0]
    if len(pts) < 3:
        return 0.0
    slopes = []
    for a in range(len(pts)):
        for b in range(a + 1, len(pts)):
            slopes.append((pts[b][1] - pts[a][1]) / (pts[b][0] - pts[a][0]))
    return _median(slopes)


def _growth_factor(m):
    """Faktor pengali 30 hari: tumbuh m^t selama HORIZON hari, lalu datar."""
    total = 0.0
    pw = m
    for t in range(1, 31):
        if t <= HORIZON:
            total += pw
            pw *= m
        else:
            total += m ** HORIZON
    return total


def score_game(g):
    """Skor satu game; None kalau tidak eligible / spike-mati / level nol."""
    if g["visits"] >= 25000:
        return None
    d = g["daily_visits"]
    n = len(d)
    half = n // 2
    w1 = _median(d[:half])
    w2 = _median(d[half:])

    # Level: median 5 hari terakhir, dibatasi 2x median paruh kedua.
    # (Kalau paruh kedua median-nya nol, pakai median 3 hari terakhir.)
    level = _median(d[-5:]) if w2 > 0 else _median(d[-3:])
    if w2 > 0:
        level = min(level, 2.0 * w2)
    if level <= 0:
        return None

    # Spike-mati: pernah meledak lalu reda -> buang.
    last3 = _median(d[-3:])
    peak = max(d)
    if peak >= 3.0 * max(last3, 1) and d[-1] < 0.5 * peak:
        return None

    # Laju tumbuh: yang paling pesimis dari OLS-7 dan Theil-Sen-14.
    # Satu estimator yang ketipu spike tidak boleh lolos lewat rata-rata.
    recent7 = d[-7:]
    xs = [i for i, v in enumerate(recent7) if v > 0]
    ys = [math.log(v) for v in recent7 if v > 0]
    m_ols = max(1.0, math.exp(_ols_slope(xs, ys)))
    m_ts = max(1.0, math.exp(_theil_sen(d[-14:])))
    m = min(m_ols, m_ts)
    m = max(1.0, min(m, M_CAP))

    need = NEED - g["visits"]
    proj = level * _growth_factor(m)
    s = math.log(max(proj / max(need, 1), 1e-9))

    # Bonus kualitas: favorites ratio, konsistensi, tren akhir.
    favr = g["favorites"] / g["visits"] if g["visits"] else 0.0
    s += W_FAV * math.log(max(favr, 0.005) / 0.05)
    cons = last3 / peak if peak else 0.0
    s += W_CONS * math.log(max(cons, 0.05))
    trend = d[-1] / max(d[-3], 1)
    s += W_TREND * math.log(max(min(trend, 3.0), 0.05))

    # Game baru (belum ada sejarah di paruh pertama) lebih tidak pasti.
    if w1 <= 0:
        s += NEW_PENALTY
    return s


def main(argv):
    in_dir = argv[1] if len(argv) > 1 else os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = argv[2] if len(argv) > 2 else os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    if not names:
        return 0
    name = names[0]
    with open(os.path.join(in_dir, name), encoding="utf-8") as f:
        snap = json.load(f)

    ranked = []
    for g in snap["games"]:
        s = score_game(g)
        if s is not None:
            ranked.append((s, g["id"]))
    # Skor turun, id naik (penentu kalau skor sama persis -> deterministik).
    ranked.sort(key=lambda t: (-t[0], t[1]))

    if not ranked or ranked[0][0] < GATE:
        picks = []
    else:
        picks = [gid for s, gid in ranked if s >= PICK_MIN][:10]

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, name[:-3] + ".out")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"ranked": picks}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
