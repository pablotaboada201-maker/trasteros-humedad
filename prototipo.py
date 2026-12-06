"""Prototipo del lago de datos de los trasteros con control de humedad (AE03, grupo 4).

Uso, desde la carpeta del repositorio:   python prototipo.py

Borra el lago, genera los datos con semilla fija y construye bronze -> silver -> gold con DuckDB.
Después responde a las cinco preguntas del negocio (P1-P5).
"""
import shutil
import sys
import time

import duckdb

from etapas.comun import RAIZ, DATOS, LAGO, titulo
from etapas.bronze import capa_bronze
from etapas.silver import capa_silver
from etapas.gold import capa_gold
from etapas.preguntas import preguntas

sys.path.insert(0, str(RAIZ / "generador"))
import genera_datos_trasteros as generador  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):                       # para que la consola de Windows no falle con las tablas
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
inicio = time.perf_counter()

if LAGO.exists():
    shutil.rmtree(LAGO)                                       # siempre desde un lago vacío
titulo("DATOS · generador propio con semilla fija (2026)")
manifiesto = generador.generar(DATOS, escala=1.0, semilla=2026)
print(f"{manifiesto['filas_total']:,} filas generadas en datos/")

con = duckdb.connect()                                        # DuckDB en memoria: los datos viven en lago/
capa_bronze(con)
capa_silver(con)
capa_gold(con)
preguntas(con)
print(f"\nTotal: {time.perf_counter() - inicio:.1f} s")
