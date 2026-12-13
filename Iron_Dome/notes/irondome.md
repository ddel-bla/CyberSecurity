# irondome: cómo notar un ransomware mientras trabaja

Esta guía es un diario: no parte de la solución, sino del camino que se
recorre delante del problema. Qué se le pide al programa, qué hace de verdad
un ransomware (se lanza uno simulado y se mira), qué hipótesis de detección
sale de cada observación y cómo se comprueba (el ataque **sí** alerta, el
trabajo normal **no**). Cada paso empieza en un problema que dejó el
anterior; cada intento que falla se enseña con su salida real y la decisión
que provocó.

Programa: [`irondome`](../irondome) (Python 3, solo biblioteca estándar).

**Dónde se ejecutan los comandos.** Los `make ...` se lanzan en el host, desde
la carpeta `Iron_Dome/`. Todo lo demás (las líneas con `$`) se escribe
**dentro del contenedor**, en la terminal que abre `make shell` (root, en
`/root`). Las secciones van en orden: algunas dependen del estado que deja la
anterior, y cuando hace falta se dice cómo volver a empezar.

Todas las salidas son reales. Cambian de una ejecución a otra: las fechas y
horas, los PID, los números de inodo, los nombres de las instantáneas, los MB/s
y el % de CPU, y el segundo decimal de la entropía de los datos aleatorios
(7,95 a 7,99).

**Copias de laboratorio.** Para reproducir un primer intento que falla, sin
tocar el programa, se copia `irondome` a `/tmp` con una pieza anulada
(`cp /usr/local/bin/irondome /tmp/ird_algo` y un `sed` sobre la copia). Cada
vez se dice qué pieza falta. El programa de verdad no cambia.

---

## 0. El enunciado

**Qué se pide.** Un programa `irondome` para Linux que:

- solo se ejecuta como **root**, nunca pasa de **100 MB** de memoria y **no
  se para** pase lo que pase;
- corre en segundo plano como **demonio**;
- vigila las rutas que se le pasan como argumento (varias, o una **por
  defecto**, sugiriendo cuáles importan);
- detecta **lectura abusiva de disco**, **uso intensivo de criptografía** y
  **cambios de entropía** en los archivos;
- escribe las alertas en `/var/log/irondome/irondome.log`;
- trae una **batería de pruebas** que compruebe todo lo anterior.

Bonus: copias de seguridad **incrementales** en una carpeta del HOME del
usuario, cada cierto intervalo configurable.

**Qué tenemos.** Un Linux con Python 3 (en un contenedor, sección 1) y la
idea de que "ransomware" significa "cifra tus archivos". Nada más.

**Qué no sabemos todavía.**

- Qué le pasa a un archivo cuando lo cifra un ransomware y cómo se mide eso.
- Qué huellas deja el **proceso** que cifra (CPU, librerías, lecturas).
- Cómo se vigilan archivos sin recorrerlos una y otra vez.
- Cómo se hace un demonio que no muera y no pase de 100 MB.

El propio enunciado admite que no hay forma infalible de parar un ransomware.
La pregunta es más modesta: **¿cómo se nota uno mientras trabaja?**

## 1. El laboratorio

```sh
make          # construye la imagen y arranca el contenedor "irondome"
make shell    # terminal de root dentro del contenedor
```

Dentro hay una **víctima** y un **atacante**:

- `/home/user/documents`: archivos de un usuario normal (texto, CSV, código) y
  algunos comprimidos (`photo.jpg`, `backup.zip`, `archive/keys.bin`). Los
  crea `/opt/irondome/make_data.sh`, que también sirve para restaurarlos.
- `/opt/irondome/ransomware.sh`: un ransomware de juguete.

```
$ cat /opt/irondome/ransomware.sh
...
find "$1" -type f ! -name '*.locked' | while read -r f; do
    [ "$n" -ge "${2:-1000}" ] && break
    openssl enc -aes-256-cbc -pbkdf2 -pass pass:demo -in "$f" -out "$f.locked"
    rm -f "$f"
    n=$((n + 1))
done
```

Hace lo mismo que Stockholm o WannaCry: por cada archivo, escribe una copia
cifrada `ARCHIVO.locked` y borra el original.

> **¿Por qué Docker si el enunciado pide una VM?** `irondome` es un demonio
> Linux normal, sin dependencias: en una VM basta con copiar `irondome` y
> `tools/` y ejecutarlo como root. El contenedor es el **entorno de pruebas**:
> el mismo sistema para todos, con `openssl`, un usuario que no es root y un
> disco ext4 real montado en `/data` (lo usamos ya en la sección 3, para
> distinguir caché de disco). Con `init: true`, el PID 1 es `tini`
> (`docker-init` en `ps`), que adopta al demonio igual que `init`/`systemd` en
> una VM.

---

## 2. Observación: qué les pasa a los archivos

Se ataca una **copia** de la víctima y se compara antes y después:

```
$ cp -a /home/user/documents /tmp/victima
$ /opt/irondome/ransomware.sh /tmp/victima
$ ls /tmp/victima
archive
backup.zip.locked
budget.csv.locked
notes.md.locked
photo.jpg.locked
projects
report_1.txt.locked
...
report_9.txt.locked
$ head -c 16 /tmp/victima/report_1.txt.locked | od -c
0000000   S   a   l   t   e   d   _   _   u   N   S 351 265 370   J 256
0000020
```

Dos cosas saltan a la vista: **todos** los archivos cambian en un instante, y
su contenido deja de ser texto para parecer **ruido** (tras la cabecera
`Salted__` de `openssl`). "Parecer ruido" se puede medir.

### La entropía

La **entropía de Shannon** mide lo impredecible que es un contenido:
`H = -Σ p(b) · log2 p(b)` sobre los 256 valores posibles de un byte.

- 0 bits/byte: siempre el mismo byte.
- Texto: 4-5 bits/byte (pocas letras, muy repetidas).
- Comprimido o **cifrado**: casi 8 (todos los bytes igual de probables). Un
  buen cifrado es, a propósito, indistinguible del ruido.

Una función de shell que la calcula sobre los primeros 64 KB, como hará
`irondome`:

```sh
entropia() {
  python3 -c 'import sys, math, collections
for f in sys.argv[1:]:
    d = open(f, "rb").read(65536)
    n = len(d)
    print(f"{-sum(c/n * math.log2(c/n) for c in collections.Counter(d).values()):.2f}  {f}")' "$@"
}
```

Antes y después del ataque:

```
$ cd /home/user/documents
$ entropia report_1.txt budget.csv projects/main.c photo.jpg backup.zip archive/keys.bin
4.46  report_1.txt
4.48  budget.csv
4.47  projects/main.c
7.99  photo.jpg
7.99  backup.zip
7.99  archive/keys.bin
$ entropia /tmp/victima/report_1.txt.locked /tmp/victima/budget.csv.locked /tmp/victima/photo.jpg.locked
7.97  /tmp/victima/report_1.txt.locked
7.98  /tmp/victima/budget.csv.locked
7.99  /tmp/victima/photo.jpg.locked
$ rm -rf /tmp/victima
```

**Hipótesis 1**: un archivo cuya entropía **salta** de ~4,5 a ~8 acaba de ser
cifrado.

Y ya aparecen sus dos límites:

- **El valor absoluto no basta.** `photo.jpg` y `backup.zip` están a 7,99 sin
  que nadie los haya tocado: lo que delata el cifrado es el **cambio**, así
  que hace falta saber cuánto valía cada archivo antes.
- **Un archivo ya aleatorio no cambia.** `photo.jpg` pasa de 7,99 a 7,99: su
  cifrado es invisible para esta señal.

## 3. Observación: qué hace el proceso

Los archivos son el resultado; el **proceso** que cifra también deja huellas.
Linux las publica en `/proc/<pid>/`.

### Criptografía: CPU y librerías

Cifrar es cálculo puro. Se compara `openssl` cifrando con `yes`, que también
gasta CPU pero no cifra nada:

```
$ timeout 6 openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null &
$ timeout 6 yes > /dev/null &
$ sleep 3; ps -o pid,pcpu,comm -C openssl,yes
    PID %CPU COMMAND
     67  103 openssl
     68  103 yes
$ grep -o 'libcrypto[^ ]*' /proc/$(pgrep -x openssl)/maps | sort -u
libcrypto.so.3
$ grep -c crypto /proc/$(pgrep -x yes)/maps
0
```

Por CPU son iguales. La diferencia está en `/proc/<pid>/maps` (lo que el
proceso tiene cargado en memoria): `openssl` lleva **`libcrypto`**, `yes` no.
Lo mismo vale para un programa propio, que no se llama `openssl` pero usa la
misma librería por debajo (Python con `hashlib`, como Stockholm):

```
$ python3 -c 'import hashlib, time; time.sleep(3)' &
$ sleep 1; grep -o 'libcrypto[^ ]*' /proc/$!/maps | sort -u
libcrypto.so.3
```

**Hipótesis 2**: CPU alta **y** (herramienta de cifrado conocida **o**
librería criptográfica cargada) = actividad criptográfica intensa.

No se puede ver "qué instrucciones" ejecuta un proceso sin herramientas como
`perf`; esta es la mejor aproximación con lo que da `/proc`.

### Disco: qué cuenta como "leer del disco"

Para cifrar un archivo hay que leerlo entero. `/proc/<pid>/io` tiene dos
contadores de lectura:

- `rchar`: todo lo que el proceso ha pedido con `read()`: caché, tuberías,
  sockets...
- `read_bytes`: lo que ha hecho leer **del disco** de verdad.

Se prepara un archivo grande en el disco real (`/data`) y se lee de dos
formas: normal (justo después de escribirlo, está en la caché de páginas) y
con `O_DIRECT` (`iflag=direct`), que se salta la caché:

```
$ dd if=/dev/urandom of=/data/big bs=1M count=200 status=none
$ bash -c 'cat /data/big > /dev/null; grep -E "^(rchar|read_bytes)" /proc/$$/io'
rchar: 209732960
read_bytes: 0
$ bash -c 'dd if=/data/big of=/dev/null bs=1M iflag=direct status=none; grep -E "^(rchar|read_bytes)" /proc/$$/io'
rchar: 209732960
read_bytes: 209719296
```

(El segundo `read_bytes` puede salir unos KB por encima de 200 MiB: incluye
lo poco que lee el propio `bash`.)

Dos observaciones:

- **La caché no es disco.** Leer 200 MB de la caché deja `read_bytes` a 0.
  El enunciado habla de abuso del *disco*: el contador bueno es `read_bytes`.
- **El padre hereda las lecturas del hijo.** Los contadores que se imprimen son
  los del `bash -c` (`$$`), que no ha leído nada: los 200 MB son de su hijo
  `cat`/`dd`. Cuando un padre recoge (`wait`) a un hijo que ha terminado,
  Linux **suma los contadores del hijo a los del padre**. Para un detector
  que mire cada segundo, el shell parecería leer 200 MB de golpe. (Lo
  comprobaremos en cuanto haya un detector que mire.)

**Hipótesis 3**: un proceso cuyo `read_bytes` crece muy deprisa durante
varios segundos está leyendo el disco de forma abusiva.

---

## 4. ¿Alerta si un archivo vigilado se cifra?

La hipótesis 1 pide dos cosas: saber cuánto valía cada archivo **antes**, y
enterarse de que un archivo ha cambiado. Primer diseño, cada pieza ligada a lo
que vimos en la sección 2:

- **Referencia al arrancar.** Lo que importa es el cambio (`photo.jpg` ya
  estaba a 7,99), así que al arrancar se recorren las rutas y se guarda la
  entropía de cada archivo.
- **inotify, no recorrer cada X segundos.** El ransomware lo cambia todo en un
  instante; recorrer `/home` una y otra vez gasta disco y llega tarde. Con
  inotify (`inotify_init1` / `inotify_add_watch` de libc vía `ctypes`) el
  kernel avisa en cuanto un archivo se termina de escribir
  (`IN_CLOSE_WRITE`), se crea, se mueve o se borra.
- **Umbral: ≥ 7,5 y subida ≥ 1,0.** El texto estaba en ~4,5 y lo cifrado en
  ~7,97: los dos umbrales separan con margen. Exigir la subida evita alertar
  por un `.zip` reescrito (7,99 → 7,99).
- **Muestra de 64 KB.** Para ver si algo parece aleatorio basta el principio
  del archivo (es lo que hacía nuestra función `entropia`), y leer solo eso es
  rápido.

### ¿Trabajo normal sin alertas, cifrado con alertas?

Se empieza con datos y log limpios, y se vigila la carpeta de documentos:

```
$ /opt/irondome/make_data.sh
/home/user/documents recreated: 20 files.
$ rm -f /var/log/irondome/irondome.log
$ irondome /home/user/documents
irondome started (pid 6070), alerts in /var/log/irondome/irondome.log
$ sleep 1; cat /var/log/irondome/irondome.log
2026-12-13 20:05:42 INFO  started (pid 6070), watching: /home/user/documents
2026-12-13 20:05:42 INFO  entropy of 20 file(s) recorded
```

**Trabajo normal: no debe alertar.** Editar un texto, copiar un CSV, guardar
un `.zip` (aleatorio, pero de un formato comprimido):

```
$ cd /home/user/documents
$ echo "una línea más" >> report_1.txt
$ cp budget.csv budget_copia.csv
$ head -c 30000 /dev/urandom > vacaciones.zip
$ sleep 3; grep -c ALERT /var/log/irondome/irondome.log
0
```

Dos matices que ya salen aquí. `budget_copia.csv` y `vacaciones.zip` son
archivos **nuevos**: no tienen referencia. Para ellos no hay "antes", así que
se alerta si su entropía es alta **y** su extensión no es de un formato
comprimido por naturaleza (`.zip`, `.jpg`, `.mp4`, `.pdf`...). Y el archivo
reescrito (`report_1.txt`, con la línea añadida) se vuelve a medir y su
referencia se actualiza.

**Cifrado: debe alertar.** Un archivo reescrito con ruido, y un archivo nuevo
aleatorio sin extensión conocida:

```
$ head -c 8000 /dev/urandom > report_1.txt
$ head -c 6000 /dev/urandom > datos
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 20:05:46 ALERT [entropy] /home/user/documents/report_1.txt: entropy 4.47 -> 7.98 bits/byte, the content now looks encrypted
2026-12-13 20:05:48 ALERT [entropy] new file /home/user/documents/datos: entropy 7.97 bits/byte, looks encrypted
```

`report_1.txt` sale de 4,47 y no de 4,46 por la línea añadida antes. Pero el
ataque de la sección 2 no hace esto: no reescribe `report_1.txt`, crea
`report_1.txt.locked` y borra el original.

### ¿Y si el ransomware crea una copia cifrada y borra el original?

El nuevo `.locked` no tiene referencia. Lo probamos con una copia de
laboratorio en la que `replaced()` (la búsqueda de "qué archivo borrado
sustituye este") devuelve siempre nada: es el diseño anterior, solo con
referencias de archivos existentes. Cifrado con `.locked` y con `.enc` (otra
extensión que un ransomware podría usar):

```
$ irondome --stop; /opt/irondome/make_data.sh
$ python3 /tmp/ird_sinpar /home/user/documents
$ cd /home/user/documents
$ openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_2.txt -out report_2.txt.locked && rm report_2.txt
$ openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_3.txt -out report_3.txt.enc && rm report_3.txt
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:31:45 ALERT [entropy] new file /home/user/documents/report_2.txt.locked: entropy 7.97 bits/byte, looks encrypted
```

Dos fallos. La alerta de `.locked` dice solo "archivo nuevo", sin el salto
4,46 → 7,97, que es lo que de verdad cuenta. Y `report_3.txt.enc` **no
alerta**: `.enc` está entre las extensiones "comprimidas por naturaleza" (como
`.gpg`), así que como archivo nuevo se perdona. Un ransomware que escoja esa
extensión pasaría desapercibido, y cifrar a otra extensión y borrar el
original es justo lo que hace un ransomware.

**Decisión**: un archivo nuevo se compara con su **original**. Si había un
archivo **borrado hace poco en la misma carpeta** cuyo nombre es el principio
del nuevo (`report_3.txt` → `report_3.txt.enc`; también si solo comparten la
base, `notes.txt` → `notes.locked`), el nuevo hereda su entropía anterior. Se
guardan unos segundos los archivos borrados con su entropía. Lo mismo, con el
programa de verdad:

```
$ irondome --stop; /opt/irondome/make_data.sh
$ irondome /home/user/documents
$ cd /home/user/documents
$ openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_2.txt -out report_2.txt.locked && rm report_2.txt
$ openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_3.txt -out report_3.txt.enc && rm report_3.txt
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:31:57 ALERT [entropy] /home/user/documents/report_2.txt -> report_2.txt.locked: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
2026-12-13 19:31:57 ALERT [entropy] /home/user/documents/report_3.txt -> report_3.txt.enc: entropy 4.46 -> 7.96 bits/byte, the content now looks encrypted
```

### ¿Y si el original se borra *después* de que llegue el aviso del nuevo?

El orden de los sucesos importa. `IN_CLOSE_WRITE` del `.locked` llega cuando
`openssl` termina; el `rm` del original llega después. Si miramos el archivo
nuevo **en cuanto** llega su aviso, el original quizá aún no se ha borrado y
no hay pareja. Probamos con otra copia de laboratorio, la que mira el archivo
nuevo sin esperar (espera 0 s en vez de 1 s), contra un ransomware algo más
lento (medio segundo entre cifrar y borrar), con `.enc`:

```
$ python3 /tmp/ird_nodelay /home/user/documents
$ cd /home/user/documents
$ for i in 1 2 3 4; do openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_$i.txt -out report_$i.txt.enc; sleep 0.5; rm report_$i.txt; done
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:32:01 ALERT [entropy] /home/user/documents/report_1.txt -> report_1.txt.enc: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
2026-12-13 19:32:02 ALERT [entropy] /home/user/documents/report_3.txt -> report_3.txt.enc: entropy 4.46 -> 7.98 bits/byte, the content now looks encrypted
```

Cuatro archivos cifrados, dos alertas: los otros dos se miraron antes de que
su original desapareciera, y como `.enc` se perdona, se perdieron. **Decisión**:
los archivos nuevos se juzgan **1 segundo después** de aparecer. Con el
programa de verdad y el mismo bucle:

```
$ irondome /home/user/documents
$ for i in 1 2 3 4; do openssl enc ... -out report_$i.txt.enc; sleep 0.5; rm report_$i.txt; done
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:32:09 ALERT [entropy] /home/user/documents/report_1.txt -> report_1.txt.enc: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
2026-12-13 19:32:09 ALERT [entropy] /home/user/documents/report_2.txt -> report_2.txt.enc: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
2026-12-13 19:32:10 ALERT [entropy] /home/user/documents/report_3.txt -> report_3.txt.enc: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
2026-12-13 19:32:10 ALERT [entropy] /home/user/documents/report_4.txt -> report_4.txt.enc: entropy 4.46 -> 7.97 bits/byte, the content now looks encrypted
```

Las cuatro. (La espera tiene un coste: un ransomware que tarde más de un
segundo en borrar cada original volvería a perderse. Es un límite del diseño,
no uno que hayamos medido.)

### ¿Y los archivos temporales que aparecen y desaparecen?

Muchos programas crean un archivo, lo escriben y lo borran enseguida. Si el
detector los mirara al instante, cualquier temporal con contenido aleatorio
sería una falsa alarma. Probamos con la copia sin espera y con el programa,
creando cuatro temporales de 6 KB aleatorios que se borran a los 0,3 s:

```
$ for i in 1 2 3 4; do head -c 6000 /dev/urandom > tmp_$i; sleep 0.3; rm tmp_$i; done
$ sleep 3; grep ALERT /var/log/irondome/irondome.log        # copia sin espera
2026-12-13 20:03:54 ALERT [entropy] new file /home/user/documents/tmp_1: entropy 7.96 bits/byte, looks encrypted
2026-12-13 20:03:56 ALERT [entropy] new file /home/user/documents/tmp_4: entropy 7.97 bits/byte, looks encrypted
$ sleep 3; grep -c ALERT /var/log/irondome/irondome.log     # programa de verdad
0
```

La espera de 1 s resuelve también esto: un archivo borrado antes de ser
juzgado ni se mira.

### ¿Y si se renombra una carpeta?

`mv archive archivo_2024`. El kernel cuenta un renombrado como "desaparece
una carpeta" y "aparece otra"; los archivos de dentro parecen nuevos. Con una
copia de laboratorio que no relaciona las dos mitades del renombrado:

```
$ python3 /tmp/ird_norename /home/user/documents
$ mv archive archivo_2024; sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:32:21 ALERT [entropy] new file /home/user/documents/archivo_2024/keys.bin: entropy 7.99 bits/byte, looks encrypted
```

Falsa alarma: `keys.bin` ya era aleatorio, y como "archivo nuevo" no tiene
referencia ni extensión de comprimido. **Decisión**: las dos mitades del
renombrado se emparejan con la *cookie* que da inotify, y los archivos
conservan su entropía anterior. Con el programa de verdad:

```
$ irondome /home/user/documents
$ mv archive archivo_2024; sleep 3; grep -c ALERT /var/log/irondome/irondome.log
0
```

Y las carpetas **nuevas** se vigilan también (de lo contrario, un ransomware
que cree una carpeta y escriba dentro pasaría de largo; `make test` lo
comprueba).

¿Y una carpeta que **sale** de las rutas vigiladas? Se dejan de vigilar sus
subcarpetas:

```
$ mv projects /tmp/projects; sleep 1
$ head -c 6000 /dev/urandom > /tmp/projects/datos; sleep 3
$ grep -c ALERT /var/log/irondome/irondome.log
0
```

Es lo esperado: lo que está fuera de las rutas pedidas no es asunto del
demonio.

### Y un detalle más: ¿cuánto mide un archivo para fiarse?

Con muy pocos bytes, la entropía no es fiable. 500 bytes aleatorios:

```
$ head -c 500 /dev/urandom > pequeno       # entropía medida: 7.57
$ sleep 3; grep -c ALERT /var/log/irondome/irondome.log
0
```

Ni 8 (por poca muestra) ni alerta: no se mide por debajo de 1 KB.

### Repetimos la prueba completa

Con las tres piezas juntas (referencia, pareja con el original borrado,
espera de 1 s), desde cero:

```
$ /opt/irondome/make_data.sh; rm -f /var/log/irondome/irondome.log
$ irondome /home/user/documents
$ cd /home/user/documents
$ echo "una línea más" >> report_1.txt
$ cp budget.csv budget_copia.csv
$ head -c 30000 /dev/urandom > vacaciones.zip
$ sleep 3; grep -c ALERT /var/log/irondome/irondome.log
0
$ head -c 8000 /dev/urandom > report_1.txt
$ openssl enc -aes-256-cbc -pbkdf2 -pass pass:x -in report_2.txt -out report_2.txt.locked && rm report_2.txt
$ head -c 6000 /dev/urandom > datos
$ sleep 3; grep ALERT /var/log/irondome/irondome.log
2026-12-13 20:03:09 ALERT [entropy] /home/user/documents/report_1.txt: entropy 4.47 -> 7.98 bits/byte, the content now looks encrypted
2026-12-13 20:03:11 ALERT [entropy] /home/user/documents/report_2.txt -> report_2.txt.locked: entropy 4.46 -> 7.96 bits/byte, the content now looks encrypted
2026-12-13 20:03:11 ALERT [entropy] new file /home/user/documents/datos: entropy 7.96 bits/byte, looks encrypted
```

Ninguna alerta con el trabajo normal y tres con el cifrado, una por cada
forma de cifrar. El demonio sigue en marcha para la sección siguiente.

## 5. ¿Y si cifra muchos archivos a la vez?

Una alerta de entropía suelta puede ser un usuario cifrando un archivo a
propósito. Lo que hace un ransomware es **recorrer carpetas enteras**. De ahí
la cuarta alerta: **5 alertas de entropía en 10 s** → `[ransomware]`.

Se lanza el ransomware de juguete sobre la víctima vigilada (sigue en marcha
el demonio de la sección 4):

```
$ /opt/irondome/ransomware.sh /home/user/documents
$ sleep 3; grep '\[ransomware\]' /var/log/irondome/irondome.log
2026-12-13 20:03:14 ALERT [ransomware] 5 files look encrypted in less than 10 s: possible ransomware activity
$ grep -c '\[entropy\]' /var/log/irondome/irondome.log
19
$ grep -E '\[(crypto|disk-read)\]' /var/log/irondome/irondome.log
$
```

De las 19 alertas de entropía, 3 son de la sección 4 y 16 de este ataque. Ha
cifrado 22 archivos: los 6 que no alertan son los que **ya eran aleatorios**
(`photo.jpg`, `backup.zip`, `keys.bin`, `vacaciones.zip`, `datos` y el
`report_1.txt` ya reescrito). Es el límite visto en la sección 2. La alerta
`[ransomware]` sale una sola vez en este ataque (`grep -c` da 1).

La última línea vacía también enseña algo: este ataque **no** ha disparado
ni `[crypto]` ni `[disk-read]`. Cada `openssl` cifra un archivo de 6 KB y
termina en milisegundos, y los archivos acaban de escribirse (están en la
caché). Contra este ransomware, la única señal es la entropía. Para otros
ransomware, que lean mucho o cifren sin parar, hacen falta las señales del
proceso (sección 3): es lo que construimos ahora.

## 6. ¿Alerta si un proceso cifra o lee el disco sin parar?

Las hipótesis 2 y 3 hablan de procesos, no de archivos. Hace falta mirar
**todos** los procesos cada segundo: se lee `/proc/<pid>/stat` (CPU,
`utime + stime`) y `/proc/<pid>/io` (`read_bytes`) y se calcula, para cada
uno, lo gastado en el último segundo. Cada proceso se identifica por
`(PID, hora de inicio)`: un PID puede reutilizarse (precaución, no
observado), y la hora de inicio evita mezclar los datos de dos procesos
distintos.

Con eso, las reglas salen de la sección 3:

- **`[crypto]`**: CPU ≥ 50 % de un núcleo (`--cpu-limit`) **y** el nombre es
  una herramienta conocida (`openssl`, `gpg`, `ccrypt`, `7z`,
  `cryptsetup`...) **o** `/proc/<pid>/maps` contiene una librería
  criptográfica (`libcrypto`, `libsodium`, `libgcrypt`, `libnettle`,
  `libgnutls`, `libmbedcrypto`...). Es la hipótesis 2 tal cual.
- **`[disk-read]`**: ≥ 50 MB/s de `read_bytes` (`--read-limit`). `read_bytes`
  y no `rchar`, por la caché de la sección 3.

### ¿Alerta la criptografía, y solo la criptografía?

Dos procesos que cifran o resumen (deben alertar) y dos que solo gastan CPU
(no deben):

```
$ timeout 8 openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null
$ timeout 8 python3 -c 'import hashlib
while True: hashlib.sha256(b"x" * 65536).digest()'
$ timeout 8 yes > /dev/null
$ timeout 8 python3 -c 'while True: pass'
$ grep '\[crypto\]' /var/log/irondome/irondome.log
2026-12-12 12:55:05 ALERT [crypto] pid 164 (openssl): openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null crypto tool at 102% CPU for 3 s: intensive cryptographic activity
2026-12-12 12:55:13 ALERT [crypto] pid 166 (python3): python3 -c import hashlib while True: hashlib.sha256(b"x" * 65536).digest() uses libcrypto at 101% CPU for 3 s: intensive cryptographic activity
```

`openssl` por su nombre, el Python por `libcrypto`; `yes` y el bucle de
Python, nada.

Pero dos programas de **un solo hilo** usando "más del 100 %" de un núcleo
es imposible. Venía de dos imprecisiones de la medida:

- **El intervalo.** Se dividía por el tiempo entre dos vueltas, medido una
  vez al empezar a recorrer `/proc`. Pero recorrer cientos de procesos lleva
  su tiempo: cada proceso se lee en un momento algo distinto, y su intervalo
  real no es exactamente el de la vuelta.
- **Los ticks.** `utime + stime` cuentan en ticks enteros (`SC_CLK_TCK`,
  100 por segundo): en 1 s, un tick de más ya es un 101 %.

El arreglo:

- Cada proceso guarda la hora (`time.monotonic()`) **de su propia lectura**,
  y su CPU se divide por el tiempo transcurrido desde su lectura anterior.
- El resultado se limita a lo físicamente posible: no más núcleos que
  **hilos** tiene el proceso (campo 20 de `/proc/<pid>/stat`) ni que **CPU**
  tiene la máquina (`os.cpu_count()`). Así un `openssl` sigue sin poder
  pasar del 100 %, y un programa con 8 hilos sí puede llegar al 800 %.

Las mismas cuatro órdenes, ahora:

```
$ grep '\[crypto\]' /var/log/irondome/irondome.log
2026-12-12 13:50:05 ALERT [crypto] pid 2287 (openssl): openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null crypto tool at 100% CPU for 3 s: intensive cryptographic activity
2026-12-12 13:50:14 ALERT [crypto] pid 2289 (python3): python3 -c import hashlib while True: hashlib.sha256(b"x" * 65536).digest() uses libcrypto at 100% CPU for 3 s: intensive cryptographic activity
```

Limitación: un ransomware que implemente AES a mano, sin librerías, solo se
vería por las otras alertas.

### ¿Debe alertar un pico de un segundo?

Arrancar un programa o abrir un archivo grande gasta CPU un instante, y eso
es normal. Un `openssl` que dure 2 s frente a uno que dure 6 s:

```
$ timeout 2 openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null
$ sleep 3; grep -c '\[crypto\]' /var/log/irondome/irondome.log
0
$ timeout 6 openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null
$ sleep 1; grep '\[crypto\]' /var/log/irondome/irondome.log
2026-12-13 20:03:31 ALERT [crypto] pid 5254 (openssl): openssl enc -aes-256-ctr -pbkdf2 -pass pass:x -in /dev/zero -out /dev/null crypto tool at 100% CPU for 3 s: intensive cryptographic activity
```

El de 2 s no alerta, el de 6 s sí: se juzga la **media de los últimos 3
segundos**, no un instante.

### ¿Alerta la lectura de disco, y solo la del disco?

Para que la media de 3 s supere el límite hace falta **un mismo proceso**
leyendo del disco durante varios segundos. Lo hace
`/opt/irondome/disk_reader.py`: relee un archivo durante N segundos, con
`O_DIRECT` (`direct`) o normal, desde la caché (`cached`). Usa `/data/big`,
creado en la sección 3:

```
$ python3 /opt/irondome/disk_reader.py /data/big 7 direct
$ python3 /opt/irondome/disk_reader.py /data/big 7 cached
$ grep '\[disk-read\]' /var/log/irondome/irondome.log
2026-12-13 20:03:38 ALERT [disk-read] pid 5258 (python3): python3 /opt/irondome/disk_reader.py /data/big 7 direct reads 1534 MB/s from disk for 3 s (limit 50 MB/s)
```

La lectura directa alerta; la misma lectura servida desde la caché, no.

### ¿Y un shell que lanza un lector?

En la sección 3 vimos que, al recoger a un hijo, el padre hereda sus
contadores. Ahora hay un detector que mira cada segundo; vemos qué pasa con
un shell que vive unos segundos y lanza un `dd` de 200 MB con `O_DIRECT`
(lo hace el hijo, el shell no lee nada). Primero con una copia de
laboratorio que no descarta esa herencia:

```
$ python3 /tmp/ird_noreap /tmp
$ bash -c 'sleep 1; dd if=/data/big of=/dev/null bs=1M iflag=direct status=none; sleep 4; true'
$ sleep 1; grep ALERT /var/log/irondome/irondome.log
2026-12-13 19:33:40 ALERT [disk-read] pid 400 (bash): bash -c sleep 1; dd if=/data/big of=/dev/null bs=1M iflag=direct status=none; sleep 4; true reads 67 MB/s from disk for 3 s (limit 50 MB/s)
```

Falsa alarma: el shell "lee" 67 MB/s (200 MB repartidos en la ventana de 3
s). El que leyó fue el `dd`, que ya murió. **Decisión**: si un hijo de un
proceso acaba de morir, ese segundo de lectura **no cuenta** para el padre.
Con el programa de verdad, la misma orden:

```
$ irondome /tmp
$ bash -c 'sleep 1; dd if=/data/big of=/dev/null bs=1M iflag=direct status=none; sleep 4; true'
$ sleep 1; grep -c ALERT /var/log/irondome/irondome.log
0
```

(Mientras el `dd` está vivo y leyendo, sí cuenta y sí alerta: es el caso de
`disk_reader.py`.)

---

## 7. Hacerlo demonio, y que no se caiga

Los detectores ya funcionan. Lo que queda son los requisitos de **cómo**
debe correr el programa, cada uno con su problema.

### Solo root

Hace falta root para leer `/proc/<pid>/io` y `/maps` de procesos de otros
usuarios y para escribir en `/var/log`. Si no, error y código 1:

```
$ su user -c 'irondome /tmp'; echo "exit $?"
irondome: must be run as root
exit 1
```

(En el contenedor, además, `cap_add: [SYS_PTRACE]` en `docker-compose.yml`:
sin esa capacidad, ni root puede leer esos archivos de otros procesos.)

### En segundo plano, sin terminal

El problema: un programa lanzado desde una terminal es hijo del shell y
pertenece a su sesión; si se cierra la terminal, muere. La solución clásica:

1. **Primer `fork`**: el proceso original espera en una tubería y el hijo
   sigue. La terminal recupera el prompt, y si el demonio falla al arrancar
   (ya hay otro, no puede escribir el log), el error **llega a la terminal**
   por la tubería.
2. **`setsid()`**: nueva sesión, **sin terminal de control**.
3. **Segundo `fork`**: el nieto ya no es líder de sesión, así que nunca puede
   volver a adquirir una terminal. El hijo intermedio sale y el nieto queda
   huérfano: **lo adopta el PID 1**.
4. `chdir("/")` (no bloquear el desmontaje de ningún disco), `umask`, y
   stdin/stdout/stderr a `/dev/null`.
5. `prctl(PR_SET_NAME)`: el nombre del proceso (`comm`) pasa a ser `irondome`
   en `ps`, no `python3`. (La línea de órdenes completa, `args`, sigue siendo
   `python3 /usr/local/bin/irondome ...`: es lo que enseña `make status` más
   abajo.)

Se comprueba con el demonio que sigue en marcha:

```
$ ps -o pid,ppid,sid,tty,comm -p $(cat /run/irondome.pid)
    PID    PPID     SID TT       COMMAND
     97       1      96 ?        irondome
$ ps -o pid,comm -p 1
    PID COMMAND
      1 docker-init
```

Padre = 1 (`tini`), sin terminal (`?`), y la sesión 96 es la del hijo
intermedio, no la suya: no es líder de sesión.

### Una sola instancia, y parar sin matar a un inocente

Dos demonios a la vez duplicarían cada alerta. El archivo
`/run/irondome.pid` guarda el PID **y está bloqueado con `flock`** mientras
el demonio vive:

```
$ irondome /home/user/documents; echo "exit $?"
irondome: already running (pid 97)
exit 1
$ irondome --stop
irondome stopped
$ irondome --stop; echo "exit $?"
irondome: not running
exit 1
```

¿Por qué un cerrojo y no solo el archivo? Si el demonio muere con `kill -9`,
el archivo se queda, y ese PID puede ser ya de **otro** proceso. Con el
cerrojo no hay ambigüedad: el kernel lo suelta cuando el proceso muere.
`--stop` solo manda `SIGTERM` si el archivo sigue bloqueado. Simulando un
archivo abandonado que apunta a un proceso ajeno:

```
$ sleep 60 & echo $! > /run/irondome.pid
$ irondome --stop; echo "exit $?"
irondome: not running
exit 1
$ kill -0 $! && echo "sleep sigue vivo"
sleep sigue vivo
$ kill $!; rm -f /run/irondome.pid
```

`SIGTERM`/`SIGINT` terminan limpiamente y borran el archivo de PID.

### Rutas, y la ruta por defecto

`irondome [RUTA...]`: carpetas o archivos sueltos. Una ruta que no existe es
un error **antes** de arrancar nada:

```
$ irondome /no/existe; echo "exit $?"
irondome: no such file or folder: /no/existe
exit 1
```

Sin argumentos vigila `/home`: los datos de los usuarios, que es lo que cifra
un ransomware. Otras rutas que conviene vigilar: `/root`, `/srv` y
`/var/www` (datos servidos), `/etc` (configuración), las bases de datos de
`/var/lib`.

```
$ /opt/irondome/make_data.sh
/home/user/documents recreated: 20 files.
$ irondome
irondome started (pid 202), alerts in /var/log/irondome/irondome.log
$ tail -n 1 /var/log/irondome/irondome.log
2026-12-12 12:55:49 INFO  started (pid 202), watching: /home
```

### No parar nunca

- El bucle principal envuelve cada vuelta en `try/except`: cualquier error se
  registra (`unexpected error: ...`) y sigue.
- `SIGHUP` (lo que llega al cerrar una terminal) se ignora:

```
$ kill -HUP $(cat /run/irondome.pid); sleep 1; ps -o pid,comm -p $(cat /run/irondome.pid)
    PID COMMAND
    202 irondome
```

- Si se supera `fs.inotify.max_user_watches`, registra un error y sigue
  vigilando lo que tiene (visto en el código; no se ha provocado aquí).

### Nunca más de 100 MB

Python no deja fijar "cuánta memoria usar", pero el kernel sí deja fijar un
techo: `setrlimit(RLIMIT_AS, 100 MB)`, y cualquier reserva por encima falla.
Desde el host:

```
$ make status
    PID    PPID STAT   RSS    VSZ COMMAND
    202       1 S    14356  19400 python3 /usr/local/bin/irondome
VmPeak:	   19400 kB
VmHWM:	   14356 kB
Max address space         104857600            104857600            bytes
```

(La columna `COMMAND` de `make status` es `args`, la línea de órdenes entera:
por eso sale `python3 /usr/local/bin/irondome`, mientras que `ps -o comm`
enseña `irondome`.)

Unos 14 MB en uso, techo de 104857600 bytes (100 MB). Un techo no basta: si
se llega a él, el programa recibe `MemoryError`. Por eso, además (en el
código, no provocado aquí):

- las estructuras tienen tope (entropía de 50.000 archivos como mucho);
- si el RSS pasa del 80 % del límite, olvida la mitad de las entropías
  guardadas y baja ese tope (Python casi nunca devuelve memoria al sistema:
  se trata de **no seguir creciendo**);
- un `MemoryError` hace lo mismo en vez de parar.

## 8. El log

Formato `fecha nivel mensaje`, con `ALERT [tipo]` para las alertas (se han
visto todas arriba). Dos problemas y sus respuestas:

- **Llenar el disco.** Un proceso que cifra durante una hora daría 3.600
  alertas. Las alertas de proceso (`[crypto]`, `[disk-read]`, por PID) y la de
  `[ransomware]` salen **como mucho una vez cada 30 s**. Las de entropía no
  tienen ese freno: cada archivo cifrado es una alerta distinta.
- **Inyectar líneas falsas.** El comando del proceso va en el log, y lo elige
  el atacante. Un argumento con un salto de línea podría inventar una línea
  que pareciera una alerta (*log injection*). Por eso el comando se escribe
  **en una línea, solo con caracteres imprimibles** y cortado a 120
  caracteres:

```
$ timeout 6 python3 -c 'import hashlib
while True: hashlib.sha256(b"x" * 65536).digest()' "x
2026-01-01 00:00:00 ALERT [crypto] línea falsa"
$ tail -n 1 /var/log/irondome/irondome.log
2026-12-12 12:55:54 ALERT [crypto] pid 227 (python3): python3 -c import hashlib while True: hashlib.sha256(b"x" * 65536).digest() x 2026-01-01 00:00:00 ALERT [crypto] línea f uses libcrypto at 100% CPU for 3 s: intensive cryptographic activity
$ grep -c '^2026-01-01' /var/log/irondome/irondome.log
0
```

La línea falsa queda dentro de la verdadera, nunca al principio de una línea.

## 9. Bonus: copias incrementales

Detectar no recupera nada: cuando salta la alerta, algunos archivos ya están
cifrados. La respuesta es tener una copia **anterior** que el ransomware no
pueda tocar.

`--backup-interval SEGUNDOS` (mínimo 5): cada intervalo, una instantánea en
`~/backup/AAAAMMDD-HHMMSS/`. `~` es el HOME de quien lanza el programa (con
`sudo`, el del usuario real); aquí, root, así que `/root/backup`.

Tres ideas, y luego las comprobamos:

- **Incremental con enlaces duros** (como `rsync --link-dest` o Time
  Machine): si un archivo tiene el mismo tamaño y fecha que en la instantánea
  anterior, no se copia: se crea un **enlace duro** al mismo inodo. Cada
  instantánea parece completa, pero solo ocupa lo que ha cambiado.
- **En un proceso hijo**: la vigilancia no se para mientras copia. (El hijo
  cierra su copia del cerrojo del archivo de PID: el cerrojo significa "el
  demonio está vivo", y el hijo no es el demonio.) Su lectura masiva no debe
  contar como abuso de disco, y la carpeta `backup` se excluye de la
  vigilancia y de las copias.
- **`~/backup` es de root (modo 700)** y las copias conservan el dueño del
  original: un ransomware que corra como el usuario no puede cifrarlas.

```
$ irondome --stop
irondome stopped
$ irondome --backup-interval 5 /home/user/documents
irondome started (pid 233), alerts in /var/log/irondome/irondome.log
$ sleep 3; echo "cambio" >> /home/user/documents/notes.md
$ sleep 6; grep backup /var/log/irondome/irondome.log
2026-12-12 12:55:58 INFO  incremental backups every 5 s in /root/backup
2026-12-12 12:55:58 INFO  backup /root/backup/20261212-125558: 20 file(s) copied, 0 unchanged (hard links)
2026-12-12 12:56:03 INFO  backup /root/backup/20261212-125603: 1 file(s) copied, 19 unchanged (hard links)
$ cd /root/backup
$ ls -i 2*/home/user/documents/budget.csv 2*/home/user/documents/notes.md
434635 20261212-125558/home/user/documents/budget.csv
435228 20261212-125558/home/user/documents/notes.md
434635 20261212-125603/home/user/documents/budget.csv
434484 20261212-125603/home/user/documents/notes.md
$ ls -ld /root/backup; ls -l latest/home/user/documents/notes.md
drwx------ 4 root root 4096 Dec 12 12:56 /root/backup
-rw-r--r-- 1 user user 3997 Dec 12 12:56 latest/home/user/documents/notes.md
$ irondome --stop
irondome stopped
```

`budget.csv` no cambió: mismo inodo en las dos instantáneas (un enlace, cero
bytes más). `notes.md` cambió: inodo nuevo. Según el momento en que se mire
puede haber una tercera instantánea (`0 file(s) copied`).

### ¿Y si se interrumpe una copia a medias?

Cada copia se escribe en `<fecha>.partial` y se renombra al terminar: nunca
queda una copia a medias con nombre de buena. Para verlo hay que cogerla a
medias: se lanza el demonio con el archivo de 1 GB, se **pausa** al hijo
(`kill -STOP`) cuando ya ha creado su `.partial`, y se para el demonio:

```
$ head -c 1G /dev/zero > /home/user/documents/disk.img
$ rm -rf /root/backup /var/log/irondome/irondome.log
$ irondome --backup-interval 5 /home/user/documents
$ P=$(cat /run/irondome.pid); for i in $(seq 500); do B=$(pgrep -P $P) && break; sleep 0.01; done
$ kill -STOP $B; ls -l /root/backup; kill -TERM $P; sleep 1.5; kill -CONT $B
total 4
drwxr-x--- 3 root root 4096 Dec 13 19:34 20261213-193438.partial
$ tail -2 /var/log/irondome/irondome.log
2026-12-13 19:34:40 INFO  backup in progress interrupted
2026-12-13 19:34:40 INFO  stopped
$ ls /root/backup
20261213-193438.partial
```

Solo queda el `.partial`. Al arrancar el demonio de nuevo se borra con la
copia siguiente: es lo que se ve en el listado de la prueba de 1 GB que
sigue, donde ya no hay ninguno.

### ¿Una copia grande cuenta como abuso de disco?

El hijo que copia lee mucho. Con el archivo de 1 GB de la prueba anterior
(`disk.img`, de ceros, solo para que la copia sea grande), dejamos que se
hagan tres instantáneas seguidas:

```
$ irondome --backup-interval 5 /home/user/documents
$ sleep 12; ls -l /root/backup
drwxr-x--- 3 root root 4096 Dec 13 19:34 20261213-193444
drwxr-x--- 3 root root 4096 Dec 13 19:34 20261213-193449
drwxr-x--- 3 root root 4096 Dec 13 19:34 20261213-193455
lrwxrwxrwx 1 root root   15 Dec 13 19:34 latest -> 20261213-193455
$ grep -c disk-read /var/log/irondome/irondome.log
0
$ ls -i /root/backup/2*/home/user/documents/disk.img; du -sh /root/backup
71507 /root/backup/20261213-193444/home/user/documents/disk.img
71507 /root/backup/20261213-193449/home/user/documents/disk.img
71507 /root/backup/20261213-193455/home/user/documents/disk.img
1.1G	/root/backup
$ irondome --stop; rm -f /home/user/documents/disk.img
```

Sin alerta `[disk-read]` (el demonio ignora el PID del hijo), y tres
instantáneas de 1 GB ocupan 1,1 GB: el mismo inodo en las tres. (Con esos
ceros recién escritos, la lectura probablemente salga de la caché. Que la
copia no cuenta aunque fuera disco es la razón de ignorar al hijo, y `make
test` también lo comprueba; no hemos medido aquí una copia fría.)

### ¿Cuántas instantáneas se guardan?

Con un intervalo de 5 s se acumulan rápido. Se guardan las 20 últimas.
Dejamos el demonio con copias cada 5 s durante unos 2 minutos:

```
$ irondome --backup-interval 5 /home/user/documents
$ sleep 125; ls /root/backup | grep -vc latest
20
$ ls /root/backup | head -3
20261213-193516
20261213-193521
20261213-193528
```

Veinte instantáneas (la entrada que falta en el recuento es el enlace
`latest`), y la más antigua ya no es la primera que se hizo. Después de ~24
copias, quedan 20.

### Parar el demonio con las copias activas

Al parar, si hay una copia a medias, el demonio la termina (`SIGTERM` al hijo)
y lo anota. La primera versión lo decidía mirando solo si `backup_pid` tenía
valor. Parando medio segundo antes de que tocara la segunda copia:

```
$ irondome --backup-interval 5 /home/user/documents
irondome started (pid 2219), alerts in /var/log/irondome/irondome.log
$ sleep 4.5; irondome --stop
irondome stopped
$ tail -4 /var/log/irondome/irondome.log
2026-12-12 13:49:47 INFO  backup /root/backup/20261212-134947: 20 file(s) copied, 0 unchanged (hard links)
2026-12-12 13:49:52 INFO  backup /root/backup/20261212-134952: 0 file(s) copied, 20 unchanged (hard links)
2026-12-12 13:49:52 INFO  backup in progress interrupted
2026-12-12 13:49:52 INFO  stopped
```

Una copia **terminada** (la de las 13:49:52) y, en el mismo segundo, "copia
interrumpida". Lo que pasa:

1. `SIGTERM` llega mientras el bucle espera en `select()`. El manejador solo
   pone `running = False`, y Python reanuda el `select()` hasta el siguiente
   *tick*.
2. En ese último *tick* tocaba copia: `backups()` lanza el hijo, que con 20
   archivos sin cambios termina en milisegundos.
3. Sale del bucle. `backup_pid` sigue con valor (el hijo solo se recoge con
   `waitpid` en el *tick* siguiente, que ya no llega), así que mata a un
   proceso que ya había terminado y anota "interrupted".

Dos arreglos:

- `backup_running()` recoge el hijo con `waitpid(..., WNOHANG)` antes de
  decidir: si ya ha terminado, `backup_pid` vuelve a `None`. Al parar, además,
  "interrupted" solo se anota si el `waitpid` final dice que el hijo murió
  **por el `SIGTERM`** (`WIFSIGNALED`): si terminó justo entre la comprobación
  y el `kill`, no se anota.
- `backups()` no empieza una copia si el demonio se está parando: no tiene
  sentido lanzarla para matarla al momento.

```
$ irondome --backup-interval 5 /home/user/documents
irondome started (pid 2255), alerts in /var/log/irondome/irondome.log
$ sleep 4.5; irondome --stop
irondome stopped
$ tail -4 /var/log/irondome/irondome.log
2026-12-12 13:49:52 INFO  entropy of 20 file(s) recorded
2026-12-12 13:49:52 INFO  incremental backups every 5 s in /root/backup
2026-12-12 13:49:52 INFO  backup /root/backup/20261212-134952: 20 file(s) copied, 0 unchanged (hard links)
2026-12-12 13:49:57 INFO  stopped
```

Una copia de verdad a medias se sigue anotando: es el caso de arriba, el de
`kill -STOP`, que `make test` repite en automático.

> **¿Protege de un ransomware?** De uno que cifre los archivos del usuario,
> sí: las instantáneas antiguas son otros inodos y no se tocan. De uno con
> root, no: podría borrar `~/backup`. Lo seguro son copias fuera de la
> máquina.

---

## Epílogo

### El programa por partes

| Parte | Qué hace | La pregunta de la que salió |
|---|---|---|
| Entropía | inotify + referencia + pareja con el original borrado + espera de 1 s | ¿Se cifra un archivo vigilado? (4) |
| Ráfaga | 5 alertas de entropía en 10 s = `[ransomware]` | ¿Y muchos a la vez? (5) |
| Procesos | `/proc` cada segundo: CPU + librería, `read_bytes`, media de 3 s | ¿Cifra o lee un proceso sin parar? (6) |
| Demonio | doble fork, `flock`, `SIGHUP` ignorado, `RLIMIT_AS` | ¿Cómo corre sin terminal y sin caerse? (7) |
| Log | tope de 30 s por alerta, línea única y imprimible | Disco lleno e inyección de líneas (8) |
| Copias | instantáneas con enlaces duros, `.partial`, hijo aparte | ¿Y si el daño ya está hecho? (9) |

### Precauciones que no hemos observado

Por no provocarlas aquí, quedan como precaución (están en el programa, sin
una salida que las demuestre en esta guía):

- **PID reutilizados.** Cada proceso se identifica por `(PID, hora de
  inicio)`: así, si un PID se reutiliza, los datos de dos procesos no se
  mezclan.
- **Límite de `inotify`.** Con más vigilancias que `max_user_watches`, se
  registra un error y se sigue.
- **Memoria.** El recorte de entropías guardadas cuando el RSS pasa del 80 %
  del límite, y el tope de 50.000 archivos.

### Cómo se ha comprobado todo (`make test`)

`tools/test.sh` repite de forma automática lo de esta guía, cada caso con su
contraparte que **no** debe alertar. Se lanza desde el host (tarda unos 2
minutos, para y vuelve a crear los datos de ejemplo):

```
$ make test
docker exec irondome /opt/irondome/test.sh
== options and errors
  PASS  -h shows the help
  ...
== no false alarms
  PASS  normal work raises no alert
== entropy
  PASS  file rewritten with random content
  PASS  encrypted copy + original deleted
  PASS  new folders are watched too
  PASS  a folder renamed: its files are not new
  PASS    ...and they keep their entropy
  PASS  a folder moved out is no longer watched
  PASS  many files encrypted = ransomware
== cryptographic activity
  PASS  openssl encrypting at full speed
  PASS    ...one thread: at most 100% CPU
  PASS  a program hashing with libcrypto
  PASS    ...one thread: at most 100% CPU
  PASS  CPU use without cryptography: no alert
== disk reads
  PASS  reading the disk at full speed
  PASS  reads served from the cache: not disk
  PASS  a newline in a command line cannot fake a log line
== robustness
  PASS  SIGHUP does not stop it
  PASS  a watched folder removed: still running
  PASS  no unexpected error logged
  PASS  memory used under 100 MB
  PASS  --stop stops it
  PASS    ...pid file removed
  PASS    ...stop logged
  PASS  --stop with a stale pid file kills nothing
== default path
  PASS  without arguments it watches /home
  PASS  SIGTERM stops it cleanly
== bonus: incremental backups
  PASS  first backup in ~/backup
  PASS  second backup: only changes copied
  PASS  unchanged file: same inode (hard link)
  PASS  changed file: a new copy
  PASS    ...with the new content
  PASS  copies keep the owner of the original
  PASS  an interrupted backup is cleaned up
  PASS  latest points to the newest backup
  PASS  the backups raised no disk-read alert
  PASS  stopped when a backup is due
  PASS    ...no backup reported as 'interrupted'
  PASS  stopped during a backup
  PASS    ...reported as 'interrupted'
  PASS    ...not finished
  PASS    ...only a .partial folder left

59 passed, 0 failed.
```

Cubre: opciones y errores (no root, ruta inexistente), demonio (prompt, PID,
padre = init, sin terminal, no líder de sesión, nombre, una sola instancia,
límite de memoria), sin falsas alarmas, entropía (reescrito, sustituido,
carpeta nueva, renombrada, sacada de la ruta, ráfaga), criptografía (y que
un proceso de un hilo no pase del 100 %), disco, *log injection*, robustez
(`SIGHUP`, carpeta borrada, memoria), parada (`--stop`, `SIGTERM`, archivo de
PID abandonado), ruta por defecto y copias incrementales (inodos compartidos y
copiados, dueño, copia interrumpida limpiada después, parada cuando toca copia
sin falso "interrupted", parada con una copia de verdad a medias).

Al terminar: `make down` para el contenedor; `make clean` borra también la
imagen y el volumen `/data`.

### Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué Python? | Rápido de leer y suficiente: el trabajo pesado (inotify, `/proc`) lo hace el kernel. Sin librerías externas. |
| ¿Qué es la entropía? | Lo impredecible que es un contenido: texto ~4,5, cifrado ~8 bits/byte. |
| ¿Por qué el cambio y no el valor? | Un `.jpg` o un `.zip` ya están a ~8 sin estar cifrados (sección 2). |
| ¿Por qué no alertas con un `.zip`? | Un comprimido es aleatorio por naturaleza: esas extensiones se excluyen para archivos nuevos. |
| ¿Por qué esperar 1 s a un archivo nuevo? | Porque el ransomware borra el original justo después: sin esa espera se pierde la pareja y los temporales dan falsas alarmas (sección 4). |
| ¿Por qué inotify y no recorrer cada X segundos? | Es instantáneo y no gasta disco: el kernel avisa de cada cambio. |
| ¿Cómo sabes que es criptografía? | CPU alta + herramienta de cifrado o librería criptográfica en `/proc/<pid>/maps`. |
| ¿Por qué `read_bytes` y no `rchar`? | `rchar` cuenta caché, tuberías y sockets; `read_bytes` es disco de verdad (sección 3). |
| ¿Por qué el ransomware de prueba no dispara `[crypto]`? | Cada `openssl` vive milisegundos y la media es de 3 s; lo delata la entropía. Por eso hay varias señales. |
| ¿Por qué doble fork? | Para que el demonio no sea líder de sesión y nunca pueda tener terminal. |
| ¿Por qué `flock` en el archivo de PID? | Un PID de un archivo abandonado puede ser de otro proceso; el cerrojo dice si el demonio sigue vivo. |
| ¿Cómo limitas la memoria? | `RLIMIT_AS` de 100 MB, estructuras con tope, y vigilancia del propio RSS. |
| ¿Puede saltárselo un ransomware? | Sí: cifrando despacio, sin librerías, solo el principio de cada archivo, o archivos ya aleatorios. Ninguna defensa es perfecta. |
| ¿Cómo se usaría en serio? | Como servicio de `systemd`, con alertas enviadas fuera de la máquina y una respuesta automática (parar el proceso). |

### Para qué sirve en el mundo real

**Caso de uso.** Es el **lado defensivo** de [Stockholm](../../Stockholm/):
detectar en un host actividad típica de ransomware (cifrado masivo, archivos
que se vuelven aleatorios, picos de E/S) y **responder**: alertar y mantener
copias de seguridad. Es el concepto base de un EDR / antiransomware.

**Quién la usa.** *Blue team*, SOC, administradores de sistemas e ingenieros
de detección.

**Dónde se usa.** En *endpoints* y servidores que quieres proteger y vigilar.

**Por qué importa aprenderlo.** Aprendes a instrumentar un sistema Linux
(`inotify`, `/proc`, límites de recursos, *backups* incrementales) y, sobre
todo, a pensar en **detección y respuesta**, no solo en prevención: asumir que
algo entrará y tener con qué verlo y recuperarte.
