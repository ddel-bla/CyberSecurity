# spider: de "bájate las imágenes de una web" al crawler

Programa: [`spider`](../spider). Descarga las imágenes de una web y, con `-r`,
sigue los enlaces de forma recursiva hasta una profundidad máxima.

**Dónde se ejecuta todo.** En Linux (o WSL), desde la raíz del proyecto
(`Arachnida/`), con el entorno virtual activado y el sitio de pruebas servido
en otra terminal (sección 1). Las salidas son reales, con dos cosas que cambian
de una ejecución a otra:

- **El orden de las imágenes dentro de una misma página** (y dónde cae la línea
  del error 404): se guardan en un `set`, y Python cambia el orden de los `set`
  de cadenas en cada ejecución (*hash randomization*). Qué se descarga y en qué
  página no cambia.
- Los tiempos (`time`) y cuántas imágenes da tiempo a bajar antes de un Ctrl+C.

---

## 0. Qué pide el enunciado

```
./spider [-rlp] URL
```

| Opción | Qué hace | Por defecto |
|---|---|---|
| `-r` | Descarga las imágenes de la URL de forma recursiva | |
| `-r -l [N]` | Profundidad máxima de la recursión | 5 |
| `-p [PATH]` | Carpeta donde se guardan los archivos | `./data/` |

Extensiones: `.jpg`/`.jpeg`, `.png`, `.gif`, `.bmp`.

Y una regla que manda sobre todo lo demás: se pueden usar librerías para hacer
peticiones HTTP y manejar archivos, pero **la lógica es tuya**; usar `wget` o
`scrapy` es un 0. Por eso la única librería externa es `requests`: hace la
petición y nada más. Encontrar imágenes, seguir enlaces, controlar la
profundidad y evitar duplicados es código propio.

**Lo que tenemos:** Python, `requests` y un sitio de pruebas local
(`test_site/`) que no depende de internet.

**Lo que todavía no sabemos** (el enunciado deja estas preguntas abiertas):

- ¿Qué es "una imagen de la web"? ¿Solo `<img src>`?
- Sin `-r`, ¿qué se descarga? ¿Y `-l` sin `-r`?
- ¿Se siguen los enlaces a otros dominios?
- ¿Qué pasa si dos imágenes se llaman igual?

---

## 1. Preparar el entorno

Una vez, desde la raíz del proyecto:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
chmod +x spider scorpion
```

`./spider` funciona sin escribir `python3` delante gracias a la primera línea
del archivo, el *shebang* `#!/usr/bin/env python3`: el sistema busca `python3`
en el `PATH` (con `.venv` activado, el de `.venv`, que tiene `requests`) y le
pasa el archivo. Por eso no tiene extensión `.py` y necesita `chmod +x`.

El sitio de pruebas (`test_site/`) se sirve en otra terminal y se deja abierto:

```sh
python3 -m http.server 8000 -d test_site
```

(Si el puerto 8000 está ocupado, usa otro y cambia las URLs; las salidas solo
cambian en el puerto.) spider solo acepta `http(s)://`, así que el sitio tiene
que servirse así, no abrirse como `file://`.

---

## 2. Una sola página: ¿dónde están las imágenes?

### Paso 1: mirar el HTML que llega

Antes de escribir nada, vemos qué manda el servidor. Las etiquetas que pueden
llevar a una imagen o a otra página:

```
$ curl -s http://localhost:8000/ | grep -oE '<(img|a|link|base|source) [^>]*>'
<link rel="stylesheet" href="style.css">
<a class="brand" href="#top">
<a href="#spider">
<a href="#scorpion">
<a href="#anonymize">
<a href="#checklist">
<a href="#gallery">
<a href="pages/level1.html">
<img src="images/camera.jpg" alt="camera.jpg">
<img src="images/logo.png" alt="logo.png">
<a href="images/banner.gif">
<img srcset="images/photo.jpg 1x" alt="photo.jpg">
<img src="images/ignored.webp" alt="ignored.webp">
<img src="images/icon.svg" alt="icon.svg">
<a href="pages/level1.html">
<a href="https://example.com/">
<a href="#top">
<a class="next" href="pages/level1.html">
```

Lo que vemos:

1. Imágenes en `<img src>`, pero también una que **solo** está en `srcset`
   (`photo.jpg`) y otra a la que solo se llega por un **enlace** `<a href>`
   (`banner.gif`).
2. Imágenes con extensiones que no pide el enunciado (`.webp`, `.svg`).
3. Todas las rutas son **relativas** (`images/camera.jpg`).
4. Enlaces de varios tipos: a otra página del sitio, a otro dominio
   (`example.com`), a secciones de la misma página (`#top`) y a un `.css`.

### Paso 2: primer intento, solo `src`

El `grep` de arriba sirve para mirar, pero no para un programa: los atributos
pueden ir en cualquier orden, con comillas simples, dobles o sin ellas, en
varias líneas... Es mejor un parser de verdad. La librería estándar trae
`html.parser.HTMLParser`: recorre el HTML y, por cada etiqueta de apertura,
llama a `handle_starttag(tag, attrs)`. Basta con heredar de él y
**sobrescribir ese método**. `attrs` llega como lista de pares
`[("src", "a.jpg"), ("alt", "...")]`; `dict(attrs)` la convierte en
diccionario para leer `.get("src")`.

Del curl vemos tres sitios donde hay imágenes. Probamos primero solo con el
más obvio, el `src` de cada `<img>`:

```
$ curl -s http://localhost:8000/ | python3 -c '
import sys
from html.parser import HTMLParser
class P(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag == "img":
            print(dict(attrs).get("src"))
P().feed(sys.stdin.read())
'
images/camera.jpg
images/logo.png
None
images/ignored.webp
images/icon.svg
```

Salen `camera.jpg` y `logo.png`. Faltan dos de las del curl: la tercera
`<img>` da `None` (no tiene `src`, solo `srcset`: es `photo.jpg`) y
`banner.gif` ni aparece, porque no está en ninguna `<img>`. Mirar solo `src`
perdería dos imágenes. (Y `ignored.webp` e `icon.svg` sí salen pero no las
quiere el enunciado: de eso nos ocupamos en el Paso 5.)

### Paso 3: `srcset` y enlaces a imágenes

Para cubrir lo que falta, el parser recoge:

| Etiqueta | Atributo | Va a | Por qué |
|---|---|---|---|
| `<img>` | `src` | `images` | lo normal |
| `<img>` | `srcset` | `images` | `photo.jpg` solo está ahí |
| `<a>`, `<link>` | `href` que acaba en extensión de imagen | `images` | `banner.gif` solo está ahí; en `<link>`, un favicon `.png` |
| `<a>` | cualquier otro `href` | `links` | páginas como `pages/level1.html`; de momento solo los apuntamos |

Un `srcset` puede tener varias imágenes: `"foto-1x.jpg 1x, foto-2x.jpg 2x"`
(lo dice el estándar; el sitio de pruebas solo tiene una). Se separa por comas
y de cada trozo se coge la primera palabra:

```
$ python3 -c 'print([c.strip().split()[0] for c in "foto-1x.jpg 1x, foto-2x.jpg 2x".split(",")])'
['foto-1x.jpg', 'foto-2x.jpg']
```

`images` y `links` son `set`: si la misma URL aparece varias veces en la página
(`pages/level1.html` sale tres veces en el curl), se guarda una vez. Esto es
`LinkParser`.

### Paso 4: las rutas relativas

`images/camera.jpg` no se puede pedir tal cual: hay que convertirla en URL
absoluta respecto a la página donde aparece. `urljoin` hace exactamente lo que
haría un navegador, incluidos `../` y las URLs que empiezan por `//` (mismo
esquema, otro servidor):

```
$ python3 -c 'from urllib.parse import urljoin; print(urljoin("http://web.com/pages/a.html", "../img/x.jpg")); print(urljoin("http://web.com/a.html", "//cdn.com/x.jpg"))'
http://web.com/img/x.jpg
http://cdn.com/x.jpg
```

¿Respecto a qué URL? No siempre la que pedimos. El servidor del sitio de
pruebas redirige `/pages` a `/pages/` (con barra final):

```
$ curl -s -I http://localhost:8000/pages | head -1
HTTP/1.0 301 Moved Permanently
$ python3 -c "import requests; r = requests.get('http://localhost:8000/pages'); print(r.url, len(r.history))"
http://localhost:8000/pages/ 1
```

`requests` sigue la redirección y deja la URL final en `resp.url`. Y la
diferencia importa: resolver `level2.html` contra la URL que pedimos o contra
la final da páginas distintas:

```
$ python3 -c "
from urllib.parse import urljoin
print(urljoin('http://localhost:8000/pages', 'level2.html'))
print(urljoin('http://localhost:8000/pages/', 'level2.html'))"
http://localhost:8000/level2.html
http://localhost:8000/pages/level2.html
```

Así que las rutas relativas se resuelven contra `resp.url`, no contra la URL
pedida.

Después de resolver, descartamos lo que no sea `http(s)` (precaución: el sitio
de pruebas no tiene ninguno, pero las webs reales incrustan imágenes con
`data:image/png;base64,...`, que no se pueden descargar).

### Paso 5: filtrar por extensión

De la lista del Paso 2 sobran `ignored.webp` e `icon.svg`. Hay que filtrar por
extensión. La primera idea, `url.endswith(".jpg")`, falla con URLs reales:

```
$ python3 -c 'print("https://web.com/foto.JPG?size=big".endswith(".jpg"))'
False
```

Dos causas: la `?size=big` del final y las mayúsculas. La extensión hay que
mirarla **solo en la ruta**, y sin distinguir mayúsculas:

```
$ python3 -c 'from urllib.parse import urlparse; print(urlparse("https://web.com/foto.JPG?size=big").path)'
/foto.JPG
$ python3 -c 'from urllib.parse import urlparse; print(urlparse("https://web.com/foto.JPG?size=big").path.lower().endswith((".jpg", ".png")))'
True
```

Eso es `has_image_ext`: `urlparse(url).path.lower()` y `endswith(EXTENSIONS)`.
`EXTENSIONS` es una **tupla** porque `str.endswith()` acepta una tupla y
comprueba todas a la vez. `.webp` y `.svg` quedan fuera.

### Paso 6: guardar el archivo

Tres problemas al escribir en disco:

**1. Es binario.** `resp.content` son los bytes tal cual llegan; se escriben
con `open(..., "wb")`. En modo texto se corromperían. Así la imagen se guarda
idéntica, con todos sus metadatos, que es lo que luego lee `scorpion`.

**2. El nombre viene de fuera.** Sale de la URL, y la URL la controla la web.
Un nombre como `..\..\x.jpg` (codificado en la URL como `..%5C..%5Cx.jpg`)
podría escribir fuera de la carpeta destino (*path traversal*). No lo hemos
visto en el sitio de pruebas: es una precaución. La solución, en
`unique_path`: quedarse con el último trozo de la ruta y cambiar por `_` todo
lo que no sea letra, número, `.`, `_` o `-`. Las mismas dos líneas del
programa, sobre una URL maliciosa:

```
$ python3 -c 'import os; from urllib.parse import urlparse, unquote; n = os.path.basename(unquote(urlparse("http://evil.com/img/..%5C..%5Cx.jpg").path)); print(n); print("".join(c if c.isalnum() or c in "._-" else "_" for c in n))'
..\..\x.jpg
.._.._x.jpg
```

`unquote` deshace la codificación (`%20` → espacio, `%5C` → `\`) y
`basename` coge lo que hay tras la última `/`. Si la ruta acaba en `/` y no
queda nombre, se usa `"image"`.

**3. Dos imágenes distintas pueden llamarse igual** (`images/photo.jpg` e
`images/other/photo.jpg`: el nombre sale solo del último trozo de la ruta, así
que el choque es evidente). Si se sobrescribe, se pierde una. `unique_path`
prueba `photo.jpg`, `photo_1.jpg`, `photo_2.jpg`... hasta encontrar uno libre:
**nunca sobrescribe**. Se comprueba justo abajo, repitiendo una descarga.

`os.makedirs(self.path, exist_ok=True)` (en `run`) crea la carpeta de `-p` y
las intermedias, sin error si ya existe.

### Paso 7: comprobarlo

```
$ rm -rf data
$ ./spider http://localhost:8000/
[depth 0] http://localhost:8000/
  + http://localhost:8000/images/logo.png -> ./data/logo.png
  + http://localhost:8000/images/camera.jpg -> ./data/camera.jpg
  + http://localhost:8000/images/photo.jpg -> ./data/photo.jpg
  + http://localhost:8000/images/banner.gif -> ./data/banner.gif

Done: 4 image(s) saved in './data/'.
$ ls data
banner.gif  camera.jpg  logo.png  photo.jpg
```

Las 4 esperadas: `photo.jpg` (del `srcset`) y `banner.gif` (del `<a href>`)
están; `ignored.webp` e `icon.svg`, no. Sin `-r` solo se lee la página dada.

Si la URL ya es una imagen, `run` la descarga directamente sin buscar HTML. Y
como nunca se sobrescribe, repetirlo sobre la misma carpeta crea una copia con
otro nombre (por eso el manual pide vaciar la carpeta entre pruebas):

```
$ rm -rf /tmp/uno
$ ./spider -p /tmp/uno http://localhost:8000/images/camera.jpg
  + http://localhost:8000/images/camera.jpg -> /tmp/uno/camera.jpg

Done: 1 image(s) saved in '/tmp/uno'.
$ ./spider -p /tmp/uno http://localhost:8000/images/camera.jpg
  + http://localhost:8000/images/camera.jpg -> /tmp/uno/camera_1.jpg

Done: 1 image(s) saved in '/tmp/uno'.
```

### Paso 8: lo que el sitio de pruebas no tiene

Hay cosas que las webs reales hacen y `test_site/` no: `data-src`, `<source>`,
`<base>` y las imágenes `data:`. Para no dejarlas sin probar, montamos una
página mínima que las junta:

```sh
rm -rf /tmp/real; mkdir -p /tmp/real/other
cat > /tmp/real/index.html <<'EOF'
<html><head><base href="other/"></head><body>
<img src="" data-src="lazy.png" alt="lazy">
<picture><source srcset="wide-1x.jpg 1x, wide-2x.jpg 2x"><img src="data:image/png;base64,iVBORw0KGgo="></picture>
</body></html>
EOF
cp test_site/images/logo.png /tmp/real/other/lazy.png
cp test_site/images/camera.jpg /tmp/real/other/wide-1x.jpg
cp test_site/images/photo.jpg /tmp/real/other/wide-2x.jpg
python3 -m http.server 8003 -d /tmp/real >/dev/null 2>&1 &
```

Con lo que llevamos (`src` y `srcset` de `<img>`, y enlaces) esta página no
nos daría nada: el `src` está vacío, el `srcset` está en una `<source>` y la
otra imagen es `data:`. El parser necesita tres cosas más, y las tres salen de
esta página:

- **`data-src` / `data-original`** (y `data-srcset`): muchas webs cargan las
  imágenes con JavaScript cuando haces scroll y ponen la URL real ahí, con un
  `src` vacío o de relleno. spider no ejecuta JS, pero leyendo esos atributos
  cubre el caso habitual.
- **`<source>`**, dentro de `<picture>`, lleva `src`/`srcset` igual que `<img>`:
  se trata igual.
- **`<base href>`**: cambia cómo se resuelven las rutas relativas. Aquí
  `lazy.png` está en `/other/lazy.png`, no en `/lazy.png`. Se guarda el primero
  que aparezca y se resuelve todo contra `urljoin(resp.url, parser.base)`.

```
$ ./spider -p /tmp/real_out http://localhost:8003/
[depth 0] http://localhost:8003/
  + http://localhost:8003/other/wide-2x.jpg -> /tmp/real_out/wide-2x.jpg
  + http://localhost:8003/other/lazy.png -> /tmp/real_out/lazy.png
  + http://localhost:8003/other/wide-1x.jpg -> /tmp/real_out/wide-1x.jpg

Done: 3 image(s) saved in '/tmp/real_out'.
```

Las tres imágenes salen bajo `/other/` (el `<base>` funciona) y la `data:` se
descarta sin ruido porque no es `http(s)`. Se cierra con `kill $!`.

---

## 3. Recursión: seguir los enlaces

### Paso 1: el problema

La idea es simple: por cada enlace de la página, hacer lo mismo con la página
enlazada. Pero mirando los enlaces del sitio aparecen las trampas:

```
$ curl -s http://localhost:8000/pages/level1.html | grep -oE '<(img|a) [^>]*>'
<a class="brand" href="../">
<a href="../">
<img src="../images/level1.bmp" alt="level1.bmp">
<img src="../images/other/photo.jpg" alt="other/photo.jpg">
<img src="../images/camera.jpg" alt="camera.jpg (again)">
<img src="../images/missing.jpg" alt="missing.jpg">
<a href="../">
<a href="level2.html">
<a href="../">
<a class="next" href="level2.html">
```

- **Ciclos.** `index` enlaza a `level1`, y `level1` vuelve a `index` (`../`).
  Seguir enlaces sin más es un bucle infinito.
- **La misma página con otro nombre.** `index` enlaza a `#top`, `#spider`...
  Son la misma página; `http://localhost:8000/#top` y
  `http://localhost:8000/` no deberían visitarse dos veces.
- **Salir del sitio.** `index` enlaza a `https://example.com/`. Si se sigue,
  desde ahí se llega a medio internet.
- **La misma imagen en varias páginas** (`camera.jpg` está en `index` y en
  `level1`).
- **Una imagen rota** (`missing.jpg` no existe).
- **Dos imágenes con el mismo nombre** (`photo.jpg` en `images/` y en
  `images/other/`).

### Paso 2: una decisión por problema

**Ciclos → recordar lo visitado.** Un conjunto `visited_pages` con las
páginas ya vistas: si una página ya está, no se vuelve a entrar. Se apunta
**antes** de descargarla, para que un enlace de la página a sí misma no
provoque recursión. (De momento es un conjunto de URLs; más adelante, en el
Paso 4, habrá que cambiarlo.)

**`#fragmento` → normalizar.** Antes de comparar, se quita el fragmento con
`urldefrag` (función `normalize`):

```
$ python3 -c 'from urllib.parse import urldefrag; print(urldefrag("http://localhost:8000/#top"))'
DefragResult(url='http://localhost:8000/', fragment='top')
```

**Salir del sitio → mismo dominio.** Se guarda el dominio de la URL inicial
(`self.domain = urlparse(start_url).netloc`, por ejemplo `localhost:8000`) y
solo se siguen enlaces con ese mismo `netloc` y esquema `http(s)` (eso descarta
también `mailto:`, `javascript:`, `tel:`). Las **imágenes**, en cambio, pueden
venir de otro dominio: es habitual servirlas desde un CDN. La restricción es
solo para las páginas.

**La misma imagen → `seen_images`.** Un `set` con las URLs de imagen ya
procesadas; `download_image` sale si la URL ya está.

**Imagen rota → avisar y seguir.** `missing.jpg` da 404, y una imagen rota no
puede parar todo el crawl. Cada petición va en un `try`: `raise_for_status()`
convierte un 404 o un 500 en excepción, y cualquier fallo de red (DNS,
conexión rechazada, *timeout*) es una `requests.RequestException`. Se escribe
el error en `stderr` y se sigue con lo demás. Lo mismo, como precaución (no lo
hemos visto), si el HTML está tan roto que el parser lanza una excepción. Con
`TIMEOUT = 10` un servidor que no contesta no deja el programa colgado para
siempre (también precaución: el servidor local siempre contesta).

**No es HTML → no parsear.** Precaución, no observada: un enlace puede llevar
a un PDF o un ZIP. Se mira la cabecera `Content-Type` de la respuesta y, si no
contiene `html`, no se buscan imágenes dentro.

**Profundidad → un parámetro.** `crawl(url, depth)` recibe la profundidad de
la página: la inicial es 0, sus enlaces se visitan con `depth + 1`, y cuando
`depth` llega a `max_depth` ya no se siguen enlaces (pero sí se descargan las
imágenes de esa página). Así, `-l 2` visita las profundidades 0, 1 y 2.

Esto responde también a las preguntas del enunciado:

- **Sin `-r`**, `max_depth` es 0: solo la página dada. Es el mismo código con
  otro límite (`self.max_depth = depth if recursive else 0`).
- **Con `-r` sin `-l`**, 5.

El recorrido resultante es **en profundidad** (DFS): baja por el primer enlace
hasta el fondo antes de pasar al siguiente.

### Paso 3: comprobarlo con `-l 1`

```
$ rm -rf data
$ ./spider -r -l 1 http://localhost:8000/
[depth 0] http://localhost:8000/
  + http://localhost:8000/images/banner.gif -> ./data/banner.gif
  + http://localhost:8000/images/photo.jpg -> ./data/photo.jpg
  + http://localhost:8000/images/camera.jpg -> ./data/camera.jpg
  + http://localhost:8000/images/logo.png -> ./data/logo.png
[depth 1] http://localhost:8000/pages/level1.html
  + http://localhost:8000/images/level1.bmp -> ./data/level1.bmp
  + http://localhost:8000/images/other/photo.jpg -> ./data/photo_1.jpg
  ! cannot download http://localhost:8000/images/missing.jpg: 404 Client Error: File not found for url: http://localhost:8000/images/missing.jpg

Done: 6 image(s) saved in './data/'.
```

Cada trampa del Paso 1, en la salida:

| Trampa | Qué se ve |
|---|---|
| `level1` enlaza a `index` | `index` aparece una vez: no hay bucle |
| `#top`, `#spider`... | `index` no se repite con fragmento |
| `example.com` | no aparece ningún `[depth 1] https://example.com/` |
| `camera.jpg` también en `level1` | se descarga una vez, en `index` |
| `other/photo.jpg` | guardada como `photo_1.jpg`, sin pisar `photo.jpg` |
| `missing.jpg` | error en `stderr`, y el programa termina normal |
| `-l 1` | `level1` sí (profundidad 1), `level2` no |

### Paso 4: por qué `visited_pages` guarda la profundidad

Con un conjunto de URLs, el sitio de pruebas sale igual que arriba (lo hemos
comprobado: las mismas 10 imágenes con `-r`). Pero en un recorrido en
profundidad hay un caso que debería fallar: llegar a una página **primero por
un camino largo**.

Sitio mínimo: `index` enlaza a `a` y a `b`; `a` enlaza a `b`; `b` enlaza a
`c`, que tiene una imagen. Con `-l 2`, `c` está a profundidad 2
(`index → b → c`), así que su imagen **debe** descargarse. Si se sigue primero
el enlace a `a`, se llega a `b` por `index → a → b`, a profundidad 2: ahí ya
no se siguen enlaces. Cuando después `index` intenta `b` por el camino corto,
`b` ya estaría "visitada" y `c` no se vería nunca.

Lo comprobamos. Montamos el sitio en `/tmp/dfs` y lo servimos en el 8001:

```sh
mkdir -p /tmp/dfs
printf '<a href="a.html">A</a> <a href="b.html">B</a>\n' > /tmp/dfs/index.html
printf '<a href="b.html">B</a>\n' > /tmp/dfs/a.html
printf '<a href="c.html">C</a>\n' > /tmp/dfs/b.html
printf '<img src="c.png">\n' > /tmp/dfs/c.html
cp test_site/images/logo.png /tmp/dfs/c.png
python3 -m http.server 8001 -d /tmp/dfs >/dev/null 2>&1 &
```

Y una copia del programa con la versión del conjunto (el único cambio es
cómo se guarda y se consulta `visited_pages`):

```sh
python3 - <<'EOF'
s = open("spider").read()
s = s.replace("self.visited_pages = {}  # URL -> smallest depth it was visited at",
              "self.visited_pages = set()")
s = s.replace("""        if self.visited_pages.get(url, depth + 1) <= depth:
            return
        self.visited_pages[url] = depth
""", """        if url in self.visited_pages:
            return
        self.visited_pages.add(url)
""")
open("/tmp/spider_set", "w").write(s)
EOF
chmod +x /tmp/spider_set
```

Qué enlace se sigue primero depende del orden del `set` de enlaces; con
`PYTHONHASHSEED` se fija ese orden y se fuerzan los dos casos (las semillas 0
y 1 dan estos órdenes con Python 3.12; en otra versión puede hacer falta
probar otras):

```
$ PYTHONHASHSEED=1 /tmp/spider_set -r -l 2 -p /tmp/dfs_out1 http://localhost:8001/
[depth 0] http://localhost:8001/
[depth 1] http://localhost:8001/b.html
[depth 2] http://localhost:8001/c.html
  + http://localhost:8001/c.png -> /tmp/dfs_out1/c.png
[depth 1] http://localhost:8001/a.html

Done: 1 image(s) saved in '/tmp/dfs_out1'.
$ PYTHONHASHSEED=0 /tmp/spider_set -r -l 2 -p /tmp/dfs_out0 http://localhost:8001/
[depth 0] http://localhost:8001/
[depth 1] http://localhost:8001/a.html
[depth 2] http://localhost:8001/b.html

Done: 0 image(s) saved in '/tmp/dfs_out0'.
```

Con la semilla 1 el camino corto va primero y todo va bien. Con la semilla 0
pasa justo lo temido: `b.html` se visita a profundidad 2 (sin seguir sus
enlaces), queda marcada, y cuando `index` llega a ella por el camino corto
(profundidad 1) la ignora. `c.html` no se lee nunca y `c.png`, que está a
profundidad 2 y **debía** bajarse, se pierde: `Done: 0`. Y el fallo depende
del orden de un `set`, es decir, es intermitente en una ejecución normal.

**Arreglo.** `visited_pages` pasa a ser un diccionario URL → **menor
profundidad** a la que se ha visitado, y la condición de salida es "ya se
visitó a la misma profundidad o a una menor". Si aparece un camino más corto,
la página se vuelve a leer. Las imágenes no se duplican gracias a
`seen_images`. Con el programa real:

```
$ rm -rf /tmp/dfs_out0 /tmp/dfs_out1
$ PYTHONHASHSEED=0 ./spider -r -l 2 -p /tmp/dfs_out0 http://localhost:8001/
[depth 0] http://localhost:8001/
[depth 1] http://localhost:8001/a.html
[depth 2] http://localhost:8001/b.html
[depth 1] http://localhost:8001/b.html
[depth 2] http://localhost:8001/c.html
  + http://localhost:8001/c.png -> /tmp/dfs_out0/c.png

Done: 1 image(s) saved in '/tmp/dfs_out0'.
$ PYTHONHASHSEED=1 ./spider -r -l 2 -p /tmp/dfs_out1 http://localhost:8001/
[depth 0] http://localhost:8001/
[depth 1] http://localhost:8001/b.html
[depth 2] http://localhost:8001/c.html
  + http://localhost:8001/c.png -> /tmp/dfs_out1/c.png
[depth 1] http://localhost:8001/a.html

Done: 1 image(s) saved in '/tmp/dfs_out1'.
$ kill $!
```

Con la semilla 0 se ve la segunda visita a `b.html` (a profundidad 1), y es
esa la que llega a `c.png`. Con la semilla 1 el camino corto va primero;
cuando `a` enlaza a `b` (profundidad 2), `b` ya estaba a 1 y no se repite. En
los dos casos, la misma imagen. (El `rm -rf` previo evita que la `c.png` de la
prueba anterior nos haga salir un `c_1.png`.)

### Paso 5: la profundidad, página a página

El sitio de pruebas es una cadena (`index → level1 → ... → level6`) en la que
cada página está exactamente un nivel más abajo que la anterior. Así cada
`-l` añade una imagen nueva y se puede comprobar el límite exacto:

```
$ for n in 0 1 2 3 4 5 6 7; do rm -rf /tmp/c; ./spider -r -l $n -p /tmp/c http://localhost:8000/ >/dev/null 2>&1; echo "-l $n: $(ls /tmp/c | wc -l) $(ls /tmp/c | tr '\n' ' ')"; done
-l 0: 4 banner.gif camera.jpg logo.png photo.jpg 
-l 1: 6 banner.gif camera.jpg level1.bmp logo.png photo.jpg photo_1.jpg 
-l 2: 7 banner.gif camera.jpg level1.bmp level2.jpg logo.png photo.jpg photo_1.jpg 
-l 3: 8 banner.gif camera.jpg level1.bmp level2.jpg level3.png logo.png photo.jpg photo_1.jpg 
-l 4: 9 banner.gif camera.jpg level1.bmp level2.jpg level3.png level4.gif logo.png photo.jpg photo_1.jpg 
-l 5: 10 banner.gif camera.jpg level1.bmp level2.jpg level3.png level4.gif level5.jpg logo.png photo.jpg photo_1.jpg 
-l 6: 11 banner.gif camera.jpg level1.bmp level2.jpg level3.png level4.gif level5.jpg level6.png logo.png photo.jpg photo_1.jpg 
-l 7: 11 banner.gif camera.jpg level1.bmp level2.jpg level3.png level4.gif level5.jpg level6.png logo.png photo.jpg photo_1.jpg 
```

`-l 0` da lo mismo que sin `-r`, y `-l 7` lo mismo que `-l 6` (no hay más
páginas). Sin `-l`, profundidad 5:

```
$ rm -rf data
$ ./spider -r http://localhost:8000/
[depth 0] http://localhost:8000/
  + http://localhost:8000/images/photo.jpg -> ./data/photo.jpg
  + http://localhost:8000/images/banner.gif -> ./data/banner.gif
  + http://localhost:8000/images/logo.png -> ./data/logo.png
  + http://localhost:8000/images/camera.jpg -> ./data/camera.jpg
[depth 1] http://localhost:8000/pages/level1.html
  + http://localhost:8000/images/level1.bmp -> ./data/level1.bmp
  + http://localhost:8000/images/other/photo.jpg -> ./data/photo_1.jpg
  ! cannot download http://localhost:8000/images/missing.jpg: 404 Client Error: File not found for url: http://localhost:8000/images/missing.jpg
[depth 2] http://localhost:8000/pages/level2.html
  + http://localhost:8000/images/level2.jpg -> ./data/level2.jpg
[depth 3] http://localhost:8000/pages/level3.html
  + http://localhost:8000/images/level3.png -> ./data/level3.png
[depth 4] http://localhost:8000/pages/level4.html
  + http://localhost:8000/images/level4.gif -> ./data/level4.gif
[depth 5] http://localhost:8000/pages/level5.html
  + http://localhost:8000/images/level5.jpg -> ./data/level5.jpg

Done: 10 image(s) saved in './data/'.
```

`level6` no aparece: está a profundidad 6. Y `level3`, que enlaza también a
`level1`, no provoca otra visita: `level1` ya estaba a profundidad 1, menor
que 4.

---

## 4. No machacar al servidor

### El problema

Hasta aquí el servidor era nuestro. Contra una web real, un crawler que lanza
peticiones sin parar, entra en zonas que el sitio pide no rastrear y guarda lo
que le llegue es agresivo. Tres medidas:

### `robots.txt`

Los sitios publican en `/robots.txt` qué rutas no quieren que rastreen los
bots. Para ver qué pasa sin respetarlo, un sitio con una zona prohibida
(`/private/`) y un único enlace hacia ella:

```sh
mkdir -p /tmp/robots/private
printf 'User-agent: *\nDisallow: /private/\n' > /tmp/robots/robots.txt
printf '<a href="private/secret.html">secret</a>\n' > /tmp/robots/index.html
printf '<img src="../logo.png">\n' > /tmp/robots/private/secret.html
cp test_site/images/logo.png /tmp/robots/logo.png
python3 -m http.server 8002 -d /tmp/robots >/dev/null 2>&1 &
```

Con lo que tenemos hasta ahora (es el programa final con la comprobación de
robots desactivada, para ver el "antes"):

```sh
sed 's/if not self.robots.can_fetch(HEADERS\["User-Agent"\], url):/if False:/' spider > /tmp/spider_sin_robots
chmod +x /tmp/spider_sin_robots
```

```
$ /tmp/spider_sin_robots -r -p /tmp/robots_out http://localhost:8002/
[depth 0] http://localhost:8002/
[depth 1] http://localhost:8002/private/secret.html
  + http://localhost:8002/logo.png -> /tmp/robots_out/logo.png

Done: 1 image(s) saved in '/tmp/robots_out'.
```

Entra en `/private/` y se baja la imagen que el sitio pedía que no tocásemos.
**Decisión:** respetar el `robots.txt`. La librería estándar trae
`urllib.robotparser.RobotFileParser` para interpretarlo. `_load_robots` lo
descarga una vez al crear el `Spider`, y `crawl` comprueba
`self.robots.can_fetch(...)` antes de pedir cada página.

¿Y si no hay `robots.txt`? El sitio de pruebas no tiene:

```
$ curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://localhost:8000/robots.txt
404 text/html;charset=utf-8
```

Sin reglas no hay nada que prohibir: es *fail-open*. Si la respuesta no es 200
o la red falla, `allow_all = True` y se rastrea todo (por eso los ejemplos
anteriores funcionan).

Con el programa real sobre el sitio prohibido:

```
$ rm -rf /tmp/robots_out
$ ./spider -r -p /tmp/robots_out http://localhost:8002/
[depth 0] http://localhost:8002/
  ! skipped (robots.txt): http://localhost:8002/private/secret.html

Done: 0 image(s) saved in '/tmp/robots_out'.
$ kill $!
```

La página prohibida no se pide, y su imagen no se descarga.

### Pausa entre peticiones

Otra cortesía: no lanzar las peticiones una tras otra sin respiro.
`_throttle()` duerme `REQUEST_DELAY = 0.2` segundos antes de cada petición, de
página o de imagen (*rate limiting* de cortesía). Se nota en el tiempo total:
el crawl completo del sitio de pruebas son 17 peticiones (6 páginas, 10
imágenes y el 404), unos 3,4 s solo de pausas:

```
$ rm -rf /tmp/t
$ time ./spider -r -p /tmp/t http://localhost:8000/ >/dev/null 2>&1

real	0m3.846s
user	0m0.111s
sys	0m0.016s
```

(Los tiempos cambian de una máquina a otra.)

### Guardar solo lo que es una imagen

Que la URL acabe en `.jpg` no garantiza que lo sea: hay servidores que
responden con una página HTML de error en una URL `.jpg` (con código 200). Lo
simulamos con un servidor mínimo que devuelve HTML en `/err.jpg` y, en
cualquier otra ruta, el `logo.png` real **sin cabecera `Content-Type`** (lo
usamos también en un momento):

```sh
mkdir -p /tmp/x
cat > /tmp/x/noct.py <<'EOF'
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/err.jpg":
            data = b"<html><body>Error 200 pero soy HTML</body></html>"
            ct = "text/html"
        else:
            data = open("test_site/images/logo.png", "rb").read()
            ct = None
        self.send_response(200)
        if ct: self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", 8004), H).serve_forever()
EOF
python3 /tmp/x/noct.py &
```

Miramos el `Content-Type` de la respuesta y, si no empieza por `image/`, se
descarta:

```
$ ./spider -p /tmp/noct http://localhost:8004/err.jpg
  ! not an image, skipped (text/html): http://localhost:8004/err.jpg

Done: 0 image(s) saved in '/tmp/noct'.
```

La otra ruta, `/x.png`, es un PNG de verdad pero sin `Content-Type`. Con el
tipo vacío el programa **no** lo descarta y decide el contenido:

```
$ curl -s -o /dev/null -w '%{http_code} [%{content_type}]\n' http://localhost:8004/x.png
200 []
$ ./spider -p /tmp/noct http://localhost:8004/x.png
  + http://localhost:8004/x.png -> /tmp/noct/x.png

Done: 1 image(s) saved in '/tmp/noct'.
$ kill $!
```

Así que la regla es: si el servidor declara un tipo, tiene que ser `image/*`;
si no declara ninguno, se mira solo el contenido.

El límite de esa comprobación: se fía de lo que dice el servidor.
`test_site/samples/fake.jpg` es un archivo de texto, pero `http.server`
deduce el tipo por la extensión. Con solo el `Content-Type`, el primer
intento lo guardaba:

```
$ curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://localhost:8000/samples/fake.jpg
200 image/jpeg
$ rm -rf /tmp/fake
$ ./spider -p /tmp/fake http://localhost:8000/samples/fake.jpg
  + http://localhost:8000/samples/fake.jpg -> /tmp/fake/fake.jpg

Done: 1 image(s) saved in '/tmp/fake'.
$ file /tmp/fake/fake.jpg
/tmp/fake/fake.jpg: ASCII text
```

Un "1 image(s) saved" que no es una imagen.

**Arreglo: mirar el contenido.** Cada formato empieza por unos bytes fijos,
los *magic bytes* (los mismos que usa `file`):

```
$ for f in test_site/images/{camera.jpg,logo.png,banner.gif,level1.bmp} test_site/samples/fake.jpg; do
  printf '%-28s ' $f; head -c 8 $f | xxd -p
done
test_site/images/camera.jpg  ffd8ffe100d66874
test_site/images/logo.png    89504e470d0a1a0a
test_site/images/banner.gif  4749463839616801
test_site/images/level1.bmp  424d360807000000
test_site/samples/fake.jpg   5468697320697320
```

JPEG empieza por `FF D8 FF`, PNG por `89 50 4E 47 0D 0A 1A 0A` (`\x89PNG\r\n\x1a\n`),
GIF por `GIF87a` o `GIF89a` (`47 49 46 38 39 61`) y BMP por `BM` (`42 4D`).
`fake.jpg` empieza por `This is ` (`54 68 69 73...`): texto.

`MAGIC_BYTES` guarda esas cinco firmas (cuatro formatos: el GIF tiene dos) y
`is_image_content` comprueba con `bytes.startswith`, que acepta una tupla igual
que `str.endswith` en `has_image_ext`. `download_image` lo mira después del
`Content-Type` y antes de abrir el archivo de destino, así que un falso no
llega a escribirse:

```
$ rm -rf /tmp/fake
$ ./spider -p /tmp/fake http://localhost:8000/samples/fake.jpg
  ! not an image, skipped (content is not jpg/png/gif/bmp): http://localhost:8000/samples/fake.jpg

Done: 0 image(s) saved in '/tmp/fake'.
```

Basta con que el contenido sea **uno de los cuatro formatos**, no
necesariamente el de la extensión: un PNG servido como `foto.jpg` sigue siendo
una imagen (y `scorpion` lo abre sin problema). El crawl completo del sitio
sigue guardando las 10 imágenes de siempre.

---

## 5. Entradas malas

### Opciones

Partimos de lo que pasa si no validamos. Con una copia del programa sin la
comprobación de `-l` (el enunciado escribe `-r -l [N]`, pero nada nos obliga):

```sh
sed '/args.l is not None and not args.r/,+1d' spider > /tmp/spider_sin_l
chmod +x /tmp/spider_sin_l
```

```
$ /tmp/spider_sin_l -l 2 -p /tmp/nol http://localhost:8000/
[depth 0] http://localhost:8000/
  + http://localhost:8000/images/banner.gif -> /tmp/nol/banner.gif
  + http://localhost:8000/images/logo.png -> /tmp/nol/logo.png
  + http://localhost:8000/images/photo.jpg -> /tmp/nol/photo.jpg
  + http://localhost:8000/images/camera.jpg -> /tmp/nol/camera.jpg

Done: 4 image(s) saved in '/tmp/nol'.
```

Se ignora el `-l 2` en silencio: sin `-r` solo se lee la página inicial. Quien
escribe `-l 2` espera profundidad 2, y se queda con 4 imágenes sin saber por
qué. **Decisión:** `-l` sin `-r` es un error. Para detectarlo, `-l` tiene
`default=None` en vez de 5: así se distingue "no se ha puesto `-l`" de "se ha
puesto `-l 5`". El 5 se asigna después.

`argparse` (en `parse_args`) da gratis `-h`, el mensaje de uso, el error si
falta la URL y el error si `-l` no es un número. El resto de decisiones:

- **`-l` negativo**, error.
- **URL sin esquema** (`localhost:8000`): se le añade `http://`.
- **Esquema que no es `http(s)`** (`ftp://`, `file://`) o sin dominio: error.

`parser.error()` muestra el uso y el mensaje y sale con código 2.

```
$ ./spider
usage: spider [-h] [-r] [-l N] [-p PATH] URL
spider: error: the following arguments are required: URL
$ ./spider -l 2 http://localhost:8000/
usage: spider [-h] [-r] [-l N] [-p PATH] URL
spider: error: option -l requires -r
$ ./spider -r -l -1 http://localhost:8000/
usage: spider [-h] [-r] [-l N] [-p PATH] URL
spider: error: depth must be a non-negative integer
$ ./spider -r -l abc http://localhost:8000/
usage: spider [-h] [-r] [-l N] [-p PATH] URL
spider: error: argument -l: invalid int value: 'abc'
$ ./spider ftp://localhost/
usage: spider [-h] [-r] [-l N] [-p PATH] URL
spider: error: invalid URL: ftp://localhost/
$ echo $?
2
```

```
$ ./spider -h
usage: spider [-h] [-r] [-l N] [-p PATH] URL

Extract all the images from a website.

positional arguments:
  URL

options:
  -h, --help  show this help message and exit
  -r          recursively download the images of the URL
  -l N        maximum recursion depth (default 5), requires -r
  -p PATH     folder where the files are saved (default ./data/)
```

### Fallos al ejecutar

Servidor caído (nada escuchando en el 9999): la página no se puede pedir, se
avisa y el programa termina sin *traceback*:

```
$ ./spider -p /tmp/down http://localhost:9999/
[depth 0] http://localhost:9999/
  ! cannot fetch page: HTTPConnectionPool(host='localhost', port=9999): Max retries exceeded with url: / (Caused by NewConnectionError("HTTPConnection(host='localhost', port=9999): Failed to establish a new connection: [Errno 111] Connection refused"))

Done: 0 image(s) saved in '/tmp/down'.
```

(El texto exacto del error depende de la versión de `requests`/`urllib3`.)

Lo que no es de red lo recoge `main`:

- **`OSError`**: sin permiso para crear la carpeta de `-p`, disco lleno...
  Mensaje de una línea y código 1:

  ```
  $ ./spider -p /root/x http://localhost:8000/
  spider: [Errno 13] Permission denied: '/root/x'
  $ echo $?
  1
  ```

- **Ctrl+C** (`KeyboardInterrupt`): `Interrupted.` y código 130, el
  convencional para "interrumpido por el usuario", en vez de un *traceback*.
  `timeout` manda la misma señal (SIGINT) al cabo de 1 s; cuántas imágenes da
  tiempo a bajar cambia de una ejecución a otra:

  ```
  $ rm -rf /tmp/int
  $ timeout --preserve-status -s INT 1 ./spider -r -p /tmp/int http://localhost:8000/; echo $?
  [depth 0] http://localhost:8000/
    + http://localhost:8000/images/camera.jpg -> /tmp/int/camera.jpg
    + http://localhost:8000/images/logo.png -> /tmp/int/logo.png
    + http://localhost:8000/images/photo.jpg -> /tmp/int/photo.jpg

  Interrupted.
  130
  ```

`if __name__ == "__main__": main()` al final ejecuta `main()` solo cuando el
archivo se lanza como programa, no si se importa desde otro script.

---

## Epílogo

### El programa por partes

```
main()
 └─ parse_args()            opciones y validaciones (sección 5)
 └─ Spider(...).run()
     ├─ _load_robots()      reglas de robots.txt, fail-open (sección 4)
     └─ crawl(url, 0)       visita una página (sección 3)
         ├─ LinkParser      imágenes y enlaces del HTML (sección 2)
         ├─ download_image()  cada imagen una vez, solo si es image/* (o no declara tipo) y sus bytes lo confirman
         │    └─ unique_path()  nombre seguro y sin sobrescribir
         └─ crawl(link, depth + 1)   si queda profundidad y es del mismo dominio
```

Cada pieza responde a uno de los problemas de arriba:

| Problema | Pieza |
|---|---|
| Imágenes en `src`, `srcset`, `data-*`, `<a href>` | `LinkParser.handle_starttag` |
| Extensión con *query string* o en mayúsculas | `has_image_ext` |
| `#fragmento` = misma página | `normalize` |
| Rutas relativas, redirecciones, `<base>` | `urljoin(resp.url, parser.base)` |
| Ciclos y camino corto encontrado tarde | `visited_pages` (URL → menor profundidad) |
| Zonas prohibidas, ritmo de peticiones | `_load_robots`, `_throttle` |
| 404, red caída, HTML roto, no-HTML | `try` + `RequestException`, `Content-Type` |
| Salir del sitio | `parsed.netloc == self.domain` |
| Profundidad | parámetro `depth`, `depth >= self.max_depth` |
| Misma imagen en varias páginas | `seen_images` |
| HTML de error servido como `.jpg` | `Content-Type` empieza por `image/` |
| Texto servido como `image/jpeg` | *magic bytes* (`is_image_content`, `MAGIC_BYTES`) |
| *Path traversal*, nombres repetidos | `unique_path` |
| `-l` sin `-r`, URL inválida | `parse_args` |
| Ctrl+C, carpeta sin permisos | `main` |

Las constantes del principio son los valores que han ido saliendo:
`EXTENSIONS` (enunciado), `DEFAULT_DEPTH = 5` y `DEFAULT_PATH = "./data/"`
(enunciado), `TIMEOUT = 10`, `REQUEST_DELAY = 0.2`, `HEADERS` (el
`User-Agent`) y `MAGIC_BYTES` (las firmas de los cuatro formatos).

### Cómo se verificó

El proyecto no tiene `make test`: la verificación son las pruebas a mano de
cada paso, contra `test_site/`. Ese sitio no es una web cualquiera: cada
elemento está puesto para que un error concreto se note en el número o el
nombre de los archivos descargados. Si una trampa no puede hacer fallar la
prueba, no prueba nada.

| Trampa | Dónde | Qué error delata |
|---|---|---|
| Páginas en cadena, una imagen nueva por nivel | `index` → `level6` | Profundidad mal contada: sale un número de imágenes que no corresponde a `-l` |
| Ninguna otra página enlaza a niveles lejanos | `index` solo enlaza a `level1` | Si `index` enlazara a todas, todo estaría a profundidad 1 y `-l` no se podría comprobar |
| `photo.jpg` solo en `srcset` | `index` | Leer solo `src`: faltaría `photo.jpg` |
| `banner.gif` solo en `<a href>` | `index` | No tratar enlaces a imágenes como imágenes |
| `.webp` y `.svg` | `index` | No filtrar extensiones: aparecerían en la carpeta |
| Enlace a `example.com` | `index` | No restringir el dominio: saldría del sitio |
| Enlaces `#top`, `#spider`... | `index` | No quitar el fragmento: `index` visitada varias veces |
| `camera.jpg` repetida | `level1` | No recordar imágenes: `camera_1.jpg` |
| `other/photo.jpg` | `level1` | Sobrescribir: faltaría una de las dos fotos |
| `missing.jpg` (404) | `level1` | Parar ante un error: no se llegaría a `level2` |
| Enlaces hacia atrás | todos los niveles | No recordar páginas: bucle infinito |
| `level6` | más allá del 5 | Profundidad por defecto distinta de 5 |
| `samples/fake.jpg` (texto, servido como `image/jpeg`) | no enlazado: se pide directamente | Fiarse del `Content-Type`: se guardaría un "jpg" que es texto |

Lo que el sitio no cubre (el camino corto encontrado tarde, `robots.txt`,
`data-src`/`<base>`, la respuesta sin `Content-Type`) se probó con los sitios
mínimos de `/tmp` de las secciones 2, 3 y 4.

### Limpieza

```sh
rm -rf data /tmp/uno /tmp/c /tmp/t /tmp/fake /tmp/down /tmp/int /tmp/nol \
       /tmp/dfs /tmp/dfs_out0 /tmp/dfs_out1 /tmp/robots /tmp/robots_out \
       /tmp/real /tmp/real_out /tmp/noct /tmp/x \
       /tmp/spider_set /tmp/spider_sin_robots /tmp/spider_sin_l
deactivate
```

Y Ctrl+C en la terminal del servidor de pruebas (y `kill` de los que se
dejaron en segundo plano: `/tmp/real`, `/tmp/noct`...).

### Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Usas wget o scrapy? | No. `requests` solo hace la petición HTTP; buscar imágenes, seguir enlaces, la profundidad y los duplicados es código propio. |
| ¿Cómo encuentras las imágenes? | Con `HTMLParser` de la librería estándar: `src`, `data-src`, `srcset` de `<img>`/`<source>` y enlaces que apuntan a imágenes. |
| ¿Por qué no expresiones regulares? | Los atributos pueden ir en cualquier orden, con o sin comillas, en varias líneas; un parser lo resuelve. |
| ¿Cómo controlas la profundidad? | Cada llamada a `crawl` recibe su `depth`: la inicial es 0, los enlaces se visitan con `depth + 1` y no se siguen cuando `depth >= max_depth`. Con `-l 2` se visitan 0, 1 y 2. |
| ¿Qué hace sin `-r`? | Profundidad 0: solo la página dada. `-l` sin `-r` es un error (sin esa validación se ignoraba en silencio). |
| ¿Y si dos páginas se enlazan entre sí? | `visited_pages` lo impide: al volver, la profundidad es mayor que la apuntada y se sale. |
| ¿Por qué guardas la profundidad y no solo la URL? | En DFS se puede llegar a una página primero por un camino largo, justo en el límite. Si luego aparece uno más corto, hay que repasarla o faltarían imágenes dentro de `-l` (sección 3, paso 4: con un `set` y la semilla 0, `Done: 0`). |
| ¿Por qué solo el mismo dominio? | Para no salir de la web objetivo y recorrer internet entero. Las imágenes sí pueden venir de otro dominio (CDN). |
| ¿Qué pasa con una URL relativa? | `urljoin` la convierte en absoluta usando la URL de la página tras redirecciones (`resp.url`) o `<base href>`. |
| ¿Y con un 404? | Se muestra el error en `stderr` y se sigue con lo demás. |
| ¿Dos imágenes con el mismo nombre? | `photo.jpg`, `photo_1.jpg`...: nunca se sobrescribe. |
| ¿Un nombre malicioso en la URL? | Se queda el último trozo de la ruta y se cambia por `_` todo lo que no sea alfanumérico, `.`, `_` o `-`. |
| ¿Imágenes generadas con JavaScript? | No se ven: el programa lee el HTML que manda el servidor, no ejecuta JS. Se cubre el caso habitual de `data-src`. |
| ¿Y las imágenes en CSS (`background-image`)? | No se buscan; el enunciado habla de imágenes de la web y lo estándar son las etiquetas `<img>`. |
| ¿Por qué `Session`? | Reutiliza la conexión TCP entre peticiones al mismo servidor y aplica las cabeceras a todas. |
| ¿Por qué un `User-Agent` propio? | Precaución, no observada con el sitio de pruebas: algunas webs rechazan las peticiones sin él o con el de `python-requests`. Va con la forma `Mozilla/5.0 (compatible; arachnida-spider/1.0)`. |
| ¿Recursivo o iterativo? | Recursivo (DFS). Python corta a unas 1000 llamadas anidadas, pero la profundidad la fija `-l` (5 por defecto), así que no hay riesgo de desbordar la pila con valores razonables. |
| ¿Tu araña es agresiva? | No: lee el `robots.txt` del dominio y no rastrea lo que prohíbe, espera `REQUEST_DELAY` entre peticiones y solo guarda lo que el servidor declara como `image/*` (o no declara tipo) y cuyos primeros bytes son de JPEG, PNG, GIF o BMP. |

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
