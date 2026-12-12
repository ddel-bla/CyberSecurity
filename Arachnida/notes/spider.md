# spider: de "bájate las imágenes de una web" al crawler

Programa: [`spider`](../spider). Descarga las imágenes de una web y, con `-r`,
sigue los enlaces de forma recursiva hasta una profundidad máxima.

Esta guía no parte del código terminado. Sigue el camino: qué se ve al mirar
una página, qué problema aparece, qué decisión lo resuelve y cómo se comprueba
con el sitio de pruebas. La estructura final del programa aparece **al final**,
como conclusión.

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

El enunciado deja preguntas abiertas que hay que decidir:

- ¿Qué es "una imagen de la web"? ¿Solo `<img src>`?
- Sin `-r`, ¿qué se descarga? ¿Y `-l` sin `-r`?
- ¿Se siguen los enlaces a otros dominios?
- ¿Qué pasa si dos imágenes se llaman igual?

Cada una se responde más abajo, cuando aparece el problema.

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

Antes de escribir nada, ver qué manda el servidor. Las etiquetas que pueden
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

Lo que se ve:

1. Imágenes en `<img src>`, pero también una que **solo** está en `srcset`
   (`photo.jpg`) y otra a la que solo se llega por un **enlace** `<a href>`
   (`banner.gif`). Mirar solo `src` perdería dos.
2. Imágenes con extensiones que no pide el enunciado (`.webp`, `.svg`).
3. Todas las rutas son **relativas** (`images/camera.jpg`).
4. Enlaces de varios tipos: a otra página del sitio, a otro dominio
   (`example.com`), a secciones de la misma página (`#top`) y a un `.css`.

### Paso 2: cómo leer las etiquetas

Con expresiones regulares (como el `grep` de arriba) sirve para mirar, pero
no para un programa: los atributos pueden ir en cualquier orden, con comillas
simples, dobles o sin ellas, en varias líneas... Es mejor un parser de verdad.
La librería estándar trae `html.parser.HTMLParser`: recorre el HTML y, por cada
etiqueta de apertura, llama a `handle_starttag(tag, attrs)`. Basta con heredar
de él y **sobrescribir ese método**: eso es `LinkParser` (líneas 33-61).

`attrs` llega como lista de pares `[("src", "a.jpg"), ("alt", "...")]`;
`dict(attrs)` la convierte en diccionario para leer `attrs.get("src")`.

Lo que vimos en el paso 1 decide qué se recoge:

| Etiqueta | Atributos | Va a | Por qué |
|---|---|---|---|
| `<img>`, `<source>` | `src`, `data-src`, `data-original` | `images` | `src` es lo normal; los `data-*` son *lazy loading* (ver abajo) |
| `<img>`, `<source>` | `srcset`, `data-srcset` | `images` | `photo.jpg` solo está ahí |
| `<a>`, `<link>` | `href` que acaba en extensión de imagen | `images` | `banner.gif` solo está ahí; en `<link>`, un favicon `.png` |
| `<a>` | cualquier otro `href` | `links` | candidatos para la recursión (sección 3) |
| `<base>` | `href` | `base` (solo el primero) | cambia cómo se resuelven las rutas relativas (paso 3) |

Dos casos que el sitio de pruebas no tiene pero las webs reales sí:

- **`data-src` / `data-original`**: muchas webs cargan las imágenes con
  JavaScript cuando haces scroll y ponen la URL real ahí, con un `src` vacío o
  de relleno. spider no ejecuta JS, pero leyendo esos atributos cubre el caso
  habitual.
- **`srcset`** puede tener varias: `"foto-1x.jpg 1x, foto-2x.jpg 2x"`. Se
  separa por comas y de cada trozo se coge la primera palabra:

  ```
  $ python3 -c 'print([c.strip().split()[0] for c in "foto-1x.jpg 1x, foto-2x.jpg 2x".split(",")])'
  ['foto-1x.jpg', 'foto-2x.jpg']
  ```

`images` y `links` son `set`: si la misma URL aparece varias veces en la página
(`pages/level1.html` sale tres veces arriba), se guarda una vez.

### Paso 3: las rutas relativas

`images/camera.jpg` no se puede pedir tal cual: hay que convertirla en URL
absoluta respecto a la página donde aparece. `urljoin` hace exactamente lo que
haría un navegador, incluidos `../` y las URLs que empiezan por `//` (mismo
esquema, otro servidor):

```
$ python3 -c 'from urllib.parse import urljoin; print(urljoin("http://web.com/pages/a.html", "../img/x.jpg")); print(urljoin("http://web.com/a.html", "//cdn.com/x.jpg"))'
http://web.com/img/x.jpg
http://cdn.com/x.jpg
```

¿Respecto a qué URL? No siempre la que se pidió:

- Si el servidor redirige (`http://` → `https://`, `/carpeta` →
  `/carpeta/`), las rutas relativas son respecto a la URL **final**. `requests`
  la da en `resp.url`.
- Si la página tiene `<base href="...">`, manda esa.

De ahí la línea 134: `base = urljoin(resp.url, parser.base) if parser.base else resp.url`.

Después de resolver, se descarta lo que no sea `http(s)`: por ejemplo
imágenes incrustadas (`data:image/png;base64,...`), que no se pueden descargar.

### Paso 4: filtrar por extensión

La primera idea, `url.endswith(".jpg")`, falla con URLs reales:
`https://web.com/foto.JPG?size=big` no acaba en `.jpg`. La extensión hay que
mirarla **solo en la ruta**, y sin distinguir mayúsculas:

```
$ python3 -c 'from urllib.parse import urlparse; print(urlparse("https://web.com/foto.JPG?size=big").path)'
/foto.JPG
```

Eso es `has_image_ext` (líneas 64-66): `urlparse(url).path.lower()` y
`endswith(EXTENSIONS)`. `EXTENSIONS` es una **tupla** porque `str.endswith()`
acepta una tupla y comprueba todas a la vez. `.webp` y `.svg` quedan fuera.

### Paso 5: guardar el archivo

Tres problemas al escribir en disco:

**1. Es binario.** `resp.content` son los bytes tal cual llegan; se escriben
con `open(..., "wb")`. En modo texto se corromperían. Así la imagen se guarda
idéntica, con todos sus metadatos, que es lo que luego lee `scorpion`.

**2. El nombre viene de fuera.** Sale de la URL, y la URL la controla la web.
Un nombre como `..\..\x.jpg` (codificado en la URL como `..%5C..%5Cx.jpg`)
podría escribir fuera de la carpeta destino (*path traversal*). La solución,
en `unique_path` (líneas 186-196): quedarse con el último trozo de la ruta y
cambiar por `_` todo lo que no sea letra, número, `.`, `_` o `-`. Las mismas
dos líneas del programa, sobre una URL maliciosa:

```
$ python3 -c 'import os; from urllib.parse import urlparse, unquote; n = os.path.basename(unquote(urlparse("http://evil.com/img/..%5C..%5Cx.jpg").path)); print(n); print("".join(c if c.isalnum() or c in "._-" else "_" for c in n))'
..\..\x.jpg
.._.._x.jpg
```

`unquote` deshace la codificación (`%20` → espacio, `%5C` → `\`) y
`basename` coge lo que hay tras la última `/`. Si la ruta acaba en `/` y no
queda nombre, se usa `"image"`.

**3. Dos imágenes distintas pueden llamarse igual** (`images/photo.jpg` e
`images/other/photo.jpg`). Si se sobrescribe, se pierde una. `unique_path`
prueba `photo.jpg`, `photo_1.jpg`, `photo_2.jpg`... hasta encontrar uno libre:
**nunca sobrescribe**. Se ve en la sección 3.

`os.makedirs(self.path, exist_ok=True)` (en `run`) crea la carpeta de `-p` y
las intermedias, sin error si ya existe.

### Paso 6: comprobarlo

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

Si la URL ya es una imagen, `run` (líneas 111-117) la descarga directamente sin
buscar HTML. Y como nunca se sobrescribe, repetirlo sobre la misma carpeta
crea una copia con otro nombre (por eso el manual pide vaciar la carpeta entre
pruebas):

```
$ rm -rf /tmp/uno
$ ./spider -p /tmp/uno http://localhost:8000/images/camera.jpg
  + http://localhost:8000/images/camera.jpg -> /tmp/uno/camera.jpg

Done: 1 image(s) saved in '/tmp/uno'.
$ ./spider -p /tmp/uno http://localhost:8000/images/camera.jpg
  + http://localhost:8000/images/camera.jpg -> /tmp/uno/camera_1.jpg

Done: 1 image(s) saved in '/tmp/uno'.
```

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

**Ciclos → recordar lo visitado.** Un diccionario `visited_pages` con las
páginas ya vistas: si una página ya está, no se vuelve a entrar. Se apunta
**antes** de descargarla, para que un enlace de la página a sí misma no
provoque recursión. (Por qué guarda una profundidad y no solo la URL, en el
paso 4.)

**`#fragmento` → normalizar.** Antes de comparar, se quita el fragmento con
`urldefrag` (función `normalize`, líneas 73-75):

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
procesadas; `download_image` (líneas 161-184) sale si la URL ya está.

**Imagen rota o servidor caído → avisar y seguir.** Cada petición va en un
`try`: `raise_for_status()` convierte un 404 o un 500 en excepción, y
cualquier fallo de red (DNS, conexión rechazada, *timeout*) es una
`requests.RequestException`. Se escribe el error en `stderr` y se sigue con
lo demás: una imagen rota no puede parar todo el crawl. Lo mismo si el HTML
está tan roto que el parser lanza una excepción. Con `TIMEOUT = 10` un
servidor que no contesta no deja el programa colgado para siempre.

**No es HTML → no parsear.** Un enlace puede llevar a un PDF o un ZIP. Se mira
la cabecera `Content-Type` de la respuesta y, si no contiene `html`, no se
buscan imágenes dentro.

**Profundidad → un parámetro.** `crawl(url, depth)` (líneas 119-159) recibe
la profundidad de la página: la inicial es 0, sus enlaces se visitan con
`depth + 1`, y cuando `depth` llega a `max_depth` ya no se siguen enlaces
(pero sí se descargan las imágenes de esa página). Así, `-l 2` visita las
profundidades 0, 1 y 2.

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

Cada trampa del paso 1, en la salida:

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

La primera versión de "recordar lo visitado" es un `set` de URLs: si ya está,
no se entra. Parece suficiente, pero en un recorrido en profundidad hay un
caso que falla: llegar a una página **primero por un camino largo**.

Sitio mínimo: `index` enlaza a `a` y a `b`; `a` enlaza a `b`; `b` enlaza a
`c`, que tiene una imagen. Con `-l 2`, `c` está a profundidad 2
(`index → b → c`), así que su imagen **debe** descargarse. Pero si se sigue
primero el enlace a `a`, se llega a `b` por `index → a → b`, a profundidad 2:
ahí ya no se siguen enlaces. Cuando después `index` intenta `b` por el camino
corto, con un `set` de URLs `b` ya estaría "visitada" y `c` no se vería nunca.

Por eso `visited_pages` es un diccionario URL → **menor profundidad** a la que
se ha visitado, y la condición de salida (línea 109) es "ya se visitó a la
misma profundidad o a una menor". Si aparece un camino más corto, la página se
vuelve a leer. Las imágenes no se duplican gracias a `seen_images`.

Para verlo, se monta el sitio en `/tmp/dfs` y se sirve en el puerto 8001.
Qué enlace se sigue primero depende del orden del `set`; con
`PYTHONHASHSEED` se fija ese orden y se fuerzan los dos casos (las semillas 0
y 1 dan estos órdenes con Python 3.11 y 3.12; en otra versión puede hacer
falta probar otras):

```sh
mkdir -p /tmp/dfs
printf '<a href="a.html">A</a> <a href="b.html">B</a>\n' > /tmp/dfs/index.html
printf '<a href="b.html">B</a>\n' > /tmp/dfs/a.html
printf '<a href="c.html">C</a>\n' > /tmp/dfs/b.html
printf '<img src="c.png">\n' > /tmp/dfs/c.html
cp test_site/images/logo.png /tmp/dfs/c.png
python3 -m http.server 8001 -d /tmp/dfs >/dev/null 2>&1 &
```

```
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

Con la semilla 0 se ve justo el caso problemático: `b.html` aparece primero a
profundidad 2 (sin seguir sus enlaces) y luego otra vez a profundidad 1, y es
esa segunda visita la que llega a `c.png`. Con la semilla 1 el camino corto va
primero; cuando `a` enlaza a `b` (profundidad 2), `b` ya estaba a 1 y no se
repite. En los dos casos, la misma imagen.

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

¿Recursivo o iterativo? Recursivo. Python corta a unas 1000 llamadas
anidadas, pero la profundidad la fija `-l` (5 por defecto), así que no hay
riesgo de desbordar la pila con valores razonables.

---

## 4. No machacar al servidor

### El problema

Hasta aquí el servidor era nuestro. Contra una web real, un crawler que lanza
peticiones sin parar, entra en zonas que el sitio pide no rastrear y guarda lo
que le llegue es agresivo. Tres medidas:

### `robots.txt`

Los sitios publican en `/robots.txt` qué rutas no quieren que rastreen los
bots. La librería estándar trae `urllib.robotparser.RobotFileParser` para
interpretarlo. `_load_robots` (líneas 91-105) lo descarga una vez al crear el
`Spider`, y `crawl` comprueba `self.robots.can_fetch(...)` antes de pedir cada
página.

¿Y si no hay `robots.txt`? El sitio de pruebas no tiene:

```
$ curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://localhost:8000/robots.txt
404 text/html;charset=utf-8
```

Sin reglas no hay nada que prohibir: es *fail-open*. Si la respuesta no es 200
o la red falla, `allow_all = True` y se rastrea todo (por eso los ejemplos
anteriores funcionan).

Para ver que las reglas se cumplen, un sitio con una zona prohibida
(`/private/`) y un único enlace hacia ella:

```sh
mkdir -p /tmp/robots/private
printf 'User-agent: *\nDisallow: /private/\n' > /tmp/robots/robots.txt
printf '<a href="private/secret.html">secret</a>\n' > /tmp/robots/index.html
printf '<img src="../logo.png">\n' > /tmp/robots/private/secret.html
cp test_site/images/logo.png /tmp/robots/logo.png
python3 -m http.server 8002 -d /tmp/robots >/dev/null 2>&1 &
```

```
$ ./spider -r -p /tmp/robots_out http://localhost:8002/
[depth 0] http://localhost:8002/
  ! skipped (robots.txt): http://localhost:8002/private/secret.html

Done: 0 image(s) saved in '/tmp/robots_out'.
$ kill $!
```

La página prohibida no se pide, y su imagen no se descarga.

### Pausa entre peticiones

`_throttle()` (líneas 107-109) duerme `REQUEST_DELAY = 0.2` segundos antes de
cada petición, de página o de imagen (*rate limiting* de cortesía). Se nota en
el tiempo total: el crawl completo del sitio de pruebas son 17 peticiones
(6 páginas, 10 imágenes y el 404), unos 3,4 s solo de pausas:

```
$ rm -rf /tmp/t
$ time ./spider -r -p /tmp/t http://localhost:8000/ >/dev/null 2>&1

real	0m4.372s
user	0m0.178s
sys	0m0.017s
```

(Los tiempos cambian de una máquina a otra.)

Dos detalles más en `__init__` (líneas 79-89): una `requests.Session`, que
reutiliza la conexión TCP entre peticiones al mismo servidor y aplica las
cabeceras a todas; y un `User-Agent` propio
(`Mozilla/5.0 (compatible; arachnida-spider/1.0)`), porque algunas webs
rechazan las peticiones sin él o con el de `python-requests`.

### Guardar solo lo que es una imagen

Que la URL acabe en `.jpg` no garantiza que lo sea: hay servidores que
responden con una página HTML de error en una URL `.jpg` (con código 200).
`download_image` mira el `Content-Type` y, si no empieza por `image/`, lo
descarta: `! not an image, skipped`.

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

`MAGIC_BYTES` guarda esas firmas y `is_image_content` comprueba con
`bytes.startswith`, que acepta una tupla igual que `str.endswith` en
`has_image_ext`. `download_image` lo mira después del `Content-Type` y antes
de abrir el archivo de destino, así que un falso no llega a escribirse:

```
$ rm -rf /tmp/fake
$ ./spider -p /tmp/fake http://localhost:8000/samples/fake.jpg
  ! not an image, skipped (content is not jpg/png/gif/bmp): http://localhost:8000/samples/fake.jpg

Done: 0 image(s) saved in '/tmp/fake'.
```

Basta con que el contenido sea **uno de los cinco formatos**, no
necesariamente el de la extensión: un PNG servido como `foto.jpg` sigue siendo
una imagen (y `scorpion` lo abre sin problema). El crawl completo del sitio
sigue guardando las 10 imágenes de siempre.

---

## 5. Entradas malas

### Opciones

`argparse` (en `parse_args`, líneas 199-222) da gratis `-h`, el mensaje de
uso, el error si falta la URL y el error si `-l` no es un número. El resto son
decisiones propias:

- **`-l` sin `-r`.** El enunciado escribe `-r -l [N]`: `-l` solo tiene sentido
  con recursión, así que es un error. Para detectarlo, `-l` tiene
  `default=None` en vez de 5: así se distingue "no se ha puesto `-l`" de "se ha
  puesto `-l 5`". El 5 se asigna después.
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

Lo que no es de red lo recoge `main` (líneas 225-234):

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

## 6. Conclusión: cómo queda el programa

```
main()
 └─ parse_args()            opciones y validaciones (sección 5)
 └─ Spider(...).run()
     ├─ _load_robots()      reglas de robots.txt, fail-open (sección 4)
     └─ crawl(url, 0)       visita una página (sección 3)
         ├─ LinkParser      imágenes y enlaces del HTML (sección 2)
         ├─ download_image()  cada imagen una vez, solo si es image/* y sus bytes lo confirman
         │    └─ unique_path()  nombre seguro y sin sobrescribir
         └─ crawl(link, depth + 1)   si queda profundidad y es del mismo dominio
```

Cada pieza responde a uno de los problemas de arriba:

| Problema | Pieza | Líneas |
|---|---|---|
| Imágenes en `src`, `srcset`, `data-*`, `<a href>` | `LinkParser.handle_starttag` | 42-61 |
| Extensión con *query string* o en mayúsculas | `has_image_ext` | 64-66 |
| `#fragmento` = misma página | `normalize` | 73-75 |
| Rutas relativas, redirecciones, `<base>` | `urljoin(resp.url, parser.base)` | 146 |
| Ciclos y camino corto encontrado tarde | `visited_pages` (URL → menor profundidad) | 120-123 |
| Zonas prohibidas, ritmo de peticiones | `_load_robots`, `_throttle` | 91-109 |
| 404, red caída, HTML roto, no-HTML | `try` + `RequestException`, `Content-Type` | 131-145 |
| Salir del sitio | `parsed.netloc == self.domain` | 155-159 |
| Profundidad | parámetro `depth`, `depth >= self.max_depth` | 153-154 |
| Misma imagen en varias páginas | `seen_images` | 162-164 |
| HTML de error servido como `.jpg` | `Content-Type` empieza por `image/` | 172-175 |
| Texto servido como `image/jpeg` | *magic bytes* (`is_image_content`, `MAGIC_BYTES`) | 176-179 |
| *Path traversal*, nombres repetidos | `unique_path` | 186-196 |
| `-l` sin `-r`, URL inválida | `parse_args` | 212-221 |
| Ctrl+C, carpeta sin permisos | `main` | 227-234 |

Las constantes del principio (líneas 17-30) son los valores que han ido
saliendo: `EXTENSIONS` (enunciado), `DEFAULT_DEPTH = 5` y
`DEFAULT_PATH = "./data/"` (enunciado), `TIMEOUT = 10`,
`REQUEST_DELAY = 0.2`, `HEADERS` (el `User-Agent`) y `MAGIC_BYTES` (las
firmas de los cinco formatos).

---

## 7. El sitio de pruebas: cada trampa tiene que poder fallar

`test_site/` no es una web cualquiera: cada elemento está puesto para que un
error concreto se note en el número o el nombre de los archivos descargados.
Si una trampa no puede hacer fallar la prueba, no prueba nada.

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

Lo que el sitio no cubre (el camino corto encontrado tarde, `robots.txt`) se
probó en las secciones 3 y 4 con los sitios mínimos de `/tmp`.

### Limpieza

```sh
rm -rf data /tmp/uno /tmp/c /tmp/t /tmp/fake /tmp/down /tmp/int \
       /tmp/dfs /tmp/dfs_out0 /tmp/dfs_out1 /tmp/robots /tmp/robots_out
deactivate
```

Y Ctrl+C en la terminal del servidor de pruebas.

---

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Usas wget o scrapy? | No. `requests` solo hace la petición HTTP; buscar imágenes, seguir enlaces, la profundidad y los duplicados es código propio. |
| ¿Cómo encuentras las imágenes? | Con `HTMLParser` de la librería estándar: `src`, `data-src`, `srcset` de `<img>`/`<source>` y enlaces que apuntan a imágenes. |
| ¿Por qué no expresiones regulares? | Los atributos pueden ir en cualquier orden, con o sin comillas, en varias líneas; un parser lo resuelve. |
| ¿Cómo controlas la profundidad? | Cada llamada a `crawl` recibe su `depth`: la inicial es 0, los enlaces se visitan con `depth + 1` y no se siguen cuando `depth >= max_depth`. Con `-l 2` se visitan 0, 1 y 2. |
| ¿Qué hace sin `-r`? | Profundidad 0: solo la página dada. `-l` sin `-r` es un error. |
| ¿Y si dos páginas se enlazan entre sí? | `visited_pages` lo impide: al volver, la profundidad es mayor que la apuntada y se sale. |
| ¿Por qué guardas la profundidad y no solo la URL? | En DFS se puede llegar a una página primero por un camino largo, justo en el límite. Si luego aparece uno más corto, hay que repasarla o faltarían imágenes dentro de `-l` (sección 3, paso 4). |
| ¿Por qué solo el mismo dominio? | Para no salir de la web objetivo y recorrer internet entero. Las imágenes sí pueden venir de otro dominio (CDN). |
| ¿Qué pasa con una URL relativa? | `urljoin` la convierte en absoluta usando la URL de la página tras redirecciones (`resp.url`) o `<base href>`. |
| ¿Y con un 404? | Se muestra el error en `stderr` y se sigue con lo demás. |
| ¿Dos imágenes con el mismo nombre? | `photo.jpg`, `photo_1.jpg`...: nunca se sobrescribe. |
| ¿Un nombre malicioso en la URL? | Se queda el último trozo de la ruta y se cambia por `_` todo lo que no sea alfanumérico, `.`, `_` o `-`. |
| ¿Imágenes generadas con JavaScript? | No se ven: el programa lee el HTML que manda el servidor, no ejecuta JS. Se cubre el caso habitual de `data-src`. |
| ¿Y las imágenes en CSS (`background-image`)? | No se buscan; el enunciado habla de imágenes de la web y lo estándar son las etiquetas `<img>`. |
| ¿Por qué `Session`? | Reutiliza la conexión y aplica el `User-Agent` a todas las peticiones. |
| ¿Recursivo o iterativo? | Recursivo (DFS). La profundidad la limita `-l`, lejos del límite de recursión de Python. |
| ¿Tu araña es agresiva? | No: lee el `robots.txt` del dominio y no rastrea lo que prohíbe, espera `REQUEST_DELAY` entre peticiones y solo guarda lo que el servidor declara como `image/*` y cuyos primeros bytes son de JPEG, PNG, GIF o BMP. |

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
