# KR — grabador de Apex y datos (PÚBLICO)

- Aquí vive **el grabador** (`grabador/`, `.github/workflows/`) y **los datos públicos** (`circuitos.json`, `data/`) desde el 15/12/2026.
  Tiene que seguir siendo **público**: así GitHub Actions es gratis (el grabador va casi 24 h). No ponerlo en privado.
- No subir aquí nada personal (telemetría, trazados GPS, código de la app, llaves). La app es privada (`rafaugc/rafa_krtrnk`,
  ver su CLAUDE.md) y lo personal está en `rafaugc/kr-privado`.
- Rama `telemetria`: solo `aj/` (ajustes que deja la app; los aplica `grabador/ajustes.py`).
- El grabador recibe empujes continuos: antes de subir cambios, rebasar sobre origin/main.
- **Qué se graba** (24/12/2026): lo decide `grabador/filtro.py` con los pulsadores de la app (pestaña «Circuitos»), que llegan como
  ajustes `g` y se guardan en `data/pilotos.json`, clave `grabar` (`dias`: 1 = lunes; `circ`: 0 nada, 1 carreras con nombre, 2 todo). Sin tocar nada: viernes, sábado y
  domingo, y solo sesiones con un nombre escrito por el circuito; `solo_carreras` en `circuitos.json` = circuito que solo enciende Apex en carreras (se guarda todo).
  `solo_evento` = circuito que escribe a mano hasta las tandas de alquiler (Campillos: «CARRERA GR.1», «crono 4t»): allí solo vale lo que lleva también nombre de evento.
  Se escucha igualmente todos los días: lo que no se guarda va a `data/descartadas/` 30 días (lista en `data/descartadas.json`) y la app lo puede recuperar (ajuste `p`).
- **Un ajuste nuevo de la app** hay que enseñárselo antes al grabador (`apply_op`, `load` y `dump` de `ajustes.py`): lo que no conoce lo borra. Y los grabadores en marcha siguen
  con el código viejo hasta su relevo: tras subirlo, relevarlos (lanzar `grabar.yml` con `forzar` y, cuando lleve 3 min, cancelar el viejo; luego `grabar2.yml`).
- **Dos grabadores que se vigilan** (27/12/2026): cada 20 min cada uno mira si el otro sigue en marcha y, si no, lo lanza (`vigila` en `grabar.py`). El aviso programado de GitHub no
  basta: tardó 9 h en levantar al segundo cuando GitHub perdió su máquina. Para parar el grabador del todo hay que desactivar los dos flujos en Actions, no solo cancelar un turno.
- **Pruebas**: `python -m unittest discover -s pruebas -t .` (pasan tardes reales por el grabador entero). Nombres de sesiones: `pruebas/titulos.json`, igual que `test/titulos.json` de la app.
