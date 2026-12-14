"""Acceso de solo lectura a una base SQLite con límite de filas y de tiempo."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .validacion import validar

LIMITE_POR_DEFECTO = 100
LIMITE_MAXIMO = 1000
TIMEOUT_POR_DEFECTO_MS = 2000


class ErrorConsulta(RuntimeError):
    """La consulta falló, excedió el tiempo o fue rechazada."""


class BaseSoloLectura:
    """Envoltorio mínimo sobre sqlite3 que nunca abre la base en modo escritura."""

    def __init__(
        self,
        ruta: str | Path,
        limite_filas: int = LIMITE_POR_DEFECTO,
        timeout_ms: int = TIMEOUT_POR_DEFECTO_MS,
    ) -> None:
        self.ruta = Path(ruta).resolve()
        if not self.ruta.is_file():
            raise FileNotFoundError(f"no existe la base: {self.ruta}")
        if not 1 <= limite_filas <= LIMITE_MAXIMO:
            raise ValueError(f"limite_filas debe estar entre 1 y {LIMITE_MAXIMO}")
        if timeout_ms < 1:
            raise ValueError("timeout_ms debe ser positivo")
        self.limite_filas = limite_filas
        self.timeout_ms = timeout_ms

    def _conectar(self) -> sqlite3.Connection:
        # mode=ro lo impone el propio SQLite; query_only es la segunda barrera.
        conexion = sqlite3.connect(f"file:{self.ruta}?mode=ro", uri=True, timeout=5.0)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA query_only = ON")
        return conexion

    def consultar(self, sql: str, limite: int | None = None) -> dict:
        """Ejecuta una consulta validada y devuelve filas, columnas y estado."""
        try:
            sentencia = validar(sql)
        except ValueError as error:
            raise ErrorConsulta(str(error)) from error

        tope = min(limite or self.limite_filas, self.limite_filas)
        vence = time.monotonic() + self.timeout_ms / 1000
        conexion = self._conectar()
        try:
            conexion.set_progress_handler(
                lambda: 1 if time.monotonic() > vence else 0, 2000
            )
            cursor = conexion.execute(sentencia)
            filas = cursor.fetchmany(tope + 1)
            descripcion = [d[0] for d in (cursor.description or ())]
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error).lower():
                raise ErrorConsulta(
                    f"la consulta excedió el tiempo límite de {self.timeout_ms} ms"
                ) from error
            raise ErrorConsulta(f"error de SQLite: {error}") from error
        except sqlite3.Error as error:
            raise ErrorConsulta(f"error de SQLite: {error}") from error
        finally:
            conexion.close()

        truncado = len(filas) > tope
        filas = filas[:tope]
        columnas = list(filas[0].keys()) if filas else descripcion
        return {
            "columnas": columnas,
            "filas": [tuple(f) for f in filas],
            "cantidad": len(filas),
            "truncado": truncado,
            "limite": tope,
        }

    def esquema(self) -> dict:
        """Tablas, columnas y tipos de la base, sin exponer objetos internos."""
        conexion = self._conectar()
        try:
            tablas = conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            resultado = {}
            for (nombre,) in tablas:
                columnas = conexion.execute(
                    f'PRAGMA table_info("{nombre}")'
                ).fetchall()
                filas = conexion.execute(f'SELECT COUNT(*) FROM "{nombre}"').fetchone()[0]
                resultado[nombre] = {
                    "filas": filas,
                    "columnas": [
                        {"nombre": c[1], "tipo": c[2], "nulo": not (c[3] or c[5]), "clave": bool(c[5])}
                        for c in columnas
                    ],
                }
            return resultado
        finally:
            conexion.close()
