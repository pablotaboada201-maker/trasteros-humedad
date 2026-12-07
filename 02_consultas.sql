-- Trasteros con control de humedad · Las dos consultas de la memoria (PostgreSQL / Neon)
-- Ejecutar cada consulta por separado: cursor dentro de ella y Ctrl + Intro.


-- Consulta 1 · P3: tasa de impago mensual de particulares y pymes.
-- CTE con INNER JOIN pago -> contrato -> reserva -> cliente, y una función de ventana:
-- la media de los tres últimos meses. Los recibos pendientes (aún no vencidos) no cuentan.
WITH mensual AS (
    SELECT p.mes,
           cl.tipo_cliente,
           count(*)                                                    AS recibos,
           count(*) FILTER (WHERE p.estado IN ('impagado', 'devuelto')) AS impagados
    FROM pago p
    INNER JOIN contrato c  ON c.contrato_id = p.contrato_id
    INNER JOIN reserva  r  ON r.reserva_id  = c.reserva_id
    INNER JOIN cliente  cl ON cl.cliente_id = r.cliente_id
    WHERE p.mes BETWEEN DATE '2024-01-01' AND DATE '2026-10-01'
      AND p.estado <> 'pendiente'
    GROUP BY p.mes, cl.tipo_cliente
)
SELECT to_char(mes, 'YYYY-MM')                                        AS mes,
       tipo_cliente,
       recibos,
       impagados,
       round(100.0 * impagados / recibos, 1)                          AS tasa_impago_pct,
       round(avg(100.0 * impagados / recibos) OVER (
                 PARTITION BY tipo_cliente ORDER BY mes
                 ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1)        AS media_movil_3m
FROM mensual
ORDER BY mes DESC, tipo_cliente
LIMIT 12;


-- Consulta 2 · P2: ocupación de cada tamaño por mes y solicitudes que se quedaron sin unidad.
-- Ocupación = unidades con contrato en vigor el día 1 del mes / unidades de ese tamaño.
-- El LEFT JOIN mantiene las unidades libres (salen con contrato vacío). RANK() ordena cada mes.
WITH meses AS (
    SELECT CAST(m AS date) AS mes
    FROM generate_series(DATE '2026-05-01', DATE '2026-10-01', interval '1 month') AS m
),
ocupacion AS (
    SELECT me.mes, u.tipo_id,
           count(*)             AS unidades,
           count(c.contrato_id) AS ocupadas
    FROM meses me
    CROSS JOIN unidad u
    LEFT JOIN contrato c
           ON c.unidad_id = u.unidad_id
          AND c.fecha_inicio <= me.mes
          AND (c.fecha_fin IS NULL OR c.fecha_fin > me.mes)
    GROUP BY me.mes, u.tipo_id
),
no_atendidas AS (
    SELECT CAST(date_trunc('month', fecha_solicitud) AS date) AS mes, tipo_id, count(*) AS solicitudes
    FROM reserva
    WHERE estado IN ('en_espera', 'desistida')
    GROUP BY CAST(date_trunc('month', fecha_solicitud) AS date), tipo_id
)
SELECT to_char(o.mes, 'YYYY-MM')                    AS mes,
       t.nombre                                     AS tamano,
       round(100.0 * o.ocupadas / o.unidades, 1)    AS ocupacion_pct,
       coalesce(n.solicitudes, 0)                   AS solicitudes_no_atendidas,
       rank() OVER (PARTITION BY o.mes ORDER BY 1.0 * o.ocupadas / o.unidades DESC) AS puesto_en_el_mes
FROM ocupacion o
INNER JOIN tipo_unidad t ON t.tipo_id = o.tipo_id
LEFT JOIN no_atendidas n ON n.mes = o.mes AND n.tipo_id = o.tipo_id
ORDER BY o.mes DESC, puesto_en_el_mes;

-- Grupo_trastero
