"""Las cinco preguntas del negocio: una consulta por pregunta, con su tiempo de respuesta.

P1 se responde desde silver (es un detalle); P2-P5, desde su tabla gold.
"""
import time

from .comun import UMBRAL, titulo

CONTRATO = 370       # contrato del que se saca el detalle de P1


def responder(con, texto, sql):
    titulo(texto)
    inicio = time.perf_counter()
    con.sql(sql).show(max_rows=20)
    print(f"Respondida en {time.perf_counter() - inicio:.2f} s")


def preguntas(con):
    responder(con, f"P1 (detalle) · Recibos y accesos del contrato {CONTRATO}, con la deuda acumulada", f"""
        WITH movimientos AS (
            SELECT CAST(mes AS TIMESTAMP) AS momento, 'recibo ' || strftime(mes, '%Y-%m') AS movimiento, estado AS detalle,
                   CASE WHEN estado IN ('impagado', 'devuelto') THEN importe ELSE 0 END AS deuda
            FROM s_pagos WHERE contrato_id = {CONTRATO}
            UNION ALL
            SELECT a.instante, 'acceso', a.resultado, 0
            FROM s_accesos a JOIN s_codigos_acceso k ON k.codigo_id = a.codigo_id
            WHERE k.contrato_id = {CONTRATO}
        )
        SELECT momento, movimiento, detalle, sum(deuda) OVER (ORDER BY momento) AS deuda_acumulada
        FROM movimientos ORDER BY momento""")

    responder(con, "P2 (resumen) · Ocupación de cada tamaño el día 1 de cada mes y solicitudes que se quedaron sin unidad", """
        SELECT strftime(mes, '%Y-%m') AS mes, tamano, ocupacion_pct, solicitudes, no_atendidas
        FROM g_ocupacion_mensual WHERE mes >= DATE '2026-05-01'
        ORDER BY mes DESC, tamano""")

    responder(con, "P3 (resumen) · Tasa de impago mensual de particulares y pymes", """
        SELECT strftime(mes, '%Y-%m') AS mes, tipo_cliente, recibos, impagados, tasa_impago_pct
        FROM g_impago_mensual WHERE mes >= DATE '2026-05-01'
        ORDER BY mes DESC, tipo_cliente""")

    responder(con, f"P4 (cruce) · Unidades según sus horas por encima del {UMBRAL} %: impagos y bajas", """
        SELECT CASE WHEN horas_sobre_umbral = 0 THEN '1. nunca'
                    WHEN pct_horas_sobre_umbral < 5 THEN '2. menos del 5 % de las horas'
                    ELSE '3. el 5 % de las horas o más' END AS humedad_alta,
               count(*) AS unidades,
               round(100.0 * sum(impagados) / sum(recibos), 1) AS tasa_impago_pct,
               round(1.0 * sum(bajas) / count(*), 2) AS bajas_por_unidad
        FROM g_humedad_unidad
        GROUP BY humedad_alta ORDER BY humedad_alta""")

    responder(con, f"P5 (en segundos) · Unidades en alerta ahora: sus 3 últimas lecturas superan el {UMBRAL} %", """
        SELECT unidad_id, ultima_lectura, humedad_actual
        FROM g_estado_actual WHERE en_alerta
        ORDER BY humedad_actual DESC""")
