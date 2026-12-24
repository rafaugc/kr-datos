"""Tardes reales grabadas de Apex (data/muestras), pasadas por el grabador entero como si las recibiera en directo."""
import asyncio
import gzip
import json
import types
import unittest
from pathlib import Path

from grabador import grabar
from pruebas.test_grabar import ConCarpeta

MUESTRAS = Path(__file__).resolve().parent.parent / 'data' / 'muestras'


class Canal:
    """Hace de Apex: entrega cada mensaje a su hora. El reloj es el de la grabación."""

    def __init__(self, archivo, mueve=0, al_llegar=None):
        self.m = [json.loads(x) for x in gzip.open(MUESTRAS / archivo, 'rt', encoding='utf-8')]
        self.mueve, self.al_llegar, self.i = mueve, al_llegar, 0
        self.ahora = self.m[0][0] + mueve
        self.fin = self.m[-1][0] + mueve + 1

    def connect(self, *a, **k):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def send(self, _):
        pass

    async def recv(self):
        if self.i >= len(self.m):
            self.ahora = self.fin
            raise asyncio.TimeoutError
        t, msg = self.m[self.i]
        t += self.mueve
        if t - self.ahora > 60:          # Apex callado: el grabador deja de esperar al minuto
            self.ahora += 60
            raise asyncio.TimeoutError
        self.i, self.ahora = self.i + 1, max(self.ahora, t)
        if self.al_llegar:
            self.al_llegar(self)
        return msg


class Tarde(ConCarpeta):
    def pasa(self, canal, c):
        reloj = types.SimpleNamespace(time=lambda: canal.ahora, strftime=grabar.time.strftime, gmtime=grabar.time.gmtime)
        nada = lambda *a, **k: None
        for m, k, v in ((grabar, 'time', reloj), (grabar.websockets, 'connect', canal.connect), (grabar, 'revisar_historico', None),
                        (grabar, 'HIST_EVERY', float('inf')), (grabar, 'sample_write', nada), (grabar, 'log', nada)):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        st = {'conexiones': 0, 'mensajes': 0, 'sesiones': 0, 'errores_lectura': 0}
        asyncio.run(grabar.record(dict(c, port=1), canal.fin, st, self.dir))
        self.assertEqual(st['errores_lectura'], 0)
        t = lambda b: sorted((json.loads(f.read_text())['time'], json.loads(f.read_text())['title']) for f in (self.dir / 'data' / b).rglob('*.json'))
        return t('sesiones'), t('descartadas')

    HEN = {'slug': 'henakart', 'nombre': 'Henakart', 'grabar': True}
    CARRERAS = [('17:02', 'TROFEO NAVIDAD +90 - CRONOS'), ('17:19', 'TROFEO NAVIDAD +90 - CARRERA'), ('17:39', 'TROFEO NAVIDAD +90 - CARRERA'),
                ('19:07', 'CRONOS 85 A - Clasificación'), ('19:22', 'CRONOS 85 B - Clasificación'),
                ('19:55', 'TROFEO DE NAVIDAD +85  - GRUPO B'), ('20:35', 'TROFEO NAVIDAD +85 - GRUPO A')]
    TANDAS = [('16:28', 'Sesión 7'), ('18:28', 'Sesión 10')]

    def test_sabado(self):
        self.assertEqual(self.pasa(Canal('bruto_henakart_1520-2120.jsonl.gz'), self.HEN), (self.CARRERAS, self.TANDAS))

    def test_la_misma_tarde_en_miercoles(self):
        self.assertEqual(self.pasa(Canal('bruto_henakart_1520-2120.jsonl.gz', mueve=-3 * 86400), self.HEN), ([], sorted(self.CARRERAS + self.TANDAS)))

    def test_apagado_en_mitad_de_una_carrera(self):
        apagado = []

        def apaga(canal):
            if not apagado and canal.i > 3000:
                self.pulsadores(circ={'henakart': 0})
                apagado.append(canal.ahora)
        canal = Canal('bruto_henakart_1520-2120.jsonl.gz', al_llegar=apaga)
        # la carrera de las 17:19 se guarda entera (la bandera a cuadros cayó a las 17:37) y ya no escucha más
        self.assertEqual(self.pasa(canal, self.HEN), (self.CARRERAS[:2], self.TANDAS[:1]))
        self.assertLess(canal.i, len(canal.m) / 4)


if __name__ == '__main__':
    unittest.main()
