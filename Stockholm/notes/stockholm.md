# Stockholm: del problema al ransomware

Programa: [`stockholm`](../stockholm). Un *ransomware* inofensivo que cifra los
archivos de `~/infection` con extensiones de WannaCry, les añade `.ft`, y con
`-r CLAVE` los devuelve a su estado original.

**Dónde se ejecutan los comandos.** Desde la carpeta `Stockholm/` del
anfitrión se lanzan solo `make`, `make shell`, `make demo`, `make test` y `docker inspect`
(marcados como *anfitrión*). Todo lo demás se escribe **dentro del
contenedor**, en la terminal que abre `make shell` (usuario `user`, en
`/home/user`). `stockholm` no se ejecuta nunca fuera del contenedor.

**Qué cambia de una ejecución a otra.** Todas las salidas son reales, pero la
sal, el nonce y por tanto los bytes cifrados son aleatorios (cada `xxd` de un
`.ft` dará otros bytes), la clave que genera el programa sin `-k` también, y
los tiempos dependen de la máquina. Las fechas de `ls -l` tampoco coinciden.

---

## 0. El problema

Un ransomware cifra los archivos de la víctima y pide un rescate a cambio de la
clave. WannaCry (mayo de 2017) además se propagaba solo por la red usando
EternalBlue (fallo de SMBv1, MS17-010) y afectó a más de 200.000 equipos.

El enunciado pide la parte del cifrado, y con límites:

- Actuar **solo** en `~/infection`, y solo sobre archivos con extensiones que
  cifraba WannaCry.
- Cifrar con un algoritmo **conocido y considerado seguro**, con una clave de
  **al menos 16 caracteres**.
- Añadir `.ft` al nombre (si ya lo tiene, no renombrar).
- Poder **deshacerlo** con la clave (`-r`), dejando los archivos como estaban.
- `-h`, `-v`, `-s` (silencioso: ninguna salida), mostrar cada archivo cifrado,
  y **no pararse nunca** de forma inesperada.
- Trabajar en una VM o en Docker.

Dicho en una frase: dejar los archivos **ilegibles**, pero **recuperables solo
con la clave**, sin tocar nada más. Comparado con uno real:

| Ransomware real | stockholm |
|---|---|
| Recorre todo el disco y unidades de red | Solo `~/infection` |
| Se propaga por la red | Sin red: el contenedor tiene `network_mode: none` |
| La clave la tiene el atacante | La clave la eliges tú o queda en `~/stockholm.key` |
| Borra copias de seguridad (*shadow copies*) | Nada fuera de la carpeta |

### Punto de partida

Tenemos el enunciado y Docker. Todavía no sabemos qué extensiones cifraba
WannaCry, qué algoritmo y qué modo usar para que una clave equivocada no
estropee nada, ni qué hacer con la clave. Cada capítulo resuelve una de esas
dudas.

### Levantar el laboratorio

Para trabajar se levanta el laboratorio (*anfitrión*, desde `Stockholm/`):

```sh
make          # construye la imagen, arranca el contenedor y crea ~/infection
make shell    # abre una terminal dentro del contenedor
```

Por qué un contenedor y cómo se comprueba que no puede escapar está en la
sección 6: primero, el programa.

---

## 1. Qué archivos: las extensiones de WannaCry

### Paso 1: lo que hay en la carpeta

```
$ ls -A infection
.hidden.txt
BACKUP.ZIP
Makefile
README.md
already.ft
archive.zip
backup.tar
budget.csv
config.ini
database.sqlite3
etc_link
image.webp
letter.docx
logo.png
main.c
notes.txt
passwd_link.txt
photo.jpg
query.sql
report.pdf
script.sh
server.key
sheet.xlsx
slides.pptx
song.mp3
video.mp4
work
```

`tools/make_infection.sh` (lo que ejecuta `make infection`) crea este surtido a
propósito: archivos que **deben** cifrarse (también en `work/` y
`work/old/`, uno oculto, uno en mayúsculas y un `disk.iso` de 3 MiB), otros
que **no** (`README.md`, `config.ini`, `Makefile`, `image.webp`), uno que ya
termina en `.ft`, y dos enlaces simbólicos que apuntan **fuera**
(`passwd_link.txt` → `/etc/passwd`, `etc_link` → `/etc`).

### Paso 2: ¿qué extensiones son "de WannaCry"?

WannaCry lleva dentro del binario la lista de extensiones que cifra. Las
publicadas en el *factsheet* de la comunidad sobre WannaCrypt0r, extraídas del
binario, son **178** (Symantec habla de "176 tipos" sin publicar cuáles).
Con esa lista en el programa (la constante `WANNACRY_EXTENSIONS`), la contamos:

```
$ python3 -c 'import runpy; g = runpy.run_path("/usr/local/bin/stockholm"); print(len(g["WANNACRY_EXTENSIONS"]))'
178
```

(`runpy.run_path` carga el programa como módulo sin ejecutar `main`: así se
pueden probar sus funciones sueltas.)

Incluye documentos (`.doc`, `.pdf`, `.txt`), hojas de cálculo, imágenes, audio
y vídeo, comprimidos (`.zip`, `.tar`, `.7z`), bases de datos (`.sql`,
`.sqlite3`), código (`.c`, `.sh`, `.java`; `.py` no está), claves y
certificados (`.key`, `.pem`, `.p12`) y discos de máquinas virtuales (`.vmdk`,
`.vdi`).

### Paso 3: los casos dudosos

Una lista no basta: hay que decidir qué es "la extensión" de un nombre. Primero
lo probamos con Python solo, con nombres problemáticos:

```
$ python3 - <<'PY'
import os
for f in ["notes.txt", "BACKUP.ZIP", "foto.tar.gz", "app.py", "Makefile", "already.ft"]:
    print(f"{f:12} {os.path.splitext(f)[1].lower()!r}")
print(".TXT" in {".txt"}, ".TXT".lower() in {".txt"})
PY
notes.txt    '.txt'
BACKUP.ZIP   '.zip'
foto.tar.gz  '.gz'
app.py       '.py'
Makefile     ''
already.ft   '.ft'
False True
```

- **Mayúsculas**: sin pasar a minúsculas, `".TXT" in {".txt"}` es `False` y
  `BACKUP.ZIP` se libraría; con `.lower()` sí entra (WannaCry tenía `.ARC` y
  `.PAQ` en mayúsculas en su lista).
- **Varios puntos**: la extensión es lo que va tras el último punto
  (`os.path.splitext`): `foto.tar.gz` → `.gz`, que está en la lista.
- **Sin extensión**: `Makefile` → `''`, que no está en la lista.
- **`.ft` no está en la lista**: un archivo ya cifrado nunca vuelve a ser
  objetivo. Eso resuelve gratis "si ya tienen `.ft`, no se renombran" y evita
  `x.ft.ft` (sección 3).

Con esto escribimos `is_target` (extensión en minúsculas dentro de la lista) y
la probamos con los nombres del paso 1:

```
$ python3 - <<'PY'
import runpy
g = runpy.run_path("/usr/local/bin/stockholm")
for f in ["notes.txt", "BACKUP.ZIP", "foto.tar.gz", "app.py", "image.webp", "already.ft", "Makefile"]:
    print(f"{f:12} {g['is_target'](f)}")
PY
notes.txt    True
BACKUP.ZIP   True
foto.tar.gz  True
app.py       False
image.webp   False
already.ft   False
Makefile     False
```

---

## 2. Cómo cifrar

### Paso 1: primer intento, AES "a secas"

AES es el cifrado simétrico estándar (NIST, 2001). Pero AES solo cifra bloques
de 16 bytes; para un archivo hace falta un **modo de operación**. Probamos
CTR, con una clave buena y otra mala (claves y contador fijos para que la
salida sea repetible):

```
$ python3 - <<'PY'
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
good, bad, iv = b"A" * 32, b"B" * 32, b"\0" * 16
ct = Cipher(algorithms.AES(good), modes.CTR(iv)).encryptor().update(b"Meeting at 10:00.")
print(Cipher(algorithms.AES(good), modes.CTR(iv)).decryptor().update(ct))
print(Cipher(algorithms.AES(bad),  modes.CTR(iv)).decryptor().update(ct))
PY
b'Meeting at 10:00.'
b'\xdd\xe2\xe8\xe3\xa9\xf1e\xdb\xa6Q\xdd{\x84\x94\xd5R\xcb'
```

Con la clave mala **no hay ningún error**: devuelve basura. Si `-r` hiciera
eso, un error al teclear la clave sustituiría cada archivo por basura y los
perdería para siempre. (CBC tiene el mismo problema: como mucho falla el
*padding* por casualidad, y sin MAC es vulnerable a *padding oracle*.)

Lo que hace falta: que descifrar **diga** si la clave es la correcta.

### Paso 2: cifrado autenticado (AES-GCM)

GCM es un modo **autenticado** (AEAD): además de cifrar, calcula una
**etiqueta** (*tag*) de 16 bytes que se comprueba al descifrar. Mismo
experimento, y uno más: cambiar un solo bit del texto cifrado:

```
$ python3 - <<'PY'
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
good, bad, nonce = b"A" * 32, b"B" * 32, b"\0" * 12
ct = AESGCM(good).encrypt(nonce, b"Meeting at 10:00.", None)
print(AESGCM(good).decrypt(nonce, ct, None))
try:
    AESGCM(bad).decrypt(nonce, ct, None)
except Exception as e:
    print("clave mala:", type(e).__name__)
tampered = bytes([ct[0] ^ 1]) + ct[1:]
try:
    AESGCM(good).decrypt(nonce, tampered, None)
except Exception as e:
    print("1 bit cambiado:", type(e).__name__)
print(len(b"Meeting at 10:00."), len(ct))
PY
b'Meeting at 10:00.'
clave mala: InvalidTag
1 bit cambiado: InvalidTag
17 33
```

- Clave mala o archivo modificado → `InvalidTag`, en vez de basura. Por eso el
  programa puede decir "wrong key" y **no tocar** el archivo.
- El resultado ocupa 17 + 16: el texto cifrado mide lo mismo que el original,
  más el tag.
- GCM necesita un **nonce** de 12 bytes. Su única regla crítica: **nunca
  repetir clave + nonce**. Aquí era fijo para el ejemplo; el programa usa uno
  aleatorio por archivo.

### Paso 3: la clave del usuario es texto

AES-256 necesita exactamente 32 bytes. Si le pasamos la clave tal cual:

```
$ python3 - <<'PY'
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
try:
    AESGCM(b"evaluation-key-0123456789")
except ValueError as e:
    print(e)
PY
AESGCM key must be 128, 192, or 256 bits.
```

Hace falta convertir un texto de longitud cualquiera (mínimo 16 caracteres) en
32 bytes. Eso es una **función de derivación de claves** (KDF). El programa
usa **scrypt**, mezclando la clave con una **sal** aleatoria de 16 bytes.
Misma clave, dos sales distintas:

```
$ python3 - <<'PY'
import time
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
def derive(k, salt):
    return Scrypt(salt=salt, length=32, n=2 ** 14, r=8, p=1).derive(k.encode())
k = "evaluation-key-0123456789"
print(derive(k, b"\0" * 16).hex())
print(derive(k, b"\1" * 16).hex())
t = time.perf_counter(); derive(k, b"\0" * 16)
print(f"{(time.perf_counter() - t) * 1000:.0f} ms")
PY
aeab88acfa90761fe6342a78607b56e1ddb096b1d6b6a3f96195f5eb9f597ebb
d3750842beea707199688b0337a78d24d436211db42032878b4749e50c94e2b1
36 ms
```

(Las dos claves son fijas: misma clave y sal dan siempre lo mismo. Los
milisegundos cambian según la máquina.)

- Sal distinta → clave AES distinta: **cada archivo tiene su propia clave
  AES**, aunque el usuario dé una sola.
- scrypt es **lento y gasta memoria a propósito** (`n=2^14, r=8, p=1`: unos
  16 MB por cálculo). Unas decenas de milisegundos (36 ms aquí; el README dice
  ~50 ms por archivo, según la máquina) no se notan al cifrar, pero
  hace carísimo probar millones de claves por fuerza bruta.

### Paso 4: ¿por qué la librería `cryptography`?

El enunciado permite librerías (openssl, libsodium) si se justifica.
`cryptography` es la librería de referencia en Python y usa **OpenSSL** por
debajo. Implementar AES a mano sería inseguro (errores sutiles, ataques de
canal lateral). Lo propio del proyecto es la lógica: recorrer, filtrar,
formato, claves, escritura segura.

> **Pregunta típica:** "¿Por qué no AES-CBC?" Lo visto en el paso 1: no
> autentica, con una clave mala devuelve basura sin avisar. GCM cifra y
> autentica a la vez. Alternativa igual de buena: ChaCha20-Poly1305 (la que
> usa libsodium).

---

## 3. Cifrar y marcar: el archivo `.ft`

### Paso 1: una clave corta se rechaza

```
$ stockholm -k 123456789012345
stockholm: the key must be at least 16 characters long
```

### Paso 2: cifrar

Antes, una "foto" de los archivos para comparar al final:

```sh
(cd infection && find . -type f -exec sha256sum {} + | sort -k2) > antes.sha256
```

```
$ stockholm -k mi-clave-de-prueba-123
encrypted  infection/.hidden.txt -> .hidden.txt.ft
encrypted  infection/BACKUP.ZIP -> BACKUP.ZIP.ft
encrypted  infection/archive.zip -> archive.zip.ft
encrypted  infection/backup.tar -> backup.tar.ft
encrypted  infection/budget.csv -> budget.csv.ft
encrypted  infection/database.sqlite3 -> database.sqlite3.ft
encrypted  infection/letter.docx -> letter.docx.ft
encrypted  infection/logo.png -> logo.png.ft
encrypted  infection/main.c -> main.c.ft
encrypted  infection/notes.txt -> notes.txt.ft
encrypted  infection/photo.jpg -> photo.jpg.ft
encrypted  infection/query.sql -> query.sql.ft
encrypted  infection/report.pdf -> report.pdf.ft
encrypted  infection/script.sh -> script.sh.ft
encrypted  infection/server.key -> server.key.ft
encrypted  infection/sheet.xlsx -> sheet.xlsx.ft
encrypted  infection/slides.pptx -> slides.pptx.ft
encrypted  infection/song.mp3 -> song.mp3.ft
encrypted  infection/video.mp4 -> video.mp4.ft
encrypted  infection/work/disk.iso -> disk.iso.ft
encrypted  infection/work/report.doc -> report.doc.ft
encrypted  infection/work/old/data.csv -> data.csv.ft
22 file(s) encrypted, 0 error(s).
```

22 archivos, incluidos el oculto, el de mayúsculas y los de las subcarpetas.
Lo que **no** se ha cifrado:

```
$ find infection -type f ! -name '*.ft' | sort
infection/Makefile
infection/README.md
infection/config.ini
infection/image.webp
```

Más `already.ft` (ya terminaba en `.ft`) y los dos enlaces, que no aparecen
con `-type f` y siguen como estaban.

### Paso 3: ¿está de verdad cifrado?

```
$ grep -r 'Meeting' infection; echo "grep exit $?"
grep exit 1
$ file infection/notes.txt.ft infection/photo.jpg.ft
infection/notes.txt.ft: data
infection/photo.jpg.ft: data
```

El texto de `notes.txt` ya no está en ningún sitio y `file` no reconoce nada.
Por dentro (los bytes tras `STKHLM1` cambian en cada cifrado):

```
$ xxd infection/notes.txt.ft
00000000: 5354 4b48 4c4d 31b0 e73c b2af b4d2 8510  STKHLM1..<......
00000010: eb98 844e e958 4c40 7b15 7585 2d88 0c9c  ...N.XL@{.u.-...
00000020: 510e d6f1 9ab6 7d35 5779 b01e d658 6268  Q.....}5Wy...Xbh
00000030: 3d2c 3b10 5e91 07a4 eb5c 525a 1ef7 769e  =,;.^....\RZ..v.
00000040: f87b 01bd d861 fe1b 7253 4629 cb8f b42a  .{...a..rSF)...*
00000050: 52b9 6b3e cbeb c8                        R.k>...
$ stat -c '%s %n' infection/notes.txt.ft infection/work/disk.iso.ft
87 infection/notes.txt.ft
3145779 infection/work/disk.iso.ft
```

`notes.txt` tenía 36 bytes y `disk.iso` 3145728: los dos crecen exactamente
**51 bytes**. Eso es el formato:

```
STKHLM1 (7) | sal (16) | nonce (12) | texto cifrado (= tamaño original) | tag (16)
             0x07-0x16   0x17-0x22    0x23-...                          últimos 16
```

7 + 16 + 12 + 16 = 51.

- La cabecera `STKHLM1` identifica los archivos del programa: con `-r`, un
  `.ft` que no la tiene no es suyo y se salta (`already.ft`, capítulo 4). Además va como
  **datos asociados** (AAD) de GCM: también está autenticada.
- Sal y nonce no son secretos: se guardan en claro porque hacen falta para
  descifrar.

Que sal y nonce sean aleatorios se ve cifrando dos veces el mismo archivo
(`-s`: sin salida):

```
$ for i in 1 2; do
  stockholm -s -k mi-clave-de-prueba-123
  xxd -l 35 infection/notes.txt.ft
  stockholm -s -r mi-clave-de-prueba-123
done
00000000: 5354 4b48 4c4d 315c c128 db2e cb65 9f47  STKHLM1\.(...e.G
00000010: 1a3a ca9a 1d0e 5016 ad69 a114 d223 a798  .:....P..i...#..
00000020: 9236 64                                  .6d
00000000: 5354 4b48 4c4d 31c1 adb2 22d7 45d4 3e78  STKHLM1...".E.>x
00000010: 389b 43d3 4796 7c21 1197 0d62 3bc8 a32d  8.C.G.|!...b;..-
00000020: d317 92                                  ...
```

Misma clave, mismo contenido, cabecera distinta: nunca se repite clave +
nonce.

### Paso 4: ¿y si se ejecuta dos veces?

```
$ stockholm -k mi-clave-de-prueba-123
0 file(s) encrypted, 0 error(s).
$ find infection -name '*.ft.ft'
$
```

Ningún `.ft` es objetivo (sección 1), así que nada se cifra dos veces.

---

## 4. Deshacer sin riesgo

### Paso 1: con la clave equivocada

```
$ stockholm -r otra-clave-de-16-chars
stockholm: infection/.hidden.txt.ft: wrong key, or the file was modified
stockholm: infection/BACKUP.ZIP.ft: wrong key, or the file was modified
skipped    infection/already.ft: not a file encrypted by stockholm
stockholm: infection/archive.zip.ft: wrong key, or the file was modified
...
stockholm: infection/work/old/data.csv.ft: wrong key, or the file was modified
0 file(s) restored, 1 skipped, 22 error(s).
$ echo $?
1
$ find infection -name '*.ft' | wc -l
23
```

Es el `InvalidTag` del capítulo 2 en acción: cada archivo da error y **sigue
cifrado** (los 22, más `already.ft`, que no es del programa). Nada se ha
estropeado; basta con volver a intentarlo con la clave buena.

### Paso 2: con la clave buena (primer intento: código 1)

La primera versión trataba cualquier `.ft` igual: lo pasaba a `decrypt`, y
`already.ft` (un archivo del usuario que ya se llamaba así) fallaba por no tener
la cabecera. Se contaba como error:

```
$ stockholm -r mi-clave-de-prueba-123
restored   infection/.hidden.txt.ft -> .hidden.txt
restored   infection/BACKUP.ZIP.ft -> BACKUP.ZIP
stockholm: infection/already.ft: not a file encrypted by stockholm
restored   infection/archive.zip.ft -> archive.zip
...
restored   infection/work/old/data.csv.ft -> data.csv
22 file(s) restored, 1 error(s).
$ echo $?
1
```

Todo lo cifrado se había recuperado, pero el programa decía que no (código 1),
cuando el README promete "código 0 si todo ha ido bien". Ese `.ft` no es un
error: no hay nada que restaurar en él.

**Arreglo.** Hay que distinguir dos casos con lo único fiable que hay, la
cabecera:

- **Sin `STKHLM1`** al principio: no lo creó stockholm. Se **salta** con un
  aviso (`skipped`) y no cuenta como error.
- **Con `STKHLM1`**: es del programa. Si no se puede descifrar (clave mala,
  modificado, cortado), **sigue siendo un error**.

`reverse` lee los 7 primeros bytes (`is_stockholm_file`) antes de nada, y el
resumen cuenta los saltados aparte:

```
$ stockholm -r mi-clave-de-prueba-123
restored   infection/.hidden.txt.ft -> .hidden.txt
restored   infection/BACKUP.ZIP.ft -> BACKUP.ZIP
skipped    infection/already.ft: not a file encrypted by stockholm
restored   infection/archive.zip.ft -> archive.zip
...
restored   infection/work/old/data.csv.ft -> data.csv
22 file(s) restored, 1 skipped, 0 error(s).
$ echo $?
0
```

`already.ft` se avisa y no se toca, y el código ya es 0.

Un archivo **del programa** dañado sigue siendo un error. Cortando
`notes.txt.ft` a 20 bytes (conserva la cabecera, pierde el resto):

```
$ stockholm -s -k mi-clave-de-prueba-123
$ head -c 20 infection/notes.txt.ft > /tmp/x && mv /tmp/x infection/notes.txt.ft
$ stockholm -r mi-clave-de-prueba-123 2>&1 | grep -v '^restored'
skipped    infection/already.ft: not a file encrypted by stockholm
stockholm: infection/notes.txt.ft: truncated file (shorter than the stockholm header)
21 file(s) restored, 1 skipped, 1 error(s).
$ echo $?
1
```

(Con un byte cambiado en medio sale `wrong key, or the file was modified`: el
tag de GCM lo detecta.)

¿Han vuelto **exactamente** como estaban? Con la foto del paso 2 del
capítulo 3:

```
$ (cd infection && find . -type f -exec sha256sum {} + | sort -k2) | diff antes.sha256 - && echo idénticos
idénticos
```

Idénticos byte a byte, permisos incluidos (el programa conserva el modo del
archivo original).

### Paso 3: ¿y si el destino ya existe?

Al restaurar, el original puede haber reaparecido (alguien creó otro
`notes.txt` mientras tanto). Sobrescribirlo sería perder datos:

```
$ stockholm -s -k mi-clave-de-prueba-123
$ echo 'escrito después' > infection/notes.txt
$ stockholm -r mi-clave-de-prueba-123 2>&1 | grep -v '^restored'
skipped    infection/already.ft: not a file encrypted by stockholm
stockholm: infection/notes.txt.ft: notes.txt already exists
21 file(s) restored, 1 skipped, 1 error(s).
$ ls infection/notes.txt*
infection/notes.txt
infection/notes.txt.ft
$ cat infection/notes.txt
escrito después
```

Ni se sobrescribe ni se borra el cifrado. Quitando el estorbo:

```
$ rm infection/notes.txt
$ stockholm -r mi-clave-de-prueba-123 2>&1 | grep -v already.ft
restored   infection/notes.txt.ft -> notes.txt
1 file(s) restored, 1 skipped, 0 error(s).
$ cat infection/notes.txt
Meeting at 10:00. Bring the budget.
```

### ¿Y si falla la escritura?

Hasta aquí los fallos eran de clave. Probamos uno de escritura: quitamos el
permiso de escritura a `work/`, donde están `disk.iso` y `report.doc`:

```
$ chmod 555 infection/work
$ stockholm -k mi-clave-de-prueba-123 2>&1 | grep -v '^encrypted'; echo "exit ${PIPESTATUS[0]}"
stockholm: infection/work/disk.iso: Permission denied
stockholm: infection/work/report.doc: Permission denied
20 file(s) encrypted, 2 error(s).
exit 1
$ ls infection/work
disk.iso
old
report.doc
$ find infection -name '.stockholm_*' | wc -l
0
$ chmod 755 infection/work; stockholm -s -r mi-clave-de-prueba-123
```

Los dos archivos de `work/` dan error y **siguen en claro**, y no queda ningún
temporal (`work/old/` tiene sus propios permisos y sí se cifra). Las reglas con
las que escribimos cada archivo:

1. Se escribe el resultado en un **temporal** de la misma carpeta
   (`.stockholm_…`) y se renombra con `os.replace`, que es atómico. Si el
   programa muere a mitad, queda el original intacto y un temporal, nunca un
   destino cortado. *(Precaución: no hemos provocado una muerte a mitad de
   escritura; lo garantiza `os.replace`.)*
2. Antes, se comprueba que el destino **no existe** (paso 3).
3. Después se **borra el origen**. Si no se puede, se borra el destino: nunca
   quedan juntas la copia en claro y la cifrada.

---

## 5. La clave, los errores y el modo silencioso

### Un archivo que no se puede leer

El enunciado exige que no se pare nunca. Probamos con un archivo sin permisos:

```
$ chmod 000 infection/notes.txt
$ stockholm -k mi-clave-de-prueba-123 2>&1 | grep -v '^encrypted'; echo "exit ${PIPESTATUS[0]}"
stockholm: infection/notes.txt: Permission denied
21 file(s) encrypted, 1 error(s).
exit 1
$ chmod 644 infection/notes.txt; stockholm -s -r mi-clave-de-prueba-123
```

Se informa, se sigue con los otros 21, y el código de salida (1) dice que algo
falló. Ni un *traceback*: cualquier excepción inesperada se convierte en un
mensaje.

### Sin `-k`: ¿dónde queda la clave?

El enunciado solo exige la clave para `-r`. ¿Qué hacemos si al cifrar no se da?
La primera idea es crear una aleatoria en cada ejecución. ¿Qué falla? El caso de
arriba: un archivo sin permisos se queda sin cifrar, arreglamos el permiso y
volvemos a ejecutar. Si cada pasada inventa su clave, los archivos quedan
cifrados con **dos claves distintas**. Lo reproducimos con dos `-k`:

```
$ chmod 000 infection/notes.txt
$ stockholm -k clave-primera-pasada-AAA 2>&1 | tail -1
21 file(s) encrypted, 1 error(s).
$ chmod 644 infection/notes.txt
$ stockholm -k clave-segunda-pasada-BBB 2>&1 | tail -1
1 file(s) encrypted, 0 error(s).
$ stockholm -r clave-primera-pasada-AAA 2>&1 | grep -v '^restored'
skipped    infection/already.ft: not a file encrypted by stockholm
stockholm: infection/notes.txt.ft: wrong key, or the file was modified
21 file(s) restored, 1 skipped, 1 error(s).
$ stockholm -r clave-segunda-pasada-BBB 2>&1 | grep -v '^restored'
skipped    infection/already.ft: not a file encrypted by stockholm
1 file(s) restored, 1 skipped, 0 error(s).
```

Hay que acordarse de las dos, y si las claves eran aleatorias y no se guardó
ninguna, esos archivos están perdidos. Decisión: si no se da `-k`, el programa
crea una aleatoria de 32 caracteres (`secrets`) y la **guarda**, y las
ejecuciones siguientes sin `-k` **reutilizan** esa (la clave es distinta cada
vez que se crea):

```
$ stockholm | grep -v '^encrypted'
New key: 38mOwKLUJibIrFtHte7ofIEIbATovgeb (saved in /home/user/stockholm.key)
22 file(s) encrypted, 0 error(s).
$ ls -l stockholm.key | cut -c1-10
-rw-------
```

Permisos 600: solo la lee el usuario. Para dejarlo todo como estaba:

```
$ stockholm -s -r "$(cat stockholm.key)"
$ rm stockholm.key
```

### La salida se cierra antes de tiempo

¿Qué pasa si quien lee nuestra salida se va antes de que acabemos? Probamos con
un `print` normal y `head` cortando la tubería:

```
$ python3 -c 'for i in range(100000): print("encrypted file", i)' | head -2; echo "exit ${PIPESTATUS[0]}"
encrypted file 0
encrypted file 1
Traceback (most recent call last):
  File "<string>", line 1, in <module>
BrokenPipeError: [Errno 32] Broken pipe
exit 1
```

Un *traceback* y la salida cortada a mitad de trabajo: en stockholm eso
dejaría archivos sin cifrar y justo lo que el enunciado prohíbe (parar de forma
inesperada). Así que el programa captura el `BrokenPipeError`, se vuelve
silencioso y termina los 22:

```
$ stockholm -k mi-clave-de-prueba-123 | head -2; echo "exit ${PIPESTATUS[0]}"
encrypted  infection/.hidden.txt -> .hidden.txt.ft
encrypted  infection/BACKUP.ZIP -> BACKUP.ZIP.ft
exit 0
$ find infection -name '*.ft' ! -name already.ft | wc -l
22
$ stockholm -s -r mi-clave-de-prueba-123
```

### `-s`: ninguna salida, ni siquiera errores

```
$ stockholm -s -k mi-clave-de-prueba-123; echo "exit $?"
exit 0
$ stockholm -s -r otra-clave-de-16-chars; echo "exit $?"
exit 1
$ stockholm -s -r mi-clave-de-prueba-123; echo "exit $?"
exit 0
```

El enunciado dice "no producirá ninguna salida": tampoco los errores. Lo que
queda es el código de salida: 1 con la clave mala, 0 con la buena
(`already.ft` se salta, no es un error).

---

## 6. Confinarlo

Un programa que cifra archivos, ejecutado por error en la carpeta
equivocada, destruye datos de verdad. El enunciado obliga a usar una VM o
Docker; el contenedor de este proyecto pone varias barreras, y cada una se
comprueba.

### Barrera 1: el contenedor no ve el anfitrión ni la red

*Anfitrión*:

```
$ docker inspect stockholm -f '{{.HostConfig.NetworkMode}} {{json .Mounts}} {{.Config.User}} {{.HostConfig.Init}}'
none [] user true
```

- `none`: sin red (`network_mode: none` en `docker-compose.yml`).
- `[]`: **ningún volumen**. El programa se copia en la imagen y solo ve los
  archivos de prueba del propio contenedor: no puede tocar nada del anfitrión.
- `user`: corre como usuario sin privilegios, no como root.
- `true`: `init: true`, el proceso 1 es `tini` (`docker-init`), así `docker
  stop` para al momento (`sleep` como proceso 1 ignoraría `SIGTERM`).

Dentro:

```
$ id
uid=1000(user) gid=1000(user) groups=1000(user)
$ ls /sys/class/net
lo
$ python3 -c 'import socket; socket.create_connection(("1.1.1.1", 80), timeout=3)' 2>&1 | tail -1
OSError: [Errno 101] Network is unreachable
$ cat /proc/1/comm
docker-init
```

Solo la interfaz de *loopback*: no hay red a la que salir.

### Barrera 2: enlaces simbólicos

`infection` contiene `passwd_link.txt` → `/etc/passwd`. Tiene extensión
`.txt`: si se siguiera, el programa cifraría `/etc/passwd` (aquí fallaría por
permisos, pero como root no). En el capítulo 3 ya se vio que ni ese enlace ni
`etc_link` se tocaron:

```
$ ls -l infection/passwd_link.txt infection/etc_link
lrwxrwxrwx 1 user user  4 Dec 12 12:45 infection/etc_link -> /etc
lrwxrwxrwx 1 user user 11 Dec 12 12:45 infection/passwd_link.txt -> /etc/passwd
```

`os.walk` no entra en enlaces a carpetas (por defecto) y el programa salta los
enlaces a archivos.

¿Y si el enlace es la propia `~/infection`? Se prueba con otro `HOME`:

```
$ mkdir -p /tmp/h && ln -s /etc /tmp/h/infection
$ HOME=/tmp/h stockholm -k mi-clave-de-prueba-123; echo "exit $?"
stockholm: /tmp/h/infection is a symbolic link: refusing to follow it
exit 1
$ rm -rf /tmp/h
```

### Barrera 3: sin carpeta, no hace nada

```
$ mkdir -p /tmp/h; HOME=/tmp/h stockholm; echo "exit $?"; ls -A /tmp/h; rm -rf /tmp/h
stockholm: folder /tmp/h/infection not found
exit 1
```

`ls -A` no muestra nada: la carpeta se comprueba **antes** de crear la clave,
así que no deja un `stockholm.key` para nada.

Para dejar `~/infection` como al principio:

```
$ /opt/stockholm/make_infection.sh
~/infection recreated: 27 files, 2 symbolic links.
```

---

## Epílogo

### El programa, por partes

| Parte | Qué hace | Qué problema resuelve |
|---|---|---|
| `is_target` | Extensión en minúsculas dentro de la lista de 178. | Qué archivos (cap. 1). |
| `derive_key`, `encrypt`, `decrypt` | scrypt + AES-256-GCM, formato `STKHLM1 \| sal \| nonce \| cifrado \| tag`. | Ilegible, recuperable solo con la clave, clave mala detectada (cap. 2 y 3). |
| `walk` | `os.walk` recorre subcarpetas, no sigue enlaces a carpetas, salta enlaces a archivos y los temporales `.stockholm_`. | Nada fuera de la carpeta (cap. 6). |
| `infection_folder` | Exige que `~/infection` exista y **no sea un enlace**. | Cap. 6. |
| `write_file` | Temporal en la misma carpeta + `os.replace` (atómico). | Nunca un archivo a medias (cap. 4). |
| `replace_file` | No sobrescribe un destino existente; borra el origen o, si no puede, el destino; conserva permisos. | Nunca dos copias ni datos pisados (cap. 4). |
| `get_key` | `-k` → esa clave; si no, `~/stockholm.key`; si no existe, una aleatoria de 32 caracteres (permisos 600). | Una segunda ejecución no pierde la clave (cap. 5). |
| `infect` / `reverse` | El bucle. Cada error se muestra y **se sigue con el siguiente**; código 1 si hubo alguno. `reverse` salta (sin error) los `.ft` sin cabecera `STKHLM1` (`is_stockholm_file`). | No pararse nunca (cap. 5); un `.ft` ajeno no es un fallo (cap. 4). |
| `Output` | Imprime salvo con `-s`; si la salida se cierra, sigue en silencio. | `-s` y `\| head` (cap. 5). |
| `main` | Opciones (`-r` y `-k` incompatibles), comprueba `~/infection` antes de nada, convierte cualquier excepción en mensaje. | Sin *tracebacks*. |

Límite: los archivos se cifran en memoria; los de más de 1 GiB se rechazan con
un error (no hacen falta para el proyecto). Y scrypt cuesta: cifrar los 22
archivos de prueba lleva menos de un segundo (`time stockholm -s -k …` dio
`real 0m0.680s` en esta máquina), pero con 10.000 archivos serían minutos.

---

### Cómo se ha comprobado (`make test`)

*Anfitrión*:

```
$ make test
docker exec stockholm /opt/stockholm/test.sh
== options
  PASS  -h shows the help
...
== errors never stop the program
  PASS  unreadable file: reported
  PASS    ...the others are still encrypted
  PASS    ...exit code 1, no traceback
  PASS  no ~/infection: clear error, exit 1
  PASS    ...and no key file is created
  PASS  ~/infection as a link: refused

55 passed, 0 failed. (~/infection has been recreated)
```

`make demo` hace lo mismo de forma guiada: recorre cada requisito del
enunciado, enseña el comando exacto y qué mirar en la salida (para la
corrección).
Cubre lo mismo que esta guía de forma automática: opciones (`-h`, `-v`,
errores), cifrado (22 archivos, subcarpetas, ocultos, mayúsculas, otras
extensiones intactas, `.ft` sin renombrar, enlaces no seguidos, contenido
realmente cifrado, cabecera, segunda pasada sin `.ft.ft`), reverso (clave mala
detectada y archivos intactos, restauración **idéntica byte a byte** con
`sha256sum`, código 0 con `already.ft` saltado), archivos dañados (cortado o
modificado: error y código 1), modo silencioso (ni siquiera errores), clave generada, salida
cerrada, archivo sin permisos, sin `~/infection` y `~/infection` como enlace.
Recrea `~/infection` al empezar y al terminar.

### Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué AES-256-GCM? | Estándar, seguro, y autenticado: detecta clave mala o archivo modificado (con CTR o CBC, una clave mala da basura sin avisar). |
| ¿Qué es el nonce? | Número aleatorio de 12 bytes por archivo; con la misma clave nunca debe repetirse. |
| ¿Para qué scrypt y la sal? | Convertir el texto en una clave de 32 bytes, distinta por archivo, y hacer cara la fuerza bruta. |
| ¿Por qué el `.ft` ocupa 51 bytes más? | Cabecera (7) + sal (16) + nonce (12) + tag (16). GCM no añade relleno. |
| ¿Dónde está la clave? | La da el usuario (`-k`) o queda en `~/stockholm.key`. Un ransomware real la enviaría al atacante. |
| ¿No es inseguro pasar la clave como argumento? | Sí: queda en el historial de la shell y se ve en `ps`. El enunciado lo pide así (`-r CLAVE`); en un programa real se leería de un archivo o se pediría sin eco. |
| ¿Se puede descifrar sin la clave? | No en la práctica: habría que romper AES-256 o adivinar la clave pasando por scrypt. |
| ¿Por qué `.ft` no se cifra dos veces? | `.ft` no está en la lista de WannaCry, y así nunca hay `x.ft.ft`. |
| El enunciado dice "renombrar todos los archivos de la carpeta". ¿Por qué no se renombran `README.md` o `config.ini`? | Porque también dice que solo actúa sobre las extensiones de WannaCry: solo se renombran los que se cifran. |
| ¿Qué pasa con un enlace a `/etc/passwd`? | Se salta: no se siguen enlaces. |
| ¿Y si me equivoco de clave con `-r`? | GCM falla, se muestra "wrong key" y el archivo sigue cifrado. |
| ¿Cómo te proteges de un ransomware? | Copias de seguridad desconectadas, parches (WannaCry usaba un fallo ya parcheado), mínimos privilegios, no abrir adjuntos dudosos, desactivar SMBv1. |
| ¿Cómo se detuvo WannaCry? | Comprobaba un dominio "interruptor" (*kill switch*); Marcus Hutchins lo registró y el malware dejó de cifrar. |

---

### Para qué sirve en el mundo real

**Caso de uso.** Entender **cómo opera un ransomware** por dentro: qué ficheros
cifra, cómo los selecciona por extensión (aquí, las de WannaCry), cómo renombra
y cómo se podría pedir y verificar un rescate. Se construye para poder
**defenderse**, responder a incidentes y crear detección (enlaza directamente
con [Iron Dome](../../Iron_Dome/)).

**Quién la usa.** Analistas de malware, *blue team* / respuesta a incidentes y
desarrolladores de soluciones antiransomware (EDR).

**Dónde SÍ y dónde NO.** Sí: **solo** en un laboratorio aislado y con datos
propios, que es justo como está montado este proyecto (`~/infection`). No:
jamás contra sistemas ajenos — sería un delito grave.

**Por qué importa aprenderlo.** No se puede defender lo que no se entiende.
Construir un ransomware "de juguete" enseña exactamente los puntos donde un
defensor lo detecta y lo corta: copias de seguridad, señuelos (*honeypots*) y
monitorización del cifrado masivo de archivos.
