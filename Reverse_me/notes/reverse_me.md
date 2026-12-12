# Reverse me: cómo funciona (lo importante a entender)

Esta guía explica, paso a paso, cómo se ha resuelto cada binario, de dónde
sale cada contraseña, qué hace cada `source.c` y cómo funcionan los parches
del bonus.

---

## 0. Lo primero que miré en cada binario

```sh
file binary/level1 binary/level2 binary/level3
nm -D binary/level1          # funciones de libc que usa
strings binary/level1        # cadenas de texto
objdump -d -M intel binary/level1   # desensamblado (sintaxis Intel)
```

- **level1 y level2**: ELF 32-bit (i386), PIE, *not stripped* (conservan los
  nombres de las funciones, lo cual ayuda mucho).
- **level3**: ELF 64-bit (x86-64), PIE, *not stripped*.
- Los tres usan `scanf` para leer la clave y `strcmp` para compararla. Son
  crackmes de comparación: la clave correcta existe dentro del binario o se
  construye a partir de la entrada.

Detalle de PIE importante para el bonus: el segmento de código se carga en el
mismo sitio del fichero (`LOAD off 0x1000 -> vaddr 0x1000`), así que **la
dirección que muestra objdump es también el offset dentro del fichero**. Por
eso puedo parchear por offset sin cálculos raros.

---

## 1. level1 — fácil (la clave está en claro)

### Qué hace

```
main:
  copia "__stack_check" (13 caracteres + \0) desde .rodata a una variable local
  printf("Please enter key: ")
  scanf("%s", input)
  strcmp(input, "__stack_check")
  jne  -> "Nope.\n"     ; si son distintos
          "Good job.\n" ; si son iguales
```

La cadena `__stack_check` aparece en `.rodata` y en `strings`. No hay ninguna
transformación: **la contraseña es literalmente `__stack_check`**.

Se copia en cuatro trozos (4+4+4+2 bytes) solo porque el compilador
inicializa el `char key[14] = "__stack_check"` con movimientos de 4 y 2 bytes;
es un detalle del compilador, no una ofuscación.

### Cómo lo verifiqué con gdb

```sh
gdb ./binary/level1
(gdb) break strcmp
(gdb) run
Please enter key: AAAA
(gdb) x/s *(char **)($esp + 4)    # 1er argumento: lo que escribí ("AAAA")
(gdb) x/s *(char **)($esp + 8)    # 2º argumento: "__stack_check"
```

Al parar en `strcmp` se ven los dos argumentos: el segundo es la clave buena.
En 32 bits los argumentos van en la pila; al entrar en la función, `$esp`
apunta a la dirección de retorno, así que el primero está en `$esp + 4` y el
segundo en `$esp + 8`. (En level3, de 64 bits, van en registros: `x/s $rdi` y
`x/s $rsi`.)

### `password`

```
__stack_check
```

### `source.c`

Una copia fiel: buffer, `scanf("%s", ...)`, `strcmp`, los dos `printf`.

---

## 2. level2 — media (dígitos → caracteres, "delabere")

### Qué hace

```
scanf("%23s", input)        ; return debe ser 1 (si no -> no())
if (input[1] != '0') no()   ; debe empezar por "00"
if (input[0] != '0') no()
memset(key, 0, 9); key[0] = 'd'
i = 2; j = 1
while (strlen(key) < 8 && i < strlen(input)):
    group = input[i..i+2]   ; 3 dígitos
    key[j] = (char) atoi(group)
    i += 3; j += 1
strcmp(key, "delabere")
jne no()    else ok()
```

- `no()` imprime `Nope.` y hace `exit(1)`.
- `ok()` imprime `Good job.`.
- La clave objetivo `delabere` está en `.rodata` (se ve con `strings`).

### El razonamiento

La clave se construye empezando por `'d'` y añadiendo un carácter por cada
grupo de 3 dígitos, que se interpreta como número con `atoi` y se convierte a
carácter (su código ASCII). Como `key` ya empieza por `'d'`, faltan las letras
`elabere`:

```
e=101  l=108  a=097  b=098  e=101  r=114  e=101
```

Y la entrada debe empezar por `00`. Entonces:

```
00  101 108 097 098 101 114 101
^^ prefijo obligatorio
```

**Contraseña: `00101108097098101114101`**

### Otras contraseñas válidas

El enunciado avisa de que hay varias. Esta es la directa, pero también valen
(todas comprobadas con el binario original):

| Contraseña | Por qué funciona |
|---|---|
| `00357108097098101114101` | `(char)357` = 357 - 256 = 101 = `e`: al guardar en un `char` solo cuenta el byte bajo |
| `00101108+97098101114101` | `atoi("+97")` = 97: `atoi` acepta un signo delante |
| `00101108097098101114101999` | `%23s` solo lee 23 caracteres: lo que sobra ni se lee |

### Funciones señuelo

El binario tiene `xd`, `xxd`, `xxxd`, `xyxxd`, `n`, `ww`: solo imprimen texto
en latín (el "lorem ipsum" que se ve en `strings`). **No las llama nadie**
(`objdump -d | grep call` no muestra ninguna llamada a ellas). Son ruido para
despistar. En el `source.c` no hacen falta.

### gdb

```sh
gdb ./binary/level2
(gdb) break strcmp
(gdb) run
Please enter key: 00101108097098101114101
(gdb) x/s *(char **)($esp + 4)    # 1er argumento: la key construida, "delabere"
```

---

## 3. level3 — difícil (igual que level2 + switch ofuscado)

### Qué hace

Misma mecánica que level2, en 64 bits y con otras constantes:

```
scanf("%23s", input)         ; return debe ser 1
if (input[1] != '2') fail    ; debe empezar por "42"
if (input[0] != '4') fail
memset(key,0,9); key[0] = '*'  (0x2a = 42)
bucle igual: grupos de 3 dígitos -> atoi -> carácter
objetivo: strcmp(key, "********")   ; 8 asteriscos
switch (resultado del strcmp):
    solo case 0 -> "Good job."
    el resto    -> "Nope." y exit(1)
```

- `'*'` es el ASCII 42. La clave es ocho asteriscos: el primero ya está puesto
  (`key[0]='*'`), faltan 7, cada uno del grupo `042`.
- Debe empezar por `42`.

```
42  042 042 042 042 042 042 042
^^ prefijo obligatorio (input[0]='4', input[1]='2')
```

**Contraseña: `42042042042042042042042`**

Por los mismos motivos que en level2 también valen, por ejemplo,
`42298298298298298298298` (298 - 256 = 42) y `42+42+42+42+42+42+42+42`.

### El switch ofuscado

En vez de un simple `jne`, el binario mete el resultado de `strcmp` en una
variable y hace un `switch` con muchos `case` (-2, -1, 1, 2, 3, 4, 5, 115…).
Todos llaman a `___syscall_malloc()` (que **imprime `Nope.`**, nombre
engañoso). Solo `case 0` llama a `____syscall_malloc()` (que imprime
`Good job.`). Como `strcmp` devuelve 0 cuando son iguales, el único camino
bueno es el `case 0`.

Los nombres `___syscall_malloc` / `____syscall_malloc` son trampa: no tienen
nada que ver con malloc ni con syscalls, solo imprimen un `puts`. Igual que en
level2, hay funciones señuelo (`wt`, `nice`, `try`, `but`, `this`, `it`,
`not`, `that`, `easy`) que solo imprimen una palabra y **nadie las llama**.

---

## 4. Bonus — los parches

Objetivo del enunciado: que cada binario valide **cualquier** contraseña, sin
`LD_PRELOAD` y sin inyectar nada en ejecución. Solución: reescribir unos bytes
de **una copia** del binario. `bonus/patch.sh` lo hace y comprueba antes el
sha256 y los bytes originales de cada offset (si no coinciden, aborta).

### Idea de los saltos

- `0F 84 rel32` = `je`  (salta si iguales)
- `0F 85 rel32` = `jne` (salta si distintos)

Ambos ocupan 6 bytes. Dos maneras de neutralizarlos manteniendo el tamaño:

- **Que no salte nunca** (caer en el éxito): 6 × `90` (`nop`).
- **Que salte siempre** (saltarse un `call` al fallo): convertir el `je` en un
  `jmp` incondicional del mismo tamaño: `90 E9 rel32` (un `nop` + `E9` + el
  mismo desplazamiento de 4 bytes, porque `je` y `jmp` lo miden desde el mismo
  punto).

### level1

| Offset | Original | Nuevo | Efecto |
|---|---|---|---|
| `0x1244` | `0F 85 16…` (`jne Nope`) | `90 ×6` | nunca salta a Nope → siempre Good job |

### level2

Las tres comprobaciones son `je <sigue>; call no`; las convierto en `jmp` para
saltarme el `call no`. El test final es `jne no`, lo neutralizo con `nop`.

| Offset | Original | Nuevo |
|---|---|---|
| `0x131e` | `je`  | `90 E9 …` (ignora scanf) |
| `0x1337` | `je`  | `90 E9 …` (ignora input[1]!='0') |
| `0x1350` | `je`  | `90 E9 …` (ignora input[0]!='0') |
| `0x146d` | `jne` | `90 ×6` (siempre ok()) |

### level3

Las tres guardas igual que level2. Para el switch sobrescribo su primera
instrucción con un `jmp` directo al `case 0`:

- `0x1483`: `83 E8 FE 0F 84 AA 00 00 00` (9 bytes) → `E9 D6 00 00 00 90 90 90 90`
- `0xD6` = `0x155e - 0x1488` (destino menos el final del `jmp` de 5 bytes).

| Offset | Original | Nuevo |
|---|---|---|
| `0x135a` | `je` | `90 E9 …` (ignora scanf) |
| `0x1370` | `je` | `90 E9 …` (ignora input[1]!='2') |
| `0x1386` | `je` | `90 E9 …` (ignora input[0]!='4') |
| `0x1483` | switch | `jmp 0x155e` (salta al "Good job.") |

Todo esto está también en `bonus/PATCHES.md` (en inglés), que sí se entrega.

---

## 5. El tester: cada comprobación tiene que poder fallar

Una prueba solo demuestra algo si daría KO con una entrega mala. La primera
versión del check de `source.c` comparaba el original y el `source.c` con la
contraseña, `wrong_123`, vacío, `0` y `42`, y solo miraba si salía
`Good job.`. Un `source.c` falso de tres líneas que hace
`strcmp(input, "<contraseña>")` **pasaba en los tres niveles**: esas entradas
solo prueban "buena → Good job" y "basura → Nope", nunca el algoritmo.

Ahora (`tester/bin/rev-compare`):

- Compara **toda la salida y el código de salida**, no solo el veredicto
  (level2 y level3 hacen `exit(1)` en el Nope; level1 sale con 0).
- Usa entradas que solo acierta el algoritmo de verdad: las **contraseñas
  alternativas** (`00357…`, `00101108+97…`, `42298…`, `42+42…`), las que sobran
  por `%23s`, fallos por un carácter, prefijos mal.
- Cada check tiene un **Break**: el mismo check contra algo que debe fallar.

| Check | Break (debe dar KO) |
|---|---|
| `rev-compare levelN` | `rev-compare levelN tester/fake/levelN.c`: un falso convincente (mismo prompt, mensajes y códigos de salida). En level2/3 solo compara con la contraseña conocida; en level1 usa `strncmp` (acepta `__stack_check_`). |
| `rev-anykey bonus/patched/levelN` | `rev-anykey binary/levelN`: el original rechaza las claves, así que el OK viene del parche y no de las claves elegidas. |
| `sh bonus/patch.sh` | Lo mismo sobre una copia de los binarios con un byte añadido a `level1`: `sha256 mismatch`, no escribe nada. |

Otras decisiones del tester:

- **El botón ejecuta el comando que se ve.** El servidor tiene una lista fija de
  comandos (el navegador solo elige uno por su nombre) y el manual los pide al
  servidor para mostrarlos con `docker exec reverse_me …` delante: lo que se
  ve es lo que se ejecuta, y se puede copiar a una terminal.
- **Nada silenciado.** Antes el `entrypoint.sh` lanzaba `patch.sh` con
  `>/dev/null 2>&1 || true`: si fallaba, el manual solo decía "patched binary
  missing". Ahora su salida va al log del contenedor y hay un test
  "patch.sh runs cleanly" que la muestra.
- **Sin root.** Los binarios vienen de fuera: todo corre como el usuario `rev`,
  que solo puede escribir en `bonus/patched/`.

---

## Preguntas clave

**¿Por qué la clave de level1 se copia en trozos de 4 bytes?**
Es cómo el compilador inicializa un `char[14]` literal; no es ofuscación.

**¿`atoi("042")` no es 42 en octal?** No. `atoi` siempre interpreta en base 10
e ignora los ceros a la izquierda: `atoi("042") == 42`. El octal solo aplica a
literales en el código fuente C, no a `atoi`.

**¿Por qué `%23s` en level2/level3?** Limita la lectura a 23 caracteres (más el
`\0`) para no desbordar el buffer de entrada. La contraseña directa ocupa justo
23: 2 de prefijo + 7 grupos de 3. Lo que se escriba detrás no se lee.

**¿Por qué el parche no cambia el tamaño del fichero?** Porque reescribo bytes
"in place" (mismo número de bytes). Si cambiara el tamaño tendría que recolocar
offsets y cabeceras del ELF; con `nop` y `jmp` del mismo tamaño se evita.

**¿Por qué no vale `LD_PRELOAD`?** El enunciado lo prohíbe explícitamente:
quiere que el binario validado sea el propio fichero modificado, no una
biblioteca que lo engaña desde fuera en ejecución.

**¿Cómo sé que las funciones con nombres raros son señuelo?**
`objdump -d binary/level2 | grep -E "call.*<(xd|xxd|...)>"` no devuelve nada:
nunca se llaman. Solo `main`, `no`, `ok` (y en level3 las `_syscall_malloc`)
participan de verdad.

---

## Para qué sirve en el mundo real

**Caso de uso.** La ingeniería inversa permite analizar software del que no
tienes el código fuente: estudiar **malware**, buscar **vulnerabilidades** en
binarios, auditar formatos y protocolos cerrados, o resolver retos de **CTF**.
Parchear un binario es la base del análisis de protecciones y del *hot-patching*.

**Quién la usa.** Analistas de malware, investigadores de vulnerabilidades,
equipos de CTF e ingenieros de seguridad.

**Dónde SÍ y dónde NO.** Sí: tu propio software, muestras de malware en un
entorno aislado, retos/CTF, o binarios que tienes permiso de analizar. No:
saltarte la licencia o el DRM de software ajeno (es ilegal).

**Por qué importa aprenderlo.** Entiendes cómo piensa un atacante al romper una
comprobación, y por qué una protección que vive en el cliente (*security by
obscurity*) nunca es suficiente: todo lo que llega a manos del usuario se puede
analizar y modificar.
