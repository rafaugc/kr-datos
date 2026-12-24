"""Índice de todas las sesiones grabadas (data/indice.json) para que la página no tenga que preguntar a la API de GitHub,
y lista de las que no se guardaron (data/descartadas.json), para poder recuperarlas."""
import hashlib
import json
import time
from pathlib import Path

from . import unir

ROOT = Path(__file__).resolve().parent.parent
DIAS_DESCARTADAS = 30


def descartadas(ahora=None):
    """Borra las descartadas de hace más de 30 días y las que en realidad sí están guardadas (el otro grabador vio el nombre),
    y escribe la lista de las que quedan."""
    base, lista = ROOT / 'data' / 'descartadas', []
    limite = time.strftime('%Y-%m-%d', time.gmtime((ahora or time.time()) - DIAS_DESCARTADAS * 86400))
    for f in base.glob('*/*/*.json'):
        rel = f.relative_to(base)
        try:
            s = json.loads(f.read_text())
            guardadas = [json.loads(g.read_text()) for g in (ROOT / 'data' / 'sesiones' / rel.parent).glob('*.json')]
        except Exception:
            continue
        if f.parent.name < limite or any(unir.a_la_vez(s, g) and unir.mismos_karts(s, g) for g in guardadas):
            f.unlink()
            continue
        lista.append({'p': rel.as_posix(), 'h': s['time'], 't': s.get('title') or '', 'n': len(s['stints']),
                      'v': max((len(x['laps']) for x in s['stints']), default=0), 'x': s.get('descarte') or 'nombre'})
    lista.sort(key=lambda x: (x['p'].split('/')[1], x['h'].zfill(5)), reverse=True)
    out, new = ROOT / 'data' / 'descartadas.json', json.dumps({'dias': DIAS_DESCARTADAS, 'l': lista}, ensure_ascii=False, separators=(',', ':'))
    if (out.read_text() if out.exists() else '') != new:
        out.write_text(new)


def main():
    idx = {'actualizado': int(time.time()), 'circuitos': {}}
    for cdir in sorted((ROOT / 'data' / 'sesiones').glob('*')):
        dias = {}
        for ddir in sorted(cdir.glob('*')):
            files = [{'f': f.name, 'h': hashlib.sha1(f.read_bytes()).hexdigest()[:10]} for f in sorted(ddir.glob('*.json'))]
            if files:
                dias[ddir.name] = files
        if dias:
            idx['circuitos'][cdir.name] = {'dias': dias}
    out = ROOT / 'data' / 'indice.json'
    old = out.read_text() if out.exists() else ''
    new = json.dumps(idx, separators=(',', ':'))
    if json.loads(old or '{}').get('circuitos') != idx['circuitos']:
        out.write_text(new)
        print('Índice actualizado')
    descartadas()


if __name__ == '__main__':
    main()
