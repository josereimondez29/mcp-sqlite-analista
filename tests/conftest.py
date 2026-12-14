import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

ESQUEMA = """
CREATE TABLE clientes (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    ciudad TEXT NOT NULL
);
CREATE TABLE productos (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    precio REAL NOT NULL
);
CREATE TABLE ventas (
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id),
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    total REAL NOT NULL
);
CREATE TABLE grande (n INTEGER);
INSERT INTO clientes (id, nombre, ciudad) VALUES
    (1, 'ana', 'Panamá'), (2, 'bruno', 'Colón'), (3, 'carla', 'David');
INSERT INTO productos (id, nombre, precio) VALUES
    (1, 'café', 5.50), (2, 'arroz', 2.25);
INSERT INTO ventas (id, cliente_id, producto_id, total) VALUES
    (1, 1, 1, 5.50), (2, 2, 2, 2.25), (3, 1, 2, 4.50);
WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < 500)
INSERT INTO grande (n) SELECT x FROM c;
"""


@pytest.fixture
def base(tmp_path):
    ruta = tmp_path / "prueba.db"
    con = sqlite3.connect(ruta)
    con.executescript(ESQUEMA)
    con.commit()
    con.close()
    return ruta


class Cliente:
    """Habla el protocolo MCP con el servidor real por stdin/stdout."""

    def __init__(self, ruta, *extra):
        entorno = {**os.environ, "PYTHONPATH": str(RAIZ / "src")}
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "mcp_sqlite_analista", "--db", str(ruta), *extra],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env=entorno,
            cwd=str(RAIZ),
        )
        self._id = 0

    def escribir(self, payload):
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def notificar(self, metodo, params=None):
        self.escribir({"jsonrpc": "2.0", "method": metodo, "params": params or {}})

    def enviar(self, payload):
        self.escribir(payload)
        return json.loads(self.proc.stdout.readline())

    def pedir(self, metodo, params=None):
        self._id += 1
        return self.enviar({"jsonrpc": "2.0", "id": self._id, "method": metodo, "params": params or {}})

    def llamar(self, nombre, **argumentos):
        return self.pedir("tools/call", {"name": nombre, "arguments": argumentos})

    def inicializar(self):
        respuesta = self.pedir(
            "initialize",
            {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest"}},
        )
        self.escribir({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return respuesta

    def cerrar(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)


@pytest.fixture
def cliente(base):
    c = Cliente(base)
    yield c
    c.cerrar()
