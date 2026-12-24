"""Peticiones de la página, recuperar de la copia en bruto y el fotógrafo: todos hacen caso a los pulsadores."""
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stdout

from grabador import ajustes, peticion, reprocesar
from pruebas.test_grabar import ConCarpeta
from pruebas.test_tarde_real import MUESTRAS, Tarde


class Peticion(ConCarpeta):
    def test_volver_a_anadir_un_circuito_apagado_lo_enciende(self):
        self.addCleanup(setattr, peticion, 'CIRC', peticion.CIRC)
        peticion.CIRC = self.dir / 'circuitos.json'
        self.pulsadores(circ={'henakart': 0, 'otro': 0}, dias=[6])
        peticion.add_circuit('Enlace: https://live.apex-timing.com/henakart/\nNombre: Henakart')
        self.assertEqual(json.loads(ajustes.PIL.read_text())['grabar'], {'circ': {'otro': 0}, 'dias': [6]})


class CopiaEnBruto(ConCarpeta):
    def reprocesa(self, *args):
        bruto = self.dir / 'bruto'
        bruto.mkdir()
        shutil.copy(MUESTRAS / 'bruto_henakart_1520-2120.jsonl.gz', bruto / 'henakart_20261219-1520.jsonl.gz')
        self.addCleanup(setattr, reprocesar, 'ROOT', reprocesar.ROOT)
        self.addCleanup(setattr, sys, 'argv', sys.argv)
        reprocesar.ROOT, sys.argv = self.dir, ['reprocesar', str(bruto), '--circuitos', 'henakart', *args]
        with redirect_stdout(io.StringIO()):
            reprocesar.main()
        return sorted((json.loads(f.read_text())['time'], json.loads(f.read_text())['title']) for f in (self.dir / 'data' / 'sesiones').rglob('*.json'))

    CARRERAS = [x for x in Tarde.CARRERAS if x[0] != '17:39']     # se solapa con la de las 17:19 y se llama igual: la toma por la misma

    def test_solo_lo_que_se_quiere(self):
        self.assertEqual(self.reprocesa(), self.CARRERAS)

    def test_todo_si_se_pide(self):
        self.assertEqual(self.reprocesa('--todo'), sorted(self.CARRERAS + Tarde.TANDAS))


if __name__ == '__main__':
    unittest.main()
