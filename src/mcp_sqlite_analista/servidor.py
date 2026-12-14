"""Servidor MCP sobre stdio: JSON-RPC 2.0 delimitado por líneas, sin dependencias."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import __version__
from .db import BaseSoloLectura, ErrorConsulta

PROTOCOLO = "2025-06-18"
NOMBRE_SERVIDOR = "mcp-sqlite-analista"

HERRAMIENTAS = [
    {
        "name": "esquema",
        "title": "Esquema de la base",
        "description": (
            "Devuelve las tablas de la base con sus columnas, tipos, cantidad de "
            "filas y claves. Llamala primero para saber qué consultar."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "consultar",
        "title": "Consulta SQL de lectura",
        "description": (
            "Ejecuta una consulta SELECT (o WITH) sobre la base en modo solo "
            "lectura. Rechaza escrituras, ATTACH, PRAGMA y más de una sentencia. "
            "Devuelve una tabla de texto con un máximo de filas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {
                    "type": "string",
                    "description": "Consulta SELECT o WITH, sin punto y coma final opcional.",
                },
                "limite": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Filas a devolver; nunca supera el límite del servidor.",
                },
            },
            "required": ["sql"],
            "additionalProperties": False,
        },
    },
]


def _texto(contenido: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": contenido}], "isError": error}


def _tabla(resultado: dict) -> str:
    if not resultado["filas"]:
        return f"(sin filas)\ncolumnas: {', '.join(resultado['columnas']) or 'ninguna'}"
    lineas = [" | ".join(resultado["columnas"]), "-" * 40]
    for fila in resultado["filas"]:
        lineas.append(" | ".join("NULL" if v is None else str(v) for v in fila))
    if resultado["truncado"]:
        lineas.append(f"(truncado a {resultado['limite']} filas)")
    lineas.append(f"({resultado['cantidad']} filas)")
    return "\n".join(lineas)


def _llamar(nombre: str, argumentos: dict, base: BaseSoloLectura) -> dict:
    if nombre == "esquema":
        esquema = base.esquema()
        if not esquema:
            return _texto("la base no tiene tablas de usuario")
        partes = []
        for tabla, datos in esquema.items():
            partes.append(f"[{tabla}] {datos['filas']} filas")
            for columna in datos["columnas"]:
                marcas = " PK" if columna["clave"] else ""
                nulo = "" if columna["nulo"] else " NOT NULL"
                partes.append(f"  - {columna['nombre']} {columna['tipo']}{nulo}{marcas}")
        return _texto("\n".join(partes))

    if nombre == "consultar":
        sql = argumentos.get("sql")
        if not isinstance(sql, str):
            return _texto("falta el argumento 'sql' de tipo texto", error=True)
        limite = argumentos.get("limite")
        if limite is not None and not isinstance(limite, int):
            return _texto("'limite' debe ser un entero", error=True)
        try:
            return _texto(_tabla(base.consultar(sql, limite)))
        except ErrorConsulta as error:
            return _texto(str(error), error=True)

    raise KeyError(nombre)


def _error(identificador: Any, codigo: int, mensaje: str) -> dict:
    return {"jsonrpc": "2.0", "id": identificador, "error": {"code": codigo, "message": mensaje}}


def manejar(solicitud: Any, base: BaseSoloLectura) -> dict | None:
    """Procesa una solicitud JSON-RPC y devuelve la respuesta, o None si es notificación."""
    if not isinstance(solicitud, dict) or solicitud.get("jsonrpc") != "2.0":
        return _error(None, -32600, "solicitud JSON-RPC inválida")
    metodo = solicitud.get("method")
    identificador = solicitud.get("id")
    if identificador is None:
        return None  # notificación: el protocolo no admite respuesta
    try:
        if metodo == "initialize":
            resultado = {
                "protocolVersion": PROTOCOLO,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": NOMBRE_SERVIDOR, "version": __version__},
            }
        elif metodo == "ping":
            resultado = {}
        elif metodo == "tools/list":
            resultado = {"tools": HERRAMIENTAS}
        elif metodo == "tools/call":
            parametros = solicitud.get("params") or {}
            nombre = parametros.get("name")
            argumentos = parametros.get("arguments") or {}
            if not isinstance(argumentos, dict):
                return _error(identificador, -32602, "'arguments' debe ser un objeto")
            try:
                resultado = _llamar(nombre, argumentos, base)
            except KeyError:
                return _error(identificador, -32602, f"herramienta desconocida: {nombre!r}")
        else:
            return _error(identificador, -32601, f"método no implementado: {metodo!r}")
    except Exception as error:  # el servidor no debe caer por una herramienta
        return _error(identificador, -32603, f"error interno: {error}")
    return {"jsonrpc": "2.0", "id": identificador, "result": resultado}


def servir(base: BaseSoloLectura, entrada, salida) -> None:
    for linea in entrada:
        if not linea.strip():
            continue
        try:
            solicitud = json.loads(linea)
        except json.JSONDecodeError as error:
            respuesta = _error(None, -32700, f"JSON inválido: {error.msg}")
        else:
            respuesta = manejar(solicitud, base)
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=False) + "\n")
            salida.flush()


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=NOMBRE_SERVIDOR,
        description="Servidor MCP de solo lectura sobre una base SQLite.",
    )
    parser.add_argument("--db", required=True, help="ruta a la base SQLite")
    parser.add_argument("--limite-filas", type=int, default=100, help="filas máximas por consulta")
    parser.add_argument("--timeout-ms", type=int, default=2000, help="tiempo máximo por consulta")
    args = parser.parse_args(argv)
    try:
        base = BaseSoloLectura(args.db, args.limite_filas, args.timeout_ms)
    except (FileNotFoundError, ValueError) as error:
        print(f"{NOMBRE_SERVIDOR}: {error}", file=sys.stderr)
        return 2
    print(f"{NOMBRE_SERVIDOR} v{__version__} escuchando en stdio", file=sys.stderr)
    servir(base, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
