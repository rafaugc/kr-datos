"""Qué se guarda y qué no. Se pasan con:  python -m unittest discover pruebas"""
import json
import unittest
from pathlib import Path

from grabador import apex, filtro, unir

CASOS = json.loads((Path(__file__).parent / 'titulos.json').read_text(encoding='utf-8'))['casos']


class Clase(unittest.TestCase):
    def test_carrera_qualy_u_otra(self):
        mal = [(a, b, filtro.clase(a, b), c) for a, b, c, _ in CASOS if filtro.clase(a, b) != c]
        self.assertEqual(mal, [])

    def test_nombre_propio(self):
        mal = [(a, b, filtro.con_nombre(a, b), n) for a, b, _, n in CASOS if filtro.con_nombre(a, b) != n]
        self.assertEqual(mal, [])



class Tipo(unittest.TestCase):
    """El tipo que se guarda con la sesión («Cronos» o «Carrera») dice lo mismo que la clase."""

    def test_clasificaciones_y_carreras(self):
        mal = [(a, b, apex._tipo((a, b))) for a, b, c, _ in CASOS if c != 'otra' and apex._tipo((a, b)) != ('Cronos' if c == 'qualy' else 'Carrera')]
        self.assertEqual(mal, [])

    def test_lo_demas_como_siempre(self):
        self.assertEqual([apex._tipo(('', x)) for x in ('Sesión 7', "10'", '1 tanda', 'LIBRES', 'ENTRENOS +65', 'FP 2', 'Previa (sin anunciar)')],
                         ['Carrera', 'Carrera', 'Carrera', 'Cronos', 'Cronos', 'Cronos', 'Cronos'])

    def test_corrige_las_ya_guardadas(self):
        s = {'title': 'QUALY JUNIOR', 'group': 'QUALY JUNIOR', 'type': 'Carrera', 'source': 'grabador', 'stints': []}
        self.assertTrue(unir.limpiar(s))
        self.assertEqual(s['type'], 'Cronos')
        self.assertFalse(unir.limpiar(s))

    def test_no_toca_las_subidas_de_un_pdf(self):
        s = {'title': '+95 Carrera 1', 'group': '+95', 'type': 'Carrera 1', 'source': 'Resumen.pdf', 'stints': []}
        self.assertFalse(unir.limpiar(s))


HEN = {'slug': 'henakart', 'grabar': True}
DR7 = {'slug': 'circuito-dr7', 'grabar': True, 'solo_carreras': True}
CAM = {'slug': 'karting-campillos', 'grabar': True, 'solo_evento': True}
INV = {'slug': 'henakart-inverso', 'grabar': False, 'inverso_de': 'henakart'}
VIE, MIE = '2026-12-25', '2026-12-09'


class Pulsadores(unittest.TestCase):
    def test_sin_tocar_nada_se_graban_los_activados(self):
        self.assertEqual(filtro.modo({}, HEN), filtro.CARRERAS)
        self.assertEqual(filtro.modo({}, dict(HEN, grabar=False)), filtro.NO)
        self.assertEqual(filtro.modo({}, DR7), filtro.TODO)

    def test_manda_el_pulsador_de_la_app(self):
        g = {'circ': {'henakart': 0, 'circuito-dr7': 1}}
        self.assertEqual(filtro.modo(g, HEN), filtro.NO)
        self.assertEqual(filtro.modo(g, DR7), filtro.CARRERAS)
        self.assertEqual(filtro.modo({'circ': {'henakart': 1}}, dict(HEN, grabar=False)), filtro.CARRERAS)

    def test_el_circuito_inverso_no_se_graba_aparte(self):
        self.assertEqual(filtro.modo({'circ': {'henakart-inverso': 2}}, INV), filtro.NO)

    def test_carrera_con_nombre_en_viernes_se_guarda(self):
        self.assertIsNone(filtro.descarte({}, HEN, VIE, '10:00', 'CZCK GP11 +85', 'Final'))

    def test_tanda_y_carrera_sin_nombre_no_se_guardan(self):
        self.assertEqual(filtro.descarte({}, HEN, VIE, '10:00', '', 'Sesión 7'), 'nombre')
        self.assertEqual(filtro.descarte({}, HEN, VIE, '10:00', '', 'Carrera 35'), 'nombre')

    def test_en_un_circuito_de_solo_carreras_vale_sin_nombre(self):
        self.assertIsNone(filtro.descarte({}, DR7, VIE, '10:00', '', 'Carrera 2'))

    def test_donde_escriben_a_mano_hasta_las_tandas_solo_vale_lo_que_lleva_evento(self):
        f = lambda t1, t2, **k: filtro.descarte(k, CAM, VIE, '10:00', t1, t2)
        self.assertEqual([f('', x) for x in ('CARRERA GR.1', 'crono 4t', 'ENTRENO GR. 2', 'qualy', 'CARRERA VEINLUC')], ['nombre'] * 5)
        self.assertIsNone(f('2H', 'CARRERA 2H'))
        self.assertIsNone(f('GP KARTIANOS KC+', 'R1 G1 KC+'))
        self.assertIsNone(f('', 'CARRERA GR.1', circ={'karting-campillos': 2}))      # en «Todo» se guarda todo

    def test_los_dias_por_defecto_son_viernes_sabado_y_domingo(self):
        f = lambda d: filtro.descarte({}, HEN, d, '10:00', 'X', 'Final')
        self.assertEqual([f(f'2026-12-{d}') for d in range(21, 28)], ['dia'] * 4 + [None] * 3)

    def test_se_pueden_elegir_otros_dias(self):
        self.assertIsNone(filtro.descarte({'dias': [3]}, HEN, MIE, '12:20', 'INDIVIDUAL 1H', 'CARRERA'))
        self.assertEqual(filtro.descarte({'dias': [3]}, HEN, VIE, '12:20', 'INDIVIDUAL 1H', 'CARRERA'), 'dia')

    def test_ningun_dia_elegido_no_es_lo_mismo_que_no_haber_tocado_nada(self):
        self.assertEqual(filtro.descarte({'dias': []}, HEN, VIE, '10:00', 'X', 'Final'), 'dia')

    def test_pasada_la_medianoche_sigue_siendo_el_dia_anterior(self):
        lunes = '2026-12-28'
        self.assertIsNone(filtro.descarte({}, HEN, lunes, '01:30', '25 HORAS', 'Final'))
        self.assertEqual(filtro.descarte({}, HEN, lunes, '06:30', '25 HORAS', 'Final'), 'dia')

    def test_titulos_de_una_sesion_guardada(self):
        self.assertEqual(filtro.titulos({'title': 'CZCK GP11 +85 - Final', 'group': 'Final', 'source': 'grabador'}), ('CZCK GP11 +85', 'Final'))
        self.assertEqual(filtro.titulos({'title': 'Sesión 7', 'group': 'Sesión 7', 'source': 'grabador'}), ('', 'Sesión 7'))
        self.assertEqual(filtro.titulos({'title': 'COPA', 'group': '', 'source': 'grabador'}), ('COPA', ''))
        self.assertEqual(filtro.titulos({'title': '+95 Carrera 1', 'group': '+95', 'type': 'Carrera 1', 'source': 'Resumen.pdf'}), ('+95', 'Carrera 1'))


if __name__ == '__main__':
    unittest.main()
