# stockholm: cómo funciona, y qué responder en la defensa

Programa: [`stockholm`](../stockholm). Un *ransomware* inofensivo: cifra los
archivos de `~/infection` con extensiones de WannaCry, les añade `.ft`, y con
`-r CLAVE` los devuelve a su estado original.

---

## 0. Qué es un ransomware (y en qué se diferencia este)

Un ransomware cifra los archivos de la víctima y pide un rescate a cambio de la
clave. WannaCry (mayo de 2017) además se propagaba solo por la red usando
EternalBlue (fallo de SMBv1, MS17-010) y afectó a más de 200.000 equipos.

Este programa hace solo la parte de cifrar, y con límites:

| Ransomware real | stockholm |
|---|---|
| Recorre todo el disco y unidades de red | Solo `~/infection` |
| Se propaga por la red | Sin red: el contenedor tiene `network_mode: none` |
| La clave la tiene el atacante | La clave la eliges tú o queda en `~/stockholm.key` |
| Borra copias de seguridad (*shadow copies*) | Nada fuera de la carpeta |

## 1. Entorno: por qué Docker

El enunciado obliga a usar una VM o Docker. Con Docker:
- El programa corre **dentro del contenedor**, como un usuario normal (`user`),
  sobre sus propios archivos de prueba. No hay volúmenes: **no puede tocar
  nada del anfitrión**.
- `network_mode: none`: sin red.
- `init: true`: el proceso 1 es `tini`, así `docker stop` para al momento
  (`sleep` como proceso 1 ignoraría `SIGTERM`).
- `make test` ejecuta 49 comprobaciones automáticas.

## 2. Las extensiones de WannaCry

WannaCry lleva dentro del binario la lista de extensiones que cifra. La que usa
el programa son las **178** extraídas del binario (lista publicada en el
*factsheet* de la comunidad sobre WannaCrypt0r). Symantec habla de "176 tipos"
sin publicar cuáles. Incluye documentos (`.doc`, `.pdf`, `.txt`), hojas de
cálculo, imágenes, audio y vídeo, comprimidos (`.zip`, `.tar`, `.7z`), bases de
datos (`.sql`, `.sqlite3`), código (`.c`, `.sh`, `.java`; `.py` no está),
claves y certificados (`.key`, `.pem`, `.p12`) y discos de máquinas virtuales
(`.vmdk`, `.vdi`).

Se compara en **minúsculas**: `BACKUP.ZIP` también se cifra (WannaCry tenía
`.ARC` y `.PAQ` en mayúsculas). La extensión es lo que va tras el último
punto: `foto.tar.gz` → `.gz`.

## 3. La criptografía (lo que más se pregunta)

### AES-256-GCM
- **AES**: cifrado simétrico estándar (NIST, 2001), el más usado y estudiado.
  256 = tamaño de la clave en bits.
- **GCM**: modo de operación **autenticado** (AEAD). Además de cifrar, calcula
  una **etiqueta** (*tag*) de 16 bytes. Al descifrar se comprueba: si la clave
  es incorrecta o el archivo se ha modificado, falla (`InvalidTag`) en lugar de
  devolver basura. Por eso el programa sabe decir "wrong key" y **no estropea**
  los archivos.
- Necesita un **nonce** (número que no se repite) de 12 bytes. Es aleatorio
  para cada archivo. Nunca se repite clave + nonce, que es la única regla
  crítica de GCM.

### scrypt: de la clave de texto a la clave AES
La clave que escribe el usuario es texto (mín. 16 caracteres), pero AES-256
necesita exactamente 32 bytes aleatorios. **scrypt** es una función de
derivación de claves (KDF):
- Mezcla la clave con una **sal** aleatoria de 16 bytes, distinta para cada
  archivo → **cada archivo tiene su propia clave AES**.
- Es **lenta y gasta memoria a propósito** (`n=2^14, r=8, p=1`: unos 16 MB y
  ~50 ms). Probar millones de claves por fuerza bruta resulta carísimo.

### Formato del archivo `.ft`
```
STKHLM1 (7) | sal (16) | nonce (12) | texto cifrado (= tamaño original) | tag (16)
```
- La cabecera `STKHLM1` identifica los archivos del programa: con `-r`, un
  `.ft` que no la tiene se rechaza (`already.ft` en las pruebas). Además va
  como **datos asociados** (AAD) de GCM: también está autenticada.
- Sal y nonce no son secretos: se guardan en claro, hacen falta para descifrar.

### ¿Por qué la librería `cryptography`?
El enunciado permite librerías (openssl, libsodium) si se justifica.
`cryptography` es la librería de referencia en Python y usa **OpenSSL** por
debajo. Implementar AES a mano sería inseguro (errores sutiles, ataques de
canal lateral). Lo propio es la lógica: recorrer, filtrar, formato, claves,
escritura segura.

> **Pregunta típica:** "¿Por qué no AES-CBC?" CBC no autentica: con una clave
> mala devuelve basura y no te enteras; y sin MAC es vulnerable a *padding
> oracle*. GCM cifra y autentica a la vez. Alternativa igual de buena:
> ChaCha20-Poly1305 (la que usa libsodium).

## 4. El programa, por partes

| Parte | Qué hace |
|---|---|
| `Output` | Imprime, salvo con `-s` (nada en absoluto, ni errores). Si la salida se cierra (`stockholm \| head`), sigue en silencio en vez de fallar. |
| `derive_key`, `encrypt`, `decrypt` | La criptografía de la sección 3. |
| `infection_folder` | Exige que `~/infection` exista y **no sea un enlace simbólico** (si apuntara a `/etc`, se cifraría `/etc`). |
| `walk` | `os.walk` recorre subcarpetas. No sigue enlaces a carpetas (por defecto) y **salta los enlaces a archivos**: nada fuera de la carpeta. |
| `is_target` | Extensión en minúsculas dentro de la lista. |
| `write_file` | Escribe en un temporal de la misma carpeta y lo renombra (`os.replace`, atómico): nunca queda un archivo a medias. |
| `replace_file` | Crea el destino y borra el origen. No sobrescribe nada que ya exista. Si no puede borrar el origen, borra el destino: nunca quedan la copia en claro y la cifrada juntas. Conserva los permisos. |
| `get_key` | `-k` → esa clave; si no, la de `~/stockholm.key`; si no existe, crea una aleatoria de 32 caracteres (`secrets`, permisos 600). Reutilizarla evita que una segunda ejecución pierda la clave de la primera. |
| `infect` / `reverse` | El bucle sobre los archivos. Cada error (permisos, clave mala, archivo grande) se muestra y **se sigue con el siguiente**. Código de salida 1 si hubo alguno. |
| `main` | Opciones. `-r` y `-k` son incompatibles. Comprueba `~/infection` antes de nada (así no crea una clave si no hay carpeta). Cualquier excepción inesperada se convierte en un mensaje: nunca un *traceback*. |

Límite: los archivos se cifran en memoria; los de más de 1 GiB se rechazan con
un error (no hacen falta para el proyecto).

## 5. Comprobaciones (`make test`)

Opciones (`-h`, `-v`, errores), cifrado (22 archivos, subcarpetas, ocultos,
mayúsculas, otras extensiones intactas, `.ft` sin renombrar, enlaces no
seguidos, contenido realmente cifrado, segunda pasada sin `.ft.ft`), reverso
(clave mala detectada y archivos intactos, restauración **idéntica byte a byte**
con `sha256sum`), modo silencioso (ni una línea, ni siquiera errores), clave
generada, salida cerrada, archivo sin permisos, sin `~/infection`, y
`~/infection` como enlace.

## 6. Preguntas que te pueden hacer

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué AES-256-GCM? | Estándar, seguro, y autenticado: detecta clave mala o archivo modificado. |
| ¿Qué es el nonce? | Número aleatorio de 12 bytes por archivo; con la misma clave nunca debe repetirse. |
| ¿Para qué scrypt y la sal? | Convertir el texto en una clave de 32 bytes, distinta por archivo, y hacer cara la fuerza bruta. |
| ¿Dónde está la clave? | La da el usuario (`-k`) o queda en `~/stockholm.key`. Un ransomware real la enviaría al atacante. |
| ¿No es inseguro pasar la clave como argumento? | Sí: queda en el historial de la shell y se ve en `ps`. El enunciado lo pide así (`-r CLAVE`); en un programa real se leería de un archivo o se pediría sin eco. |
| ¿Se puede descifrar sin la clave? | No en la práctica: habría que romper AES-256 o adivinar la clave pasando por scrypt. |
| ¿Por qué `.ft` no se cifra dos veces? | `.ft` no está en la lista de WannaCry, y así nunca hay `x.ft.ft`. |
| ¿Qué pasa con un enlace a `/etc/passwd`? | Se salta: no se siguen enlaces. |
| ¿Y si me equivoco de clave con `-r`? | GCM falla, se muestra "wrong key" y el archivo sigue cifrado. |
| ¿Cómo te proteges de un ransomware? | Copias de seguridad desconectadas, parches (WannaCry usaba un fallo ya parcheado), mínimos privilegios, no abrir adjuntos dudosos, desactivar SMBv1. |
| ¿Cómo se detuvo WannaCry? | Comprobaba un dominio "interruptor" (*kill switch*); Marcus Hutchins lo registró y el malware dejó de cifrar. |

---

## Para qué sirve en el mundo real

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
