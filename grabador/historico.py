"""Histórico de Apex Timing: recupera las vueltas que el grabador no llegó a ver.

Apex guarda en su servidor, mientras dura la sesión, todas las vueltas de cada fila (kart o equipo).
La web de Apex las pide así (idea sacada de github.com/MiAnCaDev/karting-apex-v2):

    POST https://live-data.apex-timing.com/live-timing/commonv2/functions/request.php
         port=<configPort>&request=D#-999#D<fila>.L#-999#D<fila>.P#2#D<fila>.B#1#D<fila>.INF

  <fila> = número de la fila del canal en directo ("r900005625" -> 900005625)
  L = vueltas, P = paradas/relevos, B = mejores, INF = pilotos del equipo

Respuesta, una línea por dato:
  D<fila>.L<n>#s1|s2|s3|vuelta        (milisegundos; vuelta n)
  D<fila>.P<k>#n|vuelta|t_in|t_out|pit_ms|stint_ms|stint_vueltas|id_piloto|acum_ms
  D<fila>.INF#<driver id= num= name= ...><driver id= name= current=1/>...</driver>

Uso de prueba:  python -m grabador.historico --probar [slug ...]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

URL = 'https://live-data.apex-timing.com/live-timing/commonv2/functions/request.php'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
KEY_RE = re.compile(r'^D(\d+)\.(L(\d+)|P(\d+)|BL|BS|INF)$')


def peticion(fila: int, vueltas=-999, paradas=-999):
    return f'#{vueltas}#D{fila}.L#{paradas}#D{fila}.P#1#D{fila}.INF'


def pedir(port: int, filas: list[int], timeout=20) -> str:
    req = 'D' + ''.join(peticion(f) for f in filas)  # varias filas en una sola petición
    data = urllib.parse.urlencode({'port': port, 'request': req}).encode()
    r = urllib.request.Request(URL, data=data, method='POST', headers={
        'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA,
        'Origin': 'https://live.apex-timing.com', 'Referer': 'https://live.apex-timing.com/',
        'Accept': 'text/html, */*; q=0.01'})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read().decode('utf-8', 'replace')


def _ms(s):
    s = re.sub(r'^[a-zA-Z]+', '', (s or '').strip())  # Apex marca algunas: p = mejor personal, g = mejor de la sesión…
    return int(s) if s.lstrip('-').isdigit() else None


def leer(texto: str) -> dict:
    """-> {fila: {'vueltas': {n: s}, 'paradas': [..], 'pilotos': {id: nombre}, 'actual': id, 'kart': '..'}}"""
    out: dict[int, dict] = {}
    for line in texto.splitlines():
        key, sep, val = line.partition('#')
        m = KEY_RE.match(key.strip())
        if not sep or not m:
            continue
        f = out.setdefault(int(m.group(1)), {'vueltas': {}, 'paradas': [], 'pilotos': {}, 'actual': None, 'kart': ''})
        kind = m.group(2)
        try:
            if kind.startswith('L'):
                v = val.split('|')
                t = _ms(v[3] if len(v) > 3 else v[-1])
                if t and 5000 < t < 600000:
                    f['vueltas'][int(m.group(3))] = round(t / 1000, 3)
            elif kind.startswith('P'):
                p = [_ms(x) for x in val.split('|')] + [None] * 9
                f['paradas'].append({'vuelta': p[1], 'piloto': p[7]})
            elif kind == 'INF':
                root = ET.fromstring(val)
                f['kart'] = root.get('num') or ''
                for d in root.findall('driver'):
                    did = int(d.get('id'))
                    f['pilotos'][did] = (d.get('name') or '').strip()
                    if d.get('current') == '1':
                        f['actual'] = did
        except Exception:
            continue
    for f in out.values():
        f['paradas'].sort(key=lambda p: p['vuelta'] or 0)
    return out


def piloto_de(f: dict, n: int) -> str:
    """Quién conducía en la vuelta n (carreras por equipos): el del relevo que termina en la primera parada >= n."""
    for p in f['paradas']:
        if p['vuelta'] is not None and n <= p['vuelta']:
            return f['pilotos'].get(p['piloto'], '')
    return f['pilotos'].get(f['actual'], '')


def historico(port: int, filas: list[int]) -> dict:
    """Pide el histórico de varias filas (de 8 en 8). Nunca lanza error: devuelve lo que haya conseguido."""
    out = {}
    for i in range(0, len(filas), 8):
        try:
            out.update(leer(pedir(port, filas[i:i + 8])))
        except Exception as e:
            print(time.strftime('%H:%M:%S'), f'histórico: fallo pidiendo filas {filas[i:i + 8]} ({e!r})', flush=True)
        time.sleep(0.3)
    return out


# ---------------------------------------------------------------- prueba desde GitHub Actions
async def _filas_en_directo(c: dict, espera=25):
    import websockets
    from .apex import ApexState
    url = c.get('ws') or f"wss://{c.get('host', 'live-data.apex-timing.com')}:{c['port']}/"
    st = ApexState(c['slug'], c['nombre'])
    try:
        async with websockets.connect(url, origin='https://www.apex-timing.com', ssl=ssl.create_default_context(),
                                      user_agent_header=UA, ping_interval=None, max_size=2 ** 24, open_timeout=15) as ws:
            await ws.send('init')
            t0 = time.time()
            while time.time() - t0 < espera:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=5)
                except asyncio.TimeoutError:
                    continue
                st.feed(msg if isinstance(msg, str) else msg.decode('utf-8', 'replace'))
                if st.rows and time.time() - t0 > 4:
                    break
    except Exception as e:
        return None, repr(e)
    return st, ''


def probar(slugs):
    from .grabar import resolve, ROOT
    circuits = json.loads((ROOT / 'circuitos.json').read_text())
    for c in circuits:
        if not c.get('grabar') or (slugs and c['slug'] not in slugs):
            continue
        c = resolve(c)
        if not c.get('port'):
            print(f"== {c['slug']}: sin puerto"); continue
        st, err = asyncio.run(_filas_en_directo(c))
        if not st or not st.rows:
            print(f"== {c['slug']}: sin filas en directo {err}"); continue
        filas = [int(r[1:]) for r in st.rows if r[1:].isdigit()]
        tlp = {int(r[1:]): d.get('tlp', '') for r, d in st.rows.items() if r[1:].isdigit()}
        titulo = ' - '.join(x for x in (st.title1, st.title2) if x)
        print(f"== {c['slug']} ({titulo}) filas={len(filas)} puerto canal={c['port']}")
        for cand in (c['port'] - 3, c['port'], c['port'] - 2, c['port'] - 1):
            try:
                txt = pedir(cand, filas[:3])
            except Exception as e:
                print(f'   puerto {cand}: error {e!r}'); continue
            h = leer(txt)
            nv = {f: len(v['vueltas']) for f, v in h.items()}
            print(f'   puerto {cand}: {len(txt)} bytes, vueltas por fila {nv}, vueltas en el directo {[tlp.get(f) for f in filas[:3]]}')
            if h:
                f0 = next(iter(h.values()))
                ej = sorted(f0['vueltas'].items())[:5]
                print(f"     ejemplo kart {f0['kart']}: {ej} pilotos={list(f0['pilotos'].values())[:4]} paradas={len(f0['paradas'])}")
                break
            print('     respuesta:', txt[:200].replace('\n', ' / '))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--probar', nargs='*')
    a = ap.parse_args()
    if a.probar is not None:
        probar(a.probar)
