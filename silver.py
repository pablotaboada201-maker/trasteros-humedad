"""SILVER: se declara el esquema, se quitan los duplicados y se aplican las reglas de calidad.

Lo que no cumple una regla va a silver/_rechazos con su motivo, y al final se comprueba el cuadre:
bronze = silver + rechazadas + duplicadas.
"""
from .comun import BRONZE, SILVER, titulo, ruta


def capa_silver(con):
    titulo("SILVER · esquema, duplicados fuera y reglas de calidad")
    (SILVER / "operativa").mkdir(parents=True)
    (SILVER / "_rechazos").mkdir(parents=True)

    # --- Tablas operativas limpias: DuckDB deduce los tipos y DISTINCT quita las filas repetidas -------
    for tabla in ("tipos_unidad", "unidades", "clientes", "reservas", "contratos", "codigos_acceso", "accesos"):
        opciones = ", types = {'codigo': 'VARCHAR'}" if tabla == "codigos_acceso" else ""   # 012345 es texto, no un número
        con.sql(f"""COPY (SELECT DISTINCT * FROM read_csv('{ruta(BRONZE)}/operativa/{tabla}.csv'{opciones}))
                    TO '{ruta(SILVER)}/operativa/{tabla}.parquet' (FORMAT PARQUET)""")
        con.sql(f"CREATE VIEW s_{tabla} AS SELECT * FROM read_parquet('{ruta(SILVER)}/operativa/{tabla}.parquet')")

    # --- Pagos. Se leen como texto porque el importe a veces trae coma decimal (45,00) ----------------
    con.sql(f"""
        CREATE TABLE pagos AS
        SELECT DISTINCT CAST(pago_id AS INTEGER) AS pago_id, CAST(contrato_id AS INTEGER) AS contrato_id,
               CAST(mes AS DATE) AS mes,
               CAST(replace(importe, ',', '.') AS DECIMAL(7,2)) AS importe,      -- 45,00 -> 45.00
               estado
        FROM read_csv('{ruta(BRONZE)}/operativa/pagos.csv', all_varchar = true)""")
    # Regla de calidad: un recibo de un contrato que no existe no pasa a silver.
    con.sql(f"""COPY (SELECT * FROM pagos WHERE contrato_id IN (SELECT contrato_id FROM s_contratos))
                TO '{ruta(SILVER)}/operativa/pagos.parquet' (FORMAT PARQUET)""")
    con.sql(f"CREATE VIEW s_pagos AS SELECT * FROM read_parquet('{ruta(SILVER)}/operativa/pagos.parquet')")

    # --- Lecturas de los sensores: dos versiones del JSON ------------------------------------------
    # La versión 1 manda la humedad en «hum» y la 2 en «humedad_rel»; coalesce las junta en una columna.
    con.sql(f"""
        CREATE TABLE lecturas AS
        SELECT DISTINCT unidad AS unidad_id, CAST(ts AS TIMESTAMP) AS ts,
               coalesce(hum, humedad_rel) AS humedad_texto
        FROM read_json('{ruta(BRONZE)}/sensores/*.jsonl', format = 'newline_delimited',
                       columns = {{'unidad': 'VARCHAR', 'ts': 'VARCHAR', 'hum': 'VARCHAR', 'humedad_rel': 'VARCHAR'}})""")
    # Reglas de calidad: unidad que no existe, humedad que falta o no es un número, y humedad fuera de 0-100.
    con.sql("""
        CREATE TABLE lecturas_revisadas AS
        WITH t AS (
            SELECT *, TRY_CAST(replace(humedad_texto, ',', '.') AS DOUBLE) AS humedad      -- 54,1 -> 54.1
            FROM lecturas
        )
        SELECT *,
               CASE WHEN unidad_id NOT IN (SELECT unidad_id FROM s_unidades) THEN 'unidad_desconocida'
                    WHEN humedad IS NULL                                     THEN 'humedad_ausente'
                    WHEN humedad < 0 OR humedad > 100                         THEN 'humedad_fuera_de_rango'
               END AS motivo
        FROM t""")
    # Silver de lecturas particionado por el mes en que se midió (una lectura que llega tarde cae en su mes).
    con.sql(f"""COPY (SELECT unidad_id, ts, humedad, strftime(ts, '%Y-%m') AS mes
                      FROM lecturas_revisadas WHERE motivo IS NULL)
                TO '{ruta(SILVER)}/lecturas' (FORMAT PARQUET, PARTITION_BY (mes))""")
    con.sql(f"CREATE VIEW s_lecturas AS SELECT * FROM read_parquet('{ruta(SILVER)}/lecturas/*/*.parquet', hive_partitioning = true)")

    # --- Rechazos, con su motivo --------------------------------------------------------------------
    con.sql(f"""COPY (SELECT 'lecturas' AS tabla, unidad_id AS clave, humedad_texto AS valor, motivo
                      FROM lecturas_revisadas WHERE motivo IS NOT NULL
                      UNION ALL
                      SELECT 'pagos', CAST(pago_id AS VARCHAR), CAST(contrato_id AS VARCHAR), 'contrato_desconocido'
                      FROM pagos WHERE contrato_id NOT IN (SELECT contrato_id FROM s_contratos))
                TO '{ruta(SILVER)}/_rechazos/rechazos.parquet' (FORMAT PARQUET)""")

    print("Lecturas apartadas por cada regla de calidad:")
    con.sql("""SELECT coalesce(motivo, 'pasa a silver') AS resultado, count(*) AS lecturas
               FROM lecturas_revisadas GROUP BY motivo ORDER BY lecturas DESC""").show()

    print("Cuadre: ninguna fila se pierde sin explicación (bronze = silver + rechazadas + duplicadas):")
    con.sql(f"""
        WITH c AS (
            SELECT 'lecturas' AS tabla,
                   (SELECT count(*) FROM read_json('{ruta(BRONZE)}/sensores/*.jsonl', format = 'newline_delimited',
                                                   columns = {{'unidad': 'VARCHAR'}})) AS bronze,
                   (SELECT count(*) FROM lecturas) AS sin_duplicados,
                   (SELECT count(*) FROM s_lecturas) AS silver
            UNION ALL
            SELECT 'pagos',
                   (SELECT count(*) FROM read_csv('{ruta(BRONZE)}/operativa/pagos.csv', all_varchar = true)),
                   (SELECT count(*) FROM pagos),
                   (SELECT count(*) FROM s_pagos)
        )
        SELECT tabla, bronze, silver, sin_duplicados - silver AS rechazadas, bronze - sin_duplicados AS duplicadas
        FROM c""").show()

    print("Silver de lecturas: una carpeta por mes")
    con.sql("SELECT mes, count(*) AS lecturas FROM s_lecturas GROUP BY mes ORDER BY mes").show()
