"""Ajustes que se hacen desde la app (juntar pilotos, "no son el mismo", quitar pilotos, marcar seco/mojado,
borrar sesiones) sin necesidad de GitHub en cada dispositivo.

Seguridad (15/12/2026): antes la app mandaba los cambios por un canal público de ntfy.sh cuya dirección estaba en el
código público, así que cualquiera podía mandar órdenes (p. ej. borrar sesiones). Ahora la app deja cada tanda de
cambios como un archivo en la rama `telemetria`, carpeta `aj/`, y eso solo puede hacerlo quien tiene la llave de
GitHub (o, más adelante, el servicio con login). El grabador, siempre en marcha, mira esa carpeta cada minuto,
aplica los cambios a data/pilotos.json (y borra las sesiones pedidas), lo sube a GitHub con el resto de lo grabado
y después borra los archivos ya aplicados. Si cambia el turno del grabador, los archivos siguen ahí: no se pierde nada.

Cambios ("ops"), los mismos que entiende la página:
  {"o":"u","a":ALIAS,"k":NOMBRE}   juntar: ALIAS es la misma persona que NOMBRE
  {"o":"s","a":ALIAS}              separar un nombre juntado
  {"o":"q","n":NOMBRE}             quitar de la comparativa      {"o":"r","n":NOMBRE}  recuperar
  {"o":"d","p":"A|B"}              A y B NO son la misma persona
  {"o":"m","k":"circuito|día|hora","v":1|0|null}   sesión mojada / seca / automático
  {"o":"b","p":"data/sesiones/<circuito>/<día>/<archivo>.json"}   borrar sesión
  {"o":"t","f":FONDO,"r":RESALTE}  colores de la app (igual en todos los dispositivos)
  {"o":"v","c":CIRCUITO,"v":[SEGUNDOS,…]|null}   vueltas normales del circuito (en seco, a 85 kg; una por trazado)
  {"o":"l","c":CIRCUITO,"v":SEGUNDOS|null}   lastre del circuito: segundos por vuelta que cuestan 10 kg
  {"o":"k","k":"circuito|día|hora","e":PILOTO|"*","v":[[1|0|null, KART|null],…]|1|0|null}
                                   cambios de kart en las paradas de una carrera (Análisis de carrera): una pareja por parada
                                   (¿cambió?, nº del kart nuevo); con "e":"*", la regla de toda la carrera (1 todos cambian, 0 nadie,
                                   2 se marca parada a parada). Sin esa respuesta la app no enseña el análisis.
  {"o":"g","d":[5,6,7]}            qué días se graba (1 = lunes)
  {"o":"g","c":CIRCUITO,"v":0|1|2} qué se graba de un circuito: nada / solo carreras con nombre / todo (ver filtro.py)
  {"o":"c","k":"circuito|día|hora","v":1|0|null}   los pilotos de esa sesión cuentan / no cuentan / automático (por el nombre)
  {"o":"x","k":"circuito|día|hora","v":1|0|null}   justo antes de esa sesión cambian las caretas (los números pasan a ser otros karts) /
                                   no cambian / lo decide la app con los tiempos
  {"o":"p","p":"data/descartadas/<circuito>/<día>/<archivo>.json"}   recuperar una sesión que no se guardó
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIL = ROOT / 'data' / 'pilotos.json'
BR = 'telemetria'  # rama donde la app deja los cambios (carpeta aj/)
SES_RE = re.compile(r'^data/sesiones/[a-z0-9][a-z0-9-]{1,60}/\d{4}-\d\d-\d\d/[\w.+-]{1,120}\.json$')
DES_RE = re.compile(SES_RE.pattern.replace('sesiones', 'descartadas'))
CIR_RE = re.compile(r'[a-z0-9-]{2,60}')
TEMA_F = {'carbon', 'azul', 'pizarra', 'verde', 'burdeos', 'negro', 'claro'}
TEMA_R = {'amarillo', 'naranja', 'cian', 'azul', 'verde', 'rosa', 'blanco', 'amarillof', 'verdef', 'azulf', 'turquesaf', 'naranjaf', 'rojof', 'rosaf', 'magentaf', 'violetaf'}
TEMA_L = {'zendots', 'michroma', 'audiowide', 'orbitron', 'tektur', 'oxanium', 'chakra', 'rajdhani', 'exo2', 'opensans'}
MOJ_RE = re.compile(r'^[a-z0-9-]{2,61}\|\d{4}-\d\d-\d\d\|\d{1,2}:\d\d$')

PENDING: list = []          # cambios leídos y aún no subidos
FILES: list = []            # (nombre, sha, nº de cambios) de cada archivo leído, en el mismo orden que PENDING
SEEN: set = set()           # archivos ya leídos en este turno


def _nm(x) -> str:
    return re.sub(r'\s+', ' ', str(x or '')).strip().upper()[:60]


def load() -> dict:
    try:
        d = json.loads(PIL.read_text())
    except Exception:
        d = {}
    for k, v in (('unir', {}), ('quitar', []), ('mojado', {}), ('distintos', []), ('lastre', {}), ('vref', {}), ('karts', {}),
                 ('grabar', {}), ('cuenta', {}), ('caretas', {})):
        d.setdefault(k, v)
    return d


_GRABAR = {'ver': None, 'g': {}}


def grabar() -> dict:
    """Los pulsadores de qué se graba (clave «grabar»), siempre los últimos que haya en el disco."""
    try:
        st = PIL.stat()
        ver = (str(PIL), st.st_mtime_ns, st.st_size)
        if ver != _GRABAR['ver']:
            _GRABAR['g'] = json.loads(PIL.read_text()).get('grabar') or {}
            _GRABAR['ver'] = ver
    except FileNotFoundError:
        _GRABAR.update(ver=None, g={})
    except Exception:
        pass  # a medio escribir: vale lo que había
    return _GRABAR['g']


def grabar_en_github() -> dict:
    """Lo mismo, para el fotógrafo, que trabaja sin la carpeta data/."""
    repo = os.environ.get('GITHUB_REPOSITORY') or 'rafaugc/kr-datos'
    try:
        with urllib.request.urlopen(f'https://raw.githubusercontent.com/{repo}/main/data/pilotos.json', timeout=20) as r:
            return json.loads(r.read()).get('grabar') or {}
    except Exception:
        return {}


def _entero(v, *validos) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v in validos


def recuperar(p: str) -> None:
    """Pasa una sesión de descartadas/ a sesiones/. «elegida»: la ha pedido el usuario, así que cuenta aunque no tenga nombre."""
    f = ROOT / p
    if not DES_RE.match(p) or not f.exists():
        return
    s = json.loads(f.read_text())
    s.pop('descarte', None)
    s['elegida'] = True
    base = ROOT / p.replace('descartadas', 'sesiones', 1)
    dest, n = base, 2
    while dest.exists():
        dest, n = base.with_name(f'{base.stem}-{n}.json'), n + 1
    s['id'] = dest.stem
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(s, ensure_ascii=False, separators=(',', ':')))
    f.unlink()


def apply_op(d: dict, o: dict) -> None:
    t = o.get('o')
    if t == 'u':
        def can(n):
            i = 0
            while n in d['unir'] and i < 8:
                n, i = d['unir'][n], i + 1
            return n
        keep, a = can(_nm(o.get('k'))), can(_nm(o.get('a')))
        if not keep or not a or a == keep:
            return
        d['unir'][a] = keep
        for k, v in list(d['unir'].items()):
            if v == a:
                d['unir'][k] = keep
        d['unir'].pop(keep, None)
    elif t == 's':
        d['unir'].pop(_nm(o.get('a')), None)
    elif t == 'q':
        n = _nm(o.get('n'))
        if n and n not in d['quitar']:
            d['quitar'].append(n)
    elif t == 'r':
        n = _nm(o.get('n'))
        d['quitar'] = [x for x in d['quitar'] if x != n]
    elif t == 'd':
        p = str(o.get('p') or '')
        if '|' in p:
            p = '|'.join(sorted(_nm(x) for x in p.split('|', 1)))
            if p not in d['distintos']:
                d['distintos'].append(p)
    elif t == 'm':
        k = str(o.get('k') or '')
        if MOJ_RE.match(k):
            if o.get('v') in (0, 1):
                d['mojado'][k] = o['v']
            else:
                d['mojado'].pop(k, None)
    elif t == 'v':
        # vuelta normal de un circuito en segundos (en seco, a 85 kg); None = volver a la de por defecto
        c = str(o.get('c') or '')
        if CIR_RE.fullmatch(c):
            v = o.get('v')
            vals = v if isinstance(v, list) else [v]
            vals = [round(float(q), 3) for q in vals[:6] if isinstance(q, (int, float)) and not isinstance(q, bool) and 15 <= q <= 300]
            if vals:
                d['vref'][c] = vals   # lista: un circuito puede tener varios trazados
            else:
                d['vref'].pop(c, None)
    elif t == 'l':
        # lastre de un circuito: segundos por vuelta que cuestan 10 kg (None = volver al automático)
        c = str(o.get('c') or '')
        if CIR_RE.fullmatch(c):
            v = o.get('v')
            if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 2:
                d['lastre'][c] = round(float(v), 3)
            else:
                d['lastre'].pop(c, None)
    elif t == 'g':
        c, v, dias = str(o.get('c') or ''), o.get('v'), o.get('d')
        if CIR_RE.fullmatch(c) and _entero(v, 0, 1, 2):
            d['grabar'].setdefault('circ', {})[c] = v
        if isinstance(dias, list) and all(_entero(x, *range(1, 8)) for x in dias):
            d['grabar']['dias'] = sorted(set(dias))
    elif t in ('c', 'x'):
        k, donde = str(o.get('k') or ''), d['cuenta' if t == 'c' else 'caretas']
        if MOJ_RE.match(k):
            if _entero(o.get('v'), 0, 1):
                donde[k] = o['v']
            else:
                donde.pop(k, None)
    elif t == 'p':
        recuperar(str(o.get('p') or ''))
    elif t == 'k':
        k, e, v = str(o.get('k') or ''), re.sub(r'\s+', ' ', str(o.get('e') or '')).strip()[:80], o.get('v')
        if MOJ_RE.match(k) and e:
            g = d['karts'].setdefault(k, {})
            if e == '*':
                new = v if v in (0, 1, 2) and not isinstance(v, bool) else None   # 2 = se marca parada a parada
            elif isinstance(v, list):
                new = []
                for it in v[:80]:
                    c, kn = (it + [None, None])[:2] if isinstance(it, list) else (None, None)
                    kn = re.sub(r'[^\w-]', '', str(kn))[:4] if kn not in (None, '') else None
                    new.append([c if c in (0, 1) and not isinstance(c, bool) else None, kn or None])
                if not any(c is not None or kn for c, kn in new):
                    new = None
            else:
                new = None
            if new is None:
                g.pop(e, None)
            else:
                g[e] = new
            if not g:
                d['karts'].pop(k, None)
    elif t == 't':
        if o.get('f') in TEMA_F and o.get('r') in TEMA_R:
            old = d.get('tema') or {}
            d['tema'] = {'f': o['f'], 'r': o['r']}
            for k in ('lt', 'lx'):  # letra de títulos y de texto; si el mensaje no la trae (app antigua), se queda la que había
                v = o[k] if k in o else old.get(k)
                if v in TEMA_L:
                    d['tema'][k] = v
    elif t == 'b':
        p = str(o.get('p') or '')
        if SES_RE.match(p) and '..' not in p:
            f = ROOT / p
            if f.exists():
                f.unlink()
                try:
                    f.parent.rmdir()
                except OSError:
                    pass


def dump(d: dict) -> str:
    out = {'unir': dict(sorted(d['unir'].items())), 'quitar': sorted(set(d['quitar'])),
           'mojado': dict(sorted(d['mojado'].items())), 'distintos': sorted(set(d['distintos']))}
    if d.get('vref'):
        out['vref'] = dict(sorted(d['vref'].items()))
    if d.get('lastre'):
        out['lastre'] = dict(sorted(d['lastre'].items()))
    if d.get('karts'):
        out['karts'] = {k: dict(sorted(v.items())) for k, v in sorted(d['karts'].items())}
    if d.get('grabar'):
        out['grabar'] = {k: dict(sorted(v.items())) if k == 'circ' else v for k, v in sorted(d['grabar'].items())}
    for k in ('cuenta', 'caretas'):
        if d.get(k):
            out[k] = dict(sorted(d[k].items()))
    if d.get('tema'):
        out['tema'] = d['tema']
    if d.get('_ultimo'):
        out['_ultimo'] = d['_ultimo']
    return json.dumps(out, ensure_ascii=False, indent=1)


def _api(path: str, method: str = 'GET', body: dict | None = None):
    repo = os.environ.get('GITHUB_REPOSITORY') or 'rafaugc/rafa_krtrnk'
    h = {'Accept': 'application/vnd.github+json', 'User-Agent': 'krk-grabador'}
    tok = os.environ.get('GITHUB_TOKEN')
    if tok:
        h['Authorization'] = 'Bearer ' + tok
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h['Content-Type'] = 'application/json'
    req = urllib.request.Request(f'https://api.github.com/repos/{repo}/{path}', data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=20) as r:
        t = r.read()
    return json.loads(t) if t else None


def _borra(name: str, sha) -> None:
    try:
        _api(f'contents/aj/{name}', 'DELETE', {'message': 'Ajustes de la app aplicados', 'sha': sha, 'branch': BR})
    except Exception:
        pass  # si otro turno ya lo borró, no pasa nada; si ha fallado, poll() lo vuelve a intentar


def poll() -> int:
    """Lee los archivos de cambios nuevos que ha dejado la app. Devuelve cuántos cambios nuevos hay."""
    try:
        lst = _api(f'contents/aj?ref={BR}') or []
    except Exception:
        return 0  # 404 = no hay carpeta (ningún cambio pendiente) o sin conexión
    n = 0
    for f in sorted((x for x in lst if isinstance(x, dict)), key=lambda x: x.get('name', '')):
        name = f.get('name', '')
        if not name.endswith('.json'):
            continue
        if name in SEEN:
            if all(x[0] != name for x in FILES):   # ya aplicado, pero su borrado falló: si se queda, el turno siguiente lo aplicaría encima de lo decidido después
                _borra(name, f.get('sha'))
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(f['download_url'], headers={'User-Agent': 'krk-grabador'}), timeout=20) as r:
                ops = json.loads(r.read().decode('utf-8', 'replace')).get('ops') or []
        except Exception:
            continue
        ops = [o for o in ops if isinstance(o, dict)]
        SEEN.add(name)
        PENDING.extend(ops)
        FILES.append((name, f.get('sha'), len(ops)))
        n += len(ops)
    return n


def apply_pending() -> int:
    """Aplica los cambios pendientes sobre la versión de GitHub recién descargada. Devuelve cuántos se aplicaron."""
    if not PENDING:
        return 0
    k = len(PENDING)
    try:
        d = load()
        for o in PENDING[:k]:
            apply_op(d, o)
        new = dump(d)
        old = PIL.read_text() if PIL.exists() else ''
        if new != old:
            PIL.parent.mkdir(parents=True, exist_ok=True)
            PIL.write_text(new)
    except Exception:
        return 0
    return k


def done(k: int) -> None:
    """Los k primeros cambios ya están en GitHub: se quitan de la lista y se borran sus archivos de aj/."""
    del PENDING[:k]
    while FILES and FILES[0][2] <= k:
        name, sha, c = FILES.pop(0)
        k -= c
        _borra(name, sha)
    if FILES and k > 0:
        name, sha, c = FILES[0]
        FILES[0] = (name, sha, c - k)


if __name__ == '__main__':  # prueba manual: python -m grabador.ajustes
    print('cambios nuevos:', poll())
    print('aplicados:', apply_pending(), time.strftime('%H:%M:%S'))
