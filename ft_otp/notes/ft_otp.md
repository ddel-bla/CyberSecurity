# ft_otp: de "una contraseña que cambia" al código de 6 dígitos

Esta guía no empieza por la fórmula de HOTP. Sigue el camino desde el
problema: dos partes que tienen que ponerse de acuerdo en una contraseña que
cambia cada 30 segundos **sin hablar entre ellas**. Cada pieza del programa
(secreto compartido, contador, HMAC, truncado, `mod 10^6`, cifrar la clave en
disco) aparece como respuesta a un problema que se ve antes. El código de
[`ft_otp`](../ft_otp) sale al final de cada sección, como conclusión.

**Dónde se ejecuta todo.** Desde la carpeta `ft_otp/` (la raíz del proyecto),
en Linux (o WSL), con el entorno virtual activado (sección 1). Los archivos de
prueba están en `manual/samples/`.

**Qué es real y qué varía.** Todas las salidas son reales, copiadas de una
ejecución. Cambian de una ejecución a otra:

- los **códigos de `-k`**: dependen de la hora. Los de esta guía se tomaron en
  el instante `1797079497` (2026-12-12 12:44:57 UTC); para poder repetirlos,
  las comprobaciones fijan ese instante o ese contador;
- el **contenido de `ft_otp.key`**: Fernet mete un IV aleatorio y la fecha
  (sección 6);
- las **claves aleatorias** (`openssl rand`, `./ft_otp -q` sin clave);
- el nombre de usuario, las rutas y las fechas de `ls -l`.

`-g` y `-q` escriben `ft_otp.key` en la carpeta actual y, la primera vez,
crean la clave maestra en `~/.ft_otp/` (sección 6).

> **Ojo con `/mnt/c` en WSL.** En una carpeta de Windows montada en WSL los
> permisos no se guardan: `ls -l` muestra `-rwxrwxrwx` aunque el programa pida
> 600. Las comprobaciones de permisos (sección 6) solo tienen sentido en un
> sistema de archivos de Linux (por ejemplo, una copia del proyecto en `~`).

---

## 0. El problema

El enunciado pide un programa con dos órdenes:

- `-g`: recibe una clave hexadecimal de al menos 64 caracteres y la guarda
  **cifrada** en `ft_otp.key`;
- `-k`: a partir de esa clave, imprime una contraseña temporal de **6
  dígitos**, "aleatoria", y distinta cada vez que se pide un rato después.

Con dos condiciones: usar **HOTP (RFC 4226)** y **no** usar una librería de
TOTP. Y una pista: se comprueba comparando con `oathtool --totp $(cat key.hex)`.

La pregunta de fondo es la de cualquier app de autenticación: el servidor y tu
móvil muestran el **mismo** número de 6 dígitos, que cambia cada 30 s, y no se
comunican para acordarlo. ¿Cómo?

- No puede ser aleatorio de verdad: cada lado sacaría un número distinto.
- Tiene que salir de algo que **los dos tienen**: un **secreto** que se reparte
  una vez (la clave de `-g`, o el QR del bonus).
- Y de algo que **los dos ven cambiar a la vez** sin hablar: un **contador**.
  El reloj es un contador que ya comparten.

Así que buscamos una función `código = f(secreto, contador)` que dé siempre lo
mismo con las mismas entradas, y que sin el secreto sea imposible de
adivinar. El resto de la guía es construir esa `f`.

---

## 1. Preparar el entorno

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt     # cryptography (cifrar ft_otp.key) y qrcode (bonus)
chmod +x ft_otp
```

`ft_otp` es un script de Python sin extensión con *shebang*
`#!/usr/bin/env python3`: con el entorno activado, `./ft_otp` usa el Python de
`.venv`, que tiene `cryptography`.

---

## 2. Primer contacto: el ejemplo del enunciado

```
$ echo -n "NEVER GONNA GIVE YOU UP" > key.txt
$ ./ft_otp -g key.txt
./ft_otp: error: key must be 64 hexadecimal characters.
```

El enunciado esconde (`[..]`) cómo se crea `key.hex`. Una forma: 32 bytes
aleatorios escritos en hexadecimal (la clave cambia en cada ejecución, y con
ella el código):

```
$ openssl rand -hex 32 | tr -d '\n' > key.hex
$ cat key.hex | wc -c
64
$ ./ft_otp -g key.hex
Key was successfully saved in ft_otp.key.
$ ./ft_otp -k ft_otp.key
614485
```

(`tr -d '\n'` quita el salto de línea final para que `wc -c` cuente 64
exactos; `ft_otp` acepta la clave con o sin él.)

A partir de aquí se usa una clave **fija**, `manual/samples/key.hex`, para que
los resultados se puedan repetir:

```
$ cat manual/samples/key.hex; echo
b1326807daee7f9e604c91149381ee71a5bbf70665f7d128680f8476ee48057c
$ ./ft_otp -g manual/samples/key.hex
Key was successfully saved in ft_otp.key.
$ ./ft_otp -k ft_otp.key
141318
```

---

## 3. ¿Qué cuenta como clave válida?

El error del enunciado es uno solo, pero hay varias formas de equivocarse.
Probándolas con los archivos de `manual/samples/`:

```
$ ./ft_otp -g manual/samples/short.hex      # 62 caracteres hex
./ft_otp: error: key must be 64 hexadecimal characters.
$ ./ft_otp -g manual/samples/invalid.hex    # 64 caracteres, termina en "zz"
./ft_otp: error: key must be 64 hexadecimal characters.
$ ./ft_otp -g manual/samples/odd.hex        # 65 caracteres hex
./ft_otp: error: key must be 64 hexadecimal characters.
$ ./ft_otp -g nofile.hex                    # ni archivo ni clave
./ft_otp: error: key must be 64 hexadecimal characters.
$ ./ft_otp -g manual/samples/key_newline.hex   # 64 hex + salto de línea
Key was successfully saved in ft_otp.key.
$ ./ft_otp -g manual/samples/long.hex       # 128 caracteres hex
Key was successfully saved in ft_otp.key.
$ ./ft_otp -g $(cat manual/samples/key.hex) # la clave como argumento
Key was successfully saved in ft_otp.key.
```

Cada caso responde a una decisión:

- **Archivo o clave.** El ejemplo del enunciado pasa un archivo
  (`-g key.hex`), pero el texto dice "recibe como argumento una clave". Se
  aceptan las dos: si el argumento es un archivo que existe, se lee; si no, el
  propio argumento es la clave. Por eso `nofile.hex` da el error de clave y no
  "archivo no encontrado".
- **`strip()`.** `echo "..." > key.hex` y los editores añaden un `\n` al
  final. Sin quitarlo, `key_newline.hex` se rechazaría siendo correcta.
- **Al menos 64**, no exactamente 64: `long.hex` vale. 64 caracteres hex = 32
  bytes = 256 bits, imposibles de adivinar por fuerza bruta.
- **Longitud par.** Cada byte son 2 caracteres hex (`ff` = 255): con 65
  sobraría medio byte.
- **Solo `0-9a-fA-F`**, y se guarda en minúsculas para que sea siempre igual.

**Conclusión: `read_hex_key()` (líneas 71-86)**

```python
if os.path.isfile(arg):
    ...                     # leer el archivo
else:
    key = arg
key = key.strip()
if (len(key) < MIN_KEY_LENGTH or len(key) % 2 != 0
        or not all(c in string.hexdigits for c in key)):
    raise OTPError(f"key must be {MIN_KEY_LENGTH} hexadecimal characters.")
return key.lower()
```

`OTPError` es una excepción propia para los errores "esperados": `main()` la
convierte en el mensaje `./ft_otp: error: ...` en lugar de un *traceback*.

---

## 4. Construir el código, pieza a pieza

Ya tenemos el secreto: 32 bytes. Falta `f(secreto, contador)`.

### 4.1 El contador: la hora

Los dos lados ven el mismo reloj. `date +%s` da los segundos desde el
1/1/1970 00:00 **UTC** (*Unix epoch*), el mismo número en todo el mundo, sin
zonas horarias:

```
$ date +%s
1797079497
```

Pero cambia cada segundo: daría a la persona 1 segundo para teclear el código.
Se agrupa en **ventanas de 30 s** con una división entera:

```
$ python3 -c 'print(1797079497 // 30)'
59902649
```

Durante 30 segundos sale el mismo número; cambia en el segundo :00 y :30 de
cada minuto. Esto es **TOTP** (RFC 6238): el contador es el tiempo.

### 4.2 Mezclar secreto y contador: HMAC

Necesitamos una función que con la clave y el contador dé siempre lo mismo,
pero que sin la clave sea imposible de calcular o predecir. Eso es un **HMAC**:
una "firma" de un mensaje con una clave. HOTP usa HMAC-SHA1, con el contador
escrito como **8 bytes big-endian** (el byte más significativo primero):

```
$ python3 - <<'PY'
import hmac, hashlib, struct
key = bytes.fromhex(open("manual/samples/key.hex").read().strip())
for counter in (59902649, 59902650):
    msg = struct.pack(">Q", counter)
    print(counter, msg.hex(" "), "->", hmac.new(key, msg, hashlib.sha1).hexdigest())
PY
59902649 00 00 00 00 03 92 0a b9 -> 8eca5606d5e30475aba42597f269dd0860c47200
59902650 00 00 00 00 03 92 0a ba -> a69588b7892b4e2681fcf22c87c2a0965b85ff82
```

Lo que se observa:

- `struct.pack(">Q", ...)`: `>` = big-endian, `Q` = entero de 8 bytes sin
  signo. Es el formato que fija el RFC; con otro orden de bytes los códigos no
  coincidirían con nadie.
- El contador cambia en 1 y los 20 bytes cambian **por completo**. Por eso el
  código "parece aleatorio": no lo es (mismo secreto y misma hora, mismo
  resultado, y eso es lo que permite comprobarlo), pero es **impredecible** sin
  la clave.

> **¿Por qué SHA-1 si está "roto"?** Lo roto en SHA-1 es la resistencia a
> colisiones (encontrar dos mensajes con el mismo hash). HMAC no depende de
> eso y HMAC-SHA1 sigue considerándose seguro. Además, es el valor por defecto
> del RFC, de `oathtool` y de las apps.

### 4.3 Problema: 20 bytes no se pueden teclear

Hay que reducir 20 bytes a un número corto. Podríamos coger siempre los 4
primeros, pero el RFC hace algo más: el **truncado dinámico**. Los 4 bits bajos
del **último byte** (un valor de 0 a 15) dicen **desde qué posición** leer 4
bytes. Como mucho, 15 + 4 = 19: siempre cabe en los 20.

La posición cambia con cada HMAC (por eso "dinámico"):

```
$ python3 - <<'PY'
import hmac, hashlib, struct
key = bytes.fromhex(open("manual/samples/key.hex").read().strip())
for counter in range(59902648, 59902652):
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    print(counter, "último byte:", hex(digest[-1]), "-> offset", digest[-1] & 0x0F)
PY
59902648 último byte: 0x18 -> offset 8
59902649 último byte: 0x0 -> offset 0
59902650 último byte: 0x82 -> offset 2
59902651 último byte: 0x6 -> offset 6
```

### 4.4 Problema: el bit de signo

Con nuestro contador (offset 0) los 4 bytes son `8e ca 56 06`. El primer bit
de `0x8e` es 1, y aquí aparece un problema de compatibilidad:

```
$ python3 - <<'PY'
import hmac, hashlib, struct
key = bytes.fromhex(open("manual/samples/key.hex").read().strip())
digest = hmac.new(key, struct.pack(">Q", 59902649), hashlib.sha1).digest()
offset = digest[-1] & 0x0F
four = digest[offset:offset + 4]
print("4 bytes     :", four.hex(" "))
print("sin signo   :", struct.unpack(">I", four)[0])
print("con signo   :", struct.unpack(">i", four)[0])
print("& 0x7FFFFFFF:", struct.unpack(">I", four)[0] & 0x7FFFFFFF)
PY
4 bytes     : 8e ca 56 06
sin signo   : 2395624966
con signo   : -1899342330
& 0x7FFFFFFF: 248141318
```

Los mismos 4 bytes son un número u otro según el lenguaje los lea con o sin
signo (en C o Java un `int` de 32 bits sale negativo). Si cada implementación
leyera una cosa, los códigos no coincidirían. La solución del RFC: poner el
primer bit a 0 con `& 0x7FFFFFFF`. El número queda siempre entre 0 y 2^31 − 1
y todos obtienen lo mismo.

### 4.5 Problema: 6 dígitos, siempre 6

Quedarse con las 6 últimas cifras es el resto de dividir entre un millón:

```
$ python3 -c 'print(2395624966 % 10**6, 248141318 % 10**6)'
624966 141318
```

El segundo es el código que dio `./ft_otp -k` en la sección 2; el primero (sin
quitar el bit de signo) habría sido un código equivocado.

Pero el resto puede tener menos de 6 cifras. Con el contador `59902653`, el
número truncado es `1752017016`:

```
$ python3 -c 'print(1752017016 % 10**6, str(1752017016 % 10**6).zfill(6))'
17016 017016
$ oathtool --hotp -c 59902653 $(cat manual/samples/key.hex)
017016
```

`zfill(6)` rellena con ceros a la izquierda: el enunciado pide "siempre el
mismo formato, 6 dígitos", y `oathtool` también los conserva.

### Conclusión: `hotp()` y `totp()` (líneas 46-64)

Todas las piezas juntas son la sección 5.3 del RFC 4226:

```python
def hotp(key, counter, digits=DIGITS):
    msg = struct.pack(">Q", counter)                        # 4.2: 8 bytes big-endian
    digest = hmac.new(key, msg, hashlib.sha1).digest()      # 4.2: 20 bytes
    offset = digest[-1] & 0x0F                              # 4.3: truncado dinámico
    code = struct.unpack(">I", digest[offset:offset + 4])[0]
    code &= 0x7FFFFFFF                                      # 4.4: sin bit de signo
    return str(code % 10 ** digits).zfill(digits)           # 4.5: 6 dígitos

def totp(key, now=None):
    if now is None:
        now = time.time()
    return hotp(key, int(now // TIME_STEP))                 # 4.1: TIME_STEP = 30
```

El enunciado pide "TOTP usando HOTP": eso es literalmente `totp()`, que solo
calcula el contador y llama a `hotp()`. `hmac` y `hashlib` solo dan
HMAC-SHA1, que es un ingrediente: el contador, el truncado, la máscara y el
módulo están escritos a mano. Una librería como `pyotp` haría todo el trabajo y
está prohibida.

`DIGITS = 6` y `TIME_STEP = 30` son los valores por defecto del RFC 6238 y de
`oathtool`: con otros, los códigos no coincidirían con la referencia.

> **¿Y si el reloj está mal?** Saldrían otros contadores y otros códigos. TOTP
> necesita relojes sincronizados (NTP). Los servidores reales suelen aceptar
> también la ventana anterior y la siguiente para tolerar pequeños desfases.

---

## 5. Comprobar que es correcto

Que salgan 6 dígitos no prueba nada: hay que compararlo con implementaciones
independientes.

### 5.1 Con `oathtool` (la referencia del enunciado)

Si no está instalado y no se tiene `root`, se puede usar sin instalar,
extrayendo los paquetes de Ubuntu/Debian en una carpeta temporal:

```sh
cd "$(mktemp -d)"
apt-get download oathtool liboath0t64      # en Debian/Ubuntu antiguos: liboath0
for d in *.deb; do dpkg-deb -x "$d" oath; done
export PATH=$PWD/oath/usr/bin:$PATH LD_LIBRARY_PATH=$PWD/oath/usr/lib/x86_64-linux-gnu
cd - >/dev/null                            # de vuelta a ft_otp/
```

(Las variables solo valen en esa terminal.)

(Con `root`, basta `sudo apt install oathtool`.) Con la clave de
`manual/samples/key.hex` guardada:

```
$ ./ft_otp -k ft_otp.key; oathtool --totp $(cat manual/samples/key.hex)
141318
141318
```

Si los dos comandos caen a ambos lados de un cambio de ventana (:00 o :30)
salen distintos: se repite. Para que el resultado no dependa de la hora,
`oathtool` puede calcular un instante concreto:

```
$ oathtool --totp --now "@1797079497" $(cat manual/samples/key.hex)
141318
```

### 5.2 Con los vectores de prueba de los RFC

Los RFC traen tablas de resultados para la clave ASCII `12345678901234567890`
(en hex, `3132...3930`). `oathtool` las reproduce:

```
$ oathtool --hotp -c 0 -w 9 3132333435363738393031323334353637383930
755224
287082
359152
969429
338314
254676
287922
162583
399871
520489
```

Para pasar las mismas tablas por las funciones **del programa**, sin la parte
de `-k` ni la hora actual, se puede cargar `ft_otp` como módulo (no tiene
extensión `.py`, de ahí el `SourceFileLoader`; `-B` evita crear
`__pycache__/`):

```
$ python3 -B - <<'PY'
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("ft_otp", "ft_otp")
ft = importlib.util.module_from_spec(importlib.util.spec_from_loader("ft_otp", loader))
loader.exec_module(ft)

key = b"12345678901234567890"
print("RFC 4226:", [ft.hotp(key, c) for c in range(10)])
for t in (59, 1111111109, 1111111111, 1234567890, 2000000000, 20000000000):
    print(f"RFC 6238: t={t:<11} {ft.hotp(key, t // 30, 8)}  totp={ft.totp(key, t)}")
PY
RFC 4226: ['755224', '287082', '359152', '969429', '338314', '254676', '287922', '162583', '399871', '520489']
RFC 6238: t=59          94287082  totp=287082
RFC 6238: t=1111111109  07081804  totp=081804
RFC 6238: t=1111111111  14050471  totp=050471
RFC 6238: t=1234567890  89005924  totp=005924
RFC 6238: t=2000000000  69279037  totp=279037
RFC 6238: t=20000000000 65353130  totp=353130
```

- HOTP (contadores 0 a 9): las 10 cifras del Apéndice D del RFC 4226.
- TOTP: el RFC 6238 da los códigos con **8** dígitos (columna central, del
  año 1970 al 2603); con 6 son sus 6 últimas cifras (`totp=`). Coinciden con
  la tabla SHA-1 del Apéndice B, ceros a la izquierda incluidos.

### 5.3 Con `pyotp`, en momentos aleatorios

`pyotp` (solo para comprobar: no está en el proyecto ni en `requirements.txt`)
frente a `totp()` con 500 claves y 500 instantes aleatorios:

```sh
pip install pyotp
```

```
$ python3 -B - <<'PY'
import importlib.machinery, importlib.util, base64, secrets, pyotp
loader = importlib.machinery.SourceFileLoader("ft_otp", "ft_otp")
ft = importlib.util.module_from_spec(importlib.util.spec_from_loader("ft_otp", loader))
loader.exec_module(ft)
bad = 0
for _ in range(500):
    key = secrets.token_bytes(32)
    t = secrets.randbelow(2**34)
    ref = pyotp.TOTP(base64.b32encode(key).decode()).at(t)
    bad += ft.totp(key, t) != ref
print("diferencias con pyotp:", bad, "de 500")
PY
diferencias con pyotp: 0 de 500
```

(`pip uninstall pyotp` lo quita después.)

### 5.4 Que cambia con el tiempo

```
$ ./ft_otp -k ft_otp.key; sleep 30; ./ft_otp -k ft_otp.key
110438
144354
```

Los dos números dependen de la hora: lo que debe verse es que son distintos.
(El ejemplo del enunciado usa `sleep 60`; con 30 basta, porque siempre se
cruza un cambio de ventana.)

---

## 6. Guardar la clave: el problema del cifrado

El enunciado pide que `ft_otp.key` esté **cifrado**. Primero, qué hay dentro
(el contenido cambia en cada `-g`):

```
$ ./ft_otp -g manual/samples/key.hex
Key was successfully saved in ft_otp.key.
$ cat ft_otp.key; echo
gAAAAABrHUOZnJtzO7ubk243TYC5emouaFt9h2BWTwkjP823m1LS1z2fdg-16gnmbSiVeY4QgmqhuLcBjJj4HFt8faDuenjg692F7RLQ8tQuCdc8wVPcY49p3wrp0eoKTtEBO22EBB6z4RAQUnIZbo1QHuMw-SPZg8CCDTAu9JqtZnl4FwBiD3M=
$ grep -c "$(cat manual/samples/key.hex)" ft_otp.key
0
```

La clave no aparece. Pero cifrar crea un problema nuevo: para descifrar, el
programa necesita **otra clave**. ¿Dónde se guarda esa?

- Si se pidiera una contraseña al usuario, `-k` no funcionaría como en el
  ejemplo del enunciado (no pide nada).
- Si estuviera dentro del proyecto, junto a `ft_otp.key`, quien se llevara la
  carpeta se llevaría las dos.

**Decisión:** una **clave maestra** aleatoria, creada en el primer `-g`, en
`~/.ft_otp/master.key`: en la carpeta personal, **fuera del proyecto**, y
legible solo por su dueño:

```
$ ls -ld ~/.ft_otp ~/.ft_otp/master.key ft_otp.key
drwx------ 2 ddel-bla ddel-bla 4096 Dec  8 19:28 /home/ddel-bla/.ft_otp
-rw------- 1 ddel-bla ddel-bla   44 Dec  8 19:28 /home/ddel-bla/.ft_otp/master.key
-rw------- 1 ddel-bla ddel-bla  184 Dec 12 13:52 ft_otp.key
```

Carpeta 700, archivos 600. (La clave maestra es de días antes: se crea en el
primer `-g` y los siguientes la reutilizan.) Si `ft_otp.key` sale de la
máquina (git, copias de seguridad, carpetas compartidas), no sirve de nada sin
la clave maestra. Para verlo sin tocar la de verdad, se lanza `-k` con otra
carpeta personal, vacía:

```
$ HOME=$(mktemp -d) ./ft_otp -k ft_otp.key
./ft_otp: error: no master key found in /tmp/tmp.GLytinvC75/.ft_otp/master.key: save a key first with -g.
```

(La ruta temporal cambia en cada ejecución.)

> **"Si la clave maestra está en el mismo ordenador, ¿qué protege?"**
> Protege `ft_otp.key` cuando sale de la máquina o lo ve otro usuario. Contra
> alguien que ya controla tu cuenta no hay protección posible sin pedir una
> contraseña cada vez. Es el mismo compromiso que hacen las apps de
> autenticación al guardar sus claves en el móvil.

### Con qué se cifra: Fernet

Dos observaciones sobre `ft_otp.key`:

```
$ md5sum ft_otp.key; ./ft_otp -g manual/samples/key.hex >/dev/null; md5sum ft_otp.key
d86c7a54ec3f1ea6ae3f270b6edce719  ft_otp.key
0cbc5443c8f1a8258411eec53749ad14  ft_otp.key
$ head -c 12 ft_otp.key | base64 -d 2>/dev/null | xxd
00000000: 8000 0000 006b 1d43 99                   .....k.C.
```

- **Cifrar dos veces la misma clave da archivos distintos.**
- **Siempre empieza por `gAAAAA`**: decodificado, es un byte `0x80` (versión
  del formato) seguido de la fecha de cifrado en 8 bytes, en segundos desde
  1970 (aquí `00 00 00 00 6b 1d 43 99...`; 12 caracteres base64 dan solo 9 de
  los bytes), cuyos primeros bytes son ceros.

Es el formato **Fernet** de la librería `cryptography`:

- **AES-128-CBC** para cifrar, con un **IV aleatorio** en cada cifrado (por eso
  dos cifrados de lo mismo son distintos);
- **HMAC-SHA256** sobre todo el token: si cambia un solo byte, el descifrado
  **falla** en lugar de devolver basura. Se comprueba en la sección 7.

### Escribir el archivo sin ventana de exposición

Si se hiciera `open()` y después `chmod 600`, durante un instante el archivo
existiría con los permisos por defecto (normalmente legible por todos). Por
eso se crea **ya** con 600.

**Conclusión: `write_private()`, `master_key()`, `store_hex_key()` (líneas 89-120)**

```python
def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # nace con 600
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, 0o600)   # por si el archivo ya existía con otros permisos

def master_key(create):
    if os.path.isfile(MASTER_FILE):           # ~/.ft_otp/master.key
        ...                                   # leerla
    if not create:                            # en -k: sin ella no se descifra
        raise OTPError(...)
    os.makedirs(MASTER_DIR, mode=0o700, exist_ok=True)
    key = Fernet.generate_key()               # 32 bytes del generador seguro del sistema
    write_private(MASTER_FILE, key)
    return key

def store_hex_key(hex_key):
    token = Fernet(master_key(create=True)).encrypt(hex_key.encode())
    write_private(KEY_FILE, token)
```

`save_key()` (líneas 117-120) solo junta `read_hex_key()` + `store_hex_key()`
+ el mensaje de confirmación. Están separadas porque el bonus `-q` también
guarda la clave, sin repetir el mensaje.

---

## 7. Cuando algo va mal

```
$ ./ft_otp -k manual/samples/key.hex
./ft_otp: error: 'manual/samples/key.hex' is not a valid key file (not encrypted by ft_otp -g, modified, or made on another machine).
$ sed 's/./X/20' ft_otp.key > bad.key && ./ft_otp -k bad.key
./ft_otp: error: 'bad.key' is not a valid key file (not encrypted by ft_otp -g, modified, or made on another machine).
$ ./ft_otp -k missing.key
./ft_otp: error: cannot read 'missing.key': no such file or directory.
```

- Una clave **en claro** se rechaza: no es un token Fernet.
- Un solo carácter cambiado se detecta: falla el HMAC-SHA256 de Fernet.
  (`bad.key` es una copia con el carácter 20 cambiado por `X`. Si ya era una
  `X`, 1 vez de cada 64, el archivo no cambia y sale un código: se repite con
  un `-g` nuevo.)
- Un archivo cifrado con **otra clave maestra** (otro usuario u otra máquina)
  da el mismo error: para Fernet es indistinguible de uno modificado.

**Conclusión: `load_key()` (líneas 180-191)** lee el archivo (si falla,
`cannot read ...`), lo descifra con la clave maestra (si Fernet lanza
`InvalidToken`, `not a valid key file`) y convierte la clave hex en bytes con
`bytes.fromhex()` para el HMAC.

### Errores de uso

```
$ ./ft_otp
usage: ./ft_otp [-h] (-g KEY | -k FILE | -q [KEY])
./ft_otp: error: one of the arguments -g -k -q is required
$ ./ft_otp -g manual/samples/key.hex -k ft_otp.key
usage: ./ft_otp [-h] (-g KEY | -k FILE | -q [KEY])
./ft_otp: error: argument -k: not allowed with argument -g
$ ./ft_otp -k
usage: ./ft_otp [-h] (-g KEY | -k FILE | -q [KEY])
./ft_otp: error: argument -k: expected one argument
```

Los códigos de salida distinguen los dos tipos de error:

```
$ ./ft_otp -g key.txt; echo "exit $?"
./ft_otp: error: key must be 64 hexadecimal characters.
exit 1
$ ./ft_otp -k; echo "exit $?"
usage: ./ft_otp [-h] (-g KEY | -k FILE | -q [KEY])
./ft_otp: error: argument -k: expected one argument
exit 2
```

### La salida se cierra antes de tiempo

Ver solo el principio de la salida de `-q` (el QR es largo) parece inocente,
pero el primer intento acababa con un error:

```
$ ./ft_otp -q manual/samples/key.hex | head -4; echo "exit ${PIPESTATUS[0]}"
Key was successfully saved in ft_otp.key.

Scan this QR code with Google Authenticator, Authy, etc.:

./ft_otp: error: [Errno 32] Broken pipe
exit 1
$ ./ft_otp -k ft_otp.key | head -0; echo "exit ${PIPESTATUS[0]}"
Exception ignored in: <_io.TextIOWrapper name='<stdout>' mode='w' encoding='utf-8'>
BrokenPipeError: [Errno 32] Broken pipe
exit 120
```

`head` lee sus 4 líneas y cierra la tubería; la siguiente escritura de Python
lanza `BrokenPipeError`. Es una subclase de `OSError`, así que la atrapaba el
`except (OTPError, OSError)` de `main()` y la presentaba como un error del
programa. Con `-k` el fallo llegaba aún más tarde: el código se queda en el
búfer de `stdout` y Python lo escribe **al salir**, fuera de cualquier `try`
(de ahí el `Exception ignored` y el código 120).

No es un error: quien lee ya tiene lo que quería. Lo habitual en la línea de
comandos (`yes | head -1`) es terminar en silencio con código **141**
(128 + `SIGPIPE`). El arreglo, en `main()`:

1. `sys.stdout.flush()` al final del `try`: el búfer se vacía **dentro** del
   `try`, así que la tubería cerrada también se detecta con `-k`.
2. Un `except BrokenPipeError` **antes** del de `OSError` (si fuera después,
   nunca se llegaría a él).
3. Ahí, `os.dup2` apunta `stdout` a `/dev/null`: lo que quede en el búfer se
   descarta sin fallar cuando Python lo vacíe al salir. Y `sys.exit(141)`.

```
$ ./ft_otp -q manual/samples/key.hex | head -4; echo "exit ${PIPESTATUS[0]}"
Key was successfully saved in ft_otp.key.

Scan this QR code with Google Authenticator, Authy, etc.:

exit 141
$ ./ft_otp -k ft_otp.key | head -0; echo "exit ${PIPESTATUS[0]}"
exit 141
```

La clave ya se había guardado antes de escribir nada, así que `-q` no deja
nada a medias.

**Conclusión: `main()` (líneas 198-231)**

- `argparse` con un **grupo mutuamente excluyente y obligatorio**: `-g`, `-k`
  **o** `-q`, nunca ninguno ni dos. `argparse` da el error y sale con **2**.
- `prog=sys.argv[0]`: los errores salen como `./ft_otp: error: ...`, igual
  que en el ejemplo del enunciado.
- Los errores propios (`OTPError`) y del sistema (`OSError`: sin permisos,
  disco lleno...) salen con el mismo formato y código **1**.
- Si quien lee la salida la cierra antes de tiempo (`| head`), termina en
  silencio con código **141**, sin `Broken pipe`.
- El código de `-k` es lo **único** que va a `stdout`; los errores van a
  `stderr`. Así `./ft_otp -k ft_otp.key` se puede usar en scripts.

---

## 8. Bonus: el QR (`-q`)

El enunciado propone *"la creación de un código QR con generación de la
semilla"*. La pregunta es **qué** meter en el QR.

- ¿El código de 6 dígitos? No serviría: caduca en 30 s y no permite calcular
  los siguientes.
- Lo que la app necesita es lo mismo que `-k`: **el secreto**. Lo lee una vez
  y desde entonces calcula ella los códigos, sin conexión. El QR
  **aprovisiona** el secreto; la app **genera** los códigos.

Con la clave fija (el nombre de usuario de la URI varía):

```
$ ./ft_otp -q manual/samples/key.hex
Key was successfully saved in ft_otp.key.

Scan this QR code with Google Authenticator, Authy, etc.:

█████████████████████████████████████████████████████
██ ▄▄▄▄▄ ███▀▄█▀▄▄▄█▀▀█▄▀▄ ▄▄▄ ▄▀▀ ▀▄▀█ ▀▀ █ ▄▄▄▄▄ ██
██ █   █ █ ▄▀  ▄▀▀▄▀██▄█ ▀▄▄▄█▄   ▀▀▀▀█▀█ ▄█ █   █ ██
...
██▄▄▄▄▄▄▄█▄██▄▄▄▄█▄██▄██▄█▄██▄█▄▄█████▄██▄█████▄▄▄▄██
▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀

Or enter the key manually:
otpauth://totp/ft_otp%3Addel-bla?secret=WEZGQB625Z7Z4YCMSEKJHAPOOGS3X5YGMX35CKDIB6CHN3SIAV6A&issuer=ft_otp&algorithm=SHA1&digits=6&period=30
```

El QR contiene esa URI (*Key Uri Format*, el estándar de facto de Google). Dos
cosas a comprobar:

**El `secret=` es la clave, en Base32.** Las apps leen el secreto en Base32,
no en hex. Decodificándolo (con el relleno `=` que la URI omite) sale
`key.hex` byte a byte:

```
$ echo WEZGQB625Z7Z4YCMSEKJHAPOOGS3X5YGMX35CKDIB6CHN3SIAV6A==== | base32 -d | xxd -p -c 32
b1326807daee7f9e604c91149381ee71a5bbf70665f7d128680f8476ee48057c
```

**La app calculará lo mismo que `-k`.** `algorithm=SHA1&digits=6&period=30`
son los valores del programa. `oathtool -b` acepta el secreto en Base32, como
una app:

```
$ ./ft_otp -k ft_otp.key; oathtool --totp -b WEZGQB625Z7Z4YCMSEKJHAPOOGS3X5YGMX35CKDIB6CHN3SIAV6A
110438
110438
```

Sin clave, `-q` genera una semilla aleatoria (cambia cada vez) con los mismos
256 bits que exige `-g`, y la muestra para poder guardarla:

```
$ ./ft_otp -q
Key was successfully saved in ft_otp.key.

Generated seed (keep it safe): dd6f62cb715b3b069f9508e567a15c849ddae1273f962795e9e6c4db60278455

Scan this QR code with Google Authenticator, Authy, etc.:
...
```

Con una clave mala, el mismo error que `-g`:

```
$ ./ft_otp -q 1234
./ft_otp: error: key must be 64 hexadecimal characters.
```

**Conclusión (líneas 127-177)**

- `generate_seed()`: `secrets.token_hex(32)`, 64 caracteres hex del
  generador criptográficamente seguro.
- `qr_command()`: semilla (aleatoria o validada con `read_hex_key()`) →
  `store_hex_key()` (así `-k ft_otp.key` da después los códigos de esa
  semilla) → URI → QR.
- `otpauth_uri()`: `base64.b32encode(...).rstrip("=")` y los parámetros
  `algorithm`, `digits`, `period` sacados de las mismas constantes que usa
  `hotp()`.
- `print_qr()`: librería `qrcode`, importada solo aquí (sin ella, el resto
  del programa funciona). Los caracteres de bloque son UTF-8, así que se
  escriben con un `TextIOWrapper` utf-8 sobre `sys.stdout.buffer`: una consola
  de Windows en cp1252 fallaría.

`manual/index.html` dibuja el mismo QR en el navegador a partir de una clave.

---

## Mapa del programa

Lo construido, en el orden en que lo recorre `main()`:

```
main()                      -g KEY | -k FILE | -q [KEY] (exactamente una)
 ├─ -g → save_key()
 │       ├─ read_hex_key()  archivo o argumento → validar (sección 3)
 │       └─ store_hex_key() cifrar con Fernet y escribir ft_otp.key (sección 6)
 │           ├─ master_key()    leer o crear ~/.ft_otp/master.key
 │           └─ write_private() crear el archivo ya con permisos 600
 ├─ -q → qr_command()       semilla → store_hex_key() → URI → QR (sección 8)
 └─ -k → load_key()         leer y descifrar ft_otp.key (sección 7)
         └─ totp()          hora → contador (sección 4.1)
             └─ hotp()      contador → HMAC-SHA1 → truncado → 6 dígitos (4.2-4.5)
```

## Limpieza

```sh
rm -f ft_otp.key bad.key key.txt key.hex
rm -r ~/.ft_otp      # la clave maestra: cualquier ft_otp.key hecho con ella deja de leerse
deactivate
```

---

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Cómo coinciden servidor y app sin comunicarse? | Comparten un secreto (repartido una vez) y un contador que ven cambiar a la vez: el reloj. |
| ¿Diferencia entre HOTP y TOTP? | HOTP usa un contador que sube en cada uso; TOTP usa como contador el tiempo en ventanas de 30 s. |
| ¿Cómo usas HOTP? | `totp()` calcula el contador con la hora y llama a `hotp()`, que es el algoritmo del RFC 4226. |
| ¿Qué es el truncado dinámico? | Usar los 4 bits bajos del último byte del HMAC como posición para leer 4 bytes. |
| ¿Por qué `& 0x7FFFFFFF`? | `8e ca 56 06` es 2395624966 sin signo y −1899342330 con signo: sin la máscara, cada lenguaje daría un código distinto. |
| ¿Por qué 6 dígitos con ceros? | `% 10**6` da hasta 6 cifras y `zfill(6)` rellena: `17016` → `017016`. |
| ¿Por qué cambia cada 30 s? | `int(time / 30)` es el mismo número durante 30 segundos. |
| ¿Depende de la zona horaria? | No: `time.time()` cuenta segundos desde 1970 en UTC. |
| ¿Por qué parece aleatorio si no lo es? | Sale de un HMAC: cambiar el contador en 1 cambia los 20 bytes por completo, de forma impredecible sin la clave. |
| ¿Cómo sabes que es correcto? | Coincide con `oathtool`, con los vectores de los RFC 4226 y 6238 y con `pyotp` en 500 casos aleatorios. |
| ¿Cómo está cifrado `ft_otp.key`? | Fernet (AES-128-CBC + HMAC-SHA256). La clave maestra está en `~/.ft_otp/master.key`, con permisos 600. |
| ¿Por qué empieza por `gAAAAA`? | Es el byte de versión `0x80` y la fecha de cifrado, en base64. |
| ¿Y si modifico `ft_otp.key`? | Falla el HMAC de Fernet y se rechaza. |
| ¿Y si paso `key.hex` a `-k`? | Se rechaza: no es un archivo cifrado por `-g`. |
| ¿Por qué 64 caracteres mínimo? | 64 hex = 32 bytes = 256 bits: imposible de adivinar por fuerza bruta. |
| ¿Por qué la longitud tiene que ser par? | Cada byte son 2 caracteres hex. |
| ¿Usas librerías de TOTP? | No. Solo `hmac`/`hashlib` (HMAC-SHA1), `time` (hora) y `cryptography` (cifrar el archivo). |
| ¿Qué hace el bonus `-q`? | Genera (o acepta) la semilla, la guarda cifrada y muestra un QR `otpauth://` para darla de alta en una app. |
| ¿El QR lleva el código o la clave? | La **clave**. La app la lee una vez y genera ella los códigos; un QR con el código caducaría en segundos. |
| ¿Por qué el QR lleva el secreto en Base32? | Es lo que exige el *Key Uri Format*; decodificado es `key.hex` byte a byte. |

---

## Para qué sirve en el mundo real

**Caso de uso.** Es el **segundo factor (2FA / MFA)** de un inicio de sesión:
exactamente lo que hay detrás de Google Authenticator, Authy o 1Password. La
contraseña (algo que sabes) se combina con un código que cambia cada 30 s (algo
que tienes: la semilla en tu móvil).

**Quién la usa.** Desarrolladores que implementan autenticación y equipos de
seguridad que despliegan MFA en una organización.

**Dónde se usa.** Proteger cuentas sensibles: paneles de administración, VPN,
SSH, banca, correo. Si roban tu contraseña, sin el OTP no entran.

**Por qué importa aprenderlo.** Entiendes por qué MFA frena el robo de
credenciales, el modelo de **secreto compartido + tiempo**, y también sus
límites: el *phishing* de OTP en tiempo real, el robo de la semilla, y la
necesidad de que los relojes estén sincronizados.
