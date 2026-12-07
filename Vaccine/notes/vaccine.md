# vaccine: cómo funciona, y qué responder en la defensa

Programa: [`vaccine`](../vaccine). Dada una URL, detecta y explota **inyección
SQL**: prueba cada parámetro, dice si es inyectable y con qué técnica, deduce el
motor de base de datos y, si es vulnerable, saca versión, bases, tablas,
columnas y un volcado completo.

Solo biblioteca estándar de Python (`urllib`). **Sin librerías que automaticen
la inyección** (nada de sqlmap): cada *payload* se construye a mano.

---

## 0. Qué es una inyección SQL

Una web monta una consulta SQL metiendo dentro algo que escribe el usuario. Si
no lo filtra, el usuario puede **cerrar el valor y añadir SQL propio**. Ejemplo
del objetivo:

```python
sql = f"SELECT ... FROM products WHERE id = {pid}"      # pid viene de la URL
```

Si `pid` vale `1 OR 1=1`, la consulta pasa a devolver todo. Si vale `1'`, rompe
la sintaxis y la base de datos da un error. Eso es el fallo; lo correcto son
**consultas parametrizadas** (`WHERE id = ?`) y no enseñar los errores.

## 1. Requisitos del enunciado y cómo se cumplen

| Requisito | Cómo |
|---|---|
| `vaccine [-oX] URL` | `argparse`: `-o` fichero de datos, `-X` método. |
| GET y POST | GET usa los parámetros de la query; POST, los de `--data`. |
| Fichero de almacenamiento, creado en la 1ª ejecución | `-o` o `vaccine_results.json` por defecto; se le **añade** cada ejecución (JSON). |
| ≥ 2 técnicas | Cuatro: error, booleana a ciegas, UNION y temporal a ciegas. |
| ≥ 2 motores | Cinco huellas: MySQL/MariaDB, SQLite, PostgreSQL, MS SQL Server, Oracle. |
| Si es vulnerable: parámetros, payload, bases, tablas, columnas, dump | Todo eso se imprime y se guarda en el fichero. |
| Sin librerías que automaticen inyección | Solo `urllib`; los payloads son cadenas construidas aquí. |
| README y pruebas | `README.md` y `make test`. |

## 2. Las cuatro técnicas de detección

Sobre cada parámetro, con su valor original más un añadido:

### Error-based
Se rompe la consulta (`'`, `"`, `')`, `';`...). Si la respuesta trae un **mensaje
de error de la base de datos**, es inyectable **y** se sabe el motor por la
firma del mensaje:
- MySQL: *"You have an error in your SQL syntax"*, `MySQLSyntaxError`...
- SQLite: `sqlite3.OperationalError`, *"unrecognized token"*, *"near ... syntax error"*.
- PostgreSQL: `PSQLException`, *"unterminated quoted string"*.
- MS SQL: *"Unclosed quotation mark"*, `SqlClient`.
- Oracle: `ORA-xxxxx`.

### Boolean-based blind (a ciegas)
Se mandan una condición **verdadera** y una **falsa** y se comparan las páginas:
- `... AND 1=1` vs `... AND 1=2`
- `... OR 1=1` vs `... OR 1=2` (para el login, cuya página normal es "vacía").

Regla general: las dos páginas deben **diferir entre sí**, ninguna ser un error,
y **una** de ellas parecerse a la original. Así vale tanto para una página con
contenido (producto) como para una de login. La comparación usa
`difflib.SequenceMatcher` sobre el HTML normalizado (números y espacios fuera).

### UNION-based
1. **Cuántas columnas**: `ORDER BY 1`, `2`, ... hasta que falla → ese es el número.
2. **Qué columna se refleja**: `UNION SELECT 'qZx0qZx','qZx1qZx',...` y se mira
   cuál marcador aparece en la página. Esa posición es por donde se extraen datos.

### Time-based blind (a ciegas)
Cuando no hay ni error ni diferencia visible: `... AND SLEEP(5)`. Si la
respuesta **tarda** ≥ 4 s (y la normal era rápida), es inyectable. Es la prueba
contra MySQL. (SQLite no tiene `SLEEP`; se detecta por las otras tres.)

## 3. La extracción

Una vez confirmada, hay que sacar datos. La pieza clave es `extract(expr)`, que
devuelve **el texto que produce una subconsulta SQL**. Dos vías:

- **UNION** (los dos motores): se pone la expresión en la columna reflejada,
  envuelta en un centinela (`VxV…VxV`), y se lee entre los centinelas con una
  expresión regular.
- **Error-based `extractvalue`** (MySQL): `extractvalue(1, concat(0x7e, (expr)))`
  mete el resultado en el texto del error. Es el plan B si no hay UNION.

Con eso se piden, por **dialecto** de cada motor:
- versión (`@@version` / `sqlite_version()`),
- base actual (`database()` / `'main'`),
- tablas (`information_schema.tables` / `sqlite_master`),
- columnas (`information_schema.columns` / `pragma_table_info`),
- filas (`GROUP_CONCAT` de todas las columnas → el **dump**).

Los nombres de tabla se pasan en hexadecimal (`0x7573657273`) para no pelearse
con las comillas.

## 4. GET y POST, y el almacenamiento

- **GET**: los parámetros salen de la query de la URL. Se muta uno y se dejan los
  demás igual.
- **POST**: los parámetros salen de `--data "k=v&..."`; el cuerpo va
  `urlencode`-ado. Las cookies se mantienen con un `CookieJar`.
- **Fichero**: se lee el JSON si existe, se le **añade** la ejecución nueva
  (fecha, URL, método, resultados) y se reescribe de forma atómica
  (`.tmp` + `os.replace`). Si no existe, se crea.

## 5. Bonus

- Más motores (5 en total) y más técnicas (4 en total).
- `--user-agent` y `--cookie`: se puede cambiar la cabecera de la petición.

## 6. El laboratorio (3 contenedores)

No se puede probar contra sitios ajenos, así que el objetivo es propio:

- `db`: MySQL 8 con una base `shop` (productos y usuarios con contraseñas).
- `web`: una app web **vulnerable a propósito** (`target/app.py`): concatena la
  entrada en el SQL y **enseña los errores**. Dos backends: SQLite (en el
  contenedor) y MySQL (en `db`), para tener dos motores.
- `scanner`: corre `vaccine` contra `web`.

Endpoints: `GET /sqlite/product?id=1` y `/mysql/product?id=1` (numérico),
`POST /sqlite/login` y `/mysql/login` (cadena, con dos condiciones → clásico
*bypass* de login).

> `PyMySQL` solo lo usa el **objetivo** como driver de MySQL; la herramienta
> `vaccine` no usa nada de eso.

## 7. Pruebas (`make test`)

`tools/test.sh` se ejecuta en el host y lanza el scanner contra el objetivo:

- Opciones y errores: `-V`, URL no http, URL sin parámetros, POST sin `--data`.
- SQLite (GET): detecta inyección, motor SQLite, error + booleana + UNION,
  encuentra la tabla `users` y **saca la contraseña de `admin`**; crea el
  fichero de resultados (JSON válido, marcado como vulnerable).
- MySQL (GET): motor MySQL, **temporal** a ciegas, y el dump de la contraseña.
- POST (login SQLite): detecta la inyección por un parámetro del cuerpo.
- Parámetro no inyectable → "no injection found" y salida 2.
- Bonus: `--user-agent` sigue funcionando; el fichero por defecto se crea; el
  fichero guarda **histórico** (dos ejecuciones → dos entradas).

## 8. Preguntas que te pueden hacer

| Pregunta | Respuesta corta |
|---|---|
| ¿Qué es una inyección SQL? | Meter SQL propio en una consulta porque la entrada no se filtra. |
| ¿Cómo la evitas? | Consultas parametrizadas (prepared statements) y no enseñar errores. |
| ¿Diferencia entre booleana y temporal? | La booleana mira si la página cambia; la temporal, si tarda. Las dos son "a ciegas" (sin ver datos). |
| ¿Qué es UNION-based? | Añadir un `UNION SELECT` para que la consulta devuelva datos tuyos en las columnas reflejadas. |
| ¿Cómo sabes el motor? | Por el mensaje de error, y se confirma con la versión. |
| ¿Por qué `GROUP_CONCAT`? | Para traer muchas filas/columnas en una sola celda reflejada. |
| ¿Por qué nombres en hex? | Para no meter comillas dentro de la inyección. |
| ¿Y si no hay error ni cambio visible? | Queda la temporal (`SLEEP`): a ciegas del todo. |
| ¿Usaste sqlmap? | No: lo prohíbe el enunciado. Todo a mano con `urllib`. |

---

## Para qué sirve en el mundo real

**Caso de uso.** La **inyección SQL** es una de las vulnerabilidades web más
críticas (OWASP Top 10). Esta herramienta detecta y explota el fallo desde una
URL: es, a pequeña escala, lo que hacen `sqlmap` y los auditores web (*DAST*).

**Quién la usa.** *Pentesters* web, cazadores de *bug bounty*, equipos de
AppSec y desarrolladores que quieren entender el fallo para prevenirlo.

**Dónde SÍ y dónde NO.** Sí: aplicaciones propias o con permiso explícito (*bug
bounty* dentro de alcance, *pentest* contratado). No: webs ajenas sin permiso —
es un delito.

**Contramedida.** Consultas parametrizadas / *prepared statements*, un ORM,
validación de entrada, principio de **mínimo privilegio** en la cuenta de base
de datos y un WAF como capa extra.

**Por qué importa aprenderlo.** Entender el ataque es la forma más rápida de
aprender a escribir código que no lo sufra (parametrizar en vez de concatenar):
es, literalmente, el porqué del nombre *Vaccine*.
