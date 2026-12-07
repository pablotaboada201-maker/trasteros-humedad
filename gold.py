"""GOLD: una tabla Parquet por pregunta de resumen, construida solo desde silver.

P1 (el detalle de un contrato) no necesita tabla gold: se consulta directamente en silver.
"""
from .comun import GOLD, UMBRAL, titulo, ruta


def capa_gold(con):
    titulo("GOLD · una tabla por pregunta")
    GOLD.mkdir()

    def guardar(nombre, sql):
        con.sql(f"COPY ({sql}) TO '{ruta(GOLD)}/{nombre}.parquet' (FORMAT PARQUET)")
        con.sql(f"CREATE VIEW g_{nombre} AS SELECT * FROM read_parquet('{ruta(GOLD)}/{nombre}.parquet')")

    # P2 · ocupación de cada tamaño el día 1 de cada mes, y la demanda: solicitudes y cuántas se quedaron sin unidad
    guardar("ocupacion_mensual", """
        WITH meses AS (
            SELECT CAST(mes AS DATE) AS mes
            FROM generate_series(TIMESTAMP '2024-01-01', TIMESTAMP '2026-10-01', INTERVAL 1 MONTH) AS g(mes)
        ), ocupacion AS (
            SELECT m.mes, u.tipo_id, count(*) AS unidades, count(c.contrato_id) AS ocupadas
            FROM meses m
            CROSS JOIN s_unidades u
            LEFT JOIN s_contratos c ON c.unidad_id = u.unidad_id
                 AND c.fecha_inicio <= m.mes AND (c.fecha_fin IS NULL OR c.fecha_fin > m.mes)
            GROUP BY m.mes, u.tipo_id
        ), demanda AS (
            SELECT CAST(date_trunc('month', fecha_solicitud) AS DATE) AS mes, tipo_id,
                   count(*) FILTER (WHERE estado <> 'anulada') AS solicitudes,
                   count(*) FILTER (WHERE estado IN ('en_espera', 'desistida')) AS no_atendidas
            FROM s_reservas
            GROUP BY CAST(date_trunc('month', fecha_solicitud) AS DATE), tipo_id
        )
        SELECT o.mes, t.nombre AS tamano, round(100.0 * o.ocupadas / o.unidades, 1) AS ocupacion_pct,
               coalesce(d.solicitudes, 0) AS solicitudes, coalesce(d.no_atendidas, 0) AS no_atendidas
        FROM ocupacion o
        JOIN s_tipos_unidad t ON t.tipo_id = o.tipo_id
        LEFT JOIN demanda d ON d.mes = o.mes AND d.tipo_id = o.tipo_id""")

    # P3 · tasa de impago mensual por tipo de cliente (los recibos pendientes aún no han vencido: no cuentan)
    guardar("impago_mensual", """
        SELECT pg.mes, cl.tipo_cliente, count(*) AS recibos,
               count(*) FILTER (WHERE pg.estado IN ('impagado', 'devuelto')) AS impagados,
               round(100.0 * count(*) FILTER (WHERE pg.estado IN ('impagado', 'devuelto')) / count(*), 1) AS tasa_impago_pct
        FROM s_pagos pg
        JOIN s_contratos c ON c.contrato_id = pg.contrato_id
        JOIN s_reservas r ON r.reserva_id = c.reserva_id
        JOIN s_clientes cl ON cl.cliente_id = r.cliente_id
        WHERE pg.estado <> 'pendiente'
        GROUP BY pg.mes, cl.tipo_cliente""")

    # P4 · por unidad: horas por encima del umbral (sensores) junto a recibos, impagos y bajas (operativa)
    guardar("humedad_unidad", f"""
        WITH horas AS (
            SELECT unidad_id, count(*) AS horas_medidas,
                   count(*) FILTER (WHERE humedad > {UMBRAL}) AS horas_sobre_umbral
            FROM s_lecturas GROUP BY unidad_id
        ), recibos AS (
            SELECT c.unidad_id, count(*) AS recibos,
                   count(*) FILTER (WHERE pg.estado IN ('impagado', 'devuelto')) AS impagados
            FROM s_pagos pg JOIN s_contratos c ON c.contrato_id = pg.contrato_id
            WHERE pg.estado <> 'pendiente'
            GROUP BY c.unidad_id
        ), bajas AS (
            SELECT unidad_id, count(*) AS bajas FROM s_contratos WHERE fecha_fin IS NOT NULL GROUP BY unidad_id
        )
        SELECT u.unidad_id, coalesce(h.horas_sobre_umbral, 0) AS horas_sobre_umbral,
               round(100.0 * h.horas_sobre_umbral / h.horas_medidas, 1) AS pct_horas_sobre_umbral,
               coalesce(r.recibos, 0) AS recibos, coalesce(r.impagados, 0) AS impagados, coalesce(b.bajas, 0) AS bajas
        FROM s_unidades u
        LEFT JOIN horas h ON h.unidad_id = u.unidad_id
        LEFT JOIN recibos r ON r.unidad_id = u.unidad_id
        LEFT JOIN bajas b ON b.unidad_id = u.unidad_id""")

    # P5 · las tres últimas lecturas de cada unidad; está en alerta si las tres superan el umbral
    guardar("estado_actual", f"""
        WITH ultimas AS (
            SELECT unidad_id, ts, humedad,
                   row_number() OVER (PARTITION BY unidad_id ORDER BY ts DESC) AS n     -- 1 = la más reciente
            FROM s_lecturas
        )
        SELECT unidad_id, max(ts) AS ultima_lectura,
               max(CASE WHEN n = 1 THEN humedad END) AS humedad_actual,
               min(humedad) > {UMBRAL} AS en_alerta
        FROM ultimas
        WHERE n <= 3
        GROUP BY unidad_id""")

    con.sql(f"""SELECT 'ocupacion_mensual' AS tabla_gold, count(*) AS filas FROM g_ocupacion_mensual
                UNION ALL SELECT 'impago_mensual', count(*) FROM g_impago_mensual
                UNION ALL SELECT 'humedad_unidad', count(*) FROM g_humedad_unidad
                UNION ALL SELECT 'estado_actual', count(*) FROM g_estado_actual""").show()
