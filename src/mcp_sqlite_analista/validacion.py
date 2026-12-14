"""Validación de SQL: solo una sentencia de lectura, sin palabras que escriban."""

from __future__ import annotations

PALABRAS_PROHIBIDAS = frozenset(
    {
        "attach",
        "detach",
        "pragma",
        "vacuum",
        "insert",
        "update",
        "delete",
        "drop",
        "create",
        "alter",
        "replace",
        "reindex",
        "analyze",
        "begin",
        "commit",
        "rollback",
        "savepoint",
        "release",
        "trigger",
        "load_extension",
        "writable_schema",
    }
)


class SqlInvalido(ValueError):
    """La consulta no es una lectura segura."""


def _analizar(sql: str) -> tuple[str, str]:
    """Devuelve (sql sin comentarios, sql con literales enmascarados).

    Recorre la cadena carácter por carácter para no confundir comillas y
    comentarios con sintaxis SQL real.
    """
    limpio: list[str] = []
    mascara: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c in "'\"`[":
            cierre = "]" if c == "[" else c
            j = i + 1
            while j < n:
                if sql[j] == cierre:
                    if cierre != "]" and j + 1 < n and sql[j + 1] == cierre:
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise SqlInvalido("literal de texto sin cerrar")
            limpio.append(sql[i : j + 1])
            mascara.append(cierre + " " * (j - i - 1) + cierre)
            i = j + 1
        elif c == "-" and sql.startswith("--", i):
            fin = sql.find("\n", i)
            i = n if fin < 0 else fin
        elif c == "/" and sql.startswith("/*", i):
            fin = sql.find("*/", i + 2)
            if fin < 0:
                raise SqlInvalido("comentario sin cerrar")
            limpio.append(" ")
            mascara.append(" " * (fin + 2 - i))
            i = fin + 2
        else:
            limpio.append(c)
            mascara.append(c)
            i += 1
    return "".join(limpio), "".join(mascara)


def validar(sql: str) -> str:
    """Valida la consulta y la devuelve sin comentarios ni punto y coma final."""
    if not isinstance(sql, str) or not sql.strip():
        raise SqlInvalido("la consulta está vacía")
    limpio, mascara = _analizar(sql)

    punto_coma = mascara.rfind(";")
    if punto_coma >= 0:
        if mascara[punto_coma + 1 :].strip():
            raise SqlInvalido("solo se permite una sentencia por consulta")
        limpio = limpio[:punto_coma]
        mascara = mascara[:punto_coma]

    if not mascara.strip():
        raise SqlInvalido("la consulta está vacía")

    normalizado = mascara.strip().lower()
    if not normalizado.startswith(("select", "with")):
        raise SqlInvalido("solo se permiten consultas SELECT o WITH")

    palabras = {
        palabra
        for palabra in normalizado.replace('"', " ").replace("`", " ").replace("[", " ").replace("]", " ").split()
    }
    palabras = {p.strip("(),.;=") for p in palabras}
    prohibidas = sorted(palabras & PALABRAS_PROHIBIDAS)
    if prohibidas:
        raise SqlInvalido(f"palabra clave no permitida: {', '.join(prohibidas)}")

    return limpio.strip()
