"""Ajustes que llegan de la app: qué se graba, qué sesiones cuentan y recuperar una descartada."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from grabador import ajustes


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        (self.dir / 'data').mkdir()
        viejo = ajustes.ROOT, ajustes.PIL
        ajustes.ROOT, ajustes.PIL = self.dir, self.dir / 'data' / 'pilotos.json'
        self.addCleanup(lambda: setattr(ajustes, 'ROOT', viejo[0]) or setattr(ajustes, 'PIL', viejo[1]))

    def aplica(self, *ops):
        """Lo mismo que hace el grabador: leer, aplicar, escribir y volver a leer."""
        d = ajustes.load()
        for o in ops:
            ajustes.apply_op(d, o)
        ajustes.PIL.write_text(ajustes.dump(d))
        return ajustes.load()


class Grabar(ConCarpeta):
    def test_dias(self):
        self.assertEqual(self.aplica({'o': 'g', 'd': [7, 3, 5, 3]})['grabar']['dias'], [3, 5, 7])
        self.assertEqual(self.aplica({'o': 'g', 'd': []})['grabar']['dias'], [])

    def test_dias_mal_escritos_no_cambian_nada(self):
        self.aplica({'o': 'g', 'd': [6]})
        for malo in ('viernes', [0, 9, 'x', True], None):
            self.assertEqual(self.aplica({'o': 'g', 'd': malo})['grabar']['dias'], [6], malo)

    def test_circuitos(self):
        d = self.aplica({'o': 'g', 'c': 'henakart', 'v': 0}, {'o': 'g', 'c': 'circuito-dr7', 'v': 2}, {'o': 'g', 'c': '../x', 'v': 1}, {'o': 'g', 'c': 'ariza', 'v': 7})
        self.assertEqual(d['grabar'], {'circ': {'circuito-dr7': 2, 'henakart': 0}})

    def test_no_se_pierde_al_aplicar_otros_ajustes(self):
        self.aplica({'o': 'g', 'd': [3, 6]}, {'o': 'g', 'c': 'henakart', 'v': 0})
        self.assertEqual(self.aplica({'o': 'q', 'n': 'ALGUIEN'})['grabar'], {'dias': [3, 6], 'circ': {'henakart': 0}})

    def test_el_grabador_lee_lo_ultimo(self):
        self.assertEqual(ajustes.grabar(), {})
        self.aplica({'o': 'g', 'd': [3]})
        self.assertEqual(ajustes.grabar(), {'dias': [3]})
        self.aplica({'o': 'g', 'd': [4]})
        os.utime(ajustes.PIL, (1, 1))
        self.assertEqual(ajustes.grabar(), {'dias': [4]})

    def test_un_archivo_roto_no_para_el_grabador(self):
        self.aplica({'o': 'g', 'd': [3]})
        ajustes.grabar()
        ajustes.PIL.write_text('{"grabar": {"di')
        os.utime(ajustes.PIL, (2, 2))
        self.assertEqual(ajustes.grabar(), {'dias': [3]})


class Cuenta(ConCarpeta):
    K = 'henakart|2026-12-19|16:26'

    def test_si_no_y_automatico(self):
        self.assertEqual(self.aplica({'o': 'c', 'k': self.K, 'v': 1})['cuenta'], {self.K: 1})
        self.assertEqual(self.aplica({'o': 'c', 'k': self.K, 'v': 0})['cuenta'], {self.K: 0})
        self.assertEqual(self.aplica({'o': 'c', 'k': self.K, 'v': None})['cuenta'], {})

    def test_clave_mal_escrita(self):
        self.assertEqual(self.aplica({'o': 'c', 'k': 'lo que sea', 'v': 1})['cuenta'], {})


class Caretas(ConCarpeta):
    K = 'henakart|2026-12-13|13:53'

    def test_cambian_no_cambian_y_automatico(self):
        self.assertEqual(self.aplica({'o': 'x', 'k': self.K, 'v': 1})['caretas'], {self.K: 1})
        self.assertEqual(self.aplica({'o': 'x', 'k': self.K, 'v': 0})['caretas'], {self.K: 0})
        self.assertEqual(self.aplica({'o': 'x', 'k': self.K, 'v': None})['caretas'], {})

    def test_mal_escrito(self):
        self.assertEqual(self.aplica({'o': 'x', 'k': 'lo que sea', 'v': 1}, {'o': 'x', 'k': self.K, 'v': True}, {'o': 'x', 'k': self.K, 'v': 5})['caretas'], {})

    def test_no_se_pierde_al_aplicar_otros_ajustes(self):
        self.aplica({'o': 'x', 'k': self.K, 'v': 1})
        self.assertEqual(self.aplica({'o': 'q', 'n': 'ALGUIEN'})['caretas'], {self.K: 1})


class Recuperar(ConCarpeta):
    REL = 'henakart/2026-12-09/2026-12-09_1220_henakart.json'

    def pon(self, base, rel, s):
        f = self.dir / 'data' / base / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(s))
        return f

    def test_vuelve_a_las_sesiones(self):
        f = self.pon('descartadas', self.REL, {'id': '2026-12-09_1220_henakart', 'title': 'X', 'descarte': 'dia'})
        self.aplica({'o': 'p', 'p': 'data/descartadas/' + self.REL})
        self.assertFalse(f.exists())
        s = json.loads((self.dir / 'data' / 'sesiones' / self.REL).read_text())
        self.assertEqual(s, {'id': '2026-12-09_1220_henakart', 'title': 'X', 'elegida': True})

    def test_no_pisa_otra_sesion_con_el_mismo_nombre(self):
        self.pon('sesiones', self.REL, {'id': '2026-12-09_1220_henakart', 'title': 'YA ESTABA'})
        self.pon('descartadas', self.REL, {'id': '2026-12-09_1220_henakart', 'title': 'X'})
        self.aplica({'o': 'p', 'p': 'data/descartadas/' + self.REL})
        d = self.dir / 'data' / 'sesiones' / 'henakart' / '2026-12-09'
        self.assertEqual({f.name: json.loads(f.read_text())['title'] for f in d.iterdir()},
                         {'2026-12-09_1220_henakart.json': 'YA ESTABA', '2026-12-09_1220_henakart-2.json': 'X'})

    def test_solo_de_la_carpeta_de_descartadas(self):
        f = self.pon('sesiones', self.REL, {'id': 'a'})
        for malo in ('data/sesiones/' + self.REL, 'data/descartadas/../pilotos.json', 'circuitos.json', None):
            self.aplica({'o': 'p', 'p': malo})
        self.assertTrue(f.exists())

    def test_aplicarlo_dos_veces_da_lo_mismo(self):
        self.pon('descartadas', self.REL, {'id': 'a', 'title': 'X'})
        o = {'o': 'p', 'p': 'data/descartadas/' + self.REL}
        self.aplica(o, o)
        self.assertEqual(len(list((self.dir / 'data' / 'sesiones').rglob('*.json'))), 1)


class BorradoQueFalla(unittest.TestCase):
    """Un archivo ya aplicado cuyo borrado falló se quedaba para siempre: el turno siguiente lo volvía a aplicar encima de lo decidido después (27/12/2026)."""

    def test_se_vuelve_a_borrar_sin_aplicarlo_otra_vez(self):
        hay, borra, falla = {'1-a.json': 'sha1'}, [], [True]

        def api(path, method='GET', body=None):
            if method == 'DELETE':
                borra.append(path)
                if falla[0]:
                    raise OSError('409')
                hay.pop(path.rsplit('/', 1)[1])
                return None
            return [{'name': n, 'sha': x, 'download_url': 'data:application/json,{"ops":[{"o":"q","n":"X"}]}'} for n, x in hay.items()]

        for n in ('_api', 'PENDING', 'FILES', 'SEEN'):
            self.addCleanup(setattr, ajustes, n, getattr(ajustes, n))
        ajustes._api, ajustes.PENDING, ajustes.FILES, ajustes.SEEN = api, [], [], set()
        self.assertEqual(ajustes.poll(), 1)
        self.assertEqual(ajustes.poll(), 0)
        self.assertEqual(borra, [])          # aún sin subir: no se toca
        ajustes.done(1)
        self.assertEqual(list(hay), ['1-a.json'])
        falla[0] = False
        self.assertEqual(ajustes.poll(), 0)
        self.assertEqual(hay, {})
        self.assertEqual(ajustes.PENDING, [])


if __name__ == '__main__':
    unittest.main()
