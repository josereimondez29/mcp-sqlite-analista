import pytest

from mcp_sqlite_analista.validacion import SqlInvalido, validar


def test_acepta_select_simple():
    assert validar("SELECT * FROM ventas") == "SELECT * FROM ventas"


def test_acepta_with_y_quita_punto_y_coma_final():
    assert validar("WITH x AS (SELECT 1) SELECT * FROM x;") == "WITH x AS (SELECT 1) SELECT * FROM x"


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM ventas",
        "update ventas set total = 0",
        "DROP TABLE ventas",
        "INSERT INTO ventas VALUES (1, 1, 1, 1)",
        "ATTACH DATABASE 'otra.db' AS otra",
        "PRAGMA writable_schema = 1",
        "CREATE TABLE x (a INTEGER)",
        "VACUUM",
        "BEGIN",
    ],
)
def test_rechaza_escrituras_y_pragmas(sql):
    with pytest.raises(SqlInvalido):
        validar(sql)


def test_rechaza_varias_sentencias():
    with pytest.raises(SqlInvalido, match="una sentencia"):
        validar("SELECT 1; DROP TABLE ventas")


def test_rechaza_vacias_y_comentarios_solos():
    for sql in ("", "   ", "-- nada", "/* nada */"):
        with pytest.raises(SqlInvalido):
            validar(sql)


def test_no_confunde_literales_ni_identificadores_con_palabras_clave():
    consulta = "SELECT 'DELETE FROM x' AS ejemplo FROM ventas"
    assert validar(consulta) == consulta
    assert validar('SELECT "update" FROM ventas') == 'SELECT "update" FROM ventas'


def test_ignora_comentarios_al_validar():
    assert validar("SELECT 1 -- comentario\n") == "SELECT 1"


def test_rechaza_literal_sin_cerrar():
    with pytest.raises(SqlInvalido, match="sin cerrar"):
        validar("SELECT 'texto")


def test_select_con_palabra_prohibida_en_comentario_es_valido():
    assert validar("SELECT 1 /* drop table x */") == "SELECT 1"
