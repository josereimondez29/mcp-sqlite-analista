"""Demo: arranca el servidor y muestra el intercambio JSON-RPC por stdio."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

MENSAJES = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "demo"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "esquema", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "consultar", "arguments": {
        "sql": "SELECT categoria, COUNT(*) AS productos, ROUND(AVG(precio), 2) AS precio_promedio "
               "FROM productos GROUP BY categoria ORDER BY productos DESC, categoria"}}},
    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "consultar", "arguments": {
        "sql": "SELECT c.ciudad, ROUND(SUM(v.total), 2) AS ventas FROM ventas v "
               "JOIN clientes c ON c.id = v.cliente_id GROUP BY c.ciudad ORDER BY ventas DESC", "limite": 3}}},
    {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "consultar", "arguments": {
        "sql": "DELETE FROM ventas"}}},
    {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "consultar", "arguments": {
        "sql": "SELECT 1; DROP TABLE ventas"}}},
]


def resumir(respuesta: dict) -> str:
    if "error" in respuesta:
        return f"error JSON-RPC {respuesta['error']['code']}: {respuesta['error']['message']}"
    resultado = respuesta["result"]
    if isinstance(resultado, dict) and "content" in resultado:
        marca = "ERROR" if resultado.get("isError") else "ok"
        return f"[{marca}]\n{textwrap.indent(resultado['content'][0]['text'], '    ')}"
    if "tools" in resultado:
        return "herramientas: " + ", ".join(t["name"] for t in resultado["tools"])
    if "serverInfo" in resultado:
        return f"servidor {resultado['serverInfo']['name']} v{resultado['serverInfo']['version']}, protocolo {resultado['protocolVersion']}"
    return json.dumps(resultado, ensure_ascii=False)


def main() -> int:
    base = RAIZ / "datos" / "demo.db"
    if not base.is_file():
        print(f"falta {base}; ejecutá scripts/generar_demo.py", file=sys.stderr)
        return 2
    proceso = subprocess.Popen(
        [sys.executable, "-m", "mcp_sqlite_analista", "--db", str(base), "--limite-filas", "10"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
        env={**os.environ, "PYTHONPATH": str(RAIZ / "src")},
    )
    try:
        for mensaje in MENSAJES:
            proceso.stdin.write(json.dumps(mensaje) + "\n")
            proceso.stdin.flush()
            etiqueta = mensaje.get("params", {}).get("name") or mensaje["method"]
            print(f"\n-> {etiqueta}")
            if "id" not in mensaje:
                print("    (notificación, sin respuesta)")
                continue
            print(resumir(json.loads(proceso.stdout.readline())))
    finally:
        proceso.stdin.close()
        proceso.wait(timeout=10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
