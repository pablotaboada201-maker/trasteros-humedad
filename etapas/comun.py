"""Rutas del lago y umbral de humedad, compartidos por todas las etapas."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent      # carpeta del repositorio
DATOS = RAIZ / "datos"
LAGO = RAIZ / "lago"
BRONZE, SILVER, GOLD = LAGO / "bronze", LAGO / "silver", LAGO / "gold"
UMBRAL = 65            # % de humedad relativa; una unidad está en alerta si sus 3 últimas lecturas lo superan


def titulo(texto):
    print("\n" + "=" * 80 + "\n" + texto + "\n" + "=" * 80)


def ruta(carpeta):
    """La ruta con barras /, para escribirla dentro del SQL (también en Windows)."""
    return Path(carpeta).as_posix()
