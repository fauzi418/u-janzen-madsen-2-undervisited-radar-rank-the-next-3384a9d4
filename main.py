"""Radar undervisited: ranking calon breakout Roblox berikutnya.

Membaca satu snapshot JSON dari direktori input, menilai tiap game yang
visits-nya masih di bawah ambang, lalu menulis daftar peringkat ke
direktori output. Hanya memakai pustaka standar dan tanpa acak.
"""

import json
import math
import os
import statistics
import sys


def _ols_rate(recent):
    """Laju harian OLS dari log kunjungan pada jendela terakhir.

    `recent` adalah potongan daily_visits (maksimal 7 hari). Hanya hari
    dengan kunjungan positif yang dipakai; sumbu x dihitung dari 0 di
    dalam jendela. Mengembalikan exp(slope) yang dibatasi bawah 1.0,
    atau 1.0 bila titik validnya kurang dari tiga.
    """
    points = []
    for idx, value in enumerate(recent):
        if value > 0:
            points.append((idx, math.log(value)))
    if len(points) < 3:
        return 1.0
    mean_x = sum(p[0] for p in points) / len(points)
    mean_y = sum(p[1] for p in points) / len(points)
    top = 0.0
    bottom = 0.0
    for px, py in points:
        dx = px - mean_x
        top += dx * (py - mean_y)
        bottom += dx * dx
    if bottom == 0.0:
        return 1.0
    slope = top / bottom
    return max(1.0, math.exp(slope))


def _theil_sen_rate(window):
    """Laju harian Theil-Sen dari log kunjungan pada jendela terakhir.

    Mengambil median dari semua kemiringan berpasangan antar hari yang
    kunjungannya positif. Mengembalikan exp(slope) yang dibatasi bawah
    1.0, atau 1.0 bila titik validnya kurang dari tiga.
    """
    points = []
    for idx, value in enumerate(window):
        if value > 0:
            points.append((idx, math.log(value)))
    if len(points) < 3:
        return 1.0
    slopes = []
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            ax, ay = points[i]
            bx, by = points[j]
            if bx != ax:
                slopes.append((by - ay) / (bx - ax))
    if not slopes:
        return 1.0
    return max(1.0, math.exp(statistics.median(slopes)))


def _growth_factor(rate):
    """Faktor proyeksi 30 hari: tumbuh 15 hari, lalu datar 15 hari."""
    total = 0.0
    power = rate
    for _ in range(15):
        total += power
        power *= rate
    total += 15.0 * (rate ** 15)
    return total


def _first_input_path(input_dir):
    """Nama file *.in pertama (terurut) di direktori input, atau None."""
    try:
        names = sorted(os.listdir(input_dir))
    except OSError:
        return None
    for name in names:
        if name.endswith(".in"):
            return os.path.join(input_dir, name)
    return None


def _score_game(game):
    """Skor satu game, atau None bila game harus dilewati.

    Menggabungkan proyeksi kunjungan 30 hari terhadap sisa jarak ke
    100 ribu kunjungan, dengan koreksi rasio favorit, konsistensi,
    tren tiga hari, dan penalti untuk game yang masih sangat baru.
    """
    visits = game["visits"]
    if visits >= 25000:
        return None
    daily = game["daily_visits"]
    if not daily:
        return None
    total_days = len(daily)
    half = total_days // 2
    # Paruh pertama kosong hanya untuk game berumur 1 hari (half == 0);
    # w1 = 0 di situ membuat penalti game baru di bawah tetap berlaku.
    w1 = statistics.median(daily[:half]) if half > 0 else 0
    w2 = statistics.median(daily[half:])
    if w2 > 0:
        level = statistics.median(daily[-5:])
        level = min(level, 2.0 * w2)
    else:
        level = statistics.median(daily[-3:])
    if level <= 0:
        return None
    last_three = statistics.median(daily[-3:])
    peak = max(daily)
    if peak >= 3.0 * max(last_three, 1) and daily[-1] < 0.5 * peak:
        return None
    rate_ols = _ols_rate(daily[-7:])
    rate_ts = _theil_sen_rate(daily[-14:])
    rate = min(rate_ols, rate_ts)
    rate = max(1.0, min(rate, 1.22))
    projected = level * _growth_factor(rate)
    need = 100000 - visits
    score = math.log(projected / need)
    if visits == 0:
        fav_ratio = 0.0
    else:
        fav_ratio = game["favorites"] / visits
    score += 0.45 * math.log(max(fav_ratio, 0.005) / 0.05)
    if peak == 0:
        consistency = 0.0
    else:
        consistency = last_three / peak
    score += 1.00 * math.log(max(consistency, 0.05))
    three_days_ago = daily[-3] if total_days >= 3 else daily[0]
    trend = daily[-1] / max(three_days_ago, 1)
    score += 0.30 * math.log(max(min(trend, 3.0), 0.05))
    if w1 <= 0:
        score += -2.0
    return score


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    input_path = _first_input_path(input_dir)
    if input_path is None:
        return 0
    with open(input_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    scored = []
    for game in snapshot.get("games", []) or []:
        value = _score_game(game)
        if value is not None:
            scored.append((value, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if not scored or scored[0][0] < 0.02:
        ranked = []
    else:
        ranked = [gid for value, gid in scored if value >= -0.5][:10]
    os.makedirs(output_dir, exist_ok=True)
    stem = os.path.basename(input_path)[:-len(".in")]
    output_path = os.path.join(output_dir, stem + ".out")
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump({"ranked": ranked}, handle)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
