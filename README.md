# Grabador de Apex Timing

Graba automáticamente los tiempos en directo de los circuitos que usan **Apex Timing** y los guarda en `data/sesiones/`.

- **Grabar circuitos** (`.github/workflows/grabar.yml` y `grabar2.yml`): turnos de casi 6 horas que se relevan solapándose, así que no hay cortes. Solo guarda cuando hay vueltas.
- **Fotos** (`fotos.yml`): foto de la clasificación final de Apex de cada sesión, en las Releases `fotos-AAAA-MM-DD`.
- **Descubrir circuitos** (`descubrir.yml`): cada sábado busca qué circuitos emiten y lo deja en `data/circuitos_detectados.json`.
- **Peticiones** (`peticiones.yml`): atiende solo las peticiones (issues) del dueño del repositorio.
- **Ajustes** (rama `telemetria`, carpeta `aj/`): cambios que deja la app con la llave; el grabador los aplica a `data/pilotos.json`.

Los circuitos están en `circuitos.json`; cuáles se graban, qué días y si vale cualquier sesión o solo las que tienen nombre se elige en la app
(`grabador/filtro.py`). Lo que no se guarda queda 30 días en `data/descartadas/`.

Pruebas: `python -m unittest discover -s pruebas -t .`
