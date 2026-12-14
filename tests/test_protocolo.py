import json
import sqlite3

from conftest import Cliente


def test_initialize_negocia_protocolo(cliente):
    respuesta = cliente.inicializar()
    assert respuesta["jsonrpc"] == "2.0"
    servidor = respuesta["result"]["serverInfo"]
    assert servidor["name"] == "mcp-sqlite-analista"
    assert respuesta["result"]["protocolVersion"] == "2025-06-18"
    assert "tools" in respuesta["result"]["capabilities"]


def test_notificacion_no_genera_respuesta(cliente):
    cliente.inicializar()
    # la notificación no debe producir línea; la siguiente respuesta es del ping
    respuesta = cliente.pedir("ping")
    assert respuesta["result"] == {}


def test_tools_list_expone_las_herramientas(cliente):
    herramienta = cliente.pedir("tools/list")["result"]["tools"]
    assert [h["name"] for h in herramienta] == ["esquema", "consultar"]
    esquema = herramienta[1]["inputSchema"]
    assert esquema["required"] == ["sql"]


def test_esquema_lista_tablas_y_columnas(cliente):
    texto = cliente.llamar("esquema")["result"]["content"][0]["text"]
    assert "[ventas] 3 filas" in texto
    assert "cliente_id INTEGER NOT NULL" in texto
    assert "id INTEGER NOT NULL PK" in texto


def test_consultar_devuelve_tabla(cliente):
    respuesta = cliente.llamar("consultar", sql="SELECT nombre FROM clientes ORDER BY id")
    resultado = respuesta["result"]
    assert resultado["isError"] is False
    assert "ana" in resultado["content"][0]["text"]
    assert "(3 filas)" in resultado["content"][0]["text"]


def test_consultar_agrega_con_funciones(cliente):
    texto = cliente.llamar(
        "consultar", sql="SELECT cliente_id, ROUND(SUM(total), 2) AS gasto FROM ventas GROUP BY cliente_id ORDER BY cliente_id"
    )["result"]["content"][0]["text"]
    assert "10.0" in texto
    assert "2.25" in texto


def test_rechaza_delete_y_la_base_sigue_intacta(cliente, base):
    respuesta = cliente.llamar("consultar", sql="DELETE FROM ventas")
    assert respuesta["result"]["isError"] is True
    assert "SELECT" in respuesta["result"]["content"][0]["text"]
    con = sqlite3.connect(base)
    assert con.execute("SELECT COUNT(*) FROM ventas").fetchone()[0] == 3
    con.close()


def test_rechaza_attach(cliente):
    respuesta = cliente.llamar("consultar", sql="ATTACH DATABASE 'x.db' AS x")
    assert respuesta["result"]["isError"] is True
    assert "solo se permiten consultas SELECT o WITH" in respuesta["result"]["content"][0]["text"]


def test_rechaza_segunda_sentencia(cliente):
    respuesta = cliente.llamar("consultar", sql="SELECT 1; DROP TABLE clientes")
    assert respuesta["result"]["isError"] is True
    assert "sentencia" in respuesta["result"]["content"][0]["text"]


def test_rechaza_pragma(cliente):
    respuesta = cliente.llamar("consultar", sql="PRAGMA table_info(clientes)")
    assert respuesta["result"]["isError"] is True


def test_limite_de_filas_marca_truncado(base):
    cliente = Cliente(base, "--limite-filas", "2")
    try:
        texto = cliente.llamar("consultar", sql="SELECT n FROM grande ORDER BY n")["result"]["content"][0]["text"]
    finally:
        cliente.cerrar()
    assert "(truncado a 2 filas)" in texto
    assert "(2 filas)" in texto


def test_limite_pedido_no_supera_el_del_servidor(base):
    cliente = Cliente(base, "--limite-filas", "3")
    try:
        texto = cliente.llamar(
            "consultar", sql="SELECT n FROM grande ORDER BY n", limite=999
        )["result"]["content"][0]["text"]
    finally:
        cliente.cerrar()
    assert "(truncado a 3 filas)" in texto


def test_timeout_interrumpe_consulta_larga(base):
    cliente = Cliente(base, "--timeout-ms", "60")
    try:
        respuesta = cliente.llamar(
            "consultar", sql="SELECT COUNT(*) FROM grande a, grande b, grande c"
        )
    finally:
        cliente.cerrar()
    resultado = respuesta["result"]
    assert resultado["isError"] is True
    assert "tiempo" in resultado["content"][0]["text"]


def test_metodo_desconocido_devuelve_error_jsonrpc(cliente):
    respuesta = cliente.pedir("resources/list")
    assert respuesta["error"]["code"] == -32601


def test_herramienta_desconocida_devuelve_error_jsonrpc(cliente):
    respuesta = cliente.llamar("borrar_todo")
    assert respuesta["error"]["code"] == -32602


def test_json_invalido_devuelve_error_de_parseo(cliente):
    cliente.proc.stdin.write("{esto no es json}\n")
    cliente.proc.stdin.flush()
    respuesta = json.loads(cliente.proc.stdout.readline())
    assert respuesta["error"]["code"] == -32700
    assert respuesta["id"] is None


def test_servidor_sigue_vivo_despues_de_un_error(cliente):
    cliente.llamar("consultar", sql="DROP TABLE ventas")
    assert cliente.pedir("ping")["result"] == {}
