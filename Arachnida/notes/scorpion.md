# scorpion: de una foto a sus metadatos (y cómo borrarlos)

Esta guía no parte del código terminado. Sigue el camino que se recorre
delante de una imagen: dónde pueden estar sus metadatos, qué se prueba para
leerlos, qué falla en el primer intento y qué decisión sale de cada problema.
La estructura final del programa aparece **al final**, como conclusión.

Programa: [`scorpion`](../scorpion). Dos modos:

- **Mostrar** (`./scorpion FILE...`): atributos del archivo, propiedades de la
  imagen, metadatos del formato y EXIF.
- **Anonimizar** (`./scorpion -a FILE...`, el bonus): borra los metadatos del
  archivo sin volver a codificar la imagen.

**Dónde se lanzan los comandos.** Desde la raíz de `Arachnida/`, en Linux (o
WSL), con el entorno virtual activado (`source .venv/bin/activate`, ver el
README). Las imágenes de prueba están en `test_site/` y `make_images.py` las
genera con metadatos conocidos. Para no estropearlas, todo lo que modifica
archivos (`chmod`, `-a`) se hace sobre **copias** en `/tmp/sc/`:

```sh
mkdir -p /tmp/sc
cp test_site/images/*.{jpg,png,gif,bmp} /tmp/sc/
```

(Si aun así se anonimiza algo de `test_site/`, `python3
test_site/make_images.py` lo restaura.)

Todas las salidas son reales (Pillow 13.0.0, Python 3.12). Lo que cambia de
una máquina a otra: las **fechas** de `stat` y de la sección `File`, la ruta
absoluta (`Path`) y los **permisos** (en `/mnt/c` de WSL todo sale `0o777`; en
un clon en Linux nativo, `0o644`).

---

## 0. Qué pide el enunciado

> The second scorpion program receive image files as parameters and must be
> able to parse them for EXIF and other metadata, displaying them on the
> screen. [...] at least compatible with the same extensions that spider
> handles. It display basic attributes such as the creation date, as well as
> EXIF data. The output format is up to you.

- Varios archivos: `./scorpion FILE1 [FILE2 ...]`.
- Extensiones: las de spider, `.jpg/.jpeg`, `.png`, `.gif`, `.bmp`.
- Mostrar "atributos básicos como la fecha de creación" **y** el EXIF.
- **Bonus**: una opción para modificar/borrar los metadatos (aquí `-a`).
- Se pueden usar librerías para manejar archivos, pero la lógica es propia.

---

# Parte 1: leer los metadatos

## Paso 1: ¿dónde están? Mirar los bytes

Antes de usar ninguna librería, la pregunta es si la información está
realmente **dentro** del archivo. `grep -a` busca texto aunque el archivo sea
binario:

```
$ grep -a -o -E "Canon EOS R6|Jane Doe|Holiday trip[a-z -]*" test_site/images/camera.jpg
Jane Doe
Canon EOS R6
Jane Doe
Jane Doe
Holiday trip - do not share
```

El modelo de cámara, el autor (tres veces: en sitios distintos del archivo) y
un comentario están escritos en la imagen, a la vista de cualquiera.

Pero no todo está dentro. `stat` muestra otra información que no aparece en
los bytes:

```
$ stat test_site/images/camera.jpg
  File: test_site/images/camera.jpg
  Size: 40144     	Blocks: 80         IO Block: 512    regular file
Device: 0,69	Inode: 8162774324888937  Links: 1
Access: (0777/-rwxrwxrwx)  Uid: ( 1000/ddel-bla)   Gid: ( 1000/ddel-bla)
Access: 2026-12-12 13:43:51.556468800 +0100
Modify: 2026-12-08 16:44:26.238050400 +0100
Change: 2026-12-08 16:44:26.238050400 +0100
 Birth: -
```

Primera conclusión: **hay metadatos en dos sitios**.
1. El **sistema de archivos**: tamaño, fechas, permisos. No viajan con la
   imagen si se sube a una web.
2. **Dentro** del archivo: EXIF, comentarios, textos PNG, XMP... Estos sí
   viajan, y son los peligrosos.

scorpion tiene que mostrar los dos. Cada uno se lee de forma distinta.

## Paso 2: los del sistema de archivos y la "fecha de creación"

En Python, `os.stat(path)` da lo mismo que `stat`:

| Campo | Significado |
|---|---|
| `st_size` | Tamaño en bytes |
| `st_mtime` | Última modificación del contenido |
| `st_atime` | Último acceso (lectura) |
| `st_ctime` | ¿Creación? (ver abajo) |
| `st_mode & 0o777` | Permisos (`0o644` = rw-r--r--) |

El enunciado pide la **fecha de creación**. En el `stat` de arriba, `Birth`
sale vacío (en `/mnt/c` de WSL no está disponible). En un sistema de archivos
Linux nativo (`/tmp`) sí aparece:

```
$ stat /tmp/sc/camera.jpg
  File: /tmp/sc/camera.jpg
  Size: 40144     	Blocks: 80         IO Block: 4096   regular file
Device: 8,48	Inode: 490934      Links: 1
Access: (0755/-rwxr-xr-x)  Uid: ( 1000/ddel-bla)   Gid: ( 1000/ddel-bla)
Access: 2026-12-12 13:45:04.763574117 +0100
Modify: 2026-12-12 13:45:04.767680621 +0100
Change: 2026-12-12 13:45:04.767680621 +0100
 Birth: 2026-12-12 13:45:04.763574117 +0100
```

¿Lo da también Python?

```
$ python3 -c "import os; print(hasattr(os.stat('/tmp/sc/camera.jpg'), 'st_birthtime'))"
False
```

No: en Linux `os.stat` no tiene `st_birthtime`. Queda `st_ctime`, y en muchos
sitios se lee como *creation time*. Hipótesis: en Linux la `c` es de
*change*, no de *creation*. Se comprueba cambiando solo los permisos, sin
tocar el contenido:

```
$ stat -c '%y | %z' /tmp/sc/camera.jpg
2026-12-12 13:45:04.767680621 +0100 | 2026-12-12 13:45:04.767680621 +0100
$ chmod 600 /tmp/sc/camera.jpg
$ stat -c '%y | %z' /tmp/sc/camera.jpg
2026-12-12 13:45:04.767680621 +0100 | 2026-12-12 13:45:05.773754618 +0100
```

`%y` (modificación) no se mueve; `%z` (`st_ctime`) sí. Confirmado:
`st_ctime` es el **último cambio de los metadatos del archivo** (permisos,
nombre, dueño...). Llamarlo "Created" sería mentir.

**Decisión** (`file_info`): mostrar `st_ctime` con su nombre real,
`Metadata changed`, junto a `Modified`, `Accessed`, tamaño y permisos. La
fecha en que se hizo la **foto** sí existe, pero dentro del archivo: es el
`DateTimeOriginal` del EXIF (Paso 3).

> **Pregunta típica:** "¿Por qué en Linux no sale `Created`?"
> Porque `os.stat` en Linux no da la fecha de creación de forma portable, y
> `st_ctime` es el último cambio de los metadatos del inode (lo he comprobado
> con un `chmod`). Prefiero mostrar el dato con su nombre real a etiquetarlo
> mal. La fecha de la foto está en el EXIF (`DateTimeOriginal`).

## Paso 3: el EXIF con Pillow, primer intento

Para lo que hay dentro se usa Pillow (la única librería externa). Su método
para el EXIF es `getexif()`:

```
$ python3 -c "
from PIL import Image
img = Image.open('test_site/images/camera.jpg')
print(dict(img.getexif()))
"
{34853: 382, 34665: 210, 271: 'Canon', 272: 'Canon EOS R6', 305: 'Adobe Lightroom 7.2', 274: 1, 306: '2026:07:14 18:32:05', 33432: '(c) 2026 Jane Doe', 315: 'Jane Doe'}
```

Dos problemas:

1. **Las claves son números** (*tags*), no nombres. Pillow trae los
   diccionarios para traducirlos: `ExifTags.TAGS` y, para el GPS, que tiene su
   propia numeración, `ExifTags.GPSTAGS`:

   ```
   $ python3 -c "from PIL import ExifTags; print(ExifTags.TAGS[271], ExifTags.TAGS[315], ExifTags.GPSTAGS[2])"
   Make Artist GPSLatitude
   ```

2. **Falta el GPS** (y la exposición, el objetivo, `DateTimeOriginal`...). En
   su lugar hay dos entradas raras: `34853: 382` y `34665: 210`. Su valor no
   parece un dato, parece una **posición** dentro del archivo.

Hipótesis: el EXIF es un **árbol**, y esas entradas son punteros a otras
tablas. En hexadecimal:

```
$ python3 -c "print(hex(34853), hex(34665))"
0x8825 0x8769
```

`0x8825` es `GPSInfo` y `0x8769` es `ExifOffset` en la especificación EXIF.
Pillow lee la subtabla con `get_ifd(id)`:

```
$ python3 -c "
from PIL import Image
exif = Image.open('test_site/images/camera.jpg').getexif()
print(dict(exif.get_ifd(0x8825)))
"
{1: 'N', 2: (48.0, 51.0, 30.13), 3: 'E', 4: (2.0, 17.0, 40.13), 6: 35.0}
```

Confirmado. Ahí está la latitud y longitud de la Torre Eiffel (grados,
minutos, segundos). La organización del EXIF es:

- La tabla principal (**IFD0**): fabricante (`Make`), modelo, fecha, software,
  autor (`Artist`), copyright...
- Punteros desde IFD0 a otras tablas:
  - `0x8769` → tabla **Exif**: fecha original, exposición, ISO, apertura,
    objetivo...
  - `0x8825` → tabla **GPS**: latitud, longitud, altitud. **La más sensible.**
  - `0xA005` → tabla **Interop** (compatibilidad, poco interesante).

**Decisión** (`exif_info` y la constante `SUB_IFDS`):

```python
SUB_IFDS = {
    0x8769: ("Exif", ExifTags.TAGS),
    0x8825: ("GPS", ExifTags.GPSTAGS),
    0xA005: ("Interop", ExifTags.TAGS),
}
```

- Recorrer IFD0 traduciendo cada número a nombre (`Unknown 0x....` si no está
  en el diccionario) y **saltar los punteros**, porque su valor (`382`) no
  dice nada.
- Para cada puntero presente, `get_ifd(id)` y mostrar la subtabla en su propia
  sección (`EXIF - Exif`, `EXIF - GPS`) con su diccionario de nombres. Va en
  `try`: un EXIF corrupto no debe parar el programa.
- Si no hay EXIF: `No EXIF data found.`

## Paso 4: no todo es EXIF

En el Paso 1 salía un comentario `Holiday trip...` que no está en el EXIF.
Pillow guarda en `img.info` los metadatos **propios de cada formato**:

```
$ python3 -c "
from PIL import Image
print(list(Image.open('test_site/images/camera.jpg').info))
print(list(Image.open('test_site/images/logo.png').info))
print(list(Image.open('test_site/images/banner.gif').info))
"
['xmp', 'jfif', 'jfif_version', 'jfif_unit', 'jfif_density', 'exif', 'comment', 'icc_profile', 'dpi']
['Author', 'Software', 'Description', 'Comment', 'dpi', 'exif']
['version', 'background', 'loop', 'comment', 'duration', 'extension']
```

- **JPEG**: comentario, XMP (otro formato de metadatos, en XML), JFIF, DPI y
  un perfil de color ICC.
- **PNG**: bloques de texto libres (`Author`, `Software`, `Comment`...).
- **GIF**: versión, comentario, `loop` (repeticiones), `duration` (ms por
  fotograma). GIF y BMP **no tienen sitio para EXIF**.

Así que mostrar solo el EXIF dejaría fuera al autor de `logo.png`. **Decisión**
(`image_info`): además del formato real, dimensiones, modo de color y número
de fotogramas, recorrer `img.info` en una sección `Format metadata`. Dos
excepciones: `exif` (ya se muestra decodificado) e `icc_profile` (binario: se
resume como `<N bytes>`).

Los valores son de tipos muy distintos, de ahí `fmt_value`:
- `bytes` → se intenta leer como UTF-8; si no es texto imprimible
  (miniaturas, datos del fabricante), `<N bytes binary>` en vez de basura.
- `tuple` → como el GPS `(48.0, 51.0, 30.13)`: se formatea cada elemento.
- Más de 120 caracteres → se corta con `...` (el XMP es un XML largo).

Con todo junto (las fechas de `File` y la ruta varían):

```
$ ./scorpion test_site/images/camera.jpg
======================================================================
  test_site/images/camera.jpg
======================================================================

  -- File --
  Name                         camera.jpg
  Path                         /mnt/c/Users/David/CyberSeguridad/Arachnida/test_site/images/camera.jpg
  Size                         40144 bytes
  Metadata changed             2026-12-08 16:44:26
  Modified                     2026-12-08 16:44:26
  Accessed                     2026-12-12 13:43:51
  Permissions                  0o777

  -- Image --
  Format                       JPEG (JPEG (ISO 10918))
  Dimensions                   480 x 320 px
  Color mode                   RGB

  -- Format metadata --
  xmp                          <x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF><rdf:Description xmlns:dc='http://purl.org/dc/elements/1.1/' dc:creator='Ja...
  jfif                         257
  jfif_version                 (1, 1)
  jfif_unit                    0
  jfif_density                 (1, 1)
  comment                      Holiday trip - do not share
  dpi                          (72, 72)
  icc_profile                  <588 bytes>

  -- EXIF --
  Make                         Canon
  Model                        Canon EOS R6
  Software                     Adobe Lightroom 7.2
  Orientation                  1
  DateTime                     2026:07:14 18:32:05
  Copyright                    (c) 2026 Jane Doe
  Artist                       Jane Doe

  -- EXIF - Exif --
  DateTimeOriginal             2026:07:14 18:32:05
  DateTimeDigitized            2026:07:14 18:32:05
  FocalLength                  35.0
  LensModel                    Canon 35mm f/1.4
  ISOSpeedRatings              200
  ExposureTime                 0.004
  FNumber                      2.8

  -- EXIF - GPS --
  GPSLatitudeRef               N
  GPSLatitude                  (48.0, 51.0, 30.13)
  GPSLongitudeRef              E
  GPSLongitude                 (2.0, 17.0, 40.13)
  GPSAltitude                  35.0

```

Con varios archivos de formatos distintos (solo las partes que cambian):

```
$ ./scorpion test_site/images/logo.png test_site/images/banner.gif test_site/images/level1.bmp
...
  -- Format metadata --
  Author                       John Smith
  Software                     GIMP 2.10
  Description                  Company logo - internal draft
  Comment                      Secret project codename: ARACHNE
  dpi                          (299.9994, 299.9994)
...
  -- EXIF - GPS --
  GPSLatitudeRef               N
  GPSLatitude                  (40.0, 25.0, 0.41)
  GPSLongitudeRef              W
  GPSLongitude                 (3.0, 42.0, 13.64)
  GPSAltitude                  35.0
...
  -- Image --
  Format                       GIF (Compuserve GIF)
  Dimensions                   360 x 240 px
  Color mode                   P
  Frames                       3

  -- Format metadata --
  version                      GIF89a
  background                   0
  loop                         0
  duration                     600
  extension                    (NETSCAPE2.0, 219)
  comment                      Made by Jane Doe for the marketing team

  -- EXIF --
  No EXIF data found.
...
  -- Image --
  Format                       BMP (Windows Bitmap)
  Dimensions                   480 x 320 px
  Color mode                   RGB

  -- Format metadata --
  dpi                          (96.01194815354799, 96.01194815354799)
  compression                  0

  -- EXIF --
  No EXIF data found.
```

`Format` sale del **contenido**, no de la extensión. `Color mode`: `RGB`,
`RGBA` (transparencia), `L` (grises), `P` (paleta, típico de GIF), `CMYK`.

## Paso 5: archivos que no son lo que dicen

Un programa que recibe rutas del usuario va a recibir cosas raras. Las
muestras de `test_site/samples/` cubren los casos:

```
$ ./scorpion test_site/samples/fake.jpg test_site/samples/notes.txt nothing_here.png; echo "exit=$?"
======================================================================
  test_site/samples/fake.jpg
======================================================================
  Error: cannot process image: cannot identify image file 'test_site/samples/fake.jpg'

======================================================================
  test_site/samples/notes.txt
======================================================================
  Error: unsupported extension (supported: .jpg, .jpeg, .png, .gif, .bmp).

======================================================================
  nothing_here.png
======================================================================
  Error: file not found.

exit=1
$ ./scorpion; echo "exit=$?"
usage: scorpion [-h] [-a] FILE [FILE ...]
scorpion: error: the following arguments are required: FILE
exit=2
```

Y una imagen válida sin metadatos no es un error:

```
$ ./scorpion test_site/samples/clean.png
...
  -- EXIF --
  No EXIF data found.

```

De aquí salen las decisiones de `scorpion(path, ...)` y `main()`:
- Por cada archivo: cabecera con el nombre, **¿existe?**, **¿extensión
  soportada?** y luego el modo. Cualquier error (`UnidentifiedImageError`
  como en `fake.jpg`, `FormatError`, `OSError`) se captura y sale **debajo de
  su cabecera**, sin parar el resto.
- `fake.jpg` es texto con extensión `.jpg`: Pillow mira el contenido y lo
  rechaza. La extensión solo filtra; el formato lo decide el contenido.
- `files` con `nargs="+"`: uno o más archivos; sin ninguno, `argparse` muestra
  el uso y sale con **2**.
- Se procesan **todos** aunque alguno falle: `ok = scorpion(...) and ok`. El
  orden importa: con `ok and scorpion(...)`, tras el primer fallo Python ya no
  llamaría a `scorpion` (cortocircuito).
- Salida **0** si todo fue bien, **1** si falló algún archivo.

---

# Parte 2: anonimizar (`-a`, el bonus)

## Paso 6: primer intento, abrir y volver a guardar con Pillow

La idea obvia: abrir la imagen con Pillow y guardarla sin pasarle los
metadatos. Se prueba:

```
$ python3 -c "
from PIL import Image
img = Image.open('/tmp/sc/camera.jpg')
img.save('/tmp/sc/resaved.jpg')
new = Image.open('/tmp/sc/resaved.jpg')
print(list(new.info), len(new.getexif()))
print(img.tobytes() == new.tobytes())
"
['jfif', 'jfif_version', 'jfif_unit', 'jfif_density', 'comment'] 0
False
$ ls -l /tmp/sc/camera.jpg /tmp/sc/resaved.jpg
-rw------- 1 ddel-bla ddel-bla 40144 Dec 12 13:52 /tmp/sc/camera.jpg
-rw-r--r-- 1 ddel-bla ddel-bla 21372 Dec 12 13:52 /tmp/sc/resaved.jpg
$ grep -a -c "Holiday" /tmp/sc/resaved.jpg
1
$ rm /tmp/sc/resaved.jpg
```

(`camera.jpg` sale `-rw-------` por el `chmod 600` del Paso 2.) Dos fallos:
1. **Se cuela un metadato**: el EXIF desaparece, pero el comentario `Holiday
   trip...` sigue ahí (Pillow lo vuelve a escribir).
2. **La imagen cambia**: los píxeles ya no son iguales y el archivo pesa la
   mitad. Guardar un JPEG es **recomprimirlo** (con calidad 75 por defecto):
   se pierde calidad cada vez.

Conclusión: no hay que re-codificar. Hay que entender **cómo está hecho el
archivo**, copiar tal cual los trozos que forman la imagen y no copiar los
de metadatos. Eso obliga a mirar cada formato por dentro.

## Paso 7: cómo está hecho un JPEG

Los primeros bytes:

```
$ xxd -l 48 test_site/images/camera.jpg
00000000: ffd8 ffe1 00d6 6874 7470 3a2f 2f6e 732e  ......http://ns.
00000010: 6164 6f62 652e 636f 6d2f 7861 702f 312e  adobe.com/xap/1.
00000020: 302f 003c 783a 786d 706d 6574 6120 786d  0/.<x:xmpmeta xm
```

`FF D8` (inicio de imagen), y enseguida `FF E1 00 D6` seguido del texto del
XMP. Según la especificación, un JPEG es una secuencia de **segmentos**
`FF <marcador> <longitud 2 bytes> <datos>`, donde la longitud (`00D6` = 214)
incluye sus propios 2 bytes. Para comprobarlo, un recorrido mínimo que salta de
segmento en segmento usando esa longitud (`>H` = entero de 2 bytes sin signo,
*big-endian*):

```sh
cat > /tmp/jpeg_segments.py <<'EOF'
import struct, sys
data = open(sys.argv[1], "rb").read()
i = 2                                   # salta FF D8
while data[i + 1] != 0xDA:              # hasta SOS
    marker = data[i + 1]
    length = struct.unpack(">H", data[i + 2:i + 4])[0]
    print(f"{i:6}  FF {marker:02X}  {length:5}  {data[i + 4:i + 16]}")
    i += 2 + length
print(f"{i:6}  FF DA  ...    datos comprimidos hasta el final ({len(data) - i} bytes)")
EOF
```

```
$ python3 /tmp/jpeg_segments.py test_site/images/camera.jpg
     2  FF E1    214  b'http://ns.ad'
   218  FF E0     16  b'JFIF\x00\x01\x01\x00\x00\x01\x00\x01'
   236  FF E1    512  b'Exif\x00\x00MM\x00*\x00\x00'
   750  FF E2    604  b'ICC_PROFILE\x00'
  1356  FF FE     29  b'Holiday trip'
  1387  FF DB     67  b'\x00\x03\x02\x02\x03\x02\x02\x03\x03\x03\x03\x04'
  1456  FF DB     67  b'\x01\x03\x04\x04\x05\x04\x05\t\x05\x05\t\x14'
  1525  FF C0     17  b'\x08\x01@\x01\xe0\x03\x01"\x00\x02\x11\x01'
  1544  FF C4     31  b'\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00'
  1577  FF C4    181  b'\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04'
  1760  FF C4     31  b'\x01\x00\x03\x01\x01\x01\x01\x01\x01\x01\x01\x01'
  1793  FF C4    181  b'\x11\x00\x02\x01\x02\x04\x04\x03\x04\x07\x05\x04'
  1976  FF DA  ...    datos comprimidos hasta el final (38168 bytes)
```

La hipótesis se confirma: el archivo encadena exactamente así, y los
metadatos del Paso 4 tienen cada uno su segmento: XMP (`E1` con
`http://ns.adobe.com/xap`), EXIF (`E1` con `Exif`), ICC (`E2`) y el
comentario (`FE`). Después vienen los segmentos que **describen la imagen**:
tablas de cuantización (`DB`), tamaño (`C0`), tablas de Huffman (`C4`), y por
último `DA` (SOS) con los píxeles comprimidos.

Por qué el recorrido se para en `DA`: los datos comprimidos pueden contener
bytes `FF` que **no** son marcadores, así que a partir de SOS ya no se puede
seguir parseando segmentos. Se copia todo hasta el final.

Con eso, qué se queda y qué no:

| Marcador | Nombre | Contenido | ¿Se queda? |
|---|---|---|---|
| `E0` | APP0 | JFIF: densidad de píxeles | Sí (otros APP0, como JFXX, no: pueden llevar miniatura) |
| `E1` | APP1 | **EXIF** (empieza por `Exif`) o **XMP** (`http://ns.adobe.com/xap`) | **No** |
| `E2` | APP2 | Perfil de color ICC | **No** |
| `E3`-`ED` | APP3-APP13 | Photoshop, IPTC (autor, copyright, palabras clave), datos de fabricantes | **No** |
| `EE` | APP14 | `Adobe`: cómo decodificar los colores en imágenes CMYK | Sí (sin él los colores saldrían mal) |
| `EF` | APP15 | Varios | **No** |
| `FE` | COM | Comentario de texto | **No** |
| `DB`, `C0`, `C4`... | DQT, SOF, DHT... | Necesarios para decodificar | Sí |
| `DA` | SOS | Datos de la imagen | Sí, y **todo** lo que queda |

`strip_jpeg` es ese recorrido, endurecido para archivos reales:
1. Si no empieza por `FF D8`, no es un JPEG.
2. En cada vuelta debe haber un `FF`; si no, el archivo está corrupto. Los
   `FF` repetidos son relleno permitido por el estándar y se saltan.
3. `D9` (fin) → se escribe y se termina.
4. `D0`-`D7` y `01` son marcadores **sin longitud**: se copian tal cual.
5. Si un segmento no cabe en lo que queda de archivo: `truncated JPEG`.
6. `DA`: se copia todo hasta el final.
7. Para el resto se decide según la tabla. Lo borrado se apunta con un nombre
   legible (`APP1 Exif`, `APP1 XMP`, `APP2 ICC_PROFILE`, `COM (comment)`) y su
   tamaño.

## Paso 8: cómo está hecho un PNG

```
$ xxd -l 16 test_site/images/logo.png
00000000: 8950 4e47 0d0a 1a0a 0000 000d 4948 4452  .PNG........IHDR
```

Una **firma** fija de 8 bytes (`\x89PNG\r\n\x1a\n`) y luego **chunks**:
`<longitud 4 bytes> <tipo 4 letras> <datos> <CRC 4 bytes>`. Aquí, longitud
`0000000d` = 13 y tipo `IHDR`. El chunk entero mide `12 + longitud`. Mismo
experimento que con el JPEG (`>I` = entero de 4 bytes, big-endian):

```sh
cat > /tmp/png_chunks.py <<'EOF'
import struct, sys
data = open(sys.argv[1], "rb").read()
i = 8                                   # salta la firma
while i < len(data):
    length = struct.unpack(">I", data[i:i + 4])[0]
    ctype = data[i + 4:i + 8].decode()
    print(f"{ctype}  {length:6}  {data[i + 8:i + 8 + min(length, 30)]}")
    i += 12 + length                    # longitud + tipo + datos + CRC
EOF
```

```
$ python3 /tmp/png_chunks.py test_site/images/logo.png
IHDR      13  b'\x00\x00\x01\xe0\x00\x00\x01@\x08\x02\x00\x00\x00'
tEXt      17  b'Author\x00John Smith'
tEXt      18  b'Software\x00GIMP 2.10'
tEXt      41  b'Description\x00Company logo - int'
iTXt      46  b'Comment\x00\x00\x00en\x00\x00Secret project c'
pHYs       9  b'\x00\x00.#\x00\x00.#\x01'
eXIf     420  b'MM\x00*\x00\x00\x00\x08\x00\x06\x01\x0f\x00\x02\x00\x00\x00\x06\x00\x00\x00V\x01\x10\x00\x02\x00\x00\x00\x0e'
IDAT   14011  b'x\x9c\xed\x9d\x07t\x14\xf7\xb9\xf6gf\xbb*j @\xa8\xd0\x84@4a\x012\xddT\xd3\x8cm'
IEND       0  b''
```

Cada metadato del Paso 4 es un chunk: textos (`tEXt`, `iTXt`), DPI (`pHYs`),
EXIF (`eXIf`). La imagen son `IHDR` (tamaño y tipo), `IDAT` (píxeles) e `IEND`
(fin).

Se ve un patrón: los que hacen falta empiezan por **mayúscula** y los de
metadatos por **minúscula**. No es casualidad: la especificación PNG define
que primera letra mayúscula = chunk **crítico** (sin él no se puede mostrar la
imagen: `IHDR`, `PLTE`, `IDAT`, `IEND`), minúscula = **auxiliar**.

Pero no todos los auxiliares son metadatos: `tRNS` (transparencia) o `gAMA`
(gamma) cambian cómo se ve la imagen. **Decisión**: los críticos se copian
siempre; de los auxiliares solo los de una **lista blanca**
(`PNG_SAFE_CHUNKS`):

| Chunk | Para qué | ¿Se queda? |
|---|---|---|
| `tRNS` | Transparencia | Sí |
| `gAMA`, `cHRM`, `sRGB`, `sBIT` | Corrección de color | Sí |
| `bKGD` | Color de fondo | Sí |
| `acTL`, `fcTL`, `fdAT` | Animación (APNG) | Sí |
| `tEXt`, `zTXt`, `iTXt` | **Texto**: autor, software, comentarios | **No** |
| `eXIf` | **EXIF** dentro del PNG | **No** |
| `tIME` | Fecha de última modificación | **No** |
| `iCCP` | Perfil de color | **No** |
| `pHYs` | DPI | **No** |
| cualquier otro | Desconocido | **No** |

Lista blanca y no negra: un chunk de metadatos nuevo o raro se borra igual.

## Paso 9: cómo está hecho un GIF

En el Paso 4, `banner.gif` mostraba un comentario. Buscando texto en los
bytes aparece algo más:

```
$ grep -a -o -E "NETSCAPE2.0|XMP DataXMP|Made by Jane Doe[a-z ]*|creator=Jane Doe" test_site/images/banner.gif
NETSCAPE2.0
Made by Jane Doe for the marketing team
XMP DataXMP
creator=Jane Doe
```

Hay un bloque **XMP** con el autor que Pillow **no** expone en `img.info`, así
que el modo mostrar no lo enseña. Para borrarlo hay que recorrer el archivo,
no fiarse de lo que ve Pillow.

```
$ xxd -l 16 test_site/images/banner.gif
00000000: 4749 4638 3961 6801 f000 8500 00cf e1ff  GIF89ah.........
```

La estructura de un GIF:

```
GIF89a                     cabecera (6 bytes)
<pantalla lógica 7 bytes>  ancho (6801 = 360), alto (f000 = 240), flags, ...
[tabla de colores global]  opcional
bloques...                 extensiones (21) e imágenes (2C)
3B                         fin
```

- **Tabla de colores**: el byte de flags (offset 10) es `85`. El bit `0x80`
  dice que hay tabla, y los 3 bits bajos (`5`) su tamaño: `3 × 2^(5+1)` = 192
  bytes (3 bytes por color, R, G, B).
- **Sub-bloques**: los datos se guardan en trozos `<tamaño 1 byte> <datos>`,
  terminados por un trozo de tamaño 0. `gif_skip_subblocks` salta hasta el
  final de esa cadena.

El comentario y el XMP son **extensiones** (`21`) con su propia etiqueta. El
`NETSCAPE2.0` también es una extensión de aplicación, pero solo guarda las
repeticiones de la animación (`loop`). **Decisión**:

| Byte | Bloque | ¿Se queda? |
|---|---|---|
| `2C` | Imagen (descriptor + tabla local + datos LZW) | Sí |
| `21 F9` | Control gráfico: duración del fotograma, transparencia | Sí |
| `21 01` | Texto plano (se dibuja en la imagen) | Sí |
| `21 FE` | **Comentario** | **No** |
| `21 FF` + `NETSCAPE2.0` / `ANIMEXTS1.0` | Repeticiones de la animación | Sí |
| `21 FF` + otro | **Extensión de aplicación** (XMP, datos de programas) | **No** |
| `3B` | Fin | Sí |

## Paso 10: cómo está hecho un BMP

```
$ xxd -l 64 test_site/images/level1.bmp | head -4
00000000: 424d 3608 0700 0000 0000 3600 0000 2800  BM6.......6...(.
00000010: 0000 e001 0000 4001 0000 0100 1800 0000  ......@.........
00000020: 0000 0008 0700 c40e 0000 c40e 0000 0000  ................
00000030: 0000 0000 0000 df50 82df 5082 df50 82df  .......P..P..P..
```

`BM`, el tamaño, y en el offset 14 el tamaño de la cabecera: `28` = 40 bytes,
una cabecera clásica (`BITMAPINFOHEADER`): ancho, alto, bits por píxel... y a
partir de `0x36` directamente los píxeles. No hay sitio para EXIF ni texto. Lo
único extra que puede llevar un BMP es un perfil ICC, en la cabecera V5.

**Decisión**: aquí sí se usa Pillow para volver a guardar. El problema del
Paso 6 era la recompresión, y BMP **no comprime**: re-guardarlo no pierde
nada, y Pillow escribe una cabecera simple sin perfil. `BytesIO` hace de
"archivo en memoria" para no tocar el disco.

## Paso 11: elegir el formato y escribir sin romper nada

Los volcados de los pasos anteriores empiezan siempre igual: `ffd8` (JPEG),
`8950` (`\x89P`, PNG), `4749` (`GI`, GIF), `424d` (`BM`, BMP). Son los
**magic numbers** de cada formato. Con los 2 primeros bytes se elige la
función, sin mirar la extensión:

```python
STRIPPERS = {
    b"\xFF\xD8": strip_jpeg,
    b"\x89P": strip_png,
    b"GI": strip_gif,
    b"BM": strip_bmp,
}
```

Todas las `strip_*` devuelven lo mismo: `(bytes_limpios, lista_de_lo_borrado)`.
Errores de formato con la excepción propia `FormatError`; si el archivo se
acaba a mitad de un bloque (`IndexError`), `truncated image`.

Queda el riesgo de **escribir**. Si el programa falla a mitad de escribir sobre
el original, la foto se pierde. **Decisión** (`anonymize`):
- Si no se ha borrado nada, **no se toca el archivo** (ni su fecha).
- Si no, se escribe en un **archivo temporal** en la misma carpeta, se le
  copian los permisos del original (`shutil.copymode`) y se sustituye con
  `os.replace`, que es **atómico**: o queda el original o el nuevo, nunca uno
  a medias. Si algo falla, se borra el temporal.

Se comprueba con un JPEG cortado a 1000 bytes (a mitad del segmento ICC) y
con un PNG renombrado a `.jpg`:

```
$ head -c 1000 test_site/images/camera.jpg > /tmp/sc/cut.jpg
$ cp test_site/images/logo.png /tmp/sc/png_named.jpg
$ ./scorpion -a /tmp/sc/cut.jpg /tmp/sc/png_named.jpg test_site/samples/fake.jpg; echo "exit=$?"
======================================================================
  /tmp/sc/cut.jpg
======================================================================
  Error: cannot process image: truncated JPEG

======================================================================
  /tmp/sc/png_named.jpg
======================================================================

  -- Anonymize --
  Removed                      tEXt (17 bytes)
  Removed                      tEXt (18 bytes)
  Removed                      tEXt (41 bytes)
  Removed                      iTXt (46 bytes)
  Removed                      pHYs (9 bytes)
  Removed                      eXIf (420 bytes)
  Size                         14691 -> 14068 bytes

======================================================================
  test_site/samples/fake.jpg
======================================================================
  Error: cannot process image: unknown image format

exit=1
$ ls -l /tmp/sc/cut.jpg
-rw-r--r-- 1 ddel-bla ddel-bla 1000 Dec 12 13:52 /tmp/sc/cut.jpg
$ rm /tmp/sc/cut.jpg /tmp/sc/png_named.jpg
```

El truncado da error y queda intacto (1000 bytes); el PNG con extensión
`.jpg` se trata como PNG; el texto no se reconoce como imagen.

## Paso 12: comprobarlo todo

Anonimizar todas las copias:

```
$ ./scorpion -a /tmp/sc/*; echo "exit=$?"
======================================================================
  /tmp/sc/banner.gif
======================================================================

  -- Anonymize --
  Removed                      Comment extension (43 bytes)
  Removed                      Application extension 'XMP DataXMP' (43 bytes)
  Size                         11736 -> 11650 bytes

======================================================================
  /tmp/sc/camera.jpg
======================================================================

  -- Anonymize --
  Removed                      APP1 XMP (214 bytes)
  Removed                      APP1 Exif (512 bytes)
  Removed                      APP2 ICC_PROFILE (604 bytes)
  Removed                      COM (comment) (29 bytes)
  Size                         40144 -> 38777 bytes

======================================================================
  /tmp/sc/level1.bmp
======================================================================

  -- Anonymize --
  No metadata found, file left unchanged.

...
======================================================================
  /tmp/sc/logo.png
======================================================================

  -- Anonymize --
  Removed                      tEXt (17 bytes)
  Removed                      tEXt (18 bytes)
  Removed                      tEXt (41 bytes)
  Removed                      iTXt (46 bytes)
  Removed                      pHYs (9 bytes)
  Removed                      eXIf (420 bytes)
  Size                         14691 -> 14068 bytes

...
exit=0
```

Lo borrado coincide con lo que se vio en los pasos 7 y 8 (las mismas longitudes
de segmento y de chunk). Ahora, cuatro comprobaciones:

**1. scorpion ya no ve nada:**

```
$ ./scorpion /tmp/sc/camera.jpg
...
  -- Format metadata --
  jfif                         257
  jfif_version                 (1, 1)
  jfif_unit                    0
  jfif_density                 (1, 1)

  -- EXIF --
  No EXIF data found.

```

**2. No queda rastro en los bytes** (ni siquiera el XMP del GIF que el modo
mostrar no veía):

```
$ grep -a -l -E "Jane|Canon|GIMP|ARACHNE" /tmp/sc/*; echo "exit=$?"
exit=1
```

**3. Los segmentos que quedan son los de la imagen:**

```
$ python3 /tmp/jpeg_segments.py /tmp/sc/camera.jpg
     2  FF E0     16  b'JFIF\x00\x01\x01\x00\x00\x01\x00\x01'
    20  FF DB     67  b'\x00\x03\x02\x02\x03\x02\x02\x03\x03\x03\x03\x04'
    89  FF DB     67  b'\x01\x03\x04\x04\x05\x04\x05\t\x05\x05\t\x14'
   158  FF C0     17  b'\x08\x01@\x01\xe0\x03\x01"\x00\x02\x11\x01'
   177  FF C4     31  b'\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00'
   210  FF C4    181  b'\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04'
   393  FF C4     31  b'\x01\x00\x03\x01\x01\x01\x01\x01\x01\x01\x01\x01'
   426  FF C4    181  b'\x11\x00\x02\x01\x02\x04\x04\x03\x04\x07\x05\x04'
   609  FF DA  ...    datos comprimidos hasta el final (38168 bytes)
```

Los mismos 38168 bytes de datos comprimidos que antes.

**4. Los píxeles son idénticos** (todos los fotogramas, en el GIF):

```
$ python3 - <<'EOF'
from PIL import Image, ImageSequence
for name in ("camera.jpg", "logo.png", "banner.gif", "level1.bmp"):
    a = Image.open(f"test_site/images/{name}")
    b = Image.open(f"/tmp/sc/{name}")
    same = all(fa.tobytes() == fb.tobytes()
               for fa, fb in zip(ImageSequence.Iterator(a), ImageSequence.Iterator(b)))
    print(f"{name:12} {same}")
EOF
camera.jpg   True
logo.png     True
banner.gif   True
level1.bmp   True
```

Y una segunda pasada no encuentra nada más:

```
$ ./scorpion -a /tmp/sc/camera.jpg
======================================================================
  /tmp/sc/camera.jpg
======================================================================

  -- Anonymize --
  No metadata found, file left unchanged.

```

Al terminar: `rm -rf /tmp/sc /tmp/jpeg_segments.py /tmp/png_chunks.py`.

> **Pregunta típica:** "¿Cómo sabes que la imagen no cambia?"
> Porque no se recomprime: los bloques con los píxeles (`SOS` en JPEG, `IDAT`
> en PNG, los datos LZW en GIF) se copian byte a byte. Lo he comprobado
> comparando los píxeles antes y después: son idénticos. Con Pillow
> re-guardando, en cambio, no lo eran (Paso 6).

### Lo que `-a` no puede (o no hace)

- Las fechas del **sistema de archivos** no están dentro de la imagen: no se
  borran (y al reescribir, `Modified` pasa a ser ahora).
- Si la foto estaba girada mediante la etiqueta EXIF `Orientation`, al borrar
  el EXIF puede verse de lado.
- Al borrar el perfil ICC (`APP2`, `iCCP`) los colores pueden variar
  ligeramente en imágenes que no sean sRGB.
- En un JPEG todo lo que va después del primer `SOS` se copia sin mirar. En
  un JPEG progresivo (varios `SOS`), un segmento de metadatos colocado entre
  dos scans no se borraría. No pasa con las imágenes de prueba.
- El segmento JFIF (`APP0`) que se conserva puede, según el estándar, llevar
  una miniatura sin comprimir. Las de prueba no la llevan.

---

## Conclusión: cómo queda el programa

Cada parte del código es la respuesta a uno de los pasos:

```
main()                         lee -a y la lista de archivos (Paso 5)
 └─ scorpion(path, anonymize)  para cada archivo: existe, extensión, modo
     ├─ modo mostrar
     │   ├─ file_info()        os.stat: tamaño, fechas, permisos (Paso 2)
     │   ├─ image_info()       formato, tamaño, modo, img.info (Paso 4)
     │   └─ exif_info()        IFD0 + subtablas Exif, GPS, Interop (Paso 3)
     └─ modo -a
         └─ anonymize()        magic number + escritura atómica (Paso 11)
             └─ strip_jpeg / strip_png / strip_gif / strip_bmp (Pasos 7-10)
```

| Parte | Líneas | Qué hace |
|---|---|---|
| Imports | 8-16 | `argparse`, `os` (`stat`), `shutil` (`copymode`), `struct` (longitudes binarias), `sys`, `tempfile`, `datetime`, y **Pillow** como única librería externa |
| `EXTENSIONS`, `SUB_IFDS` | 18-25 | Extensiones de spider; punteros a subtablas EXIF |
| `fmt_time`, `fmt_value`, `section`, `row` | 28-56 | Formato de salida: timestamps a texto, bytes/tuplas legibles, corte a 120 caracteres, columnas alineadas a 28 |
| `file_info` | 59-70 | Metadatos del sistema de archivos |
| `image_info` | 73-87 | Propiedades de la imagen y metadatos del formato |
| `exif_info` | 90-114 | EXIF |
| `FormatError`, `strip_jpeg` | 123-192 | Segmentos JPEG |
| `PNG_SAFE_CHUNKS`, `strip_png` | 195-228 | Chunks PNG con lista blanca |
| `gif_skip_subblocks`, `strip_gif` | 231-287 | Bloques GIF |
| `strip_bmp` | 290-302 | Re-guardado sin pérdida |
| `STRIPPERS`, `anonymize` | 305-345 | Elegir por magic number y escribir de forma segura |
| `scorpion`, `main` | 348-388 | Comprobaciones, errores por archivo, código de salida |

Las dos ideas que lo sostienen todo:
1. **Hay metadatos en dos sitios**: el sistema de archivos y dentro del
   archivo. Solo los de dentro viajan con la imagen.
2. **Un archivo de imagen es una lista de bloques.** Anonimizar = recorrerlos,
   copiar los que forman la imagen y no copiar los de metadatos.

---

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Qué son los metadatos? | Datos sobre los datos: información que describe el archivo (quién, cuándo, dónde, con qué). |
| ¿Qué es EXIF? | Un estándar para guardar metadatos dentro de JPEG (y otros): cámara, fecha, exposición, GPS... Organizado en tablas con punteros a subtablas (Exif, GPS). |
| ¿Por qué GIF y BMP no muestran EXIF? | Sus formatos no tienen sitio para EXIF. GIF puede llevar comentarios, que sí se muestran. |
| ¿Usas una librería para leer el EXIF? | Pillow para leer el archivo y las tablas EXIF; la organización, el formato de salida y toda la anonimización son propios. |
| ¿Cómo detectas una imagen falsa? | Pillow (al mostrar) o el *magic number* (al anonimizar) comprueban el contenido real, no la extensión. |
| ¿Qué es un *magic number*? | Los bytes fijos con los que empieza cada formato: `FF D8` JPEG, `89 PNG` PNG, `GIF8` GIF, `BM` BMP. |
| ¿Por qué no volver a guardar la imagen con Pillow? | En JPEG recomprime (pierde calidad, los píxeles cambian) y además conserva el comentario. Probado en el Paso 6. |
| ¿Lista blanca o negra? | Blanca: solo se conserva lo necesario para ver la imagen. Lo desconocido se borra. |
| ¿Por qué un archivo temporal? | Para que el original nunca quede a medio escribir si algo falla: `os.replace` es atómico. |
| ¿Dónde está la fecha de creación? | En el sistema de archivos, pero `os.stat` en Linux no la da (`st_ctime` es el último cambio de metadatos del inode). La de la foto está en el EXIF (`DateTimeOriginal`). |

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
