"""Genera la base de demostración (sintética) usada por la demo y el README."""

from __future__ import annotations

import random
import sqlite3
from pathlib import Path

SEMILLA = 20261215
CIUDADES = ["Panamá", "Colón", "David", "Santiago", "Chitré", "La Chorrera"]
CATEGORIAS = ["bebidas", "lácteos", "abarrotes", "limpieza", "cuidado personal"]
ESQUEMA = """
CREATE TABLE clientes (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    ciudad TEXT NOT NULL,
    alta TEXT NOT NULL
);
CREATE TABLE productos (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    categoria TEXT NOT NULL,
    precio REAL NOT NULL
);
CREATE TABLE ventas (
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id),
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    fecha TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    total REAL NOT NULL
);
"""


def generar(ruta: Path) -> dict[str, int]:
    rng = random.Random(SEMILLA)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists():
        ruta.unlink()
    con = sqlite3.connect(ruta)
    con.executescript(ESQUEMA)

    ciudades = [CIUDADES[i % len(CIUDADES)] for i in range(120)]
    con.executemany(
        "INSERT INTO clientes (id, nombre, ciudad, alta) VALUES (?, ?, ?, ?)",
        [
            (i, f"cliente {i:03d}", ciudades[i - 1], f"2025-{((i % 12) + 1):02d}-{(i % 28) + 1:02d}")
            for i in range(1, 121)
        ],
    )
    productos = [
        (
            i,
            f"producto {i:02d}",
            CATEGORIAS[i % len(CATEGORIAS)],
            round(rng.uniform(0.75, 24.0), 2),
        )
        for i in range(1, 26)
    ]
    con.executemany(
        "INSERT INTO productos (id, nombre, categoria, precio) VALUES (?, ?, ?, ?)", productos
    )
    precios = {p[0]: p[3] for p in productos}
    ventas = []
    for i in range(1, 901):
        producto = rng.randint(1, 25)
        cantidad = rng.choice([1, 1, 2, 3, 5])
        mes = rng.randint(1, 12)
        ventas.append(
            (
                i,
                rng.randint(1, 120),
                producto,
                f"2025-{mes:02d}-{rng.randint(1, 28):02d}",
                cantidad,
                round(precios[producto] * cantidad, 2),
            )
        )
    con.executemany(
        "INSERT INTO ventas (id, cliente_id, producto_id, fecha, cantidad, total) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ventas,
    )
    con.commit()
    conteos = {
        tabla: con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
        for tabla in ("clientes", "productos", "ventas")
    }
    con.close()
    return conteos


if __name__ == "__main__":
    destino = Path(__file__).resolve().parents[1] / "datos" / "demo.db"
    totales = generar(destino)
    resumen = ", ".join(f"{tabla}: {n}" for tabla, n in totales.items())
    print(f"{destino} -> {resumen}")
