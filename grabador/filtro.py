"""Qué se guarda y qué no, según los pulsadores de la app (pestaña «Circuitos»).

El nombre de la sesión dice casi todo. Apex tiene dos títulos: el del evento («CZCK GP11 +85») y el de la sesión («Final»).
Si el circuito no escribe nada, Apex pone uno automático («Sesión 12», «Carrera 35»): son las tandas y carreras de alquiler,
de gente que no conocemos. Los casos reales, con su respuesta, están en pruebas/titulos.json (la app tiene la misma lista).
Hay circuitos que escriben a mano hasta las tandas de alquiler («CARRERA GR.1», «crono 4t»): llevan `solo_evento` en circuitos.json
y allí solo vale la sesión que lleva también nombre de evento («2H - CARRERA 2H»). Visto en Campillos (26 y 27/12/2026).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

# ---------- qué es una sesión, por su nombre ----------
_AUTO = re.compile(r'^(Sesi[oó]n|Sess[aã]o|Session|Carrera|Corrida) \d+$')      # lo pone Apex; «carrera 1» lo escribe una persona
_PAQUETE = re.compile(r'^GP ?\d+( ?\+ ?\d+)+$')                                 # paquetes de alquiler de Viana: «GP 5+20» (minutos)
_VACIO = re.compile(r"^(\d+ ?('|MIN[A-Z]*)?)?( ?(CARRERA|CRONO)( ?\d+ ?('|MIN[A-Z]*|VUELTAS))?)?$")   # «10'», «CARRERA 15'», «CRONO», «20 CARRERA»
_TANDA = re.compile(r'^(SESION|SESSAO|SESSION) ?\d+|^(\d+ ?[AO]? ?)?TANDA( ?\d+)?$')      # «SESION 4 390CC», «1 tanda», «3ª TANDA»
_PRUEBA = re.compile(r'(?<![A-Z])TEST(?![A-Z])')
_QUALY = re.compile(r'CRONO|CLASI|QUAL|POLE|SUPERPO|TIME ?ATTACK|PREVIA|(?<![A-Z0-9])(Q|SP) ?\d*(?![A-Z0-9])')
_ENTRENO = re.compile(r'LIBRE|ENTRE?N|ENRTREN|FREE|PRACT|WARM|ESSAI|SESION|SESSAO|SESSION|TANDA|(?<![A-Z0-9])FP ?\d*(?![A-Z0-9])')
_CARRERA = re.compile(r'CARRERA|CORRIDA|RACE|FINAL|HEAT|MANGA|SPRINT|RESISTENCIA|HORAS|(?<![A-Z0-9])(R ?\d+|\d+ ?H)(?![A-Z0-9])')


def _n(x) -> str:
    x = re.sub('[´’`′]', "'", str(x or ''))
    x = unicodedata.normalize('NFKD', x).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', x).strip().upper()


def con_nombre(t1, t2) -> bool:
    """¿Le ha puesto nombre alguien del circuito? (lo que en la app se llama «carreras publicadas»)"""
    a, b = _n(t1), _n(t2)
    if _PRUEBA.search(a) or _PRUEBA.search(b):
        return False
    if a:
        return not _PAQUETE.match(a)
    return not (_AUTO.match(str(t2 or '').strip()) or _VACIO.match(b) or _TANDA.match(b) or 'SIN ANUNCIAR' in b)


def clase(t1, t2) -> str:
    """'carrera', 'qualy' u 'otra' (entrenos, tandas y lo que no se sabe). Manda el nombre de la sesión sobre el del evento."""
    a, b = _n(t1), _n(t2)
    if _PRUEBA.search(a) or _PRUEBA.search(b) or (not a and 'SIN ANUNCIAR' in b):
        return 'otra'
    for t in (b, a):
        if _QUALY.search(t):
            return 'qualy'
        if _ENTRENO.search(t):
            return 'otra'
        if _CARRERA.search(t):
            return 'carrera'
    return 'carrera' if con_nombre(t1, t2) else 'otra'


def titulos(s: dict) -> tuple:
    """(título del evento, título de la sesión) de una sesión ya guardada, que los lleva juntos: «EVENTO - SESIÓN»."""
    t, g = (s.get('title') or '').strip(), (s.get('group') or '').strip()
    if s.get('source') != 'grabador':     # subida de un PDF: grupo y tipo
        return g, (s.get('type') or '').strip()
    if not g:
        return t, ''
    return (re.sub(r'\s*-?\s*$', '', t[:-len(g)]) if t.endswith(g) else ''), g


# ---------- los pulsadores ----------
# Se guardan en data/pilotos.json, clave «grabar» (ver ajustes.py): {"dias": [5, 6, 7], "circ": {circuito: modo}}
NO, CARRERAS, TODO = 0, 1, 2      # no se graba · solo carreras con nombre · todo (circuitos que solo encienden Apex cuando hay carrera)
DIAS = [5, 6, 7]                  # viernes, sábado y domingo (1 = lunes), si nadie ha elegido otros
MADRUGADA = '06:00'               # lo que empieza antes de esta hora es del día anterior (carreras que pasan de medianoche)


def modo(g: dict, c: dict) -> int:
    """Qué se graba de un circuito `c` de circuitos.json."""
    if c.get('inverso_de'):       # no tiene canal propio: sale del grabador del circuito normal
        return NO
    v = (g.get('circ') or {}).get(c['slug'])
    if v in (NO, CARRERAS, TODO):
        return v
    return NO if not c.get('grabar') else TODO if c.get('solo_carreras') else CARRERAS


def descarte(g: dict, c: dict, fecha: str, hora: str, t1, t2) -> str | None:
    """None si la sesión se guarda; si no, por qué no: 'dia' o 'nombre'."""
    d = date.fromisoformat(fecha)
    if hora.zfill(5) < MADRUGADA:
        d -= timedelta(days=1)
    if d.isoweekday() not in g.get('dias', DIAS):
        return 'dia'
    if modo(g, c) != TODO and not (con_nombre(t1, t2) and (_n(t1) or not c.get('solo_evento'))):
        return 'nombre'
    return None
