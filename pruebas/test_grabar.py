"""Dónde acaba cada sesión que se graba, y qué pasa al encender o apagar un circuito desde la app."""
import asyncio
import json
import os
import tempfile
import time
import types
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from grabador import ajustes, grabar, indice, unir
from grabador.apex import ApexState

HEN = {'slug': 'henakart', 'nombre': 'Henakart', 'tz': 'Europe/Madrid', 'grabar': True}
VIE, MIE = '2026-12-25 11:00', '2026-12-09 11:00'


def ts(cuando):
    return datetime.strptime(cuando, '%Y-%m-%d %H:%M').replace(tzinfo=ZoneInfo('Europe/Madrid')).timestamp()


def sesion(st, cuando, t1, t2, vueltas=3, karts=('7', '9', '12')):
    """Manda por el canal una sesión entera, como lo hace Apex."""
    t = ts(cuando)
    st.feed(f'title1||{t1}\ntitle2||{t2}\n', t)
    st.feed('grid||<tbody><tr data-id="r0" class="head"><td data-type="no">Kart</td><td data-type="dr">Piloto</td><td data-type="llp">Última</td></tr>'
            + ''.join(f'<tr data-id="r{i + 1}"><td>{k}</td><td>PILOTO {k}</td><td></td></tr>' for i, k in enumerate(karts)) + '</tbody>', t)
    for v in range(1, vueltas + 1):
        for i, _ in enumerate(karts):
            st.feed(f'r{i + 1}c3|tn|5{v}.{i}00', t + v * 55 + i)


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        (self.dir / 'data').mkdir()
        (self.dir / 'circuitos.json').write_text(json.dumps([HEN, {'slug': 'henakart-inverso', 'nombre': 'x', 'grabar': False, 'inverso_de': 'henakart'}]))
        for m, k, v in ((grabar, 'ROOT', self.dir), (indice, 'ROOT', self.dir), (unir, 'ROOT', self.dir), (ajustes, 'ROOT', self.dir),
                        (ajustes, 'PIL', self.dir / 'data' / 'pilotos.json'), (grabar, 'MINE', {})):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        self.st = ApexState('henakart', 'Henakart')
        self.stats = {'sesiones': 0}

    def pulsadores(self, **g):
        ajustes.PIL.write_text(json.dumps({'grabar': g}))

    def hay(self, base):
        return sorted(str(f.relative_to(self.dir / 'data' / base)) for f in (self.dir / 'data' / base).rglob('*.json'))

    def rapido(self, **mas):
        """El reloj del grabador, mil veces más rápido. `mas`: lo que se cambia además en grabar.py."""
        real, t0, dormir = time.time, time.time(), asyncio.sleep
        reloj = types.SimpleNamespace(time=lambda: t0 + (real() - t0) * 1000, strftime=time.strftime, gmtime=time.gmtime)
        for m, k, v in ((grabar, 'time', reloj), (grabar.asyncio, 'sleep', lambda s: dormir(s / 1000)), (grabar, 'log', lambda *a: None), *((grabar, k, v) for k, v in mas.items())):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        return reloj, dormir

    def graba(self, cuando, t1, t2, **k):
        sesion(self.st, cuando, t1, t2, **k)
        self.st.close_session()
        grabar.save_sessions(self.st, self.stats, HEN)


class Guardar(ConCarpeta):
    def test_carrera_con_nombre(self):
        self.graba(VIE, 'CZCK +85', 'Final')
        self.assertEqual(self.hay('sesiones'), ['henakart/2026-12-25/2026-12-25_1100_henakart.json'])
        self.assertEqual(self.hay('descartadas'), [])

    def test_tanda(self):
        self.graba(VIE, '', 'Sesión 7')
        self.assertEqual(self.hay('sesiones'), [])
        self.assertEqual(self.hay('descartadas'), ['henakart/2026-12-25/2026-12-25_1100_henakart.json'])
        s = json.loads((self.dir / 'data/descartadas/henakart/2026-12-25/2026-12-25_1100_henakart.json').read_text())
        self.assertEqual(s['descarte'], 'nombre')

    def test_dia_no_elegido(self):
        self.graba(MIE, 'INDIVIDUAL 1H', 'CARRERA')
        self.assertEqual((self.hay('sesiones'), len(self.hay('descartadas'))), ([], 1))

    def test_el_nombre_que_vale_es_el_ultimo(self):
        sesion(self.st, VIE, '', 'Sesión 7')
        self.st.session_title = ('CZCK +85', 'Final')      # el circuito lo escribe con la carrera en marcha
        self.st.close_session()
        grabar.save_sessions(self.st, self.stats, HEN)
        self.assertEqual(len(self.hay('sesiones')), 1)


class EnVivo(ConCarpeta):
    def test_solo_lo_que_se_va_a_guardar(self):
        sesion(self.st, VIE, '', 'Sesión 7')
        grabar.save_live(self.st, self.stats, HEN)
        self.assertEqual(self.hay('envivo'), [])
        self.st.session_title = ('CZCK +85', 'Final')
        grabar.save_live(self.st, self.stats, HEN)
        self.assertEqual(self.hay('envivo'), ['henakart.json'])

    def test_se_quita_si_deja_de_guardarse(self):
        sesion(self.st, VIE, 'CZCK +85', 'Final')
        grabar.save_live(self.st, self.stats, HEN)
        self.pulsadores(dias=[1])
        grabar.save_live(self.st, self.stats, HEN)
        self.assertEqual(self.hay('envivo'), [])


class Encender(ConCarpeta):
    def test_circuitos_elegidos(self):
        self.assertEqual([c['slug'] for c in grabar.elegidos()], ['henakart'])
        self.pulsadores(circ={'henakart': 0})
        self.assertEqual(grabar.elegidos(), [])

    def test_apagado_termina_la_sesion_en_curso_y_para(self):
        fin = time.time() + 600
        self.assertTrue(grabar.sigue(self.st, HEN, fin))
        self.assertFalse(grabar.sigue(self.st, HEN, time.time() - 1))
        self.pulsadores(circ={'henakart': 0})
        self.assertFalse(grabar.sigue(self.st, HEN, fin))
        sesion(self.st, VIE, 'CZCK +85', 'Final')
        self.assertTrue(grabar.sigue(self.st, HEN, fin))
        self.st.close_session()
        self.assertFalse(grabar.sigue(self.st, HEN, fin))


class Turno(ConCarpeta):
    """El turno entero, con el reloj mil veces más rápido."""

    def corre(self, minutos, *pasos):
        self.grabando = []

        async def record(c, fin, stats, raw):
            self.grabando.append(c['slug'])
            while grabar.sigue(self.st, c, fin):
                await dormir(0.005)
        reloj, dormir = self.rapido(record=record, publish_git=lambda: None, resolve=lambda c: dict(c, port=1), PUB=None)
        self.addCleanup(setattr, ajustes, 'poll', ajustes.poll)
        ajustes.poll, t0 = lambda: 0, reloj.time()
        os.environ['KR_PUBLICAR'] = '1'
        self.addCleanup(os.environ.pop, 'KR_PUBLICAR')

        async def todo():
            t = asyncio.create_task(grabar.main_async(minutos, None))
            for paso in pasos:       # repartidos por el turno
                await dormir(minutos * 0.06 / (len(pasos) + 1))
                self.assertFalse(t.done())
                paso()
            await t
        asyncio.run(todo())
        return reloj.time() - t0

    def test_con_todo_apagado_sigue_atento_y_al_encender_graba(self):
        self.pulsadores(circ={'henakart': 0})
        dura = self.corre(10, self.enciende)
        self.assertEqual(self.grabando, ['henakart'])
        self.assertGreaterEqual(dura, 600)

    def test_apagar_y_volver_a_encender(self):
        self.corre(12, self.apaga, self.enciende)
        self.assertEqual(self.grabando, ['henakart', 'henakart'])

    def test_apagar_no_lo_vuelve_a_encender_solo(self):
        self.corre(12, self.apaga)
        self.assertEqual(self.grabando, ['henakart'])

    def test_mira_si_el_otro_grabador_sigue_vivo(self):
        self.addCleanup(setattr, grabar, '_gh', grabar._gh)
        mira = []
        grabar._gh = lambda metodo, ruta, cuerpo=None: mira.append(ruta) or {'total_count': 1}
        self.corre(50)
        self.assertEqual([r.split('?')[0] for r in mira], ['workflows/grabar2.yml/runs'] * 2)

    def enciende(self):
        self.pulsadores(circ={'henakart': 1})

    def apaga(self):
        self.pulsadores(circ={'henakart': 0})


class ElOtro(ConCarpeta):
    """Si el otro grabador se cae, este lo vuelve a lanzar: el aviso programado de GitHub puede tardar horas (27/12/2026: 9 h con uno solo)."""

    def vigila(self, *turnos, yo='grabar.yml'):
        """`turnos`: cuántos turnos del otro hay en marcha cada vez que se mira (o el fallo de GitHub). Devuelve lo que ha lanzado."""
        turnos, lanzados = list(turnos), []

        def gh(metodo, ruta, cuerpo=None):
            if metodo == 'POST':
                lanzados.append((ruta, cuerpo))
                return {}
            n = turnos.pop(0)
            if isinstance(n, Exception):
                raise n
            return {'total_count': n}
        reloj, _ = self.rapido(_gh=gh, WF=yo)
        asyncio.run(grabar.vigila(reloj.time() + (len(turnos) * 20 - 5) * 60))
        self.assertEqual(turnos, [])
        return lanzados

    def test_si_sigue_vivo_no_hace_nada(self):
        self.assertEqual(self.vigila(1, 2, 1), [])

    def test_si_se_ha_caido_lo_lanza_y_deja_de_insistir_cuando_vuelve(self):
        self.assertEqual(self.vigila(1, 0, 0, 1, 1), [('workflows/grabar2.yml/dispatches', {'ref': 'main'})] * 2)

    def test_el_segundo_vigila_al_primero(self):
        self.assertEqual(self.vigila(0, yo='grabar2.yml'), [('workflows/grabar.yml/dispatches', {'ref': 'main'})])

    def test_si_github_falla_lo_vuelve_a_mirar(self):
        self.assertEqual(len(self.vigila(OSError('sin red'), 0)), 1)

    def test_sin_respuesta_no_lanza_nada(self):
        self.rapido(_gh=lambda *a: None)
        asyncio.run(grabar.vigila(grabar.time.time() + 30 * 60))


class Lista(ConCarpeta):
    """data/descartadas.json: lo que la app enseña para poder recuperarlo."""
    HOY = ts('2026-12-28 12:00')

    def lista(self):
        indice.descartadas(self.HOY)
        return json.loads((self.dir / 'data' / 'descartadas.json').read_text())

    def test_lo_que_ensena(self):
        self.graba(VIE, '', 'Carrera 35')
        self.graba('2026-12-26 18:00', '', 'Sesión 7', karts=('1', '2'))
        self.assertEqual(self.lista(), {'dias': 30, 'l': [
            {'p': 'henakart/2026-12-26/2026-12-26_1800_henakart.json', 'h': '18:00', 't': 'Sesión 7', 'n': 2, 'v': 3, 'x': 'nombre'},
            {'p': 'henakart/2026-12-25/2026-12-25_1100_henakart.json', 'h': '11:00', 't': 'Carrera 35', 'n': 3, 'v': 3, 'x': 'nombre'}]})

    def test_a_los_30_dias_se_borran(self):
        self.graba('2026-11-27 18:00', '', 'Sesión 7')
        self.graba('2026-11-28 18:00', '', 'Sesión 8')
        self.assertEqual([x['t'] for x in self.lista()['l']], ['Sesión 8'])
        self.assertEqual(len(self.hay('descartadas')), 1)

    def test_fuera_si_ya_esta_guardada_con_nombre(self):
        self.graba(VIE, 'CZCK +85', 'Final')
        self.graba('2026-12-25 11:01', '', 'Sin anunciar')       # el otro grabador se enganchó tarde y no vio el nombre
        self.assertEqual(self.lista()['l'], [])
        self.assertEqual(len(self.hay('sesiones')), 1)

    def test_no_reescribe_el_archivo_si_no_cambia_nada(self):
        self.graba(VIE, '', 'Carrera 35')
        self.lista()
        f = self.dir / 'data' / 'descartadas.json'
        antes = f.stat().st_mtime_ns
        self.lista()
        self.assertEqual(f.stat().st_mtime_ns, antes)

    def test_los_dos_grabadores_no_la_repiten(self):
        self.graba(VIE, '', 'Carrera 35')
        self.graba(VIE, '', 'Carrera 35')
        self.assertEqual(len(self.hay('descartadas')), 2)
        unir.main()
        self.assertEqual(len(self.hay('descartadas')), 1)


if __name__ == '__main__':
    unittest.main()
