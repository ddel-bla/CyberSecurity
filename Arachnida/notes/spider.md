# spider: cómo funciona (lo importante a entender)

Programa: [`spider`](../spider). Descarga las imágenes de una web y, con `-r`,
sigue los enlaces de forma recursiva hasta una profundidad máxima.

## Visión general

```
main()
 └─ parse_args()            lee y valida las opciones (-r, -l, -p, URL)
 └─ Spider(...).run()
     └─ crawl(url, 0)       visita una página
         ├─ LinkParser      saca del HTML las imágenes y los enlaces
         ├─ download_image()  descarga cada imagen (una sola vez)
         │    └─ unique_path()  elige un nombre que no pise otro archivo
         └─ crawl(link, depth + 1)   si queda profundidad, visita los enlaces
```

La idea clave: **`crawl` es recursiva**. Cada vez que sigue un enlace se llama
a sí misma con `depth + 1`, y deja de bajar cuando `depth` llega al máximo.

---

## 1. Cabecera e imports (líneas 1-15)

```python
#!/usr/bin/env python3
```
El *shebang*. Hace que `./spider` funcione directamente en Linux/macOS: el
sistema busca `python3` y le pasa el archivo. Por eso el archivo no tiene
extensión `.py` y necesita `chmod +x`. Con el entorno virtual activado
(`source .venv/bin/activate`), ese `python3` es el de `.venv`, que tiene
`requests` instalado.

| Import | Para qué |
|---|---|
| `argparse` | Leer las opciones de la línea de comandos |
| `os` | Crear carpetas, construir rutas, comprobar si un archivo existe |
| `sys` | Escribir errores en `stderr` y salir con un código |
| `HTMLParser` | Parser de HTML de la librería estándar: avisa cada vez que encuentra una etiqueta |
| `urljoin`, `urldefrag`, `urlparse`, `unquote` | Manipular URLs (ver más abajo) |
| `requests` | **Única librería externa**: hace las peticiones HTTP |

## 2. Constantes (líneas 17-22)

```python
EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".bmp")
DEFAULT_DEPTH = 5
DEFAULT_PATH = "./data/"
TIMEOUT = 10
REQUEST_DELAY = 0.2
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; arachnida-spider/1.0)"}
```
- `EXTENSIONS`: las que pide el enunciado. Es una **tupla** porque
  `str.endswith()` acepta una tupla y comprueba todas a la vez.
- `DEFAULT_DEPTH` y `DEFAULT_PATH`: los valores por defecto del enunciado.
- `TIMEOUT`: si un servidor tarda más de 10 s en responder, se abandona esa
  petición en lugar de quedarse colgado para siempre.
- `REQUEST_DELAY`: pausa (en segundos) entre peticiones para no saturar el
  servidor (*rate limiting* de cortesía). Ver la sección de `robots.txt`.
- `HEADERS`: algunas webs bloquean peticiones sin `User-Agent` (o con el de
  `python-requests`). Con uno parecido al de un navegador se evitan rechazos.

## 3. `LinkParser`: leer el HTML (líneas 25-53)

`HTMLParser` recorre el HTML y, cada vez que encuentra una etiqueta de
apertura (`<img ...>`, `<a ...>`), llama a `handle_starttag(tag, attrs)`.
Nosotros heredamos de él y **sobrescribimos ese método** para quedarnos con
lo que nos interesa.

```python
self.images = set()   # URLs de imágenes encontradas
self.links = set()    # URLs de páginas a las que se puede saltar
self.base = None      # contenido de <base href>, si existe
```
Son `set` (conjuntos) para que una misma URL repetida en la página solo
aparezca una vez.

`attrs` llega como lista de pares `[("src", "a.jpg"), ("alt", "...")]`;
`dict(attrs)` la convierte en diccionario para leerla con `attrs.get("src")`.

Qué se recoge según la etiqueta:

| Etiqueta | Atributos | Va a |
|---|---|---|
| `<base>` | `href` | `self.base` (solo el primero) |
| `<img>`, `<source>` | `src`, `data-src`, `data-original` | `images` |
| `<img>`, `<source>` | `srcset`, `data-srcset` | `images` |
| `<a>`, `<link>` | `href` que acaba en extensión de imagen | `images` |
| `<a>` | cualquier otro `href` | `links` |

Detalles importantes:
- **`data-src` / `data-original`**: muchas webs cargan las imágenes con
  JavaScript (*lazy loading*) y ponen la URL real ahí en vez de en `src`.
- **`srcset`** tiene el formato `"foto-1x.jpg 1x, foto-2x.jpg 2x"`: se separa
  por comas y de cada trozo se coge la primera palabra (la URL).
- **`<a href="foto.jpg">`**: un enlace que apunta directamente a una imagen
  también cuenta como imagen.
- **`<base href>`**: si la página la tiene, las URLs relativas se resuelven
  respecto a ella y no respecto a la URL de la página.
- `<link>` solo se mira por si apunta a una imagen (un favicon `.png`, por
  ejemplo). Las hojas de estilo (`.css`) se ignoran.

## 4. Funciones auxiliares (líneas 56-63)

```python
def has_image_ext(url):
    path = urlparse(url).path.lower()
    return path.endswith(EXTENSIONS)
```
Mira la extensión **solo en la ruta** de la URL. Así
`https://web.com/foto.jpg?size=big` cuenta como `.jpg`: `urlparse` separa la
ruta (`/foto.jpg`) de la query (`size=big`). `.lower()` hace que `FOTO.JPG`
también valga.

```python
def normalize(url):
    return urldefrag(url)[0]
```
Quita el fragmento `#...`. `pagina.html#seccion1` y `pagina.html#seccion2`
son la misma página: sin esto se visitaría varias veces.

## 5. Clase `Spider`: estado (líneas 67-77)

```python
self.domain = urlparse(start_url).netloc        # p. ej. "localhost:8000"
self.max_depth = depth if recursive else 0
self.session = requests.Session()
self.robots = self._load_robots(start_url)      # reglas de robots.txt
self.visited_pages = {}                         # URL -> menor profundidad
self.seen_images = set()
self.downloaded = 0
```
- `domain`: el dominio de la URL inicial. Solo se siguen enlaces de este
  dominio; si no, la araña acabaría recorriendo medio internet.
- `max_depth`: **sin `-r` la profundidad es 0**, es decir, solo la página
  dada. Con `-r` es el valor de `-l` (5 por defecto).
- `Session`: reutiliza la conexión TCP entre peticiones al mismo servidor
  (más rápido) y aplica las cabeceras a todas.
- `visited_pages`: páginas ya visitadas, con la menor profundidad a la que se
  ha llegado a cada una. **Evita bucles infinitos** (A enlaza a B y B enlaza a A).
- `seen_images`: imágenes ya procesadas. **Evita descargar dos veces** la
  misma imagen aunque aparezca en varias páginas.

### `robots.txt` y ritmo de peticiones (líneas 79-97)

Dos métodos auxiliares hacen que la araña sea "educada" con el servidor:

- **`_load_robots(start_url)`** (79-93): al crear el `Spider`, descarga el
  `robots.txt` del dominio (`http://dominio/robots.txt`) y lo parsea con
  `RobotFileParser` de la librería estándar. Es *fail-open*: si no existe (404)
  o la red falla, se permite rastrear (`allow_all`). Luego, en `crawl`, antes de
  pedir cada página se comprueba `self.robots.can_fetch(...)`; si el sitio
  prohíbe esa ruta, no se visita.
- **`_throttle()`** (95-97): duerme `REQUEST_DELAY` segundos antes de cada
  petición (páginas e imágenes), para no machacar al servidor.

> **Pregunta típica:** "¿Tu araña es agresiva?"
> No: respeto el `robots.txt` del sitio y espero entre peticiones. Además solo
> descargo lo que de verdad es una imagen (compruebo el `Content-Type`).

## 6. `run()`: punto de entrada (líneas 99-105)

```python
os.makedirs(self.path, exist_ok=True)
```
Crea la carpeta de destino (y las intermedias). `exist_ok=True` evita el error
si ya existe.

Si la URL inicial ya es una imagen (`./spider https://web.com/foto.jpg`), la
descarga directamente. Si no, empieza a rastrear en profundidad 0. Al final
muestra cuántas imágenes se han guardado.

## 7. `crawl(url, depth)`: el corazón del programa (líneas 107-147)

Paso a paso:

1. **¿Ya visitada?** (108-111): normaliza la URL y, si ya se visitó a la misma
   profundidad o a una menor, sale. Si no, apunta la profundidad **antes** de
   descargarla, para que un enlace a sí misma no provoque recursión.
2. **¿Permitido por `robots.txt`?** (113-115): comprueba
   `self.robots.can_fetch(...)`; si el sitio prohíbe esa ruta, avisa y sale sin
   visitarla.
3. **Descargar la página** (117-124): primero `_throttle()` (pausa de cortesía)
   y luego `session.get(...)` y
   `raise_for_status()`, que lanza una excepción si el servidor responde con
   un error (404, 500...). Cualquier fallo de red (DNS, conexión rechazada,
   timeout) es una `RequestException`: se muestra el error y **se sigue con
   el resto**, no se para todo el programa.
4. **¿Es HTML?** (125-126): si el enlace era un PDF, un ZIP o un `.css`, no
   tiene sentido buscar imágenes dentro. Se decide por la cabecera
   `Content-Type` que manda el servidor.
5. **Parsear** (128-133): se pasa el HTML a `LinkParser`. Si el HTML está tan
   roto que el parser falla, se avisa y se sigue.
6. **URL base** (134): `resp.url` es la URL final **después de redirecciones**
   (si `http://` redirige a `https://`, por ejemplo). Si la página tiene
   `<base href>`, se usa esa.
7. **Descargar las imágenes** (136-139): cada `src` se convierte en URL
   absoluta con `urljoin`:
   - `urljoin("http://web.com/pages/a.html", "../img/x.jpg")` →
     `http://web.com/img/x.jpg`
   - `urljoin("http://web.com/a.html", "//cdn.com/x.jpg")` →
     `http://cdn.com/x.jpg`

   Se descartan esquemas que no sean `http(s)` (por ejemplo imágenes
   incrustadas `data:image/png;base64,...`) y extensiones no pedidas
   (`.webp`, `.svg`).
   Las imágenes **pueden ser de otro dominio** (es habitual servirlas desde un
   CDN); la restricción de dominio es solo para las páginas.
8. **¿Seguir bajando?** (141-142): si ya estamos en la profundidad máxima, no
   se siguen enlaces. Sin `-r`, `max_depth` es 0 y se para aquí en la primera
   página.
9. **Recursión** (143-147): cada enlace se hace absoluto, y solo se sigue si
   es `http(s)` (descarta `mailto:`, `javascript:`, `tel:`...) y del **mismo
   dominio**. Entonces `crawl(link, depth + 1)`.

Es un **recorrido en profundidad** (DFS): baja por el primer enlace hasta el
fondo antes de pasar al siguiente.

> **Pregunta típica:** "¿Cómo controlas la profundidad?"
> Cada llamada recibe su `depth`. La página inicial es 0; los enlaces que
> encuentro en ella se visitan con 1, los de esas con 2, etc. Antes de seguir
> enlaces compruebo `depth >= max_depth`. Con `-l 2` se visitan páginas de
> profundidad 0, 1 y 2, y se descargan sus imágenes.

> **Pregunta típica:** "¿Y si dos páginas se enlazan entre sí?"
> `visited_pages` lo impide: al volver a una página la profundidad es mayor que
> la apuntada, así que se sale.

> **Pregunta típica:** "¿Por qué guardas la profundidad y no solo la URL?"
> Porque el recorrido es en profundidad: puedo llegar a una página primero por
> un camino largo, justo en el límite, y no seguir sus enlaces. Si después
> aparece un camino más corto hay que repasarla, o faltarían imágenes que sí
> están dentro de `-l`. Las imágenes no se repiten gracias a `seen_images`.

## 8. `download_image(url)` (líneas 149-168)

1. Si ya está en `seen_images`, sale; si no, la apunta.
2. Hace una pausa (`_throttle()`) y la descarga. Si falla (404, red...),
   muestra el error y sigue.
3. **Comprueba el `Content-Type`**: si la respuesta no es `image/*` (por
   ejemplo, una página de error HTML servida en una URL `.jpg`), la descarta
   sin guardarla.
4. Elige el nombre con `unique_path` y escribe el contenido en modo `"wb"`
   (**binario**: una imagen no es texto, abrirla en modo texto la corrompería).
5. Suma 1 al contador y lo muestra por pantalla.

`resp.content` son los bytes tal cual llegan del servidor: la imagen se guarda
idéntica, con todos sus metadatos, que luego leerá `scorpion`.

## 9. `unique_path(url)`: nombre del archivo (líneas 170-180)

```python
name = os.path.basename(unquote(urlparse(url).path)) or "image"
```
- `urlparse(url).path` → `/images/mi%20foto.jpg`
- `unquote` → `/images/mi foto.jpg` (deshace la codificación `%20`)
- `basename` → `mi foto.jpg`
- `or "image"`: por si la ruta acaba en `/` y no hay nombre.

```python
name = "".join(c if c.isalnum() or c in "._-" else "_" for c in name)
```
Sustituye por `_` cualquier carácter que no sea letra, número, `.`, `_` o `-`.
**Seguridad**: impide que un nombre malicioso como `..\..\x.jpg` escriba
fuera de la carpeta destino (*path traversal*).

```python
while os.path.exists(candidate):
    candidate = os.path.join(self.path, f"{stem}_{counter}{ext}")
```
Si ya existe un archivo con ese nombre (dos imágenes distintas que se llaman
`photo.jpg` en carpetas diferentes), prueba `photo_1.jpg`, `photo_2.jpg`...
**Nunca sobrescribe.**

## 10. `parse_args()`: opciones (líneas 183-206)

```python
parser.add_argument("-r", action="store_true")             # booleano
parser.add_argument("-l", type=int, metavar="N", default=None)
parser.add_argument("-p", metavar="PATH", default=DEFAULT_PATH)
parser.add_argument("url", metavar="URL")                  # obligatorio
```
`argparse` se encarga solo de: `-h`, mostrar el uso, error si falta la URL,
error si `-l` no es un número.

Validaciones propias:
- **`-l` sin `-r`** → error. El enunciado dice `-r -l [N]`: `-l` solo tiene
  sentido con recursión. Por eso `default=None`: así se distingue "no se ha
  puesto `-l`" de "se ha puesto `-l 5`".
- **`-l` negativo** → error.
- Sin `-l`, profundidad 5.
- **URL sin esquema** (`localhost:8000`) → se le añade `http://`.
- **Esquema distinto de http/https** (`ftp://`, `file://`) o sin dominio →
  error.

`parser.error()` muestra el uso, el mensaje y sale con código 2.

## 11. `main()` (líneas 209-218)

- **Ctrl+C** (`KeyboardInterrupt`): mensaje limpio y código 130 (el
  convencional para "interrumpido por el usuario") en vez de un *traceback*.
- **`OSError`**: por ejemplo, sin permiso para crear la carpeta de `-p` o
  disco lleno. Mensaje claro y código 1.

```python
if __name__ == "__main__":
    main()
```
Ejecuta `main()` solo cuando el archivo se lanza como programa, no si se
importa desde otro script.

---

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Usas wget o scrapy? | No. `requests` solo hace la petición HTTP; buscar imágenes, seguir enlaces, la profundidad y los duplicados es código propio. |
| ¿Cómo encuentras las imágenes? | Con `HTMLParser` de la librería estándar: `src`, `data-src`, `srcset` de `<img>`/`<source>` y enlaces que apuntan a imágenes. |
| ¿Por qué solo el mismo dominio? | Para no salir de la web objetivo y recorrer internet entero. Las imágenes sí pueden venir de otro dominio (CDN). |
| ¿Qué pasa con una URL relativa? | `urljoin` la convierte en absoluta usando la URL de la página (tras redirecciones) o `<base href>`. |
| ¿Y con un 404? | Se muestra el error y se sigue con lo demás. |
| ¿Imágenes generadas con JavaScript? | No se ven: el programa lee el HTML que manda el servidor, no ejecuta JS. Se cubre el caso habitual de `data-src`. |
| ¿Y las imágenes en CSS (`background-image`)? | No se buscan; el enunciado habla de imágenes de la web y lo estándar son las etiquetas `<img>`. |
| ¿Por qué `Session`? | Reutiliza la conexión y aplica el `User-Agent` a todas las peticiones. |
| ¿Recursivo o iterativo? | Recursivo (DFS). Con profundidad 5 no hay riesgo de desbordar la pila de Python. |
| ¿Respetas `robots.txt` y eres "educado"? | Sí: leo el `robots.txt` del dominio al arrancar y no rastreo lo que prohíbe, espero `REQUEST_DELAY` entre peticiones y compruebo que lo descargado sea `image/*`. |

---

## Para qué sirve en el mundo real

**Caso de uso.** Descargar en masa recursos de una web (aquí, imágenes) es la
base del *web scraping*: creación de datasets, archivística, monitorización de
precios... En seguridad es la fase de **reconocimiento / OSINT**: recopilar de
forma automática los activos públicos de un objetivo para mapear su superficie
de exposición.

**Quién la usa.** Analistas OSINT, red team (fase de recon), investigadores,
periodistas de datos e ingenieros de datos.

**Dónde SÍ y dónde NO.** Sí: tu propia web, objetivos con autorización, sitios
cuyo `robots.txt` y términos lo permiten, con un ritmo de peticiones razonable.
No: saltarte `robots.txt` o un *paywall*, recolectar datos personales, o lanzar
tantas peticiones que degrades el servicio (eso roza el DoS).

**Por qué importa aprenderlo.** Entiendes cómo un atacante automatiza el mapeo
de tu superficie pública y, por el otro lado, cómo limitar esa exposición
(*rate limiting*, `robots.txt`, no publicar lo que no debe ser público). Este
spider se pone del lado "educado": respeta `robots.txt`, espera entre peticiones
y solo guarda lo que de verdad es una imagen.
