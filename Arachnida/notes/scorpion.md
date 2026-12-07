# scorpion: cómo funciona, bloque por bloque

Programa: [`scorpion`](../scorpion). Tiene dos modos:

- **Mostrar** (`./scorpion FILE...`): atributos del archivo, propiedades de la
  imagen, metadatos del formato y EXIF.
- **Anonimizar** (`./scorpion -a FILE...`): borra los metadatos del archivo
  sin volver a codificar la imagen.

## Visión general

```
main()                         lee las opciones (-a) y la lista de archivos
 └─ scorpion(path, anonymize)  para cada archivo: comprobaciones y modo
     ├─ modo mostrar
     │   ├─ file_info()        tamaño, fechas, permisos (sistema de archivos)
     │   ├─ image_info()       formato, tamaño, modo, metadatos del formato
     │   └─ exif_info()        EXIF y sus subsecciones (Exif, GPS, Interop)
     └─ modo -a
         └─ anonymize()        detecta el formato por sus primeros bytes
             └─ strip_jpeg / strip_png / strip_gif / strip_bmp
```

Dos ideas clave:
1. **Hay metadatos en dos sitios**: el sistema de archivos (fechas, permisos)
   y **dentro** del propio archivo (EXIF, comentarios, textos PNG...).
2. **Un archivo de imagen es una lista de bloques**. Anonimizar = recorrer
   esos bloques, copiar los que forman la imagen y no copiar los de metadatos.

---

## 1. Cabecera e imports (líneas 1-16)

| Import | Para qué |
|---|---|
| `argparse` | Opciones de la línea de comandos (`-a`, lista de archivos) |
| `os` | `os.stat` (fechas, tamaño, permisos), comprobar si existe un archivo |
| `shutil` | `copymode`: copiar los permisos del original al archivo nuevo |
| `struct` | Leer números binarios (longitudes de bloques) |
| `sys` | Código de salida |
| `tempfile` | Crear el archivo temporal al anonimizar |
| `datetime` | Pasar fechas de "segundos desde 1970" a texto |
| `PIL` (Pillow) | **Única librería externa**: abrir la imagen y leer su EXIF |

## 2. Constantes (líneas 18-25)

```python
EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".bmp")
```
Las mismas que spider: el enunciado pide que scorpion sea compatible al menos
con ellas.

```python
SUB_IFDS = {
    0x8769: ("Exif", ExifTags.TAGS),
    0x8825: ("GPS", ExifTags.GPSTAGS),
    0xA005: ("Interop", ExifTags.TAGS),
}
```
**Cómo está organizado el EXIF.** Es una estructura en forma de árbol:
- La tabla principal (**IFD0**) tiene datos básicos: fabricante (`Make`),
  modelo, fecha, software, autor (`Artist`), copyright...
- Algunas entradas de IFD0 no son datos, sino **punteros** a otras tablas:
  - `0x8769` → tabla **Exif**: datos de la foto (fecha original, exposición,
    ISO, apertura, objetivo...).
  - `0x8825` → tabla **GPS**: latitud, longitud, altitud. **La más sensible.**
  - `0xA005` → tabla **Interop** (compatibilidad, poco interesante).

Cada entrada es un **número** (tag). `ExifTags.TAGS` y `ExifTags.GPSTAGS` son
diccionarios de Pillow que traducen el número a un nombre legible
(`0x010F` → `Make`). El GPS usa su propia numeración, por eso tiene su propio
diccionario.

## 3. Funciones de formato (líneas 28-57)

**`fmt_time(ts)`**: el sistema guarda las fechas como segundos desde el
1/1/1970 (*timestamp*). Las convierte a `2026-12-06 10:08:13`.

**`fmt_value(value)`**: los valores EXIF pueden ser de muchos tipos:
- `bytes` → se intenta leer como texto UTF-8. Si no es texto legible
  (miniaturas, datos del fabricante), se muestra `<N bytes binary>` en lugar
  de llenar la pantalla de basura.
- `tuple` → por ejemplo, las coordenadas GPS: `(48.0, 51.0, 30.13)` son
  **grados, minutos y segundos**. Se formatea cada elemento (recursivamente).
- Cualquier otra cosa → `str()`.
- Si el resultado pasa de 120 caracteres se corta con `...` (XMP, por ejemplo,
  puede ser muy largo).

**`section()` y `row()`**: solo imprimen títulos y filas alineadas
(`{key:<28}` = alineado a la izquierda en 28 caracteres).

## 4. `file_info(path)`: metadatos del sistema de archivos (líneas 60-71)

`os.stat(path)` devuelve la información que guarda el **sistema de archivos**
(no está dentro de la imagen):

| Campo | Significado |
|---|---|
| `st_size` | Tamaño en bytes |
| `st_mtime` | Última modificación del contenido |
| `st_atime` | Último acceso (lectura) |
| `st_ctime` | Último cambio de los metadatos del archivo (ver abajo) |
| `st_mode & 0o777` | Permisos (`0o644` = rw-r--r--) |

**La fecha de creación**, que pide el enunciado, es delicada: en **Linux**
`st_ctime` **no** es la creación, es el último cambio de los metadatos del
archivo (permisos, nombre...). Por eso se muestra como `Metadata changed`,
para no mentir.

> **Pregunta típica:** "¿Por qué en Linux no sale `Created`?"
> Porque `os.stat` en Linux no da la fecha de creación de forma portable:
> `st_ctime` es el último cambio de los metadatos del inode. Prefiero
> mostrar el dato con su nombre real a etiquetarlo mal.
> Además, la fecha en que se hizo la **foto** está en el EXIF
> (`DateTimeOriginal`), que sí se muestra.

## 5. `image_info(img)`: propiedades y metadatos del formato (líneas 74-88)

- `img.format`: formato **real** detectado por el contenido (JPEG, PNG...),
  no por la extensión.
- `img.width`, `img.height`: dimensiones.
- `img.mode`: modo de color (`RGB`, `RGBA` con transparencia, `L` escala de
  grises, `P` paleta —típico de GIF—, `CMYK`).
- `n_frames`: número de fotogramas (GIF animado).

`img.info` es un diccionario con los **metadatos propios de cada formato**,
que no son EXIF:
- **PNG**: bloques de texto (`Author`, `Software`, `Comment`...), DPI.
- **JPEG**: comentario (`COM`), XMP, datos JFIF, DPI.
- **GIF**: versión, comentario, `loop` (repeticiones), `duration` (ms por
  fotograma).

Se excluye `exif` (se muestra aparte, decodificado) y el perfil ICC se resume
como `<N bytes>` porque es binario.

## 6. `exif_info(img)`: el EXIF (líneas 91-115)

```python
exif = img.getexif()
```
Pillow lee el bloque EXIF y lo convierte en un diccionario
`{número_de_tag: valor}`. Si está vacío: `No EXIF data found.` (lo normal en
GIF y BMP, que no tienen EXIF, o en una imagen ya anonimizada).

1. **Tabla principal** (105-108): recorre todas las entradas y traduce el
   número a nombre. Se saltan las que son punteros a subtablas (`SUB_IFDS`)
   porque su valor es solo una posición dentro del archivo, no un dato útil.
   Si un tag no está en el diccionario se muestra como `Unknown 0x....`.
2. **Subtablas** (110-121): para cada puntero presente, `exif.get_ifd(id)`
   lee esa tabla y se muestra en su propia sección (`EXIF - Exif`,
   `EXIF - GPS`). Va en `try` porque un EXIF corrupto no debe parar el
   programa.

> **Pregunta típica:** "¿Por qué el EXIF es peligroso?"
> Puede revelar **dónde** se hizo la foto (GPS, con precisión de metros),
> **cuándo**, **con qué dispositivo** (marca, modelo, a veces número de
> serie), el **autor** y el **software** usado. En la web de pruebas,
> `camera.jpg` lleva las coordenadas de la Torre Eiffel.

---

# Anonimización (`-a`)

## 7. Idea general (líneas 118-125)

No se usa Pillow para "abrir y volver a guardar" la imagen, porque:
- En **JPEG** volver a guardar = **recomprimir** = perder calidad.
- Pillow conserva algunos metadatos al guardar (los comentarios, por ejemplo).

En su lugar: se lee el archivo como **bytes**, se recorren sus bloques según
la especificación de cada formato y se construye un archivo nuevo **copiando
solo los bloques necesarios**. Los píxeles comprimidos se copian byte a byte:
la imagen queda **idéntica**.

`FormatError`: excepción propia para archivos corruptos o que no son lo que
dicen ser.

Todas las funciones `strip_*` devuelven lo mismo: `(bytes_limpios, lista_de_lo_borrado)`.

## 8. `strip_jpeg(data)` (líneas 128-193)

**Estructura de un JPEG:** una secuencia de **segmentos**:

```
FF D8                       SOI: inicio de imagen (siempre al principio)
FF <marcador> <longitud 2 bytes> <datos>     un segmento
FF <marcador> <longitud 2 bytes> <datos>     otro segmento
...
FF DA <longitud> <cabecera> <datos comprimidos de la imagen...>
FF D9                       EOI: fin de imagen
```
La longitud incluye sus propios 2 bytes. Se lee con
`struct.unpack(">H", ...)`: `>` = *big-endian* (el byte más significativo
primero), `H` = entero sin signo de 2 bytes.

**Qué marcador es cada cosa:**

| Marcador | Nombre | Contenido | ¿Se queda? |
|---|---|---|---|
| `E0` | APP0 | JFIF: solo la densidad de píxeles | Sí (otros APP0 no: pueden llevar miniatura) |
| `E1` | APP1 | **EXIF** (empieza por `Exif`) o **XMP** (empieza por `http://ns.adobe.com/xap`) | **No** |
| `E2` | APP2 | Perfil de color ICC | **No** |
| `E3`-`ED` | APP3-APP13 | Photoshop, IPTC (autor, copyright, palabras clave), datos de fabricantes | **No** |
| `EE` | APP14 | `Adobe`: indica cómo decodificar los colores en imágenes CMYK | Sí (sin él los colores saldrían mal) |
| `EF` | APP15 | Varios | **No** |
| `FE` | COM | Comentario de texto | **No** |
| `DB`, `C0`, `C4`... | DQT, SOF, DHT... | Tablas de cuantización, tamaño, tablas de Huffman: **necesarios para decodificar** | Sí |
| `DA` | SOS | Inicio de los datos de la imagen | Sí, y se copia **todo** lo que queda |

**El bucle, paso a paso:**
1. Comprueba que empieza por `FF D8`; si no, no es un JPEG.
2. En cada vuelta debe haber un `FF`; si no, el archivo está corrupto.
   Los `FF` repetidos son relleno permitido por el estándar y se saltan.
3. `D9` (fin) → se escribe y se termina.
4. `D0`-`D7` y `01` son marcadores **sin longitud**: se copian tal cual.
5. Se lee la longitud y se separa el segmento. Si el segmento no cabe en lo que
   queda de archivo, está truncado: error, y el original no se toca.
6. **`DA` (SOS)**: lo que viene después son los datos comprimidos, que pueden
   contener bytes `FF` que **no** son marcadores. Por eso no se intenta seguir
   parseando: se copia todo hasta el final.
7. Se decide `keep` según la tabla anterior. Si se queda, se copia; si no, se
   apunta en `removed` con un nombre legible (`APP1 Exif`, `APP1 XMP`,
   `APP2 ICC_PROFILE`, `COM (comment)`) y su tamaño.

## 9. `strip_png(data)` (líneas 196-229)

**Estructura de un PNG:** una firma fija y luego **chunks**:

```
89 50 4E 47 0D 0A 1A 0A            firma (los bytes de "\x89PNG\r\n\x1a\n")
<longitud 4 bytes> <tipo 4 letras> <datos> <CRC 4 bytes>    un chunk
...
... IEND                           último chunk
```
Por eso el final de un chunk es `i + 4 (longitud) + 4 (tipo) + datos + 4 (CRC)`
= `i + 12 + length`. `">I"` = entero sin signo de 4 bytes, big-endian.

**El truco de las mayúsculas**: la especificación de PNG define que si la
**primera letra** del tipo es **mayúscula**, el chunk es **crítico** (sin él la
imagen no se puede mostrar): `IHDR` (tamaño y tipo), `PLTE` (paleta), `IDAT`
(píxeles), `IEND` (fin). Esos se copian siempre.

Si es **minúscula**, es **auxiliar** (opcional). Se queda solo si está en
`PNG_SAFE_CHUNKS`, que son los que afectan a cómo se ve la imagen:

| Chunk | Para qué | ¿Se queda? |
|---|---|---|
| `tRNS` | Transparencia | Sí |
| `gAMA`, `cHRM`, `sRGB`, `sBIT` | Corrección de color | Sí |
| `bKGD` | Color de fondo | Sí |
| `acTL`, `fcTL`, `fdAT` | Animación (APNG) | Sí |
| `tEXt`, `zTXt`, `iTXt` | **Texto**: autor, software, comentarios, descripción | **No** |
| `eXIf` | **EXIF** dentro del PNG | **No** |
| `tIME` | Fecha de última modificación | **No** |
| `iCCP` | Perfil de color | **No** |
| `pHYs` | DPI | **No** |
| cualquier otro | Desconocido | **No** |

Se usa una **lista blanca** (se queda solo lo que se conoce como seguro) en
lugar de una lista negra: un chunk de metadatos nuevo o raro se borra igual.

## 10. `strip_gif(data)` (líneas 232-288)

**Estructura de un GIF:**
```
GIF89a                     cabecera (6 bytes)
<pantalla lógica 7 bytes>  ancho, alto, flags...
[tabla de colores global]  opcional
bloques...                 extensiones (21) e imágenes (2C)
3B                         fin
```

- **Tamaño de la tabla de colores**: si el bit `0x80` de los flags está
  activo, hay tabla; su tamaño es `3 × 2^(N+1)` bytes, donde `N` son los 3
  bits bajos (`flags & 0x07`). 3 porque cada color son 3 bytes (R, G, B).
- **Sub-bloques** (`gif_skip_subblocks`): los datos en GIF se guardan en
  trozos `<tamaño 1 byte> <datos>`, terminados por un trozo de tamaño 0. Esta
  función salta hasta el final de esa cadena.

Qué se hace con cada bloque:

| Byte | Bloque | ¿Se queda? |
|---|---|---|
| `2C` | Imagen (descriptor + tabla local + datos LZW) | Sí |
| `21 F9` | Control gráfico: duración del fotograma, transparencia | Sí |
| `21 01` | Texto plano (se dibuja en la imagen) | Sí |
| `21 FE` | **Comentario** | **No** |
| `21 FF` + `NETSCAPE2.0` / `ANIMEXTS1.0` | Número de repeticiones de la animación | Sí |
| `21 FF` + otro | **Extensión de aplicación** (XMP, datos de programas) | **No** |
| `3B` | Fin | Sí |

## 11. `strip_bmp(data)` (líneas 291-303)

BMP **no tiene** EXIF ni campos de texto. Lo único extra que puede llevar es un
perfil de color ICC (en la versión 5 de su cabecera). Aquí sí se usa Pillow
para volver a guardar la imagen: BMP **no tiene compresión**, así que volver a
guardarla no pierde calidad, y Pillow escribe una cabecera simple sin perfil.

`BytesIO` es un "archivo en memoria": permite abrir y guardar con Pillow sin
tocar el disco.

## 12. `STRIPPERS` y `anonymize(path)` (líneas 306-346)

```python
STRIPPERS = {
    b"\xFF\xD8": strip_jpeg,
    b"\x89P": strip_png,
    b"GI": strip_gif,
    b"BM": strip_bmp,
}
```
Cada formato empieza siempre por los mismos bytes (**magic number**). Con los
2 primeros bytes del archivo se elige qué función usar. Así se detecta el
formato **real**, aunque el archivo tenga la extensión equivocada.

`anonymize`:
1. Lee el archivo entero en binario.
2. Elige la función por el *magic number* (si no coincide ninguno →
   `unknown image format`). Si el archivo se acaba a mitad de un bloque
   (`IndexError`), el error es `truncated image`.
3. Si no se ha borrado nada, **no toca el archivo** (no cambia ni la fecha de
   modificación).
4. **Escritura segura**:
   - Escribe el resultado en un **archivo temporal** en la misma carpeta.
   - Le copia los permisos del original (`copymode`).
   - `os.replace(tmp, path)`: sustituye el original **de una sola vez**
     (operación atómica). Si algo falla a mitad, el original sigue intacto y se
     borra el temporal. Nunca queda un archivo a medio escribir.
5. Muestra lo borrado y el tamaño antes → después.

> **Pregunta típica:** "¿Cómo sabes que la imagen no cambia?"
> Porque no se recomprime: los bloques con los píxeles (`SOS` en JPEG, `IDAT`
> en PNG, los datos LZW en GIF) se copian byte a byte. Se puede comprobar
> abriendo la imagen antes y después: se ve igual. En las pruebas comparé los
> píxeles y son idénticos.

> **Pregunta típica:** "¿Qué no puedes borrar?"
> Las fechas del sistema de archivos (creación, modificación) no están dentro
> de la imagen. Y si la foto estaba girada mediante la etiqueta EXIF
> `Orientation`, al borrar el EXIF puede verse de lado.

## 13. `scorpion(path, anonymize_file)` (líneas 349-371)

Para cada archivo:
1. Imprime una cabecera con el nombre.
2. **¿Existe?** → si no, `file not found`.
3. **¿Extensión soportada?** → si no, `unsupported extension`.
4. Según el modo, anonimiza o muestra los tres bloques de información.
5. Cualquier error (archivo que no es una imagen, corrupto, sin permisos) se
   captura y se muestra **debajo de su cabecera**.

Devuelve `True` o `False` para saber al final si algo ha fallado.

`with Image.open(path) as img:` cierra el archivo automáticamente al terminar,
aunque haya un error.

## 14. `main()` (líneas 374-389)

- `-a` / `--anonymize`: booleano.
- `files` con `nargs="+"`: **uno o más** archivos. Sin ninguno, `argparse`
  muestra el uso y un error.
- Procesa **todos** los archivos aunque alguno falle:
  `ok = scorpion(...) and ok` (el orden importa: si fuera `ok and scorpion(...)`,
  tras el primer fallo Python dejaría de llamar a `scorpion`).
- Código de salida **0** si todo fue bien, **1** si falló algún archivo.

---

## Preguntas que te pueden hacer

| Pregunta | Respuesta corta |
|---|---|
| ¿Qué son los metadatos? | Datos sobre los datos: información que describe el archivo (quién, cuándo, dónde, con qué). |
| ¿Qué es EXIF? | Un estándar para guardar metadatos dentro de JPEG (y otros): cámara, fecha, exposición, GPS... |
| ¿Por qué GIF y BMP no muestran EXIF? | Sus formatos no tienen sitio para EXIF. GIF puede llevar comentarios, que sí se muestran. |
| ¿Usas una librería para leer el EXIF? | Pillow para leer el archivo y las tablas EXIF; la organización, el formato de salida y toda la anonimización son propios. |
| ¿Cómo detectas una imagen falsa? | Pillow (al mostrar) o el *magic number* (al anonimizar) comprueban el contenido real, no la extensión. |
| ¿Qué es un *magic number*? | Los bytes fijos con los que empieza cada formato: `FF D8` JPEG, `89 PNG` PNG, `GIF8` GIF, `BM` BMP. |
| ¿Por qué no volver a guardar la imagen con Pillow? | En JPEG perdería calidad al recomprimir, y Pillow conserva algunos metadatos. |
| ¿Lista blanca o negra? | Blanca: solo se conserva lo necesario para ver la imagen. Lo desconocido se borra. |
| ¿Por qué un archivo temporal? | Para que el original nunca quede a medio escribir si algo falla. |
| ¿Dónde está la fecha de creación? | En el sistema de archivos (`os.stat`), y la de la foto en el EXIF (`DateTimeOriginal`). En Linux `st_ctime` no es la creación. |

---

## Para qué sirve en el mundo real

**Caso de uso.** Los metadatos (EXIF con GPS y modelo de cámara, autor,
software, fechas, rutas...) filtran información sensible sin que te des cuenta.
**Leerlos** es forense / OSINT; **borrarlos** es higiene de privacidad antes de
publicar un archivo.

**Quién la usa.** Investigadores forenses, analistas OSINT, periodistas y, en
realidad, cualquiera que publique fotos o documentos.

**Casos reales.** La geolocalización de fotos filtradas a partir del GPS del
EXIF (el caso de John McAfee, localizado por una foto); fugas de rutas internas
y nombres de usuario en PDFs y documentos de Office.

**Dónde SÍ y dónde NO.** Sí: limpiar tus propios archivos antes de subirlos, o
analizar material en una investigación autorizada. No: usar los metadatos de
fotos ajenas para rastrear o perfilar a personas.

**Por qué importa aprenderlo.** Ves el doble filo: qué revelan tus ficheros a
cualquiera que sepa mirar, y cómo auditarlo y neutralizarlo.
