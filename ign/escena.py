#!/usr/bin/env python3
"""Escena 3D alrededor de un circuito con datos abiertos de España:
relieve (MDT 5 m del IGN) y edificios con su número de plantas (Catastro INSPIRE).
Uso: escena.py <id> <lat0> <lon0> <dir_entrada> <salida.json>
Coordenadas de salida en metros, las mismas que usa Ingeniero de pista (x este, y norte desde lat0/lon0)."""
import sys, json, math, re, time
from pyproj import Transformer
from PIL import Image
tid, lat0, lon0, din, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4], sys.argv[5]
KX, KY = math.cos(lat0 * math.pi / 180) * 111320, 110574
inv = Transformer.from_crs(25830, 4326, always_xy=True)
def loc(e, n):
    lon, lat = inv.transform(e, n); return ((lon - lon0) * KX, (lat - lat0) * KY)
x0, y0, x1, y1 = map(float, open(din + '/bbox_mdt.txt').read().split())
im = Image.open(din + '/mdt5.tif'); W, H = im.size; px = im.load()
# rejilla local de 5 m: se muestrea el MDT (en UTM) en cada punto local
fwd = Transformer.from_crs(4326, 25830, always_xy=True)
R = int(min(x1 - x0, y1 - y0) / 2) - 10; step = 5; n = 2 * R // step + 1; z = []
for j in range(n):
    for i in range(n):
        lx, ly = -R + i * step, -R + j * step
        e, nn = fwd.transform(lon0 + lx / KX, lat0 + ly / KY)
        fi, fj = (e - x0) / (x1 - x0) * W - 0.5, (y1 - nn) / (y1 - y0) * H - 0.5
        i0, j0 = max(0, min(W - 2, int(fi))), max(0, min(H - 2, int(fj))); a, b = fi - i0, fj - j0
        v = (px[i0, j0] * (1 - a) + px[i0 + 1, j0] * a) * (1 - b) + (px[i0, j0 + 1] * (1 - a) + px[i0 + 1, j0 + 1] * a) * b
        z.append(round(v * 10))
s = open(din + '/cat_bp.gml', encoding='latin-1').read(); B = []; seen = set()
for part in re.findall(r'<bu-ext2d:BuildingPart.*?</bu-ext2d:BuildingPart>', s, re.S):
    gid = re.search(r'gml:id="([^"]+)"', part)
    if gid and gid.group(1) in seen: continue
    if gid: seen.add(gid.group(1))
    pl = re.search(r'<gml:posList[^>]*>([^<]+)', part); fl = re.search(r'numberOfFloorsAboveGround>(\d+)', part)
    if not pl: continue
    v = list(map(float, pl.group(1).split())); pts = [loc(v[k], v[k + 1]) for k in range(0, len(v) - 1, 2)]
    if len(pts) > 3 and pts[0] == pts[-1]: pts = pts[:-1]
    f = int(fl.group(1)) if fl else 1
    area = abs(sum(pts[k][0] * pts[(k + 1) % len(pts)][1] - pts[(k + 1) % len(pts)][0] * pts[k][1] for k in range(len(pts)))) / 2
    if f == 0 and area > 400: continue   # sin plantas y grande: pistas, patios o cubiertas abiertas, no se levantan
    h = 2.6 if f == 0 else 1.0 + 3.0 * f
    B.append([[[round(p[0] * 10), round(p[1] * 10)] for p in pts], round(h * 10)])
json.dump({'kind': 'escena', 'id': tid, 'lat0': lat0, 'lon0': lon0, 'at': int(time.time() * 1000), 'src': 'IGN MDT05 · Catastro INSPIRE', 'dem': {'r': R, 's': step, 'n': n, 'z': z}, 'b': B}, open(out, 'w'), separators=(',', ':'))
print(tid, 'rejilla', n, 'x', n, 'edificios', len(B))
