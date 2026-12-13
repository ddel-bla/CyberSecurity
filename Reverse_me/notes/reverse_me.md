# Reverse me: del binario a la contraseña

Este es el diario de lo que se hace delante de tres binarios desconocidos:
qué se prueba primero, qué se observa, qué pregunta sale de ahí y cómo se
comprueba la respuesta. Las herramientas aparecen en el paso donde hacen falta
por primera vez; el pseudocódigo de cada nivel ("Qué hace") va **al final** de
su sección, como conclusión.

Todas las salidas están sacadas de los binarios de `binary/` dentro del
contenedor (`make shell`: terminal en `/rev` con `gdb` 13.1, `objdump`,
`strings`, `xxd` y `gcc`). Las únicas ediciones son de recorte: en las salidas
de gdb omito las dos líneas `[Thread debugging using libthread_db enabled]` /
`Using host libthread_db library ...` y los mensajes de cierre de la sesión.
Las direcciones que da gdb (`0xffffdd2b`…) cambian de una máquina a otra; las
de `objdump` no.

Para poder repetir las sesiones de gdb sin teclear, la entrada se mete con
`run < /tmp/in` (con `echo <clave> > /tmp/in` antes). Es lo mismo que escribir
la clave cuando el programa la pide.

---

## 0. Punto de partida

**Qué pide el enunciado.** Tres binarios (`level1`, `level2`, `level3`), cada
uno protegido por una contraseña. Para cada uno hay que entregar la contraseña
(`password`) y un `source.c` que se comporte igual que el original. Como bonus,
hay que modificar el propio fichero para que acepte **cualquier** clave, sin
`LD_PRELOAD` y sin inyectar nada en ejecución.

**Qué tenemos.** Los tres ejecutables en `binary/` y un contenedor con las
herramientas de análisis. Ni código fuente ni documentación.

**Qué no sabemos todavía.** Qué contraseña quiere cada uno, ni siquiera si la
comprueban comparándola con algo, ni qué hace con lo que escribimos antes de
decidir.

---

## 1. level1 — fácil

### Paso 1: ejecutarlo y ver qué tipo de binario es

```
$ ./binary/level1
Please enter key: hola
Nope.
```

Pide una clave y dice `Nope.`. No hay más información. Preguntamos al sistema
qué es el fichero:

```
$ file binary/level1
binary/level1: ELF 32-bit LSB pie executable, Intel 80386, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux.so.2, BuildID[sha1]=eb5da614822252396c09636a0c179de2fe79938c, for GNU/Linux 3.2.0, not stripped
```

Tres datos que nos importan: **32 bits** (i386), **PIE** (se carga en una
dirección que cambia en cada ejecución) y **not stripped** (conserva los
nombres de las funciones, así que en el desensamblado veremos `main` y no
direcciones sueltas). Con `file binary/level2 binary/level3` sale lo mismo
para level2, y para level3 `ELF 64-bit ... x86-64 ... not stripped`.

### Paso 2: `strings`, buscar texto legible

Primera idea barata: si la contraseña está escrita en el fichero, saldrá
entre las cadenas de texto.

```
$ strings binary/level1 | grep -n -A3 -B1 "__stack"
17-_ITM_registerTMCloneTable
18:__stack_check
19-Please enter key: 
20-Good job.
21-Nope.
```

(`strings` solo muestra cadenas de 4 caracteres o más: el `%s` de `scanf` no
sale.)

Aparecen los mensajes que ya conocemos y uno que no: `__stack_check`. Parece
el nombre de algo del compilador, pero no lo es (la función real es
`__stack_chk_fail`). Es candidato. Lo probamos:

```
$ echo __stack_check | ./binary/level1
Please enter key: Good job.
```

Ya tenemos la contraseña. Pero solo sabemos **que** funciona, no **por qué**, y
para escribir el `source.c` hay que saber exactamente qué hace el programa.

### Paso 3: el desensamblado de `main`

Pasamos del texto al código. `objdump -d` desensambla el fichero **sin
ejecutarlo** (análisis estático); `-M intel` pide la sintaxis Intel y
`--disassemble=main` limita la salida a `main`:

```
$ objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level1
...
000011c0 <main>:
    11c0:	push   ebp
    11c1:	mov    ebp,esp
...
```

La primera línea del cuerpo dice que `main` empieza en la dirección `0x11c0`;
nos hará falta más adelante.

No hace falta entender cada instrucción. Para no perderse basta buscar tres
cosas:

1. **Las llamadas** (`call <printf@plt>`, `call <strcmp@plt>`): dicen *qué*
   hace el programa y en qué orden. Las funciones de libc siempre tienen
   nombre.
2. **Las comparaciones y saltos** (`cmp` seguido de `je`/`jne`): son las
   **decisiones**. Cada una es una condición que nuestra entrada tiene que
   cumplir.
3. **Las direcciones de datos** (`lea eax,[ebx-0x1fea]`): apuntan a cadenas de
   `.rodata`. `objdump -d` **no muestra el texto**; hay que buscarlo aparte
   (siguiente paso).

Leído por bloques, con las direcciones que imprime objdump:

```
11ca:  call   11cf <main+0xf>            ┐ truco de 32 bits para saber dónde
11cf:  pop    ebx                        │ está cargado el programa (PIE):
11d0:  add    ebx,0x2e31                 ┘ ebx = 0x11cf + 0x2e31 = 0x4000

11e0:  mov    eax,DWORD PTR [ebx-0x1ff8] ┐ copia 4 + 4 + 4 + 2 bytes
11e6:  mov    DWORD PTR [ebp-0x7a],eax   │ desde 0x4000-0x1ff8 = 0x2008
 ...                                     │ a una variable local [ebp-0x7a]
11fb:  mov    ax,WORD PTR [ebx-0x1fec]   │
1202:  mov    WORD PTR [ebp-0x6e],ax     ┘

1206:  lea    eax,[ebx-0x1fea]           ; 0x2016
120f:  call   1060 <printf@plt>          ; printf(<cadena en 0x2016>)

1217:  lea    eax,[ebp-0x6c]             ; buffer de entrada
121a:  lea    ecx,[ebx-0x1fd7]           ; 0x2029
1227:  call   1070 <__isoc99_scanf@plt>  ; scanf(<0x2029>, buffer)

122f:  lea    ecx,[ebp-0x6c]             ; 1er arg: lo que escribí
1232:  lea    edx,[ebp-0x7a]             ; 2º arg: lo que se copió al principio
123c:  call   1040 <strcmp@plt>
1241:  cmp    eax,0x0
1244:  jne    1260                       ; ¿distintos? -> salta a 1260

124d:  lea    eax,[ebx-0x1fd4]           ; 0x202c
1256:  call   1060 <printf@plt>          ; (iguales)
125b:  jmp    1271

1263:  lea    eax,[ebx-0x1fc9]           ; 0x2037
126c:  call   1060 <printf@plt>          ; (distintos)
1271:  xor    eax,eax                    ; return 0 (también en Nope)
```

(Los `ebx-0x1ff8` salen de que `ebx` vale `0x4000`: `0x4000 - 0x1ff8 =
0x2008`. En 32 bits el código no sabe dónde está cargado, así que el propio
programa calcula su base con el `call`/`pop`.)

Con esto sabemos la **estructura**: copia algo, `printf`, `scanf`, `strcmp`,
y dos `printf` según el resultado. Nos faltan los **datos**: qué hay en
`0x2008`, `0x2016`, etc.

### Paso 4: los datos de `.rodata`

Esas direcciones (`0x2008`…) apuntan a la sección `.rodata`, que es donde van
las constantes de texto. La volcamos:

```
$ objdump -s -j .rodata binary/level1
 2000 03000000 01000200 5f5f7374 61636b5f  ........__stack_
 2010 63686563 6b00506c 65617365 20656e74  check.Please ent
 2020 6572206b 65793a20 00257300 476f6f64  er key: .%s.Good
 2030 206a6f62 2e0a004e 6f70652e 0a00       job...Nope...
```

Casando direcciones (`0x2008` es el byte 8 de la fila `2000`):

| Dirección | Contenido | Dónde se usa |
|---|---|---|
| `0x2008` | `__stack_check\0` (14 bytes) | se copia a la variable local |
| `0x2016` | `Please enter key: ` | `printf` |
| `0x2029` | `%s` | formato de `scanf` |
| `0x202c` | `Good job.\n` | `printf` si iguales |
| `0x2037` | `Nope.\n` | `printf` si distintos |

La copia en trozos de 4+4+4+2 bytes son los 14 bytes de
`char key[14] = "__stack_check"`: es cómo el compilador inicializa un array
local, no una ofuscación. Así que `strcmp` compara lo que escribimos con la
cadena que acabamos de ver.

### Paso 5: confirmarlo con gdb

Hasta aquí es una hipótesis hecha leyendo. Para confirmarla ejecutamos el
programa bajo `gdb` y lo paramos justo al entrar en `strcmp`. Usamos la
dirección `0x1040` porque es la de `strcmp@plt` en el desensamblado
(`123c: call 1040 <strcmp@plt>`); `break strcmp` por nombre hace lo mismo:

```
$ echo AAAA > /tmp/in
$ gdb -q ./binary/level1
(gdb) break strcmp
Breakpoint 1 at 0x1040
(gdb) run < /tmp/in
Breakpoint 1, 0xf7f1d6d0 in ?? () from /lib/i386-linux-gnu/libc.so.6
(gdb) x/s *(char **)($esp + 4)
0xffffdcdc:	"AAAA"
(gdb) x/s *(char **)($esp + 8)
0xffffdcce:	"__stack_check"
```

- `x/s <dirección>` significa "examina como cadena" lo que hay ahí.
- En 32 bits los argumentos van en la pila. Al entrar en la función, `$esp`
  apunta a la dirección de retorno, así que el 1º está en `$esp + 4` y el 2º en
  `$esp + 8`; como cada uno es un puntero, `*(char **)(...)` lo sigue.
- El `?? ()` solo quiere decir que la libc no trae símbolos de depuración.

Con la entrada `AAAA` vemos exactamente con qué se compara: el 1er argumento
es lo que escribimos y el 2º, `__stack_check`. En level1 eso **es** la
contraseña, porque la entrada se compara tal cual, sin transformar. Hipótesis
comprobada.

### Conclusión: qué hace

```c
char key[14] = "__stack_check";
printf("Please enter key: ");
scanf("%s", input);
if (strcmp(input, key) == 0) printf("Good job.\n");
else                         printf("Nope.\n");
return 0;                    // sale con 0 en los dos casos
```

**`password`**: `__stack_check`

**`source.c`**: exactamente eso.

---

## 2. level2 — media

### Paso 1: lo que funcionó en level1 ya no funciona

Repetimos `strings` y miramos solo las líneas que se parecen a los mensajes
del programa:

```
$ strings binary/level2 | grep -n -E '^(Nope|Good job|Please|%23s|delabere)'
23:Nope.
26:Good job.
27:Please enter key: 
28:%23s
29:delabere
32:Nope. 
35:Good job. 
36:Please entrer key: 
37:%23s. 
38:delabere. 
```

Entre medias (líneas 24, 25, 30, 31…) hay párrafos enteros de latín de
relleno. Pero junto a los mensajes reales aparece `delabere` (línea 29), y
hay copias "casi iguales" con un espacio o un punto de más (líneas 32-38):
más ruido. Probamos la candidata:

```
$ echo delabere | ./binary/level2
Please enter key: Nope.
```

No funciona. Repetimos lo de level1, parar en `strcmp` (`1040 <strcmp@plt>`
también aquí) con una entrada cualquiera:

```
$ echo 929292 > /tmp/in
$ gdb -q ./binary/level2
(gdb) break strcmp
Breakpoint 1 at 0x1040
(gdb) run < /tmp/in
Please enter key: Nope.
[Inferior 1 (process 841) exited with code 01]
```

El breakpoint **no salta**: el programa sale con `Nope.` antes de llegar a
`strcmp`. Dos pistas:

- Hay alguna comprobación **antes** del `strcmp`.
- Sale con código **1**, no 0 como level1: el fallo hace un `exit(1)`.

### Paso 2: buscar las comprobaciones previas

La pregunta ahora es qué hay entre el `scanf` y el `strcmp`. Desensamblamos
`main`:

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level2
```

(Cabecera: `000012d0 <main>:`.) Lo que interesa está justo después del
`scanf`. Incluimos las líneas que preparan la llamada, porque dicen dónde se
guarda lo que escribimos:

```
12fe:  lea    eax,[ebp-0x35]             ; 2º arg de scanf: el buffer, empieza en ebp-0x35
1301:  lea    ecx,[ebx-0x42d2]           ; 1er arg: el formato ("%23s")
130e:  call   10c0 <__isoc99_scanf@plt>
1313:  mov    DWORD PTR [ebp-0xc],eax    ; resultado de scanf
1316:  mov    eax,0x1
131b:  cmp    eax,DWORD PTR [ebp-0xc]    ; ¿scanf devolvió 1?
131e:  je     132c                       ; sí -> sigue
1327:  call   1220 <no>                  ; no -> no()

132c:  movsx  ecx,BYTE PTR [ebp-0x34]    ; un byte de la entrada
1330:  mov    eax,0x30                   ; 0x30 = '0'
1335:  cmp    eax,ecx
1337:  je     1345
1340:  call   1220 <no>

1345:  movsx  ecx,BYTE PTR [ebp-0x35]    ; el byte anterior
1349:  mov    eax,0x30                   ; '0'
134e:  cmp    eax,ecx
1350:  je     135e
1359:  call   1220 <no>
```

Como el buffer de `scanf` empieza en `[ebp-0x35]`:

- `[ebp-0x35]` = `input[0]`
- `[ebp-0x34]` = `input[1]`

Hay tres guardas: `scanf` tiene que leer algo, y la entrada tiene que empezar
por **`00`** (comprueba primero `input[1]` y luego `input[0]`). Si falla
cualquiera, se llama a `no()`. Desensamblamos `no` para ver qué hace:

```
$ objdump -d -M intel --no-show-raw-insn --disassemble=no binary/level2
00001220 <no>:
    ...
    1236:	lea    eax,[ebx-0x4ff8]
    123c:	mov    DWORD PTR [esp],eax
    123f:	call   1080 <puts@plt>
    1244:	mov    ebx,DWORD PTR [ebp-0x8]
    1247:	mov    DWORD PTR [esp],0x1
    124e:	call   1090 <exit@plt>
```

`puts("Nope.")` y `exit(1)`: de ahí el código de salida 1. Y esto explica los
dos fallos anteriores: con `delabere`, `input[1]` es `'e'` y con `929292` es
`'2'`; ninguno es `'0'`, así que `no()` sale antes de llegar a `strcmp`.

### Paso 3: llegar al strcmp y observar

Ahora sabemos que la entrada debe empezar por `00`. Probamos `0022`, con el
mismo breakpoint:

```
$ echo 0022 > /tmp/in
(gdb) run < /tmp/in
Breakpoint 1, 0xf7f1d6d0 in ?? () from /lib/i386-linux-gnu/libc.so.6
(gdb) x/s *(char **)($esp + 4)
0xffffdd2b:	"d\026"
```

Ahora sí para. El 1er argumento no es lo que hemos escrito: es `"d\026"`.

- Una `d` que **no hemos escrito**.
- `\026` es un carácter no imprimible, que gdb muestra en **octal**:
  `\026` = 2×8 + 6 = **22**. Es nuestro número.

Hipótesis: **la entrada se transforma** antes de compararla. Probamos con
números que den letras legibles (`a`=97, `b`=98, `c`=99):

```
$ echo 00097098099 > /tmp/in
(gdb) run < /tmp/in
Breakpoint 1, 0xf7f1d6d0 in ?? () from /lib/i386-linux-gnu/libc.so.6
(gdb) x/s *(char **)($esp + 4)
0xffffdd2b:	"dabc"
(gdb) x/s *(char **)($esp + 8)
0x56557d33:	"delabere"
```

Confirmado:

- la `d` viene puesta;
- cada grupo de **3 dígitos** se convierte en el carácter con ese código ASCII;
- el resultado se compara con `delabere` (el 2º argumento).

### Paso 4: construir la contraseña

La clave empieza por `d`; faltan `elabere`:

```
e=101  l=108  a=097  b=098  e=101  r=114  e=101
```

Con el prefijo `00` delante:

```
00  101 108 097 098 101 114 101
^^ prefijo obligatorio
```

Lo comprobamos con el binario original:

```
$ echo 00101108097098101114101 | ./binary/level2
Please enter key: Good job.
```

**Contraseña: `00101108097098101114101`**

Para sacar la contraseña ha bastado gdb y unas pruebas, sin entender el
ensamblado entero (análisis de "caja negra"). Pero para el `source.c` hay que
saber exactamente **cómo** se construye la clave: cuándo para el bucle, qué
función convierte los dígitos, qué pasa con los números grandes. Eso está en
el desensamblado.

### Paso 5: el bucle, en el desensamblado

Antes de leer `main` entero queda una duda: el binario tiene más funciones de
las que usamos. Listamos todas las que tienen nombre propio:

```
$ objdump -d binary/level2 | grep -E "^[0-9a-f]+ <"
...
00001220 <no>:
00001260 <xd>:
000012a0 <ok>:
000012d0 <main>:
00001490 <xxd>:
000014d0 <n>:
00001500 <xxxd>:
00001540 <ww>:
000015b0 <xyxxd>:
000015ec <_fini>:
```

`xd`, `xxd`, `xxxd`, `xyxxd`, `n` y `ww` no las hemos visto en ningún sitio.
¿Las llama alguien? Buscamos cualquier `call` a ellas en todo el binario y
contamos a qué llama `main`:

```
$ objdump -d binary/level2 | grep -E "call.*<(xd|xxd|xxxd|xyxxd|n|ww)>"
$ echo $?
1
$ objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level2 | grep call | awk '{print $NF}' | sort | uniq -c
      1 <__isoc99_scanf@plt>
      1 <atoi@plt>
      1 <fflush@plt>
      1 <main+0xc>
      1 <memset@plt>
      4 <no>
      1 <ok>
      1 <printf@plt>
      1 <strcmp@plt>
      2 <strlen@plt>
```

El `grep` no encuentra nada (código de salida 1): **no las llama nadie**
(solo imprimen el latín que veíamos en `strings`). Son ruido; el `source.c` no
las necesita. Y `main` solo llama a `printf`, `scanf`, `fflush`, `memset`,
`strlen`, `atoi`, `strcmp`, `no` y `ok` (el `<main+0xc>` es el `call`/`pop`
del truco de `ebx`).

Ahora sí, el mismo comando del paso 2 pero fijándonos en lo que va **después**
de las guardas y antes del `strcmp`:

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level2
```

Para saber a qué cadena apunta el `strcmp` (la dirección `0x2d33` que sale
abajo):

```sh
strings -t x binary/level2 | grep " delabere$"   # -> 2d33 delabere
```

(Con un `grep delabere` a secas salen más líneas: el texto en latín contiene
la palabra *delaberer*, y la cadena aparece también fuera de `.rodata`. El
`$` obliga a que la línea termine justo en `delabere`.)

```
1392:  call   10b0 <memset@plt>          ; memset(key, 0, 9)   key = [ebp-0x1d]
1397:  mov    BYTE PTR [ebp-0x1d],0x64   ; key[0] = 'd'  (0x64)
139b:  mov    BYTE PTR [ebp-0x36],0x0    ; group[3] = '\0'
139f:  mov    DWORD PTR [ebp-0x14],0x2   ; i = 2
13a6:  mov    DWORD PTR [ebp-0x10],0x1   ; j = 1

13b7:  call   10a0 <strlen@plt>          ; strlen(key)
13c0:  cmp    ecx,0x8                    ; >= 8 -> fin del bucle
 ...
13dc:  call   10a0 <strlen@plt>          ; strlen(input)
13e6:  cmp    eax,ecx                    ; i < strlen(input) -> sigue
 ...
1404:  mov    al,BYTE PTR [ebp+eax*1-0x35]   ; group[0] = input[i]
140e:  mov    al,BYTE PTR [ebp+eax*1-0x34]   ; group[1] = input[i+1]
1418:  mov    al,BYTE PTR [ebp+eax*1-0x33]   ; group[2] = input[i+2]
1425:  call   10d0 <atoi@plt>            ; atoi(group)
142f:  mov    BYTE PTR [ebp+eax*1-0x1d],cl   ; key[j] = (char) resultado
1436:  add    eax,0x3                    ; i += 3
143f:  add    eax,0x1                    ; j += 1
1445:  jmp    13ad                       ; vuelta al principio

1450:  mov    BYTE PTR [ebp+eax*1-0x1d],0x0  ; key[j] = '\0'
1458:  lea    edx,[ebx-0x42cd]           ; ebx = 0x7000 -> 0x2d33 = "delabere"
1465:  call   1040 <strcmp@plt>          ; strcmp(key, "delabere")
146d:  jne    1480                       ; distintos -> no()
1476:  call   12a0 <ok>                  ; iguales   -> ok()
```

Esto cuadra con lo observado en gdb: `key[0]='d'`, y desde `i=2` (saltándose el
prefijo `00`) se lee de 3 en 3 con `atoi`. (`ebx` se calcula igual que en
level1: `0x12dc + 0x5d24 = 0x7000`, y `0x7000 - 0x42cd = 0x2d33`, que es donde
`strings -t x` dice que está `delabere`.)

### Otras contraseñas válidas

Con el algoritmo delante surge una pregunta: el enunciado dice que hay varias
contraseñas válidas. ¿Cuáles salen de aquí? Tres ideas, cada una con su
razón. Las probamos con el binario original (la quinta es el contraste, una
clave **mala** pegada a la buena):

```
$ for k in 00101108097098101114101 00357108097098101114101 00101108+97098101114101 00101108097098101114101999 00101108097098101114100; do echo "-- $k"; echo $k | ./binary/level2; echo " exit=$?"; done
-- 00101108097098101114101
Please enter key: Good job.
 exit=0
-- 00357108097098101114101
Please enter key: Good job.
 exit=0
-- 00101108+97098101114101
Please enter key: Good job.
 exit=0
-- 00101108097098101114101999
Please enter key: Good job.
 exit=0
-- 00101108097098101114100
Please enter key: Nope.
 exit=1
```

| Contraseña | Por qué funciona |
|---|---|
| `00357108097098101114101` | `(char)357` = 357 - 256 = 101 = `e`: al guardar en un `char` solo cuenta el byte bajo |
| `00101108+97098101114101` | `atoi("+97")` = 97: `atoi` acepta un signo delante |
| `00101108097098101114101999` | `%23s` solo lee 23 caracteres: lo que sobra ni se lee |

### Conclusión: qué hace

```c
printf("Please enter key: ");
if (scanf("%23s", input) != 1) no();
if (input[1] != '0') no();
if (input[0] != '0') no();
fflush(stdin);
memset(key, 0, 9);
key[0] = 'd';
i = 2; j = 1;
while (strlen(key) < 8 && i < strlen(input)) {
    group[0] = input[i]; group[1] = input[i+1]; group[2] = input[i+2];  // group[3] = '\0'
    key[j++] = (char) atoi(group);
    i += 3;
}
key[j] = '\0';
if (strcmp(key, "delabere") == 0) ok();   // puts("Good job.")
else                              no();   // puts("Nope.") + exit(1)
```

---

## 3. level3 — difícil

### Paso 1: lo de siempre

```
$ file binary/level3
binary/level3: ELF 64-bit LSB pie executable, x86-64, version 1 (SYSV), dynamically linked, interpreter /lib64/ld-linux-x86-64.so.2, BuildID[sha1]=26a7c615f73fac182924d75acbfbe7363560cdb2, for GNU/Linux 3.2.0, not stripped
$ echo hola | ./binary/level3
Please enter key: Nope.
$ echo $?
1
```

Misma pinta que level2: sale con código 1. Ahora es de **64 bits**. `strings`
(con `-t x` para ver la dirección de cada cadena) devuelve unas 100 líneas;
estas son las de `.rodata`:

```
$ strings -t x binary/level3 | grep -n -E "\*\*\*|Nope|Good job|Please|%23s"
24:   2004 ********
30:   2033 Nope.
31:   2039 Good job.
32:   2043 Please enter key: 
33:   2056 %23s
```

Esta vez no hay ninguna palabra candidata, solo ocho asteriscos. Miramos qué
funciones con nombre hay:

```
$ objdump -d binary/level3 | grep -E "^[0-9a-f]+ <[^@]*>:"
0000000000001000 <_init>:
00000000000010d0 <_start>:
...
00000000000011c0 <wt>:
00000000000011e0 <nice>:
0000000000001200 <try>:
0000000000001220 <but>:
0000000000001240 <this>:
0000000000001260 <it>:
0000000000001280 <not>:
00000000000012a0 <that>:
00000000000012c0 <easy>:
00000000000012e0 <___syscall_malloc>:
0000000000001300 <____syscall_malloc>:
0000000000001320 <main>:
0000000000001580 <_fini>:
```

Hay dos cosas raras: `___syscall_malloc` y `____syscall_malloc` (3 y 4
guiones bajos), y nueve funciones de una palabra (`wt`, `nice`, `try`…) que
leídas seguidas forman una frase. Igual que en level2, parecen señuelo.
Comprobémoslo:

```
$ objdump -d binary/level3 | grep -E "call.*<(wt|nice|try|but|this|it|not|that|easy)>"
$ echo $?
1
$ objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level3 | grep call | awk '{print $NF}' | sort | uniq -c
      1 <____syscall_malloc>
     12 <___syscall_malloc>
      1 <__isoc99_scanf@plt>
      1 <atoi@plt>
      1 <fflush@plt>
      1 <memset@plt>
      1 <printf@plt>
      1 <strcmp@plt>
      2 <strlen@plt>
```

Nadie llama a las nueve palabras. `main` solo llama a las dos
`_syscall_malloc` (una 1 vez y la otra 12) y a las funciones de libc de
siempre. Las dos con nombre raro sí cuentan; ya veremos qué hacen.

### Paso 2: ¿se parece a level2?

Desensamblamos `main` y buscamos las mismas piezas que en level2: dónde se
guarda la entrada, qué se comprueba antes del `strcmp` y qué hay después.

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level3
```

Una diferencia práctica de 64 bits: los datos se direccionan relativos a
`rip`, y **objdump calcula la dirección por nosotros** (el comentario
`# 2004`). No hace falta el cálculo con `ebx` de 32 bits.

El buffer de entrada se ve en la preparación del `scanf` (el 2º argumento va
en `rsi`):

```
133d:  lea    rsi,[rbp-0x40]             ; 2º arg de scanf: el buffer, empieza en rbp-0x40
1341:  lea    rdi,[rip+0xd0e]        # 2056 <_IO_stdin_used+0x56>   (formato "%23s")
134a:  call   10a0 <__isoc99_scanf@plt>
134f:  mov    DWORD PTR [rbp-0x8],eax
1352:  mov    eax,0x1
1357:  cmp    eax,DWORD PTR [rbp-0x8]    ; ¿scanf devolvió 1?
135a:  je     1365
1360:  call   12e0 <___syscall_malloc>
```

Así que `input[0]` está en `[rbp-0x40]` e `input[1]` en `[rbp-0x3f]`. Y las
dos guardas que siguen comparan precisamente esos bytes:

```
1365:  movsx  ecx,BYTE PTR [rbp-0x3f]    ; input[1]
1369:  mov    eax,0x32                   ; '2'
136e:  cmp    eax,ecx
1370:  je     137b
1376:  call   12e0 <___syscall_malloc>

137b:  movsx  ecx,BYTE PTR [rbp-0x40]    ; input[0]
137f:  mov    eax,0x34                   ; '4'
1384:  cmp    eax,ecx
1386:  je     1391
138c:  call   12e0 <___syscall_malloc>
```

Mismas tres guardas que level2 (`scanf` leyó algo, `input[1]`, `input[0]`) con
otras constantes: `0x32` es `'2'` y `0x34` es `'4'`, así que la entrada debe
empezar por **`42`**. Después, la clave se prepara y el bucle empieza:

```
13a6:  mov    edx,0x9
13ab:  call   1060 <memset@plt>          ; memset(key, 0, 9)   key = [rbp-0x21]
13b0:  mov    BYTE PTR [rbp-0x21],0x2a   ; key[0] = '*'  (0x2a = 42)
13b8:  mov    QWORD PTR [rbp-0x18],0x2   ; i = 2
13c0:  mov    DWORD PTR [rbp-0xc],0x1    ; j = 1
13c7:  lea    rdi,[rbp-0x21]
13cb:  call   1040 <strlen@plt>          ; strlen(key)
13d5:  cmp    rcx,0x8                    ; >= 8 -> fin del bucle
 ...
13ee:  call   1040 <strlen@plt>          ; strlen(input)
 ...
1438:  call   1090 <atoi@plt>            ; atoi(grupo de 3 caracteres desde input[i])
```

Y el `strcmp` final compara la clave con una cadena en `0x2004`, que es la de
los ocho asteriscos:

```
146a:  lea    rsi,[rip+0xb93]        # 2004 <_IO_stdin_used+0x4>
1471:  lea    rdi,[rbp-0x21]
1475:  call   1070 <strcmp@plt>          ; strcmp(key, "********")
```

Hipótesis: igual que level2, pero la entrada empieza por `42`, la clave
empieza por `*` (`0x2a`) y el objetivo es `********`.

### Paso 3: comprobarlo con gdb

Probamos con la misma jugada que en level2: una entrada con el prefijo `42` y
dos grupos reconocibles, `097` y `098` (`a` y `b`). Si la hipótesis es
cierta, el breakpoint de `strcmp` debe saltar y el 1er argumento debe ser
`*ab`. En 64 bits los argumentos van en **registros**, no en la pila: el 1º
en `rdi`, el 2º en `rsi`.

```
$ echo 42097098 > /tmp/in
$ gdb -q ./binary/level3
(gdb) break strcmp
Breakpoint 1 at 0x1070
(gdb) run < /tmp/in
Breakpoint 1, 0x00007ffff7f2f910 in ?? () from /lib/x86_64-linux-gnu/libc.so.6
(gdb) x/s $rdi
0x7fffffffebef:	"*ab"
(gdb) x/s $rsi
0x555555556004:	"********"
(gdb) bt 3
#0  0x00007ffff7f2f910 in ?? () from /lib/x86_64-linux-gnu/libc.so.6
#1  0x000055555555547a in main ()
```

La hipótesis se confirma: `*` puesto,
`097` → `a`, `098` → `b`. Y `bt` dice que quien llama a `strcmp` es `main`
(retorna a `0x...547a`, la instrucción justo después del `call` de `0x1475`).

Para el paso siguiente (ver qué **devuelve** `strcmp`) queremos parar en la
propia llamada de `main`, no dentro de libc. Para eso necesitamos un número
que ya tenemos en el desensamblado: el `call strcmp@plt` está en `0x1475` y
`main` empieza en `0x1320` (la cabecera de objdump es
`0000000000001320 <main>:`). Entonces `0x1475 - 0x1320 = 0x155 = 341`, es decir,
`main+341`. Lo confirma el propio gdb:

```
$ gdb -q ./binary/level3
(gdb) disassemble main
Dump of assembler code for function main:
   0x0000000000001320 <+0>:	push   %rbp
...
   0x0000000000001475 <+341>:	call   0x1070 <strcmp@plt>
```

(Salida filtrada con `grep` para quedarnos con la primera y la última de esas
líneas; gdb usa sintaxis AT&T por defecto, de ahí el `%rbp`.) Ponemos el
breakpoint en esa instrucción exacta con `break *main+341` (el `*` significa
"en esta dirección", no "en esta función"):

```
(gdb) break *main+341
Breakpoint 1 at 0x1475
(gdb) run < /tmp/in
Breakpoint 1, 0x0000555555555475 in main ()
(gdb) x/i $pc
=> 0x555555555475 <main+341>:	call   0x555555555070 <strcmp@plt>
(gdb) x/s $rdi
0x7fffffffebef:	"*ab"
(gdb) x/s $rsi
0x555555556004:	"********"
```

(`0x555555555475` es `0x1475` más la base `0x555555554000` en la que gdb
carga el binario PIE; el `=>` lo imprime `x/i $pc`, no la parada.) Vemos lo
mismo que antes, pero ahora estamos en la instrucción previa a `strcmp`, así
que podemos ejecutar la llamada y mirar el resultado.

Precaución, no observado aquí: en otras combinaciones de gdb/libc he visto
que `break strcmp` por nombre se para antes de `main`, en el `strcmp` del
cargador dinámico (`/lib64/ld-linux-x86-64.so.2`, el `interpreter` que sale
en `file`), con argumentos que no tienen que ver. En este contenedor (gdb
13.1) **no ocurre**: `break strcmp` salta directamente en la llamada de
`main`. Usar `break *main+341` evita el problema en cualquier caso.

Probamos ahora `42abc` para ver qué pasa con un grupo que no son dígitos:

```
$ echo 42abc > /tmp/in
(gdb) run < /tmp/in
Breakpoint 1, 0x0000555555555475 in main ()
(gdb) x/s $rdi
0x7fffffffebef:	"*"
```

`atoi("abc")` es 0, y ese 0 se escribe en `key[1]`: el `\0` corta la cadena en
`"*"`. Esto confirma que cada grupo pasa por `atoi` y se guarda como un
`char`. Y con `44abc` (prefijo mal), el breakpoint no salta; el programa sale
antes con `Nope.`, como en level2.

### Paso 4: construir la contraseña

`'*'` es el ASCII 42. La clave es ocho asteriscos: el primero ya está puesto,
faltan 7, cada uno del grupo `042`.

```
42  042 042 042 042 042 042 042
^^ prefijo obligatorio (input[0]='4', input[1]='2')
```

Lo comprobamos, junto con las variantes del mismo truco que en level2
(`298 - 256 = 42` y `+42`) y una clave mala pegada a la buena:

```
$ echo 42042042042042042042042 | ./binary/level3
Please enter key: Good job.
$ echo 42298298298298298298298 | ./binary/level3
Please enter key: Good job.
$ echo 42+42+42+42+42+42+42+42 | ./binary/level3
Please enter key: Good job.
$ echo 42042042042042042042043 | ./binary/level3
Please enter key: Nope.
$ echo $?
1
```

**Contraseña: `42042042042042042042042`**

### Paso 5: el switch, o por qué no hay un simple `jne`

Tras el `strcmp` no hay un `jne` como en los otros niveles, sino una cadena de
restas y saltos:

```
1483:  sub    eax,0xfffffffe   ; ¿== -2?
1486:  je     1536
1494:  sub    eax,0xffffffff   ; ¿== -1?
1497:  je     152c
14a5:  test   eax,eax          ; ¿== 0?
14a7:  je     155e
14b5:  sub    eax,0x1          ; ¿== 1?   ... y así con 2, 3, 4, 5 y 0x73 (115)
 ...
1536:  call   12e0 <___syscall_malloc>
155e:  call   1300 <____syscall_malloc>   ; solo el caso 0 va aquí
1572:  call   12e0 <___syscall_malloc>    ; cualquier otro valor
```

Es un `switch` sobre el resultado de `strcmp`. Para entenderlo hay que saber
qué devuelve `strcmp`: no 0/1, sino la **diferencia** entre los primeros
caracteres distintos. Lo comprobamos ejecutando la llamada (`nexti`, "una
instrucción") desde el breakpoint de `main+341` y mirando `eax`:

```
$ echo 42097098 > /tmp/in
(gdb) break *main+341
(gdb) run < /tmp/in
Breakpoint 1, 0x0000555555555475 in main ()
(gdb) nexti
0x000055555555547a in main ()
(gdb) p $eax
$1 = 55
```

`55 = 'a' (97) - '*' (42)`. Con `42abc` sale `-42` (`'\0'` menos `'*'`) y con la
contraseña buena, `0`:

```
$ echo 42042042042042042042042 > /tmp/in
(gdb) run < /tmp/in
Breakpoint 1, 0x0000555555555475 in main ()
(gdb) x/s $rdi
0x7fffffffebef:	"********"
(gdb) nexti
0x000055555555547a in main ()
(gdb) p $eax
$1 = 0
```

¿Qué hacen las dos funciones `_syscall_malloc`? Desensamblándolas:

```
$ objdump -d -M intel --no-show-raw-insn --disassemble=___syscall_malloc binary/level3
00000000000012e0 <___syscall_malloc>:
    12e0:	push   rbp
    12e1:	mov    rbp,rsp
    12e4:	lea    rdi,[rip+0xd48]        # 2033 <_IO_stdin_used+0x33>
    12eb:	call   1030 <puts@plt>
    12f0:	mov    edi,0x1
    12f5:	call   10b0 <exit@plt>
$ objdump -d -M intel --no-show-raw-insn --disassemble=____syscall_malloc binary/level3
0000000000001300 <____syscall_malloc>:
    1300:	push   rbp
    1301:	mov    rbp,rsp
    1304:	lea    rdi,[rip+0xd2e]        # 2039 <_IO_stdin_used+0x39>
    130b:	call   1030 <puts@plt>
    1310:	pop    rbp
    1311:	ret
```

Con las direcciones del paso 1 (`2033` = `Nope.`, `2039` = `Good job.`): los
nombres son una trampa, no tienen nada que ver con `malloc` ni con syscalls.
Con 3 guiones bajos es el fallo (`puts("Nope.")` y `exit(1)`); con 4, el éxito
(`puts("Good job.")`). Y solo el `case 0` (`155e`) llama al éxito. Todo el
`switch` equivale a un `if (strcmp(...) == 0)`; está ahí para que el salto
decisivo no sea evidente.

### Conclusión: qué hace

```c
printf("Please enter key: ");
if (scanf("%23s", input) != 1) fail();   // ___syscall_malloc
if (input[1] != '2') fail();
if (input[0] != '4') fail();
fflush(stdin);
memset(key, 0, 9);
key[0] = '*';
// mismo bucle que level2: grupos de 3 dígitos -> atoi -> (char)
switch (strcmp(key, "********")) {
    case 0:  success(); break;            // ____syscall_malloc: puts("Good job.")
    default: fail();                      // -2, -1, 1..5, 115 y el resto
}
```

---

## 4. Bonus — los parches

### El problema

Que cada binario acepte **cualquier** clave, sin `LD_PRELOAD` y sin inyectar
nada en ejecución: el propio fichero tiene que estar modificado.

### Paso 1: ¿dónde decide el programa?

De los niveles anteriores ya lo sabemos: cada comprobación termina en un
**salto condicional**. En level1 hay uno solo, el `jne` de `0x1244`, justo
después del `strcmp` (lo vimos en el desensamblado del paso 3). Si ese salto
no se toma, el programa cae en `Good job.`.

### Paso 2: probarlo en vivo con gdb

Antes de tocar el fichero, comprobamos la idea con gdb. Paramos **en** el
`jne` y cambiamos el flag que lo controla: `jne` salta si `ZF` (zero flag,
bit `0x40` de `eflags`) es 0. Si lo ponemos a 1, no salta.

Para parar en `0x1244` usamos de nuevo el truco de `main+N`: `main` empieza
en `0x11c0` (cabecera `000011c0 <main>:` del desensamblado de level1), así que
`0x1244 - 0x11c0 = 0x84 = 132`. gdb lo confirma:

```
(gdb) disassemble main
...
   0x00001244 <+132>:	jne    0x1260 <main+160>
```

(de nuevo, línea filtrada con `grep`). Ahora la sesión, con una clave mala:

```
$ echo AAAA > /tmp/in
$ gdb -q ./binary/level1
(gdb) break *main+132
Breakpoint 1 at 0x1244
(gdb) run < /tmp/in
Breakpoint 1, 0x56556244 in main ()
(gdb) x/i $pc
=> 0x56556244 <main+132>:	jne    0x56556260 <main+160>
(gdb) p $eflags
$1 = [ PF SF IF ]
(gdb) set $eflags |= 0x40
(gdb) p $eflags
$2 = [ PF ZF SF IF ]
(gdb) continue
Please enter key: Good job.
```

`ZF` estaba a 0 (saltaría a `Nope`); lo ponemos a 1 y el salto no se toma. Con
una clave mala y sin tocar el fichero, `Good job.`. Esa es la decisión. El
parche hace lo mismo, pero de forma permanente.

En level2 y level3 hay **varias** decisiones (las tres guardas y la
comparación final). Con gdb habría que forzar cada una: si solo se fuerza la
primera guarda, la siguiente sigue mandando a `no()`.

### Paso 3: de dirección a byte del fichero

Para escribir en el fichero hay que saber en qué byte está la instrucción. En
estos binarios PIE el segmento de código se mapea en el mismo offset que tiene
en el fichero. Lo vemos en las cabeceras de programa:

```
$ readelf -lW binary/level1 | grep -E "Type|LOAD"
  Type           Offset   VirtAddr   PhysAddr   FileSiz MemSiz  Flg Align
  LOAD           0x000000 0x00000000 0x00000000 0x00438 0x00438 R   0x1000
  LOAD           0x001000 0x00001000 0x00001000 0x00294 0x00294 R E 0x1000
  LOAD           0x002000 0x00002000 0x00002000 0x000f8 0x000f8 R   0x1000
  LOAD           0x002ef4 0x00003ef4 0x00003ef4 0x00130 0x00134 RW  0x1000
```

La segunda fila, la de permisos `R E` (leer y ejecutar: el código), tiene
`Offset 0x1000` y `VirtAddr 0x1000`: coinciden. Así que **la dirección que
muestra objdump es también el offset en el fichero**. Lo comprobamos mirando
esos bytes:

```
$ xxd -s 0x1244 -l 6 binary/level1
00001244: 0f85 1600 0000                           ......
$ objdump -d -M intel binary/level1 | grep -E "^ *1244:"
    1244:	0f 85 16 00 00 00    	jne    1260 <main+0xa0>
```

`0F 85` + 4 bytes de desplazamiento = `jne rel32`. Es nuestro salto, los mismos
seis bytes en el fichero y en el desensamblado.

### Paso 4: qué bytes poner

Hay que mantener el tamaño: si la instrucción ocupara más o menos, se
moverían todas las siguientes. `je` (`0F 84 rel32`) y `jne` (`0F 85 rel32`)
ocupan 6 bytes. Dos maneras de neutralizarlos:

- **Que no salte nunca** (caer en el éxito): 6 × `90` (`nop`).
- **Que salte siempre** (saltarse un `call` al fallo): `90 E9 rel32`, un `nop`
  y un `jmp` incondicional con el mismo desplazamiento. Funciona porque `je` y
  `jmp` miden el desplazamiento desde el mismo punto (el final de la
  instrucción).

### Paso 5: aplicarlo y comprobarlo

`bonus/patch.sh` copia cada original y reescribe los bytes en la copia. Antes
comprueba el sha256 del binario y los bytes originales de cada offset: si no
coinciden, aborta sin escribir. Le damos el directorio de entrada y el de
salida (`make patch` hace lo mismo con `/rev/bonus/patched`; aquí uso `/tmp`
para no tocar el proyecto):

```
$ sh bonus/patch.sh /rev/binary /tmp/patched
level1 (i386)
  0x1244  0f 85 16 00 00 00    -> 90 90 90 90 90 90    jne Nope  -> nop x6 (always Good job)
level2 (i386)
  0x131e  0f 84 08 00 00 00    -> 90 e9 08 00 00 00    je  -> jmp (ignore scanf result)
  0x1337  0f 84 08 00 00 00    -> 90 e9 08 00 00 00    je  -> jmp (ignore input[1] != '0')
  0x1350  0f 84 08 00 00 00    -> 90 e9 08 00 00 00    je  -> jmp (ignore input[0] != '0')
  0x146d  0f 85 0d 00 00 00    -> 90 90 90 90 90 90    jne no()  -> nop x6 (always ok())
level3 (x86-64)
  0x135a  0f 84 05 00 00 00    -> 90 e9 05 00 00 00    je  -> jmp (ignore scanf result)
  0x1370  0f 84 05 00 00 00    -> 90 e9 05 00 00 00    je  -> jmp (ignore input[1] != '2')
  0x1386  0f 84 05 00 00 00    -> 90 e9 05 00 00 00    je  -> jmp (ignore input[0] != '4')
  0x1483  83 e8 fe 0f 84 aa 00 00 00 -> e9 d6 00 00 00 90 90 90 90 switch    -> jmp 0x155e (case 0: Good job)

Patched binaries written to /tmp/patched
  level1: 6 bytes changed
  level2: 12 bytes changed
  level3: 15 bytes changed
```

Para comprobar en el fichero qué bytes cambiaron:

```
$ cmp -l binary/level1 /tmp/patched/level1
4677  17 220
4678 205 220
4679  26 220
4680   0 220
4681   0 220
4682   0 220
```

`cmp -l` da el offset en **decimal y contando desde 1**, y los bytes en
**octal**. Traducido: 4677 - 1 = 4676 = `0x1244`; `17` = `0x0f`, `205` =
`0x85`, `26` = `0x16`; `220` = `0x90`. Son los 6 bytes del `jne`
(`0f 85 16 00 00 00`) convertidos en 6 `nop`. Y el resultado, con claves que
el original rechaza:

```
$ echo xx | /tmp/patched/level1
Please enter key: Good job.
$ echo xx | /tmp/patched/level2
Please enter key: Good job.
$ echo xx | /tmp/patched/level3
Please enter key: Good job.
```

### level1

| Offset | Original | Nuevo | Efecto |
|---|---|---|---|
| `0x1244` | `0F 85 16…` (`jne Nope`) | `90 ×6` | nunca salta a Nope → siempre Good job |

### level2

Las tres guardas son `je <sigue>; call no`: hay que convertirlas en `jmp` para
saltarse el `call no`. El test final es `jne no`: se neutraliza con `nop`.

| Offset | Original | Nuevo |
|---|---|---|
| `0x131e` | `je`  | `90 E9 …` (ignora scanf) |
| `0x1337` | `je`  | `90 E9 …` (ignora input[1]!='0') |
| `0x1350` | `je`  | `90 E9 …` (ignora input[0]!='0') |
| `0x146d` | `jne` | `90 ×6` (siempre ok()) |

### level3

Las tres guardas igual que level2. Para el `switch`, en vez de tocar cada
caso, se sobrescribe su primera comparación con un `jmp` directo al `case 0`:

- `0x1483`: `83 E8 FE 0F 84 AA 00 00 00` (`sub eax,-2` + `je`, 9 bytes) →
  `E9 D6 00 00 00 90 90 90 90`
- `0xD6` = `0x155e - 0x1488` (destino menos el final del `jmp` de 5 bytes).

| Offset | Original | Nuevo |
|---|---|---|
| `0x135a` | `je` | `90 E9 …` (ignora scanf) |
| `0x1370` | `je` | `90 E9 …` (ignora input[1]!='2') |
| `0x1386` | `je` | `90 E9 …` (ignora input[0]!='4') |
| `0x1483` | switch | `jmp 0x155e` (salta al "Good job.") |

Todo esto está también en `bonus/PATCHES.md` (en inglés), que sí se entrega.

---

## Epílogo

### El tester: la clave buena abre, las malas no

#### El problema: probar solo "la buena funciona" no demuestra nada

La primera versión del check de `source.c` comparaba el original y el
`source.c` con la contraseña, `wrong_123`, vacío, `0` y `42`, y solo miraba si
salía `Good job.`. Un `source.c` falso de tres líneas que hace
`strcmp(input, "<contraseña>")` **pasaba en los tres niveles**: esas entradas
solo prueban "buena → Good job" y "basura → Nope", nunca el algoritmo.

Un crackme tiene dos mitades: la clave buena lo abre **y las malas no**. Un
`source.c`, o un parche, que dijera `Good job.` a todo pasaría la primera
mitad. Así que cada prueba va en pareja, y las dos dan OK cuando la entrega se
porta como debe:

| Prueba | Contraprueba: claves que no deben funcionar |
|---|---|
| `levelN/password` abre el original | `rev-wrong levelN`: el original rechaza las claves malas (`Nope.` y su código de salida) |
| `rev-compare levelN`: `source.c` responde igual que el original a las claves **válidas** (contraseña, alternativas, `%23s`) | `rev-compare levelN --wrong`: y también a las **malas** |
| `rev-anykey bonus/patched/levelN`: el parcheado acepta todas | `rev-wrong levelN`: el original rechaza esas mismas, así que el OK viene del parche |
| `sh bonus/patch.sh` parchea los originales | Con un byte añadido a `level1`: `sha256 mismatch`, no escribe nada |

Las claves salen de una sola lista (`tester/bin/revkeys.py`). Las malas no son
basura al azar: están **pegadas a las buenas** (un carácter de más o de menos,
el último grupo cambiado, el prefijo mal), que es donde fallan las
reimplementaciones descuidadas. `rev-compare` compara **toda la salida y el
código de salida**, no solo el veredicto (level2 y level3 hacen `exit(1)` en
el Nope; level1 sale con 0).

#### Comprobar que la pareja hace falta

En `tester/fake/` hay tres `source.c` falsos y convincentes (mismo prompt,
mismos mensajes y códigos de salida). Cada uno se escapa por una mitad
distinta (salidas recortadas; se repiten dentro del contenedor con las
herramientas de `tester/bin`):

```
$ rev-compare level1 tester/fake/level1.c
...
RESULT: identical on the only key
$ rev-compare level1 tester/fake/level1.c --wrong
...
  DIFF '__stack_check_'             original: Nope. (exit 0)           level1.c: Good job. (exit 0)
...
RESULT: 1 of 8 keys differ
$ rev-compare level2 tester/fake/level2.c
...
  DIFF '00357108097098101114101'    original: Good job. (exit 0)       level2.c: Nope. (exit 1)
  DIFF '00101108+97098101114101'    original: Good job. (exit 0)       level2.c: Nope. (exit 1)
...
RESULT: 2 of 4 keys differ
$ rev-compare level2 tester/fake/level2.c --wrong
...
RESULT: identical on all 9 keys
```

- El falso de level1 usa `strncmp(input, key, 13)`: acepta **de más**
  (`__stack_check_`). Pasa las claves válidas; lo pilla la contraprueba.
- Los de level2 y level3 solo comparan con la contraseña conocida: aceptan
  **de menos**. Pasan las claves malas; los pillan las contraseñas
  alternativas.

Con una sola de las dos mitades, alguno de los tres habría pasado. Y del
mismo modo, un binario que lo acepta todo no pasa la contraprueba (aquí, el
level2 parcheado del paso 5 del bonus):

```
$ rev-wrong level2 /tmp/patched/level2
feeding 9 wrong keys to /tmp/patched/level2 (each must give Nope. and exit 1):

  NO   '00101108097098101114100'    Good job. (exit 0)
...
RESULT: 9 of 9 wrong keys not refused
```

(`NO` aquí es lo esperado para un parche que acepta todo; el OK del tester es
que `rev-anykey` lo apruebe y el original, con `rev-wrong`, rechace esas
mismas claves.)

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

### Preguntas clave

**¿Por qué la clave de level1 se copia en trozos de 4 bytes?**
Es cómo el compilador inicializa un `char[14]` literal; no es ofuscación.

**¿Por qué en 32 bits hay que calcular `ebx` y en 64 no?**
El código PIE no sabe en qué dirección se cargará. En 64 bits puede
direccionar relativo a `rip` (la instrucción actual) y objdump resuelve la
dirección. En 32 bits no existe ese modo: el programa usa el truco
`call`/`pop` para obtener su propia dirección en `ebx`, y hay que hacer la
suma a mano.

**¿`atoi("042")` no es 42 en octal?** No. `atoi` siempre interpreta en base 10
e ignora los ceros a la izquierda: `atoi("042") == 42`. El octal solo aplica a
literales en el código fuente C, no a `atoi`. (El `\026` de gdb es otra cosa:
gdb muestra en octal los caracteres no imprimibles.)

**¿Por qué `%23s` en level2/level3?** Limita la lectura a 23 caracteres (más el
`\0`) para no desbordar el buffer de entrada. La contraseña directa ocupa justo
23: 2 de prefijo + 7 grupos de 3. Lo que se escriba detrás no se lee.

**¿Basta con parar en `strcmp` y leer el 2º argumento?**
Solo en level1, donde la entrada se compara tal cual. En level2 y level3 el 2º
argumento es el **objetivo**, no lo que hay que teclear: hace falta saber cómo
se transforma la entrada (eso lo da el 1er argumento, probando entradas).

**¿Por qué el parche no cambia el tamaño del fichero?** Porque reescribo bytes
"in place" (mismo número de bytes). Si cambiara el tamaño tendría que recolocar
offsets y cabeceras del ELF; con `nop` y `jmp` del mismo tamaño se evita.

**¿Por qué no vale `LD_PRELOAD`?** El enunciado lo prohíbe explícitamente:
quiere que el binario validado sea el propio fichero modificado, no una
biblioteca que lo engaña desde fuera en ejecución.

**¿De dónde sale el `main+341` / `main+132` de gdb?** De restar a la dirección
de la instrucción (la de `objdump`) la de la cabecera de `main` (la línea
`<dirección> <main>:`): level3, `0x1475 - 0x1320 = 0x155 = 341`; level1,
`0x1244 - 0x11c0 = 0x84 = 132`. `disassemble main` en gdb muestra los mismos
desplazamientos entre `<+ >`.

### Para qué sirve en el mundo real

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
