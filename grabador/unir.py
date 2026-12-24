"""Une las sesiones que quedaron partidas en dos (relevo entre turnos o reconexión).

Dos archivos son la misma sesión si: uno de los dos quedó a medias, mismo circuito, mismo título, se tocan en el
tiempo (menos de 10 min entre el final de uno y el principio del otro, o se solapan)
y comparten al menos la mitad de los karts. Las vueltas repetidas se quitan.
Se miran las sesiones guardadas y, aparte, las descartadas (data/descartadas, ver filtro.py).
"""
from __future__ import annotations

import json
from pathlib import Path

from .apex import _tipo
from .filtro import titulos

ROOT = Path(__file__).resolve().parent.parent
GAP = 10 * 60


def span(s):
    ts = [t for st in s['stints'] for t in st.get('ts', [])]
    return (min(ts), max(ts)) if ts else (None, None)


def mismos_karts(a, b):
    ka, kb = {str(s['kart']) for s in a['stints']}, {str(s['kart']) for s in b['stints']}
    return len(ka & kb) >= 0.5 * min(len(ka), len(kb))


def a_la_vez(a, b):
    """¿Se solapan en el tiempo? (la han grabado los dos grabadores)"""
    (a0, a1), (b0, b1) = span(a), span(b)
    return a0 is not None and b0 is not None and min(a1, b1) - max(a0, b0) > 0


def same(a, b):
    if a.get('slug') != b.get('slug') or a.get('title') != b.get('title'):
        return False
    (a0, a1), (b0, b1) = span(a), span(b)
    if a0 is None or b0 is None:
        return False
    near = b0 - a1 <= GAP and a0 - b1 <= GAP
    if not (a_la_vez(a, b) or ((a.get('partial') or b.get('partial')) and near)):
        return False
    return mismos_karts(a, b)


ARR = ('laps', 'gaps', 'ts', 'posv', 'lider', 'pitsv')


def merge(a, b):
    by = {}
    for s in a['stints'] + b['stints']:
        key = (str(s['kart']), s['driver'])
        cur = by.setdefault(key, dict({k: v for k, v in s.items() if k not in ARR}, **{k: [] for k in ARR}))
        for i, t in enumerate(s['laps']):
            ts = s['ts'][i] if i < len(s.get('ts', [])) else None
            # los dos grabadores pueden recibir la misma vuelta con varios segundos de diferencia (si a uno le llega
            # con retraso): mismo tiempo a menos de media vuelta = la misma vuelta
            dup = any(abs(t - t2) < 0.002 and (ts is None or ts2 is None or abs(ts - ts2) < max(5, 0.5 * t))
                      for t2, ts2 in zip(cur['laps'], cur['ts']))
            if not dup:
                for k in ARR:
                    src = s.get(k, [])
                    cur[k].append(src[i] if i < len(src) else (t if k == 'laps' else None))
        if s.get('pos') is not None:
            cur['pos'] = s['pos']
        if s.get('v0') is not None:
            cur['v0'] = min(s['v0'], cur['v0']) if cur.get('v0') is not None else s['v0']
    for s in by.values():
        order = sorted(range(len(s['laps'])), key=lambda i: s['ts'][i] or 0)
        for k in ARR:
            s[k] = [s[k][i] for i in order]
    first, last = (a, b) if span(a)[0] <= span(b)[0] else (b, a)
    out = dict(first)
    for k in ('columnas', 'clasificacion', 'comentarios', 'pista'):
        if last.get(k):
            out[k] = last[k]
    out['stints'] = sorted(by.values(), key=lambda s: (s['pos'] is None, s['pos'] or 0))
    out['partial'] = bool(last.get('partial'))
    return out


def limpiar(d):
    """Quita vueltas fantasma ya guardadas (mismo tiempo repetido a menos de media vuelta de la anterior,
    herencia de juntar los dos grabadores) y corrige el tipo («QUALY JUNIOR» se guardaba como carrera). Devuelve si cambió algo."""
    changed = False
    if d.get('source') == 'grabador' and d.get('type') != (tipo := _tipo(titulos(d))):
        d['type'] = tipo
        changed = True
    for s in d.get('stints', []):
        laps, ts = s.get('laps', []), s.get('ts', [])
        keep = []
        for i, lt in enumerate(laps):
            if keep and i < len(ts) and lt is not None:
                j = keep[-1]
                if (laps[j] is not None and abs(lt - laps[j]) < 0.002 and j < len(ts) and ts[i] and ts[j]
                        and ts[i] - ts[j] < 0.5 * lt):
                    continue
            keep.append(i)
        if len(keep) != len(laps):
            for k in ARR:
                if isinstance(s.get(k), list) and len(s[k]) == len(laps):
                    s[k] = [s[k][i] for i in keep]
            changed = True
    return changed


def main():
    changed = 0
    for circuit in [c for b in ('sesiones', 'descartadas') for c in (ROOT / 'data' / b).glob('*')]:
        files = sorted(circuit.rglob('*.json'))
        items = []
        for f in files:
            try:
                items.append([f, json.loads(f.read_text())])
            except Exception:
                pass
        for it in items:
            if limpiar(it[1]):
                it[0].write_text(json.dumps(it[1], ensure_ascii=False, separators=(',', ':')))
                changed += 1
        items.sort(key=lambda x: span(x[1])[0] or 0)
        i = 0
        while i < len(items):
            j = i + 1
            while j < len(items):
                if same(items[i][1], items[j][1]):
                    items[i][1] = merge(items[i][1], items[j][1])
                    items[j][0].unlink()
                    del items[j]
                    changed += 1
                    items[i][0].write_text(json.dumps(items[i][1], ensure_ascii=False, separators=(',', ':')))
                else:
                    j += 1
            i += 1
    print(f'Sesiones unidas o limpiadas: {changed}')


if __name__ == '__main__':
    main()
