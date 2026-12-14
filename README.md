# mcp-sqlite-analista

Servidor MCP (Model Context Protocol) que le da a un agente acceso de **solo
lectura** a una base SQLite. Habla JSON-RPC 2.0 sobre stdio, implementado a mano
con la biblioteca estándar: sin SDK, sin dependencias, sin red.

Antes de ejecutar nada, valida el SQL: una sola sentencia, que empiece por
`SELECT` o `WITH`, sin `ATTACH`, `PRAGMA`, `VACUUM` ni verbos de escritura. Encima
de eso la base se abre con `mode=ro` y `PRAGMA query_only`, y toda consulta tiene
tope de filas y de tiempo.

## Arquitectura

```mermaid
flowchart LR
    CLIENTE["Cliente MCP<br/>agente, IDE o chat"]

    subgraph SERVIDOR["mcp-sqlite-analista (proceso local)"]
        BUCLE["bucle stdio<br/>una línea JSON por mensaje"]
        RUTEO["manejar()<br/>initialize · tools/list · tools/call"]
        H1["herramienta esquema<br/>tablas, columnas, claves"]
        H2["herramienta consultar<br/>sql + limite"]
        VAL["validacion.validar<br/>léxico propio: 1 sentencia,<br/>SELECT/WITH, sin verbos de escritura"]
        DB["BaseSoloLectura<br/>mode=ro + PRAGMA query_only"]
        TOPE["límite de filas<br/>fetchmany(limite + 1)"]
        RELOJ["timeout<br/>progress_handler"]
    end

    SQLITE[("SQLite<br/>datos/demo.db")]

    CLIENTE -- "JSON-RPC 2.0" --> BUCLE
    BUCLE --> RUTEO
    RUTEO --> H1
    RUTEO --> H2
    H2 --> VAL --> DB
    DB --> TOPE
    DB --> RELOJ
    DB --> SQLITE
    RUTEO -- "JSON-RPC 2.0" --> CLIENTE
```

## Instalación y prueba

```bash
make install   # crea .venv e instala pytest
make test      # 34 pruebas; incluye hablar el protocolo por stdin/stdout
make demo      # genera datos/demo.db y muestra un intercambio completo
```

Sin `make`:

```bash
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python scripts/generar_demo.py
PYTHONPATH=src .venv/bin/python -m mcp_sqlite_analista --db datos/demo.db
```

## Herramientas expuestas

| Herramienta | Argumentos | Devuelve |
| --- | --- | --- |
| `esquema` | ninguno | Tablas con filas, columnas, tipo, nulabilidad y clave primaria |
| `consultar` | `sql` (obligatorio), `limite` (opcional) | Tabla de texto, cantidad de filas y aviso de truncado |

`consultar` devuelve `isError: true` con un mensaje en español cuando rechaza la
consulta; nunca cierra el proceso ni pierde el estado de la sesión.

## Conectarlo a un cliente MCP

Configuración para Claude Desktop (`claude_desktop_config.json`), Cursor o
cualquier cliente que acepte el formato `mcpServers`:

```json
{
  "mcpServers": {
    "sqlite-analista": {
      "command": "/ruta/al/repo/.venv/bin/python",
      "args": [
        "-m", "mcp_sqlite_analista",
        "--db", "/ruta/al/repo/datos/demo.db",
        "--limite-filas", "100",
        "--timeout-ms", "2000"
      ],
      "env": { "PYTHONPATH": "/ruta/al/repo/src" }
    }
  }
}
```

El cliente lanza el proceso, envía `initialize`, `notifications/initialized` y
después `tools/list` / `tools/call`. Cada mensaje es una línea JSON terminada en
salto de línea; no se usan cabeceras `Content-Length`.

Prueba manual, sin cliente:

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' \
  | PYTHONPATH=src .venv/bin/python -m mcp_sqlite_analista --db datos/demo.db
```

Flags del servidor:

| Flag | Por defecto | Descripción |
| --- | --- | --- |
| `--db` | obligatorio | Ruta a la base (se abre en `mode=ro`) |
| `--limite-filas` | `100` | Tope duro; el `limite` que pida el cliente nunca lo supera |
| `--timeout-ms` | `2000` | Tiempo máximo por consulta |

## Resultados reales (`make demo`)

Base de demostración generada por `scripts/generar_demo.py` (semilla fija):
120 clientes, 25 productos y 900 ventas. El intercambio completo, tal como lo
imprime la demo:

```
-> initialize
servidor mcp-sqlite-analista v1.0.0, protocolo 2025-06-18

-> notifications/initialized
    (notificación, sin respuesta)

-> tools/list
herramientas: esquema, consultar

-> esquema
[ok]
    [clientes] 120 filas
      - id INTEGER NOT NULL PK
      - nombre TEXT NOT NULL
      - ciudad TEXT NOT NULL
      - alta TEXT NOT NULL
    [productos] 25 filas
      - id INTEGER NOT NULL PK
      - nombre TEXT NOT NULL
      - categoria TEXT NOT NULL
      - precio REAL NOT NULL
    [ventas] 900 filas
      - id INTEGER NOT NULL PK
      - cliente_id INTEGER NOT NULL
      - producto_id INTEGER NOT NULL
      - fecha TEXT NOT NULL
      - cantidad INTEGER NOT NULL
      - total REAL NOT NULL

-> consultar
[ok]
    categoria | productos | precio_promedio
    ----------------------------------------
    abarrotes | 5 | 9.89
    bebidas | 5 | 9.1
    cuidado personal | 5 | 15.91
    limpieza | 5 | 12.14
    lácteos | 5 | 15.27
    (5 filas)

-> consultar
[ok]
    ciudad | ventas
    ----------------------------------------
    Santiago | 5105.79
    Panamá | 4374.25
    La Chorrera | 4318.85
    (truncado a 3 filas)
    (3 filas)

-> consultar
[ERROR]
    solo se permiten consultas SELECT o WITH

-> consultar
[ERROR]
    solo se permite una sentencia por consulta
```

| Caso | Resultado observado |
| --- | --- |
| `esquema` sobre 3 tablas | 120 filas en clientes, 900 en ventas, 6 columnas en ventas |
| Agregado por categoría | 5 categorías, precio promedio entre 9.1 y 15.91 |
| Agregado por ciudad con `limite: 3` | 3 filas, marca `(truncado a 3 filas)` |
| `DELETE FROM ventas` | rechazado antes de tocar la base |
| `SELECT 1; DROP TABLE ventas` | rechazado por ser dos sentencias |
| `SELECT COUNT(*) FROM grande a, grande b, grande c` con `--timeout-ms 60` | interrumpido, mensaje de tiempo límite |

## Decisiones

1. **JSON-RPC a mano en vez del SDK oficial de MCP.** El protocolo sobre stdio es
   una línea JSON por mensaje; implementarlo son 174 líneas, buena parte el
   esquema de las herramientas, y cero dependencias,
   lo que permite clonar y correr en una Raspberry Pi sin descargar nada. El costo
   es que solo se cubre el subconjunto necesario (`initialize`, `ping`,
   `tools/list`, `tools/call`): no hay `resources`, `prompts` ni transporte HTTP.
2. **Validador propio más dos barreras de SQLite.** La validación léxica da
   mensajes claros y ataja el error humano antes de abrir la conexión; `mode=ro` y
   `query_only` son la garantía real si el validador tuviera un hueco. Una sola
   capa habría sido más corta, pero un fallo del validador se convertiría en
   escritura silenciosa.
3. **Timeout con `progress_handler` en vez de hilos o señales.** SQLite llama al
   callback cada 2000 instrucciones de su máquina virtual y ahí se compara el
   reloj; no hay hilos, ni `SIGALRM` que interfiera con el bucle de stdio. Límite
   conocido: no interrumpe una única instrucción nativa larga, sí cualquier
   recorrido de tabla o join.
4. **El límite del cliente se acota con el del servidor (`min`).** Quien despliega
   fija el techo con `--limite-filas` y ningún agente puede pedir más. La
   alternativa —confiar en el cliente— dejaba la memoria del proceso en manos de
   un prompt.

## Pruebas

```
$ .venv/bin/python -m pytest -q
..................................                                       [100%]
34 passed in 2.06s
```

17 pruebas unitarias de la validación (escrituras, `ATTACH`, `PRAGMA`, varias
sentencias, literales y comentarios que imitan palabras clave) y 17 pruebas de
protocolo que arrancan el servidor con `subprocess` y le hablan por
`stdin`/`stdout`: negociación, notificaciones sin respuesta, `tools/list`,
consultas válidas, rechazos, truncado, timeout, `-32601`, `-32602` y `-32700`.

## Seguridad

- La conexión se abre con URI `file:...?mode=ro`; SQLite rechaza cualquier
  escritura aunque el SQL pase la validación.
- `PRAGMA query_only = ON` como segunda barrera.
- Las palabras prohibidas se buscan sobre el texto enmascarado: lo que está
  dentro de literales o comentarios no cuenta, así que `SELECT 'DELETE FROM x'`
  funciona y `SELECT 1; DROP TABLE x` no.
- El servidor nunca escribe en `stdout` nada que no sea una respuesta JSON-RPC;
  los mensajes de arranque van a `stderr` para no romper el framing.

## Licencia

MIT. Ver `LICENSE`.
