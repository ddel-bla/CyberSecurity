# ft_otp: cómo funciona (lo importante a entender)

Programa: [`ft_otp`](../ft_otp). Guarda una clave secreta cifrada (`-g`) y, a
partir de ella, genera una contraseña de 6 dígitos que cambia cada 30 segundos
(`-k`). Son los mismos códigos que dan Google Authenticator y apps parecidas.
El **bonus** `-q` muestra además un código QR para dar de alta **la clave** (no el
código) en esas apps (sección 9); el manual web lo dibuja en vivo.

## Visión general

```
main()                      lee las opciones: -g KEY | -k FILE | -q [KEY] (una)
 ├─ -g → save_key()
 │       ├─ read_hex_key()  lee la clave (de un archivo o del argumento) y la valida
 │       └─ store_hex_key() la cifra y escribe ft_otp.key con permisos 600
 │           ├─ master_key()    obtiene (o crea) la clave maestra de cifrado
 │           └─ write_private() escritura atómica con permisos 600
 ├─ -q → qr_command()       (bonus) genera o lee la semilla, la guarda y...
 │       ├─ generate_seed() crea una semilla aleatoria si no se pasa KEY
 │       ├─ otpauth_uri()   compone la URI otpauth:// (secreto en Base32)
 │       └─ print_qr()      la dibuja como QR en la terminal
 └─ -k → load_key()         lee ft_otp.key y lo descifra
         └─ totp()          tiempo → contador
             └─ hotp()      contador → HMAC-SHA1 → truncado → 6 dígitos
```

## Conceptos antes de empezar

| Término | Qué es |
|---|---|
| **OTP** | *One-Time Password*: una contraseña que solo sirve una vez o durante poco tiempo. |
| **HOTP** (RFC 4226) | OTP basada en un **contador**: `HOTP(clave, contador)`. Cada vez que se usa, el contador sube. |
| **TOTP** (RFC 6238) | HOTP donde el contador es **el tiempo**: `contador = segundos desde 1970 / 30`. Cliente y servidor solo necesitan la misma clave y la hora correcta. |
| **HMAC** | Una "firma" que se calcula con una clave secreta y un mensaje. Sin la clave es imposible calcularla o predecirla. |
| **SHA-1** | La función hash que usa el HMAC de HOTP. Da 20 bytes. |

El enunciado pide **TOTP usando HOTP**: eso es justo lo que hace el programa.
`totp()` solo calcula el contador a partir de la hora y llama a `hotp()`.

> **¿Por qué SHA-1 si está "roto"?** Lo que está roto en SHA-1 es la
> resistencia a colisiones (encontrar dos mensajes con el mismo hash). HMAC
> no depende de eso, y HMAC-SHA1 sigue considerándose seguro. Además, es lo que
> usan por defecto el RFC, `oathtool` y las apps de autenticación.

---

## 1. Cabecera e imports (líneas 1-24)

El *shebang* `#!/usr/bin/env python3` hace que `./ft_otp` se ejecute
directamente (como en Arachnida: sin extensión y con `chmod +x`). Con el entorno
virtual activado (`source .venv/bin/activate`), usa el Python de `.venv`, que
tiene `cryptography` instalado.

| Import | Para qué |
|---|---|
| `argparse` | Opciones `-g` / `-k` |
| `hashlib`, `hmac` | **HMAC-SHA1**: la pieza criptográfica de HOTP (librería estándar) |
| `os` | Rutas, permisos, crear archivos |
| `string` | `string.hexdigits` = `0123456789abcdefABCDEF` |
| `struct` | Convertir entre números y bytes |
| `sys` | Errores por `stderr` y código de salida |
| `time` | La hora del sistema (el enunciado dice que se debe usar) |
| `base64`, `secrets`, `io`, `urllib.parse` | Solo para el bonus `-q`: Base32 del secreto, semilla aleatoria, salida UTF-8, codificar la URI |
| `cryptography.fernet` | Librería externa: cifrar `ft_otp.key` |
| `qrcode` (import perezoso) | Librería externa **solo del bonus**: dibujar el QR |

> **Pregunta típica:** "¿Usas una librería de TOTP?"
> No. `hmac` y `hashlib` solo calculan HMAC-SHA1, que es un ingrediente.
> El algoritmo HOTP (contador en 8 bytes, truncado dinámico, módulo 10^6) y el
> TOTP (el contador a partir del tiempo) los he escrito yo. El enunciado
> permite librerías que "faciliten la implementación" mientras no hagan el
> trabajo sucio: por ejemplo `pyotp` estaría prohibida.

## 2. Constantes (líneas 26-35)

```python
KEY_FILE = "ft_otp.key"
MIN_KEY_LENGTH = 64
DIGITS = 6
TIME_STEP = 30
MASTER_DIR = os.path.join(os.path.expanduser("~"), ".ft_otp")
MASTER_FILE = os.path.join(MASTER_DIR, "master.key")
```
- `KEY_FILE`, `MIN_KEY_LENGTH`, `DIGITS`: los fija el enunciado.
- `TIME_STEP = 30`: el valor por defecto del RFC 6238 y de `oathtool`. Si no
  fuera el mismo, los códigos no coincidirían con la referencia.
- `MASTER_FILE`: la clave que cifra `ft_otp.key`. `expanduser("~")` es la
  carpeta personal del usuario (`/home/usuario`, `C:\Users\usuario`). Está
  **fuera del proyecto** a propósito (ver sección 6).

`OTPError` (línea 31) es una excepción propia para los errores "esperados"
(clave mal formada, archivo inválido...). Así `main()` los muestra como un
mensaje limpio en lugar de un *traceback*.

## 3. `hotp(key, counter)`: el algoritmo (líneas 46-56)

Es el corazón del proyecto: la sección 5.3 del RFC 4226, paso a paso.

**Paso 1: HMAC-SHA1 del contador**
```python
msg = struct.pack(">Q", counter)
digest = hmac.new(key, msg, hashlib.sha1).digest()
```
- `struct.pack(">Q", counter)`: el contador como **8 bytes big-endian**
  (`>` = el byte más significativo primero, `Q` = entero sin signo de 8 bytes).
  Ejemplo: `1` → `00 00 00 00 00 00 00 01`. El RFC lo exige así.
- `hmac.new(...).digest()`: 20 bytes que dependen de la clave y del contador.

**Paso 2: truncado dinámico** (*dynamic truncation*)
```python
offset = digest[-1] & 0x0F
code = struct.unpack(">I", digest[offset:offset + 4])[0]
code &= 0x7FFFFFFF
```
- `digest[-1] & 0x0F`: los **4 bits bajos del último byte**. Valen de 0 a 15
  y dicen **desde qué posición** leer. Por eso se llama "dinámico": la
  posición cambia con cada HMAC.
- Se leen **4 bytes** desde esa posición y se interpretan como un entero de
  32 bits big-endian (`">I"`). Como mucho, offset 15 + 4 = 19: siempre cabe en
  los 20 bytes.
- `& 0x7FFFFFFF`: pone a 0 el **primer bit**. Así el número es siempre
  positivo (entre 0 y 2^31 − 1), y da igual si el lenguaje trata los enteros
  con signo o sin signo: todos obtienen el mismo resultado.

**Paso 3: quedarse con 6 dígitos**
```python
return str(code % 10 ** digits).zfill(digits)
```
- `% 1000000`: el resto de dividir entre un millón = las 6 últimas cifras.
- `zfill(6)`: rellena con ceros a la izquierda. Si sale `42817`, devuelve
  `042817`. Así **siempre son 6 dígitos**, como pide el enunciado.

> **Pregunta típica:** "¿Por qué la contraseña parece aleatoria?"
> Porque sale de un HMAC: cambiar el contador en 1 cambia por completo los 20
> bytes, de forma imprevisible para quien no tiene la clave. No es aleatoria de
> verdad (con la misma clave y la misma hora sale lo mismo, y eso es lo que
> permite comprobarla), pero es **impredecible** sin la clave.

## 4. `totp(key, now)` (líneas 59-68)

```python
return hotp(key, int(now // TIME_STEP))
```
- `time.time()`: segundos desde el 1/1/1970 00:00 UTC (*Unix epoch*). Es
  igual en todo el mundo: **no depende de la zona horaria**.
- `// 30`: división entera. Durante 30 segundos el resultado es el mismo, y
  por tanto la contraseña también. Los cambios caen en el segundo :00 y :30 de
  cada minuto.
- El parámetro `now` permite calcular el código de cualquier momento (sirve
  para probar con los vectores del RFC).

> **Pregunta típica:** "¿Qué pasa si el reloj está mal?"
> Saldrían otros códigos. TOTP necesita que los relojes estén sincronizados
> (por NTP). Los servidores reales suelen aceptar también la ventana anterior y
> la siguiente para tolerar pequeños desfases.

## 5. `read_hex_key(arg)`: leer y validar la clave (líneas 71-86)

1. **¿Archivo o clave?** Si `arg` es un archivo que existe, se lee. Si no,
   se toma el propio argumento como clave. Así funcionan las dos formas:
   `./ft_otp -g key.hex` (como en el ejemplo del enunciado) y
   `./ft_otp -g 3132...` (el enunciado dice "recibe como argumento una clave").
2. **`strip()`**: quita espacios y saltos de línea del principio y el final.
   `echo "..." > key.hex` añade un `\n` al final; sin esto, una clave correcta
   se rechazaría.
3. **Validación**, y si falla, el mensaje exacto del enunciado:
   - al menos 64 caracteres;
   - **longitud par**: cada byte son 2 caracteres hex; con 65 sobraría medio
     byte;
   - todos los caracteres en `0-9a-fA-F`.
4. Se devuelve en minúsculas, para guardarla siempre igual.

> **¿Qué es una clave hexadecimal?** Bytes escritos con 2 caracteres cada uno
> (`ff` = 255). 64 caracteres hex = **32 bytes = 256 bits**. Para la clave real
> del HMAC se convierten de nuevo a bytes con `bytes.fromhex()`.

## 6. Guardar la clave de forma segura (líneas 89-121)

El enunciado pide que `ft_otp.key` esté **cifrado**. Problema clásico: para
descifrarlo, el programa necesita otra clave, y esa clave hay que guardarla en
algún sitio.

**Decisión tomada:**
- `ft_otp.key` (en la carpeta actual) contiene la clave **cifrada**.
- La **clave maestra** que lo cifra está en `~/.ft_otp/master.key`, en la
  carpeta personal, **fuera del proyecto**.
- Los dos archivos tienen permisos **600** (solo su dueño puede leerlos) y la
  carpeta `~/.ft_otp` tiene **700**.

Resultado: si alguien se lleva `ft_otp.key` (lo sube a git, lo copia...), no
le sirve de nada sin la clave maestra.

**`write_private(path, data)`** (89-95)
```python
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
```
Crea el archivo **directamente** con permisos 600. Si se usara `open()` y
después `chmod`, habría un instante en que el archivo existiría con los
permisos por defecto (normalmente legible por todos). El `os.chmod` final
corrige los permisos si el archivo ya existía de antes con otros.

**`master_key(create)`** (97-108)
- Si existe `master.key`, la lee.
- Si no existe y estamos en `-g` (`create=True`): crea la carpeta y una clave
  aleatoria con `Fernet.generate_key()` (32 bytes aleatorios del generador
  seguro del sistema).
- Si no existe y estamos en `-k`: error, porque sin ella no se puede
  descifrar nada.

**`store_hex_key(hex_key)`** (111-115) y **`save_key(arg)`** (117-121):
`store_hex_key` cifra la clave con Fernet y escribe `ft_otp.key`; `save_key`
valida el argumento con `read_hex_key`, llama a `store_hex_key` e imprime el
mensaje de confirmación. Se separan porque el bonus `-q` también necesita
guardar la clave (reutiliza `store_hex_key` sin repetir el mensaje).

**¿Qué es Fernet?** Un formato de la librería `cryptography` que combina:
- **AES-128 en modo CBC** para cifrar (con un IV aleatorio: cifrar dos veces lo
  mismo da resultados distintos);
- **HMAC-SHA256** para firmar el resultado: si alguien cambia un solo byte,
  el descifrado **falla** en lugar de devolver basura.

Por eso `ft_otp.key` empieza siempre por `gAAAAA...`: es la versión del formato
y la fecha, en base64.

> **Pregunta típica:** "Si la clave maestra está en el mismo ordenador, ¿qué
> protege?"
> Protege `ft_otp.key` cuando sale de la máquina o lo ve otro usuario (git,
> copias de seguridad, carpetas compartidas). Contra alguien que ya controla tu
> cuenta no hay protección posible sin pedir una contraseña cada vez, y el
> ejemplo del enunciado usa `-k` sin pedir nada. Es el mismo compromiso que
> hacen las apps de autenticación al guardar sus claves en el móvil.

## 7. `load_key(path)` (líneas 180-196)

1. Lee el archivo. Si no existe o no se puede leer → `cannot read ...`.
2. Lo descifra con la clave maestra. Fernet lanza `InvalidToken` si:
   - el archivo **no está cifrado** (por ejemplo, se pasa `key.hex`
     directamente);
   - se ha **modificado** (falla la firma HMAC);
   - se cifró con **otra clave maestra** (otro usuario u otra máquina).

   En los tres casos se muestra el mismo error: "not a valid key file".
3. Convierte la clave hex en bytes (`bytes.fromhex`) para el HMAC.

## 8. `main()` (líneas 198-224)

```python
parser = argparse.ArgumentParser(prog=sys.argv[0], ...)
group = parser.add_mutually_exclusive_group(required=True)
```
- `prog=sys.argv[0]`: el nombre con el que se ha lanzado el programa. Así los
  errores salen como `./ft_otp: error: ...`, igual que en el ejemplo del
  enunciado.
- **Grupo mutuamente excluyente y obligatorio**: hay que poner `-g`, `-k`
  **o** `-q`, nunca más de uno ni ninguno. `argparse` muestra el error solo.
  `-q` usa `nargs="?"` con `const=""`: si se pone `-q` sin valor, se genera una
  semilla aleatoria; con valor, se usa esa clave.
- Los errores propios (`OTPError`) y del sistema (`OSError`: sin permisos,
  disco lleno...) se muestran con el mismo formato, y el programa sale con
  código **1**. Los errores de opciones de `argparse` salen con código **2**.
- El código de `-k` se imprime **solo** por `stdout`; los errores van por
  `stderr`. Así `./ft_otp -k ft_otp.key` se puede usar en scripts.

## 9. Bonus: código QR (`-q`, líneas 127-196)

El enunciado propone como bonus *"la creación de un código QR con generación de
la semilla"*.

**Qué contiene el QR (y para qué sirve).** El QR lleva **la clave secreta**
(en Base32), **no** el código de 6 dígitos. Es la forma de *dar de alta* la cuenta
en Google Authenticator, Authy, etc.: la app lee la clave **una vez** y a partir de
ahí genera ella misma los códigos que cambian cada 30 s, sin volver a necesitar el
QR ni a `ft_otp`. Por eso, tras escanearlo, la app muestra el mismo código que
`./ft_otp -k ft_otp.key`, y escanearlo dos veces simplemente vuelve a dar de alta la
misma cuenta. Esto es justo lo que hacen las apps reales: el QR **aprovisiona** el
secreto, la app **genera** los códigos. Un QR que llevara el código de turno no
serviría de nada (caduca en segundos y no permite generar los siguientes).

Con `./ft_otp -q`:

1. **`generate_seed()`** (127-130): si no se pasa clave, crea una semilla
   aleatoria de 64 caracteres hex con `secrets.token_hex(32)` (generador
   criptográficamente seguro, los mismos 256 bits que exige `-g`). Si se pasa
   `KEY`, se valida con `read_hex_key` igual que en `-g`.
2. **`store_hex_key()`**: guarda la clave cifrada en `ft_otp.key`, así que
   después `-k ft_otp.key` genera los códigos de esa misma semilla.
3. **`otpauth_uri()`** (132-139): compone la URI estándar *Key Uri Format*:
   ```
   otpauth://totp/ft_otp:usuario?secret=BASE32&issuer=ft_otp&algorithm=SHA1&digits=6&period=30
   ```
   El secreto viaja en **Base32** (`base64.b32encode`), que es lo que leen
   Google Authenticator, Authy, etc. (no en hex). Los parámetros
   `algorithm=SHA1&digits=6&period=30` son justo los valores del programa, así
   que la app calcula **los mismos códigos** que `-k`.
4. **`print_qr()`** (142-164): dibuja la URI como QR en la terminal con la
   librería `qrcode` (import perezoso: solo hace falta para el bonus). Los
   caracteres de bloque son UTF-8, así que se escriben envolviendo
   `sys.stdout.buffer` en un `TextIOWrapper` utf-8 (una consola en cp1252
   fallaría). Con `fit=True` el QR se ajusta al tamaño mínimo necesario.

> **¿Por qué Base32 y no hex?** El *Key Uri Format* (el estándar de facto de
> Google) define el secreto en Base32 sin relleno. La semilla es la misma; solo
> cambia la codificación con que se escribe en la URI.

> **Comprobación:** el secreto Base32 de la URI, decodificado, es byte a byte
> la semilla guardada; y el OTP de `-k` coincide con el que muestra la app tras
> escanear el QR (y con `oathtool`).

---

## Cómo se ha comprobado

- Los **vectores de prueba oficiales** del RFC 4226 (HOTP, contadores 0 a 9)
  y del RFC 6238 (TOTP con SHA-1, desde el año 1970 hasta el 2603) dan los
  resultados del RFC.
- 500 claves aleatorias en momentos aleatorios dan lo mismo que `pyotp`
  (usada solo para comprobar, no está en el proyecto).
- En la evaluación se compara con `oathtool --totp $(cat key.hex)`, que usa
  los mismos valores por defecto: SHA-1, 30 segundos, 6 dígitos.

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Diferencia entre HOTP y TOTP? | HOTP usa un contador que se incrementa en cada uso; TOTP usa como contador el tiempo dividido en ventanas de 30 s. |
| ¿Cómo usas HOTP? | `totp()` calcula el contador con la hora y llama a `hotp()`, que es el algoritmo del RFC 4226. |
| ¿Qué es el truncado dinámico? | Usar los 4 últimos bits del HMAC como posición para leer 4 bytes, y quitarles el bit de signo. |
| ¿Por qué `& 0x7FFFFFFF`? | Para que el número sea positivo en cualquier lenguaje (evita problemas con enteros con signo). |
| ¿Por qué 6 dígitos con ceros? | `% 10**6` da hasta 6 cifras y `zfill(6)` rellena: `042817`. |
| ¿Por qué cambia cada 30 s? | `int(time / 30)` es el mismo número durante 30 segundos. |
| ¿Depende de la zona horaria? | No: `time.time()` es UTC (segundos desde 1970). |
| ¿Cómo está cifrado `ft_otp.key`? | Con Fernet (AES-128-CBC + HMAC-SHA256). La clave maestra está en `~/.ft_otp/master.key`, con permisos 600. |
| ¿Y si modifico `ft_otp.key`? | La firma de Fernet no cuadra y se rechaza. |
| ¿Y si paso `key.hex` a `-k`? | Se rechaza: no es un archivo cifrado por `-g`. |
| ¿Por qué 64 caracteres mínimo? | 64 hex = 32 bytes = 256 bits de clave: imposible de adivinar por fuerza bruta. |
| ¿Por qué la longitud tiene que ser par? | Cada byte son 2 caracteres hex. |
| ¿Usas librerías de TOTP? | No. Solo `hmac`/`hashlib` (HMAC-SHA1), `time` (hora) y `cryptography` (cifrar el archivo). |
| ¿Qué hace el bonus `-q`? | Genera (o acepta) la semilla, la guarda cifrada y muestra un QR `otpauth://` para darla de alta en una app de autenticación. |
| ¿El QR lleva el código o la clave? | La **clave** (el secreto). La app la lee una vez y genera ella los códigos; un QR con el código no serviría (caduca en segundos). |
| ¿Por qué el QR lleva el secreto en Base32? | Es lo que exige el *Key Uri Format*; la semilla es la misma, solo cambia la codificación. |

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
