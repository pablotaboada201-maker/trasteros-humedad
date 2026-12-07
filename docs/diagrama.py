"""Dibuja docs/arquitectura.png (diagrama de la sección 4.1). python docs/diagrama.py"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

fig, ax = plt.subplots(figsize=(15, 7.2), dpi=160)
ax.set_xlim(0, 150); ax.set_ylim(0, 72); ax.axis("off")
C = {"op": "#dbe9f6", "ing": "#fde9d2", "br": "#e9d8c4", "si": "#e4e6ea", "go": "#f7e6a8", "co": "#dcefdc", "mg": "#e2f0e8"}

def caja(x, y, w, h, titulo, texto, color, fs=8.3):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=color, ec="#444", lw=1))
    ax.text(x + w / 2, y + h - 2.2, titulo, ha="center", va="top", fontsize=fs + 1.3, weight="bold")
    ax.text(x + w / 2, y + h - 6.2, texto, ha="center", va="top", fontsize=fs, linespacing=1.35)

def flecha(x1, y1, x2, y2, txt="", dy=1.2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13, lw=1.2, color="#333"))
    if txt:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, txt, ha="center", fontsize=7.3, style="italic", color="#333")

for x, t in [(1, "1. OPERATIVO"), (33, "2. INGESTA"), (62, "3. LAGO (DuckDB en una máquina)"), (123, "4. CONSUMO")]:
    ax.text(x, 70, t, fontsize=10.5, weight="bold", color="#1f3b5a")

caja(1, 40, 27, 26, "PostgreSQL (Neon)", "reservas, contratos,\npagos, códigos, accesos\n\n~300 recibos/mes\n~900 accesos/mes\n3FN, restricciones", C["op"])
caja(1, 6, 27, 27, "Sensores (300)", "1 lectura/hora/unidad\nJSON, firmware 1.4 y 2.1\n\n7 200 lecturas/día\n~106 B cada una\n≈ 0,76 MB/día", C["op"])

caja(33, 45, 24, 18, "Exportación nocturna", "CSV «;» por tabla\nlotes · ventana 24 h", C["ing"])
caja(33, 20, 24, 18, "Pasarela de sensores", "JSON Lines por día\nmicrolotes · ventana 1 h\n(llegan tarde y repetidas)", C["ing"])
caja(33, 1.5, 24, 14, "MongoDB (Atlas)", "último mes, 1 cubeta\npor unidad y día", C["mg"], fs=7.8)

caja(62, 13, 17, 50, "BRONZE", "ficheros tal cual\nllegan, sin tocar\n\nCSV y JSONL\n\nun fichero por\ndía de llegada\n\nesquema al leer", C["br"])
caja(83, 13, 17, 50, "SILVER", "Parquet tipado\n\nlecturas: v1+v2\nunificadas\npartición: mes\n\nreglas:\nduplicados\nhumedad 0–100\nunidad conocida\ncontrato conocido\nimporte con coma\n\n_rechazos\ncon motivo", C["si"])
caja(104, 13, 17, 50, "GOLD", "Parquet, una\ntabla por pregunta\n\nP2 ocupacion_\nmensual\nP3 impago_\nmensual\nP4 humedad_\nunidad\nP5 estado_\nactual", C["go"])

caja(125, 47, 24, 16, "Cuadro de mando", "P2 ocupación y demanda\nP3 impago · P4 cruce\nactualización diaria", C["co"])
caja(125, 26, 24, 16, "Aviso de alertas", "P5: unidades en alerta\n(3 lecturas > 65 %)\ncada hora", C["co"])
caja(125, 5, 24, 16, "Gestión diaria", "P1: detalle de un\ncontrato (Neon)\ny ficha de unidad (Atlas)", C["co"])

flecha(28, 53, 33, 54); flecha(28, 22, 33, 28); flecha(28, 15, 33, 9, "")
flecha(57, 54, 62, 50, "lotes"); flecha(57, 29, 62, 29, "microlotes")
flecha(79, 35, 83, 35); flecha(100, 35, 104, 35)
flecha(121, 50, 125, 55); flecha(121, 34, 125, 34);
ax.annotate("", xy=(125, 8), xytext=(57, 8), arrowprops=dict(arrowstyle="-|>", lw=0.9, ls="--", color="#777"))
ax.text(62, 9.6, "lago: carpeta local en el prototipo; S3 (o equivalente) en producción", fontsize=7.6, color="#555")
plt.savefig("docs/arquitectura.png", bbox_inches="tight", facecolor="white")
