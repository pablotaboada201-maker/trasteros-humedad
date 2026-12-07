#!/usr/bin/env python3
"""Generador de datos sintéticos del proyecto: alquiler de trasteros con control de humedad.

Negocio ficticio: unas 300 unidades en una ciudad mediana, alquiler por meses y acceso por código.
Cada unidad lleva un sensor que manda una lectura de humedad y temperatura cada hora.

Escribe en la carpeta de salida (por defecto datos/):

  operativa/     exportación nocturna del sistema operativo (CSV, separador «;»), con la suciedad
                 propia de una exportación: tipos_unidad, unidades, clientes, reservas, contratos,
                 pagos, codigos_acceso y accesos
  sensores/      lecturas de los sensores en JSON Lines, un fichero por día de LLEGADA
                 (lecturas_AAAA-MM-DD.jsonl), con dos versiones de firmware y suciedad
  neon/          carga_operativa.sql: los mismos datos operativos, limpios, en INSERT por lotes,
                 para ejecutar en Neon desde DBeaver después de sql/01_ddl.sql
  mongo/         unidades.json y lecturas_dia.json (Extended JSON) para importar en Atlas
  manifiesto.json filas de cada fichero y cuánta suciedad se ha metido de cada tipo

Propiedades (las mismas que el generador de ejemplo de la asignatura):
  1. Reproducible: semilla fija; dos ejecuciones dan los mismos ficheros. Los datos no se suben al
     repositorio: se suben este generador y la instrucción para ejecutarlo.
  2. Sucio a propósito y documentado en el manifiesto, para comprobar que silver lo detecta todo.
  3. Con escala: --escala multiplica el número de unidades (y con ellas, todo lo demás).
  4. Ficticio: nombres inventados y correos en el dominio correo.example.

Solo usa la biblioteca estándar de Python 3.9 o posterior.

Uso:
    python generador/genera_datos_trasteros.py                 # escala 1: 300 unidades
    python generador/genera_datos_trasteros.py --escala 0.1    # 30 unidades, para probar
    python generador/genera_datos_trasteros.py --salida otra --semilla 7
"""
import argparse
import csv
import json
import math
import random
import shutil
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

# --------------------------------------------------------------------------------------------
# Parámetros del caso
# --------------------------------------------------------------------------------------------
INICIO_OPERATIVA = date(2024, 1, 1)       # desde aquí hay contratos, pagos y accesos
FECHA_REF = date(2026, 10, 31)            # «hoy» en los datos: el último día con datos
INICIO_LECTURAS = date(2026, 8, 1)        # los sensores: tres meses de lecturas horarias
DIAS_MONGO = 31                           # Atlas guarda solo el último mes (ventana operativa)
UMBRAL = 65.0                             # % de humedad relativa (ver la memoria, sección 1)
MIGRACION_V2 = date(2026, 9, 15)          # a partir de aquí los sensores van pasando a firmware 2

TIPOS = [  # tipo, m2, precio base en 2024 (€/mes), peso en el parque, demanda relativa, hueco medio entre contratos (días)
    ("S", 2, 45, 40, 4.0, 10),
    ("M", 4, 75, 30, 3.0, 18),
    ("L", 8, 120, 20, 1.2, 35),
    ("XL", 15, 190, 10, 0.5, 60),
]
SUBIDAS_TARIFA = [(date(2025, 1, 1), 1.04), (date(2026, 1, 1), 1.03)]
PROB_PYME = {"S": 0.15, "M": 0.30, "L": 0.45, "XL": 0.65}
NOMBRES = ["Ana", "Luis", "Marta", "Pablo", "Lucía", "Javier", "Sara", "Diego", "Elena", "Hugo",
           "Carmen", "Iván", "Nerea", "Óscar", "Paula", "Raúl", "Noa", "Adrián", "Irene", "Bruno"]
APELLIDOS = ["García", "Fernández", "López", "Martínez", "Rodríguez", "Pérez", "Vázquez", "Rey",
             "Castro", "Otero", "Iglesias", "Seoane", "Varela", "Pardo", "Lorenzo"]
EMPRESAS = ["Comercial", "Suministros", "Distribuciones", "Talleres", "Reformas", "Eventos",
            "Mudanzas", "Papelería", "Ferretería", "Textil"]
SUFIJOS = ["Atlántico", "Norte", "del Puerto", "Ría", "Galaica", "Centro", "Hermanos", "Express"]


def inicio_mes(d):
    return date(d.year, d.month, 1)


def sumar_mes(d):
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def precio_en(precio_base, d):
    p = precio_base
    for desde, factor in SUBIDAS_TARIFA:
        if d >= desde:
            p *= factor
    return round(p, 2)


def generar(salida: Path, escala: float, semilla: int) -> dict:
    rnd = random.Random(semilla)
    sucio = Counter()
    if salida.exists():
        shutil.rmtree(salida)
    for sub in ("operativa", "sensores", "neon", "mongo"):
        (salida / sub).mkdir(parents=True)

    n_unidades = max(20, round(300 * escala))

    # ---- Maestros: tipos y unidades --------------------------------------------------------
    tipos = [{"tipo_id": i + 1, "nombre": t[0], "m2": t[1], "precio_base": precio_en(t[2], FECHA_REF)}
             for i, t in enumerate(TIPOS)]
    tipo_por_nombre = {t[0]: (i + 1, t) for i, t in enumerate(TIPOS)}

    unidades = []
    for i in range(1, n_unidades + 1):
        nombre_tipo = rnd.choices([t[0] for t in TIPOS], [t[3] for t in TIPOS])[0]
        planta = rnd.choices([-1, 0, 1], [25, 45, 30])[0]
        # Unidades «húmedas»: un 30 % de las del sótano y un 5 % de las demás plantas (filtraciones).
        humeda = rnd.random() < (0.30 if planta == -1 else 0.05)
        unidades.append({
            "unidad_id": f"U{i:03d}", "tipo_id": tipo_por_nombre[nombre_tipo][0], "tipo": nombre_tipo,
            "planta": planta, "pasillo": rnd.choice("ABCDEF"),
            "fecha_alta": date(2023, 1, 1).isoformat(), "humeda": humeda,
        })

    # ---- Contratos, reservas y clientes ----------------------------------------------------
    clientes, reservas, contratos = [], [], []

    def nuevo_cliente(tipo_cliente, fecha):
        cid = len(clientes) + 1
        if tipo_cliente == "pyme":
            nombre = f"{rnd.choice(EMPRESAS)} {rnd.choice(SUFIJOS)} SL"
        else:
            nombre = f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)} {rnd.choice(APELLIDOS)}"
        email = f"cliente{cid}@correo.example"
        if rnd.random() < 0.03:           # nulo que dice la verdad: no dio correo
            email = ""
            sucio["cliente_sin_email"] += 1
        clientes.append({"cliente_id": cid, "tipo_cliente": tipo_cliente, "nombre": nombre,
                         "email": email, "fecha_alta": fecha.isoformat()})
        return cid

    def nueva_reserva(cliente_id, tipo_id, fecha_solicitud, estado, fecha_resolucion):
        rid = len(reservas) + 1
        reservas.append({"reserva_id": rid, "cliente_id": cliente_id, "tipo_id": tipo_id,
                         "fecha_solicitud": fecha_solicitud.strftime("%Y-%m-%d %H:%M:%S"),
                         "estado": estado,
                         "fecha_resolucion": fecha_resolucion.isoformat() if fecha_resolucion else ""})
        return rid

    clientes_por_tipo = defaultdict(list)
    for u in unidades:
        nombre_tipo = u["tipo"]
        hueco_medio = tipo_por_nombre[nombre_tipo][1][5]
        precio_base = tipo_por_nombre[nombre_tipo][1][2]
        # La mayoría de unidades ya estaban alquiladas al empezar 2024.
        if rnd.random() < 0.85:
            inicio = INICIO_OPERATIVA - timedelta(days=rnd.randint(0, 400))
        else:
            inicio = INICIO_OPERATIVA + timedelta(days=rnd.randint(0, 60))
        while inicio <= FECHA_REF:
            tipo_cliente = "pyme" if rnd.random() < PROB_PYME[nombre_tipo] else "particular"
            media = 540 if tipo_cliente == "pyme" else 300
            if u["humeda"]:
                media *= 0.6              # en las unidades húmedas la gente se va antes
            dur = max(30, int(rnd.expovariate(1 / media)))
            fin = inicio + timedelta(days=dur)
            solicitud = datetime.combine(inicio - timedelta(days=rnd.randint(1, 20)),
                                         datetime.min.time()) + timedelta(hours=rnd.randint(9, 20),
                                                                          minutes=rnd.randint(0, 59))
            if clientes_por_tipo[tipo_cliente] and rnd.random() < 0.12:
                cid = rnd.choice(clientes_por_tipo[tipo_cliente])  # cliente que repite
            else:
                cid = nuevo_cliente(tipo_cliente, solicitud.date())
                clientes_por_tipo[tipo_cliente].append(cid)
            rid = nueva_reserva(cid, u["tipo_id"], solicitud, "confirmada",
                                solicitud.date() + timedelta(days=rnd.randint(0, 2)))
            if fin > FECHA_REF:
                fin, motivo = None, ""
            else:
                if u["humeda"]:
                    motivo = rnd.choices(["humedad", "impago", "voluntaria", "traslado"], [35, 15, 40, 10])[0]
                else:
                    motivo = rnd.choices(["humedad", "impago", "voluntaria", "traslado"], [3, 12, 60, 25])[0]
            contratos.append({"contrato_id": len(contratos) + 1, "reserva_id": rid, "unidad_id": u["unidad_id"],
                              "fecha_inicio": inicio.isoformat(), "fecha_fin": fin.isoformat() if fin else "",
                              "motivo_baja": motivo, "precio_mes": precio_en(precio_base, inicio),
                              # campos auxiliares, no se exportan
                              "_cliente": cid, "_tipo_cliente": tipo_cliente, "_humeda": u["humeda"],
                              "_ini": inicio, "_fin": fin})
            if fin is None:
                break
            inicio = fin + timedelta(days=1 + int(rnd.expovariate(1 / hueco_medio)))

    # Solicitudes que no acaban en contrato: la lista de espera (lo que mide la demanda no atendida).
    mes = INICIO_OPERATIVA
    while mes <= FECHA_REF:
        estacion = 1.6 if mes.month in (6, 7, 8, 9) else (0.7 if mes.month in (12, 1) else 1.0)
        for nombre_tipo, (tipo_id, t) in tipo_por_nombre.items():
            esperado = t[4] * estacion * escala
            n = sum(1 for _ in range(int(esperado * 3) + 3) if rnd.random() < esperado / (int(esperado * 3) + 3))
            for _ in range(n):
                dia = mes + timedelta(days=rnd.randint(0, 27))
                if dia > FECHA_REF:
                    continue
                momento = datetime.combine(dia, datetime.min.time()) + timedelta(hours=rnd.randint(9, 20),
                                                                                   minutes=rnd.randint(0, 59))
                tipo_cliente = "pyme" if rnd.random() < PROB_PYME[nombre_tipo] else "particular"
                cid = nuevo_cliente(tipo_cliente, dia)
                if (FECHA_REF - dia).days < 75:
                    estado, resol = "en_espera", None          # sigue esperando
                else:
                    estado, resol = "desistida", dia + timedelta(days=rnd.randint(15, 70))
                nueva_reserva(cid, tipo_id, momento, estado, resol)
        mes = sumar_mes(mes)
    # Algunas reservas se anulan por el propio cliente antes de firmar (no es demanda no atendida).
    for _ in range(int(len(reservas) * 0.04)):
        dia = INICIO_OPERATIVA + timedelta(days=rnd.randint(0, (FECHA_REF - INICIO_OPERATIVA).days))
        nombre_tipo = rnd.choices([t[0] for t in TIPOS], [t[3] for t in TIPOS])[0]
        cid = nuevo_cliente("pyme" if rnd.random() < PROB_PYME[nombre_tipo] else "particular", dia)
        nueva_reserva(cid, tipo_por_nombre[nombre_tipo][0],
                      datetime.combine(dia, datetime.min.time()) + timedelta(hours=rnd.randint(9, 20)),
                      "anulada", dia + timedelta(days=rnd.randint(0, 5)))

    # ---- Pagos: un recibo al mes por contrato -------------------------------------------------
    pagos = []
    for c in contratos:
        ultimo = c["_fin"] or FECHA_REF
        m = inicio_mes(c["_ini"])
        meses = []
        while m <= ultimo:
            meses.append(m)
            m = sumar_mes(m)
        p_impago = (0.06 if c["_tipo_cliente"] == "pyme" else 0.03) + (0.05 if c["_humeda"] else 0)
        for k, m in enumerate(meses):
            emision = max(m, c["_ini"])
            r = rnd.random()
            if c["motivo_baja"] == "impago" and k >= len(meses) - 2:
                estado = "impagado"       # los dos últimos recibos de quien se va por impago
            elif r < p_impago:
                estado = "impagado"
            elif r < p_impago + 0.015:
                estado = "devuelto"       # el banco devuelve el recibo domiciliado
            else:
                estado = "cobrado"
            cobro = ""
            if estado == "cobrado":
                d = emision + timedelta(days=rnd.randint(0, 9))
                if d > FECHA_REF:
                    estado = "pendiente"  # nulo que dice la verdad: todavía no ha vencido
                else:
                    cobro = d.isoformat()
            pagos.append({"pago_id": len(pagos) + 1, "contrato_id": c["contrato_id"], "mes": m.isoformat(),
                          "importe": f"{c['precio_mes']:.2f}", "fecha_emision": emision.isoformat(),
                          "fecha_cobro": cobro, "estado": estado})

    # ---- Códigos de acceso y accesos ------------------------------------------------------------
    codigos, accesos = [], []
    usados = set()

    def codigo_nuevo():
        while True:
            c = f"{rnd.randint(0, 999999):06d}"
            if c not in usados:
                usados.add(c)
                return c

    for c in contratos:
        ini, fin = c["_ini"], (c["_fin"] or FECHA_REF)
        tramos = [(ini, c["_fin"])]
        if (fin - ini).days > 90 and rnd.random() < 0.2:  # el cliente pide cambiar el código
            cambio = ini + timedelta(days=rnd.randint(30, (fin - ini).days - 30))
            tramos = [(ini, cambio), (cambio, c["_fin"])]
        for desde, hasta in tramos:
            cod_id = len(codigos) + 1
            codigos.append({"codigo_id": cod_id, "contrato_id": c["contrato_id"], "codigo": codigo_nuevo(),
                            "valido_desde": desde.isoformat(), "valido_hasta": hasta.isoformat() if hasta else ""})
            a = max(desde, INICIO_OPERATIVA)
            b = hasta or FECHA_REF
            if b <= a:
                continue
            por_mes = 5.0 if c["_tipo_cliente"] == "pyme" else 1.8
            n = int(rnd.gauss(por_mes * (b - a).days / 30, 1.5))
            for _ in range(max(0, n)):
                d = a + timedelta(days=rnd.randint(0, (b - a).days - 1))
                accesos.append({"unidad_id": c["unidad_id"], "codigo_id": cod_id,
                                "instante": (datetime.combine(d, datetime.min.time()) +
                                             timedelta(hours=rnd.randint(8, 21), minutes=rnd.randint(0, 59),
                                                       seconds=rnd.randint(0, 59))).strftime("%Y-%m-%d %H:%M:%S"),
                                "resultado": "concedido"})
    # Intentos denegados: código mal tecleado en la puerta de una unidad (no casan con ningún código).
    for _ in range(int(len(accesos) * 0.03)):
        d = INICIO_OPERATIVA + timedelta(days=rnd.randint(0, (FECHA_REF - INICIO_OPERATIVA).days))
        accesos.append({"unidad_id": rnd.choice(unidades)["unidad_id"], "codigo_id": "",
                        "instante": (datetime.combine(d, datetime.min.time()) +
                                     timedelta(hours=rnd.randint(8, 21), minutes=rnd.randint(0, 59))).strftime("%Y-%m-%d %H:%M:%S"),
                        "resultado": "denegado"})
        sucio["acceso_denegado_sin_codigo"] += 1
    accesos.sort(key=lambda x: x["instante"])
    for i, a in enumerate(accesos, 1):
        a["acceso_id"] = i

    # ---- Lecturas de los sensores -------------------------------------------------------------
    dias_lluvia = set()
    d = INICIO_LECTURAS
    while d <= FECHA_REF:
        p = 0.12 if d.month == 8 else (0.25 if d.month == 9 else 0.40)  # el otoño gallego
        if rnd.random() < p:
            dias_lluvia.add(d)
        d += timedelta(days=1)
    # Algunas unidades normales tienen una fuga puntual: varios días de humedad muy alta.
    fugas = {}
    for u in rnd.sample(unidades, max(1, n_unidades // 60)):
        if not u["humeda"]:
            ini = INICIO_LECTURAS + timedelta(days=rnd.randint(5, 80))
            fugas[u["unidad_id"]] = (ini, ini + timedelta(days=rnd.randint(2, 5)))

    migracion = {u["unidad_id"]: MIGRACION_V2 + timedelta(days=rnd.randint(0, 40)) for u in unidades}
    por_dia_llegada = defaultdict(list)
    buckets = {}                          # (unidad, día) -> lista de 24 lecturas limpias, para Atlas
    n_horas = ((FECHA_REF - INICIO_LECTURAS).days + 1) * 24
    for u in unidades:
        uid = u["unidad_id"]
        base = rnd.gauss(62, 3) if u["humeda"] else rnd.gauss(50, 4)
        temp_base = rnd.gauss(19, 1.5)
        efecto_lluvia = 0.0
        for h in range(n_horas):
            ts = datetime.combine(INICIO_LECTURAS, datetime.min.time()) + timedelta(hours=h)
            dia = ts.date()
            if ts.hour == 0:
                efecto_lluvia *= 0.55     # la humedad de la lluvia se va secando día a día
                if dia in dias_lluvia:
                    efecto_lluvia += 9 if u["humeda"] else 3.5
            hum = base + efecto_lluvia + 2 * math.sin((ts.hour - 6) / 24 * 2 * math.pi) + rnd.gauss(0, 1.5)
            if uid in fugas and fugas[uid][0] <= dia <= fugas[uid][1]:
                hum += 22
            hum = round(min(99.0, max(15.0, hum)), 1)
            otono = (dia - INICIO_LECTURAS).days / 90 * 4   # va bajando la temperatura
            temp = round(temp_base - otono + 1.2 * math.sin((ts.hour - 9) / 24 * 2 * math.pi) + rnd.gauss(0, 0.4), 1)
            ts_real = ts + timedelta(minutes=rnd.randint(0, 3), seconds=rnd.randint(0, 59))

            if (FECHA_REF - dia).days < DIAS_MONGO:
                buckets.setdefault((uid, dia), []).append({"ts": ts_real, "humedad": hum, "temperatura": temp})

            if rnd.random() < 0.002:      # hueco: la lectura no llega nunca (sin batería, sin red)
                sucio["lectura_perdida"] += 1
                continue
            v2 = dia >= migracion[uid]
            if v2:
                ev = {"unidad": uid, "ts": ts_real.isoformat(timespec="seconds"), "humedad_rel": hum,
                      "temperatura": {"valor": temp, "unidad": "C"}, "bateria": rnd.randint(40, 100), "fw": "2.1"}
                campo_hum = "humedad_rel"
                sucio["lectura_firmware_v2"] += 1
            else:
                ev = {"unidad": uid, "ts": ts_real.strftime("%Y-%m-%d %H:%M:%S"), "hum": hum,
                      "temp_f": round(temp * 9 / 5 + 32, 1), "fw": "1.4"}
                campo_hum = "hum"
            r = rnd.random()
            if r < 0.015:                 # campo ausente: el sensor no pudo medir
                del ev[campo_hum]
                sucio["humedad_ausente"] += 1
            elif r < 0.020:               # valor imposible: código de error del sensor
                ev[campo_hum] = rnd.choice([-1, 999, 140.5])
                sucio["humedad_fuera_de_rango"] += 1
            elif r < 0.025:               # mal formado: texto con coma decimal (firmware antiguo)
                ev[campo_hum] = f"{hum:.1f}".replace(".", ",")
                sucio["humedad_como_texto"] += 1
            if rnd.random() < 0.002:      # sensor de pruebas dado de alta con un código que no existe
                ev["unidad"] = f"U{n_unidades + rnd.randint(1, 50):03d}"
                sucio["unidad_desconocida"] += 1
            llegada = ts_real
            if rnd.random() < 0.03:       # llega tarde: la pasarela estuvo sin conexión
                llegada = ts_real + timedelta(hours=rnd.randint(2, 40))
                sucio["lectura_tardia"] += 1
            if llegada.date() > FECHA_REF:
                llegada = datetime.combine(FECHA_REF, datetime.max.time())
            por_dia_llegada[llegada.date()].append(ev)
            if rnd.random() < 0.01:       # la pasarela reenvía el mismo mensaje
                por_dia_llegada[llegada.date()].append(dict(ev))
                sucio["lectura_duplicada"] += 1

    # ---- Suciedad de la exportación operativa ---------------------------------------------------
    pagos_export = []
    for p in pagos:
        fila = dict(p)
        r = rnd.random()
        if r < 0.03:                      # el banco exporta parte de las fechas en formato europeo
            fila["fecha_emision"] = date.fromisoformat(p["fecha_emision"]).strftime("%d/%m/%Y")
            sucio["pago_fecha_europea"] += 1
        elif r < 0.04:                    # importe con coma decimal
            fila["importe"] = p["importe"].replace(".", ",")
            sucio["pago_importe_con_coma"] += 1
        pagos_export.append(fila)
        if rnd.random() < 0.01:           # las ventanas de exportación se solapan: fila repetida
            pagos_export.append(dict(fila))
            sucio["pago_duplicado"] += 1
    for _ in range(max(3, len(pagos) // 200)):  # recibos de contratos que aún no están en la exportación
        m = INICIO_OPERATIVA + timedelta(days=rnd.randint(0, (FECHA_REF - INICIO_OPERATIVA).days))
        pagos_export.append({"pago_id": len(pagos) + len(pagos_export) + 1, "contrato_id": len(contratos) + rnd.randint(1, 300),
                             "mes": inicio_mes(m).isoformat(), "importe": "75.00",
                             "fecha_emision": inicio_mes(m).isoformat(), "fecha_cobro": "", "estado": "impagado"})
        sucio["pago_contrato_huerfano"] += 1
    accesos_export = []
    for a in accesos:
        accesos_export.append(a)
        if rnd.random() < 0.01:
            accesos_export.append(dict(a))
            sucio["acceso_duplicado"] += 1

    # ---- Escritura --------------------------------------------------------------------------------
    def escribir_csv(nombre, filas, campos):
        with open(salida / "operativa" / nombre, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos, delimiter=";", extrasaction="ignore")
            w.writeheader()
            w.writerows(filas)

    C_UNI = ["unidad_id", "tipo_id", "planta", "pasillo", "fecha_alta"]
    C_CLI = ["cliente_id", "tipo_cliente", "nombre", "email", "fecha_alta"]
    C_RES = ["reserva_id", "cliente_id", "tipo_id", "fecha_solicitud", "estado", "fecha_resolucion"]
    C_CON = ["contrato_id", "reserva_id", "unidad_id", "fecha_inicio", "fecha_fin", "motivo_baja", "precio_mes"]
    C_PAG = ["pago_id", "contrato_id", "mes", "importe", "fecha_emision", "fecha_cobro", "estado"]
    C_COD = ["codigo_id", "contrato_id", "codigo", "valido_desde", "valido_hasta"]
    C_ACC = ["acceso_id", "unidad_id", "codigo_id", "instante", "resultado"]
    escribir_csv("tipos_unidad.csv", tipos, ["tipo_id", "nombre", "m2", "precio_base"])
    escribir_csv("unidades.csv", unidades, C_UNI)
    escribir_csv("clientes.csv", clientes, C_CLI)
    escribir_csv("reservas.csv", reservas, C_RES)
    escribir_csv("contratos.csv", contratos, C_CON)
    escribir_csv("pagos.csv", pagos_export, C_PAG)
    escribir_csv("codigos_acceso.csv", codigos, C_COD)
    escribir_csv("accesos.csv", accesos_export, C_ACC)

    n_lecturas = 0
    for dia in sorted(por_dia_llegada):
        evs = por_dia_llegada[dia]
        rnd.shuffle(evs)                  # dentro de un fichero, las lecturas no llegan ordenadas
        n_lecturas += len(evs)
        with open(salida / "sensores" / f"lecturas_{dia.isoformat()}.jsonl", "w", encoding="utf-8") as f:
            for ev in evs:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    # Neon: los datos operativos LIMPIOS (los que de verdad tiene la base de datos).
    def sql_valor(v, tipo):
        if v == "" or v is None:
            return "NULL"
        if tipo == "n":
            return str(v)
        return "'" + str(v).replace("'", "''") + "'"

    def inserts(f, tabla, filas, campos):
        f.write(f"-- {tabla}: {len(filas)} filas\n")
        for i in range(0, len(filas), 1000):
            f.write(f"INSERT INTO {tabla} ({', '.join(c for c, _ in campos)}) VALUES\n")
            f.write(",\n".join("(" + ", ".join(sql_valor(fila[c], t) for c, t in campos) + ")"
                               for fila in filas[i:i + 1000]))
            f.write(";\n")
        f.write("\n")

    with open(salida / "neon" / "carga_operativa.sql", "w", encoding="utf-8") as f:
        f.write("-- Carga de los datos operativos (limpios) del caso de trasteros.\n"
                "-- Generado por genera_datos_trasteros.py; ejecutar en Neon después de sql/01_ddl.sql.\n"
                "BEGIN;\n\n")
        inserts(f, "tipo_unidad", tipos, [("tipo_id", "n"), ("nombre", "s"), ("m2", "n"), ("precio_base", "n")])
        inserts(f, "unidad", unidades, [("unidad_id", "s"), ("tipo_id", "n"), ("planta", "n"), ("pasillo", "s"), ("fecha_alta", "s")])
        inserts(f, "cliente", clientes, [("cliente_id", "n"), ("tipo_cliente", "s"), ("nombre", "s"), ("email", "s"), ("fecha_alta", "s")])
        inserts(f, "reserva", reservas, [(c, "n" if c.endswith("_id") else "s") for c in C_RES])
        inserts(f, "contrato", contratos, [("contrato_id", "n"), ("reserva_id", "n"), ("unidad_id", "s"), ("fecha_inicio", "s"),
                                           ("fecha_fin", "s"), ("motivo_baja", "s"), ("precio_mes", "n")])
        inserts(f, "pago", pagos, [("pago_id", "n"), ("contrato_id", "n"), ("mes", "s"), ("importe", "n"),
                                   ("fecha_emision", "s"), ("fecha_cobro", "s"), ("estado", "s")])
        inserts(f, "codigo_acceso", codigos, [("codigo_id", "n"), ("contrato_id", "n"), ("codigo", "s"),
                                              ("valido_desde", "s"), ("valido_hasta", "s")])
        inserts(f, "acceso", accesos, [("acceso_id", "n"), ("unidad_id", "s"), ("codigo_id", "n"),
                                       ("instante", "s"), ("resultado", "s")])
        f.write("COMMIT;\n\n-- Comprobación: filas cargadas en cada tabla.\n")
        f.write("\nUNION ALL\n".join(f"SELECT '{t}' AS tabla, count(*) AS filas FROM {t}" for t in
                ["tipo_unidad", "unidad", "cliente", "reserva", "contrato", "pago", "codigo_acceso", "acceso"]) + ";\n")

    # Atlas: fichas de unidad (con el mantenimiento embebido) y lecturas agrupadas por unidad y día.
    def fecha_ej(d):
        return {"$date": (d if isinstance(d, datetime) else datetime.combine(d, datetime.min.time())).strftime("%Y-%m-%dT%H:%M:%SZ")}

    fichas = []
    for u in unidades:
        mant = []
        for _ in range(rnd.randint(2, 5) if u["humeda"] else rnd.randint(0, 2)):
            d = date(2024, 1, 1) + timedelta(days=rnd.randint(0, (FECHA_REF - date(2024, 1, 1)).days))
            tipo_m = rnd.choice(["revision", "sellado", "deshumidificador"] if u["humeda"] else ["revision", "cambio_bateria"])
            m = {"fecha": fecha_ej(d), "tipo": tipo_m, "tecnico": rnd.choice(["Iago", "Rosa", "Manuel"])}
            if tipo_m == "deshumidificador":
                m["equipo"] = {"modelo": "DH-12", "litros_dia": 12}
            if rnd.random() < 0.5:
                m["nota"] = rnd.choice(["Mancha en la pared del fondo", "Junta de la puerta gastada",
                                        "Sin incidencias", "Cliente avisa de olor a humedad"])
            mant.append(m)
        mant.sort(key=lambda x: x["fecha"]["$date"])
        fichas.append({"_id": u["unidad_id"], "tipo": u["tipo"],
                       "m2": tipo_por_nombre[u["tipo"]][1][1], "planta": u["planta"], "pasillo": u["pasillo"],
                       "sensor": {"id": f"S-{u['unidad_id']}", "modelo": "HT-200",
                                  "firmware": "2.1" if migracion[u["unidad_id"]] <= FECHA_REF else "1.4",
                                  "instalado": fecha_ej(date(2023, 1, 1))},
                       "mantenimiento": mant})
    with open(salida / "mongo" / "unidades.json", "w", encoding="utf-8") as f:
        json.dump(fichas, f, ensure_ascii=False, indent=1)

    docs = []
    for (uid, dia), ls in sorted(buckets.items()):
        hs = [x["humedad"] for x in ls]
        docs.append({"_id": f"{uid}-{dia.isoformat()}", "unidad_id": uid, "dia": fecha_ej(dia), "n": len(ls),
                     "lecturas": [{"ts": fecha_ej(x["ts"]), "humedad": x["humedad"], "temperatura": x["temperatura"]} for x in ls],
                     "resumen": {"hum_min": min(hs), "hum_max": max(hs), "hum_media": round(sum(hs) / len(hs), 1),
                                 "horas_sobre_umbral": sum(1 for x in hs if x > UMBRAL)}})
    with open(salida / "mongo" / "lecturas_dia.json", "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False)

    filas = {"operativa/tipos_unidad.csv": len(tipos), "operativa/unidades.csv": len(unidades),
             "operativa/clientes.csv": len(clientes), "operativa/reservas.csv": len(reservas),
             "operativa/contratos.csv": len(contratos), "operativa/pagos.csv": len(pagos_export),
             "operativa/codigos_acceso.csv": len(codigos), "operativa/accesos.csv": len(accesos_export),
             "sensores/lecturas_*.jsonl": n_lecturas, "sensores (ficheros)": len(por_dia_llegada),
             "mongo/unidades.json": len(fichas), "mongo/lecturas_dia.json": len(docs)}
    manifiesto = {"semilla": semilla, "escala": escala, "unidades": n_unidades,
                  "periodo_operativa": [INICIO_OPERATIVA.isoformat(), FECHA_REF.isoformat()],
                  "periodo_lecturas": [INICIO_LECTURAS.isoformat(), FECHA_REF.isoformat()],
                  "umbral_humedad": UMBRAL,
                  "unidades_humedas": sum(u["humeda"] for u in unidades),
                  "filas": filas, "filas_total": sum(v for k, v in filas.items() if "ficheros" not in k and "mongo" not in k),
                  "suciedad": dict(sorted(sucio.items()))}
    with open(salida / "manifiesto.json", "w", encoding="utf-8") as f:
        json.dump(manifiesto, f, ensure_ascii=False, indent=2)
    return manifiesto


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--salida", default="datos", help="carpeta de salida (se borra y se vuelve a crear)")
    p.add_argument("--escala", type=float, default=1.0, help="multiplica el número de unidades (1 = 300)")
    p.add_argument("--semilla", type=int, default=2026, help="semilla (misma semilla, mismos datos)")
    a = p.parse_args()
    print(json.dumps(generar(Path(a.salida), a.escala, a.semilla), ensure_ascii=False, indent=2))
