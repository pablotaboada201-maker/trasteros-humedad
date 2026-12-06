"""BRONZE: los ficheros se guardan tal como llegan (CSV y JSON Lines), sin transformarlos."""
import shutil

from .comun import DATOS, BRONZE, titulo, ruta


def capa_bronze(con):
    titulo("BRONZE · los ficheros tal como llegaron")
    shutil.copytree(DATOS / "operativa", BRONZE / "operativa")     # CSV exportados de la base operativa
    shutil.copytree(DATOS / "sensores", BRONZE / "sensores")       # un fichero JSON Lines por día de llegada

    # Bronze ya se puede consultar sin transformar nada (esquema al leer).
    con.sql(f"""
        SELECT 'lecturas (JSON Lines)' AS fuente, count(*) AS filas
        FROM read_json('{ruta(BRONZE)}/sensores/*.jsonl', format = 'newline_delimited', columns = {{'unidad': 'VARCHAR'}})
        UNION ALL
        SELECT 'pagos (CSV)', count(*) FROM read_csv('{ruta(BRONZE)}/operativa/pagos.csv', all_varchar = true)
    """).show()
