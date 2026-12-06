# Trasteros con control de humedad · Proyecto final AE03 (grupo 4)

Una empresa ficticia alquila unos 300 trasteros por meses, con acceso por código y un sensor de humedad y temperatura en cada unidad. Cruzamos los contratos y pagos (PostgreSQL) con las lecturas de los sensores (JSON) para saber si la humedad se asocia a impagos y bajas y qué unidades están en alerta ahora mismo.

Grupo 4: Alberto Diz Barros · Lucas Fernández-Alvariño González · María González Fernández · Pablo Taboada Lois · Carlos Vila Cid

## Requisitos

- Python 3.10 o posterior
- `pip install -r requirements.txt` (solo DuckDB)

## Ejecutar el prototipo (un solo comando, desde un lago vacío)

```bash
python prototipo.py
```

En Windows, si `python` no se reconoce o abre otro Python sin DuckDB, se usa `py`: `py -m pip install -r requirements.txt` y `py prototipo.py`.

Borra `lago/`, genera los datos con semilla fija (`datos/`), monta bronze → silver → gold con DuckDB y responde a las cinco preguntas. Procesa unas 720 000 filas y escribe cada respuesta con su tiempo.


## Los datos

Son sintéticos y los escribe `generador/genera_datos_trasteros.py` (solo biblioteca estándar, semilla 2026). No se suben al repositorio: se regeneran iguales cada vez. Para generarlos sin ejecutar el lago:

```bash
python generador/genera_datos_trasteros.py            # 300 unidades, ~720 000 filas
```

| Carpeta | Contenido | Para qué |
|---|---|---|
| `datos/operativa/` | 8 CSV (`;`): tipos, unidades, clientes, reservas, contratos, pagos, códigos y accesos, con la suciedad de una exportación | bronze del lago |
| `datos/sensores/` | 92 ficheros JSON Lines, uno por día de llegada (~668 000 lecturas, dos versiones de firmware) | bronze del lago |
| `datos/neon/carga_operativa.sql` | los datos operativos limpios en INSERT | Neon (sección 2) |
| `datos/mongo/` | `unidades.json` y `lecturas_dia.json` (último mes, una cubeta por unidad y día) | Atlas (sección 3) |
| `datos/manifiesto.json` | filas de cada fichero y cuánta suciedad se ha metido de cada tipo | comprobar silver |

## PostgreSQL (Neon), desde DBeaver

1. `sql/01_ddl.sql` (crea las tablas y restricciones)
2. `datos/neon/carga_operativa.sql` (carga los datos; se genera con el generador)
3. `sql/02_consultas.sql` (las dos consultas de la memoria; cada una con Ctrl + Intro)

## MongoDB (Atlas)

Desde Compass, conectado al clúster de Atlas:

1. Abrir la consola (`>_ MONGOSH`), pegar el contenido de `mongo/01_colecciones_validador.js` y ejecutarlo: crea la base `trasteros` y la colección `lecturas_dia` con su validador (la última orden es una inserción que tiene que dar error).
2. Importar `datos/mongo/unidades.json` en `unidades` y `datos/mongo/lecturas_dia.json` en `lecturas_dia` (colección → Add data → Import JSON or CSV file).
3. En la consola, pegar y ejecutar `mongo/02_pipelines.js` (los dos pipelines) y después `mongo/03_indice_explain.js` (el índice con explain).

Si la consola da un error de sintaxis al pegar un fichero entero, se pega bloque a bloque: cada bloque empieza con un comentario `//`.

La cadena de conexión de Atlas se queda en Compass o en un `.env` local; nunca va al repositorio.

## Estructura

```
generador/genera_datos_trasteros.py   generador de datos (semilla, escala, manifiesto)
prototipo.py                          programa principal: borra el lago, genera los datos y llama a cada etapa
etapas/comun.py                       rutas, umbrales y utilidades compartidas
etapas/bronze.py                      bronze: copia los ficheros tal como llegan
etapas/silver.py                      silver: esquema, unificación de firmwares y reglas de calidad
etapas/gold.py                        gold: una tabla por pregunta (P2-P5) y la regla de alerta
etapas/preguntas.py                   las cinco preguntas (P1-P5)
sql/                                  DDL y consultas de PostgreSQL (Neon)
mongo/                                validador, pipelines e índice de MongoDB (Atlas)
docs/                                 diagramas: arquitectura (diagrama.py), E-R de Chen y modelo lógico (.dot de Graphviz)
```
