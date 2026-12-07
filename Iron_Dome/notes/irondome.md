# irondome: cómo funciona, y qué responder en la defensa

Programa: [`irondome`](../irondome). Un demonio que vigila el sistema y avisa
en `/var/log/irondome/irondome.log` cuando ve lo que haría un ransomware:
leer mucho disco, cifrar a lo bestia, y dejar archivos con contenido aleatorio.

---

## 0. La idea

No hay una forma infalible de parar un ransomware (lo dice el enunciado), pero
sí deja **huellas** mientras trabaja:

| Huella | Por qué la deja | Alerta |
|---|---|---|
| Lee muchísimo disco | Tiene que leer cada archivo para cifrarlo | `[disk-read]` |
| Gasta mucha CPU en criptografía | Cifrar es cálculo puro | `[crypto]` |
| Los archivos pasan a parecer aleatorios | Un buen cifrado es indistinguible del ruido | `[entropy]` |
| Muchos archivos cambian a la vez | Recorre carpetas enteras | `[ransomware]` |

Cada una por separado puede ser normal (una copia de seguridad lee mucho,
`ssh` cifra, un `.zip` es aleatorio). Juntas y en poco tiempo, no.

## 1. Requisitos del enunciado y cómo se cumplen

| Requisito | Cómo |
|---|---|
| Solo como root | `os.geteuid() != 0` → error y salida 1. Hace falta para leer `/proc` de todos los procesos y escribir en `/var/log`. |
| Nunca más de 100 MB | `setrlimit(RLIMIT_AS, 100 MB)`: el kernel niega cualquier reserva por encima. Además, si el RSS pasa del 80 %, olvida la mitad de las entropías guardadas y baja el tope de archivos (Python casi nunca devuelve memoria al sistema, así que se trata de no seguir creciendo). Las estructuras tienen tope (50.000 archivos). Usa unos 14 MB (`make status`). |
| No parar nunca | Bucle principal con `try/except` que registra el error y sigue. `MemoryError` → libera memoria. `SIGHUP` ignorado. |
| Demonio en segundo plano | Doble `fork` + `setsid` (ver 2). |
| Rutas como argumento, varias, o una por defecto | `irondome [RUTA...]`; sin argumentos, `/home`. Pueden ser carpetas o archivos sueltos. |
| Alertas en `/var/log/irondome/irondome.log` | `logging` con formato `fecha ALERT [tipo] mensaje`. |
| Batería de pruebas | `make test`: 51 comprobaciones. |

### ¿Por qué Docker si el enunciado dice VM?
El programa es un demonio Linux normal, sin dependencias: funciona igual en
una VM (basta copiar `irondome`). El contenedor es el **entorno de pruebas**:
mismo sistema para todos, con `openssl`, un usuario no root y un disco ext4
real en `/data` para medir lecturas. `init: true` hace que `tini` sea el
proceso 1 y adopte al demonio, como `systemd`/`init` en una VM.
**Si el evaluador exige VM**: se instala Debian, se copia `irondome` y
`tools/`, y `test.sh` funciona igual (necesita `/data` en un disco real).

## 2. Cómo se hace un demonio

1. **Primer `fork`**: el proceso original espera en una tubería y el hijo
   sigue. Así la terminal recupera el prompt, y si el demonio falla al
   arrancar (ya hay otro, no puede escribir el log), el error **llega a la
   terminal** por la tubería.
2. **`setsid()`**: nueva sesión, **sin terminal de control** (cerrar la
   terminal no lo mata).
3. **Segundo `fork`**: el nieto ya no es líder de sesión, así que nunca puede
   volver a adquirir una terminal. El hijo intermedio sale y el nieto queda
   **huérfano: lo adopta init** (PID 1).
4. `chdir("/")` (no bloquear el desmontaje de ningún disco), `umask`, y
   stdin/stdout/stderr a `/dev/null`.
5. **Archivo de PID** `/run/irondome.pid` con `flock`: mientras corre está
   bloqueado, así que una segunda instancia falla ("already running"). Con un
   cerrojo no hay archivos de PID "huérfanos" tras un cuelgue: el kernel
   suelta el cerrojo cuando el proceso muere.
6. `prctl(PR_SET_NAME)`: aparece como `irondome` en `ps` y no como `python3`.
7. `SIGTERM`/`SIGINT` → termina limpiamente y borra el archivo de PID.
   `irondome --stop` manda `SIGTERM` al PID del archivo, **solo si el archivo
   sigue bloqueado**. Si el demonio murió con `kill -9`, el archivo se queda
   y ese PID puede ser ya de otro proceso: sin la comprobación, `--stop`
   mataría a un inocente. El hijo que hace las copias cierra su copia del
   cerrojo por lo mismo.

## 3. Lectura abusiva de disco

Cada segundo lee `/proc/<pid>/io` de **todos** los procesos:
- `read_bytes`: bytes que el proceso ha hecho leer **del disco**.
- `rchar`: todo lo que ha leído con `read()`, incluida la caché, tuberías...

Se usa `read_bytes`: es la lectura real de disco. Si la media de los últimos
3 segundos supera 50 MB/s (`--read-limit`), alerta con PID, nombre y comando.

Dos detalles que salieron en las pruebas:
- **Las lecturas desde la caché no cuentan** como disco (`read_bytes` = 0):
  leer un archivo por segunda vez no toca el disco. Por eso la prueba usa
  `O_DIRECT`, que se salta la caché. Es correcto: el enunciado habla de abuso
  del *disco*.
- **Los hijos terminados**: cuando un padre recoge a un hijo que ha terminado
  (`wait`), Linux **suma las lecturas del hijo al padre**. El shell parecía
  leer 4.500 MB/s de golpe. Por eso, si un hijo de un proceso acaba de morir,
  ese segundo no cuenta para el padre.

Los procesos se identifican por `(PID, hora de inicio)`: si un PID se
reutiliza no se mezclan los datos.

## 4. Actividad criptográfica intensa

No se puede ver "qué instrucciones" ejecuta un proceso sin herramientas como
`perf`. La heurística es:

**CPU alta** (≥ 50 % de un núcleo durante 3 s, de `utime + stime` en
`/proc/<pid>/stat`) **y** una de estas dos:
- es una **herramienta de cifrado** conocida (`openssl`, `gpg`, `ccrypt`,
  `7z`, `cryptsetup`...), o
- tiene **cargada una librería criptográfica**: se busca en
  `/proc/<pid>/maps` (`libcrypto`, `libsodium`, `libgcrypt`, `libnettle`,
  `libgnutls`, `libmbedcrypto`...). Así se detecta también un programa propio,
  por ejemplo en Python con `hashlib` o `cryptography` (Stockholm), que usan
  `libcrypto` por debajo.

Un proceso que gasta CPU **sin** librerías de cifrado (`yes`, un bucle) no
alerta: es la prueba de "falso positivo".

Limitación: un ransomware que implemente AES a mano, sin librerías, solo se
vería por las otras alertas (disco y entropía). Por eso son tres.

## 5. Entropía

### Qué es
La **entropía de Shannon** mide lo impredecible que es un contenido:
`H = -Σ p(b) · log2 p(b)` sobre los 256 valores posibles de un byte.
- 0 bits/byte: siempre el mismo byte.
- Texto: 4-5 bits/byte (pocas letras, muy repetidas).
- Comprimido o **cifrado**: casi 8 (todos los bytes igual de probables).

Se calcula con los primeros 64 KB de cada archivo (suficiente y rápido). Por
debajo de 1 KB no se mide: con tan pocos bytes la cifra no es fiable.

### Cuándo alerta
- Al arrancar, **recorre** las rutas y guarda la entropía de cada archivo.
- Con **inotify** (llamadas `inotify_init1` / `inotify_add_watch` de libc
  vía `ctypes`) el kernel avisa al instante cuando un archivo se termina de
  escribir (`IN_CLOSE_WRITE`), se mueve, se crea o se borra, sin tener que
  recorrer todo una y otra vez. Las carpetas nuevas se vigilan también.
- **Carpeta renombrada** (`mv fotos fotos_2024`): sus archivos conservan la
  entropía que tenían (se emparejan con la *cookie* que inotify da a las dos
  mitades del renombrado), así que no salen como "archivos nuevos". Si la
  carpeta sale de las rutas vigiladas, se dejan de vigilar sus subcarpetas.
- **Archivo reescrito**: si pasa a ≥ 7,5 y sube al menos 1,0 → alerta
  (`4.31 -> 7.98`).
- **Archivo sustituido**: un ransomware suele escribir `a.txt.locked` y
  borrar `a.txt`. El archivo nuevo no tiene entropía previa, así que se busca
  un archivo borrado hace poco en la misma carpeta cuyo nombre sea el
  principio del nuevo (o tenga la misma base) y se comparan: `a.txt ->
  a.txt.locked`. Los archivos nuevos se juzgan 1 segundo después, cuando el
  original ya se ha borrado; los temporales que desaparecen enseguida
  (`.stockholm_xxx`) ni se miran.
- **Archivo nuevo** con entropía alta que no tiene extensión de formato
  comprimido (`.zip`, `.jpg`, `.mp4`, `.pdf`...) → alerta.
- **Ráfaga**: 5 alertas de entropía en 10 s → `[ransomware]`.

## 6. El log

```
2026-12-07 01:42:03 ALERT [ransomware] 5 files look encrypted in less than 10 s: possible ransomware activity
2026-12-07 01:42:07 ALERT [crypto] pid 196 (openssl): openssl enc -aes-256-ctr ... crypto tool at 99% CPU for 3 s
```
- Una misma alerta (mismo proceso y tipo) como mucho cada 30 s: no se llena
  el disco.
- El comando del proceso se escribe **en una línea y solo con caracteres
  imprimibles**: un proceso con un salto de línea en sus argumentos podría
  inventar líneas falsas en el log (*log injection*). Hay una prueba para
  ello.

## 7. Bonus: copias incrementales

`--backup-interval SEGUNDOS` → cada intervalo, una instantánea en
`~/backup/AAAAMMDD-HHMMSS/` (el HOME del usuario que lanzó el programa; con
`sudo`, el del usuario real).
- **Incremental con enlaces duros** (como `rsync --link-dest` o Time
  Machine): si un archivo tiene el mismo tamaño y fecha que en la instantánea
  anterior, en vez de copiarlo se crea un **enlace duro** al mismo inodo. Cada
  instantánea parece completa, pero solo ocupa lo que ha cambiado.
- `latest` apunta a la última. Se escribe en `<fecha>.partial` y se renombra
  al terminar: nunca queda una copia a medias con nombre de buena. Se guardan
  las 20 últimas.
- Se hace en un **proceso hijo** (`fork`): la vigilancia no se para mientras
  copia. Sus lecturas no cuentan como abuso de disco.
- La carpeta `backup` se excluye de la vigilancia y de las copias.
- Las copias conservan el dueño del original, pero `~/backup` es de root
  (modo 700): un ransomware que corra como el usuario no puede cifrarlas.
  Para restaurar hace falta `sudo`.
- Si se para el demonio a mitad de una copia, se interrumpe y su
  `.partial` se borra en la siguiente.

> **¿Protege de un ransomware?** De uno que cifre los archivos sí: las
> instantáneas antiguas no se tocan (son otros inodos). De uno que tenga root
> no: podría borrar `~/backup`. Lo seguro son copias fuera de la máquina.

## 8. Pruebas (`make test`)

Opciones y errores (no root, ruta inexistente), demonio (vuelve el prompt,
PID, padre = init, sin terminal, no líder de sesión, nombre, una sola
instancia, límite de memoria), sin falsas alarmas (texto, `.zip`, CPU sin
cifrado), entropía (reescrito, sustituido, carpeta nueva, ráfaga), criptografía
(`openssl`, Python con `hashlib`, falso positivo), disco (`O_DIRECT` sí,
caché no), *log injection*, carpetas renombradas o sacadas de la ruta,
robustez (`SIGHUP`, carpeta borrada, memoria), parada (`--stop`, `SIGTERM`,
archivo de PID abandonado), ruta por defecto y copias incrementales (inodos
compartidos y copiados, dueño, copia interrumpida).

## 9. Preguntas que te pueden hacer

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué Python? | Rápido de leer y suficiente: el trabajo pesado (inotify, `/proc`) lo hace el kernel. Sin librerías externas. |
| ¿Cómo limitas la memoria? | `RLIMIT_AS` de 100 MB, estructuras con tope, y vigilancia del propio RSS. |
| ¿Por qué doble fork? | Para que el demonio no sea líder de sesión y nunca pueda tener terminal. |
| ¿Por qué `read_bytes` y no `rchar`? | `rchar` cuenta caché, tuberías y sockets; `read_bytes` es disco de verdad. |
| ¿Qué es la entropía? | Lo impredecible que es un contenido: texto ~4,5, cifrado ~8 bits/byte. |
| ¿Por qué no alertas con un `.zip`? | Un comprimido es aleatorio por naturaleza: se excluyen esas extensiones para archivos nuevos. |
| ¿Cómo sabes que es criptografía? | CPU alta + herramienta de cifrado o librería criptográfica en `/proc/<pid>/maps`. |
| ¿Por qué inotify y no recorrer cada X segundos? | Es instantáneo y no gasta disco: el kernel avisa de cada cambio. |
| ¿Qué pasa si hay demasiadas carpetas? | Si se supera `fs.inotify.max_user_watches`, se registra un error y sigue con lo que tiene. |
| ¿Puede saltárselo un ransomware? | Sí: cifrando despacio, sin librerías, o solo el principio de cada archivo. Por eso se combinan varias señales; ninguna defensa es perfecta. |
| ¿Cómo se usaría en serio? | Como servicio de `systemd`, con alertas enviadas fuera de la máquina y una respuesta automática (parar el proceso). |

---

## Para qué sirve en el mundo real

**Caso de uso.** Es el **lado defensivo** de [Stockholm](../../Stockholm/):
detectar en un host actividad típica de ransomware (cifrado masivo, creación de
muchos ficheros, picos de E/S) y **responder** — alertar y mantener copias de
seguridad. Es el concepto base de un EDR / antiransomware.

**Quién la usa.** *Blue team*, SOC, administradores de sistemas e ingenieros de
detección.

**Dónde se usa.** En *endpoints* y servidores que quieres proteger y vigilar.

**Por qué importa aprenderlo.** Aprendes a instrumentar un sistema Linux
(`inotify`, límites de CPU/E/S, *backups* incrementales) y, sobre todo, a pensar
en **detección y respuesta**, no solo en prevención: asumir que algo entrará y
tener con qué verlo y recuperarte.
