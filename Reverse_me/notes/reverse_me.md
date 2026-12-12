# Reverse me: del binario a la contraseña

Esta guía no parte de la solución. Sigue el camino que se recorre delante de
un binario desconocido: qué se prueba primero, qué se observa, qué hipótesis
sale de ahí y cómo se comprueba. El pseudocódigo de cada nivel ("Qué hace")
aparece **al final**, como conclusión, no al principio.

Todas las salidas de esta guía son reales: están sacadas de los binarios de
`binary/`. Los comandos se lanzan desde la raíz del proyecto: dentro del
contenedor (`make shell`, que abre una terminal en `/rev` con `gdb`,
`objdump`, `strings`, `xxd` y `gcc`) o en cualquier Linux con esas
herramientas y `libc6:i386`. Las direcciones que da gdb (`0xffffd66b`…)
pueden cambiar de una máquina a otra; las de `objdump` no.

---

## 0. Las herramientas y cómo encajan

Hay dos formas de mirar un binario:

| | Estático | Dinámico |
|---|---|---|
| Herramientas | `file`, `strings`, `nm`, `objdump` | `gdb` |
| Qué hace | Lee el fichero **sin ejecutarlo** | **Ejecuta** el programa y lo detiene donde quieras |
| Qué da | El código y los datos tal como están en el fichero | Los valores reales en ese instante: argumentos, registros, memoria |
| Para qué | Plantear hipótesis ("parece que compara con X") | Confirmarlas ("al llamar a `strcmp`, el 2º argumento es X") |

Los primeros comandos, siempre los mismos:

```sh
file binary/level1                 # qué tipo de binario es
strings binary/level1              # cadenas de texto legibles
nm -D binary/level1                # funciones de libc que usa
objdump -d -M intel binary/level1  # desensamblado (sintaxis Intel)
```

Lo que dicen de los tres:

- **level1 y level2**: ELF 32-bit (i386), PIE, *not stripped*.
- **level3**: ELF 64-bit (x86-64), PIE, *not stripped*.
- *Not stripped* = conservan los nombres de las funciones. En `objdump` se ve
  `<main>`, `<no>`, `<ok>`… en vez de direcciones sueltas.
- Los tres usan `scanf` para leer y `strcmp` para comparar: son crackmes de
  comparación. La pregunta es siempre **qué se compara con qué**.

### Cómo leer objdump sin perderse

No hace falta entender cada instrucción. Basta con buscar tres cosas:

1. **Las llamadas** (`call <printf@plt>`, `call <strcmp@plt>`): dicen *qué*
   hace el programa y en qué orden. Las funciones de libc siempre tienen nombre.
2. **Las comparaciones y saltos** (`cmp` seguido de `je`/`jne`): son las
   **decisiones**. Cada una es una condición que tu entrada tiene que cumplir.
3. **Las direcciones de datos** (`lea eax,[ebx-0x1fea]`): apuntan a cadenas de
   `.rodata`. `objdump -d` **no muestra el texto**; hay que buscarlo con
   `objdump -s -j .rodata` o `strings -t x` (que da la dirección de cada cadena).

---

## 1. level1 — fácil

### Paso 1: ejecutarlo

```
$ ./binary/level1
Please enter key: hola
Nope.
```

Pide una clave y dice `Nope.`. No hay más información.

### Paso 2: `strings`

```
$ strings binary/level1
...
__stack_check
Please enter key:
Good job.
Nope.
```

(`strings` solo muestra cadenas de 4 caracteres o más. El formato `%s` de
`scanf` también está, pero solo sale con `strings -n 2`.)

Aparecen los textos que ya hemos visto y uno que no: `__stack_check`. Parece
el nombre de algo del compilador, pero no lo es (la función real es
`__stack_chk_fail`). Es candidato. Lo probamos:

```
$ ./binary/level1
Please enter key: __stack_check
Good job.
```

Ya tenemos la contraseña. Pero solo sabemos **que** funciona, no **por qué**.
Para escribir el `source.c` hay que saber exactamente qué hace el programa.

### Paso 3: el desensamblado de `main`

```
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level1
```

Leído por bloques:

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

Con esto sabemos la **estructura**: copia algo, `printf`, `scanf`, `strcmp`,
y dos `printf` según el resultado. Nos faltan los **datos**: qué hay en
`0x2008`, `0x2016`, etc.

### Paso 4: los datos de `.rodata`

```
$ objdump -s -j .rodata binary/level1
 2000 03000000 01000200 5f5f7374 61636b5f  ........__stack_
 2010 63686563 6b00506c 65617365 20656e74  check.Please ent
 2020 6572206b 65793a20 00257300 476f6f64  er key: .%s.Good
 2030 206a6f62 2e0a004e 6f70652e 0a00       job...Nope...
```

Casando direcciones:

| Dirección | Contenido | Dónde se usa |
|---|---|---|
| `0x2008` | `__stack_check\0` (14 bytes) | se copia a la variable local |
| `0x2016` | `Please enter key: ` | `printf` |
| `0x2029` | `%s` | formato de `scanf` |
| `0x202c` | `Good job.\n` | `printf` si iguales |
| `0x2037` | `Nope.\n` | `printf` si distintos |

La copia en trozos de 4+4+4+2 bytes son los 14 bytes de
`char key[14] = "__stack_check"`: es cómo el compilador inicializa un array
local, no una ofuscación.

### Paso 5: confirmarlo con gdb

```
$ gdb ./binary/level1
(gdb) break strcmp
(gdb) run
Please enter key: AAAA
(gdb) x/s *(char **)($esp + 4)    # 1er argumento -> "AAAA"
(gdb) x/s *(char **)($esp + 8)    # 2º argumento  -> "__stack_check"
```

- `break strcmp`: para la ejecución al entrar en `strcmp`.
- `x/s`: "examina como cadena" lo que hay en una dirección.
- En 32 bits los argumentos van en la pila. Al entrar en la función, `$esp`
  apunta a la dirección de retorno, así que el 1º está en `$esp + 4` y el 2º en
  `$esp + 8`.

Con una entrada cualquiera vemos con qué se compara. En level1 eso **es** la
contraseña, porque la entrada se compara tal cual, sin transformar.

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

```
$ strings binary/level2
...
Nope.
Iii sapores crescit rei habetur disputo. An ab istud mo prius ...   (mucho latín)
...
Good job.
Please enter key:
%23s
delabere
```

Hay mucho texto de relleno en latín, pero al final aparece `delabere` junto a
los mensajes del programa. Lo probamos:

```
$ ./binary/level2
Please enter key: delabere
Nope.
```

No funciona. Repetimos lo de level1, parar en `strcmp`:

```
(gdb) break strcmp
(gdb) run
Please enter key: 929292
Nope.
[Inferior 1 (process 5511) exited with code 01]
```

El breakpoint **no salta**: el programa sale con `Nope.` antes de llegar a
`strcmp`. Dos pistas:

- Hay alguna comprobación **antes** del `strcmp`.
- Sale con código **1**, no 0 como level1: el fallo hace un `exit(1)`.

### Paso 2: buscar las comprobaciones previas

Desensamblamos `main`:

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level2
```

Lo que interesa está entre el `scanf` y el `strcmp`:

```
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

El buffer de `scanf` empieza en `[ebp-0x35]` (es el que se pasa a `scanf` en
`12fe: lea eax,[ebp-0x35]`), así que:

- `[ebp-0x35]` = `input[0]`
- `[ebp-0x34]` = `input[1]`

Tres guardas: `scanf` tiene que leer algo, y la entrada tiene que empezar por
**`00`** (comprueba primero `input[1]` y luego `input[0]`). Si falla cualquiera,
`no()`. Desensamblando `no` se ve que hace `puts("Nope.")` y `exit(1)`: por
eso el código de salida 1.

### Paso 3: llegar al strcmp y observar

Ahora sabemos que la entrada debe empezar por `00`. Probamos:

```
(gdb) run
Please enter key: 0022
Breakpoint 1, 0xf7f12e50 in ?? () from /lib32/libc.so.6
(gdb) x/s *(char **)($esp + 4)
0xffffcf2b:     "d\026"
```

Ahora sí para. El 1er argumento no es lo que hemos escrito: es `"d\026"`.

- Una `d` que **no hemos escrito**.
- `\026` es un carácter no imprimible, que gdb muestra en **octal**:
  `\026` = 2×8 + 6 = **22**. Es nuestro número.

Hipótesis: **la entrada se transforma** antes de compararla. Probamos con
números que den letras legibles (`a`=97, `b`=98, `c`=99):

```
(gdb) run
Please enter key: 00097098099
(gdb) x/s *(char **)($esp + 4)
0xffffd66b:     "dabc"
(gdb) x/s *(char **)($esp + 8)
0x56557d33:     "delabere"
```

Confirmado:

- la `d` viene puesta;
- cada grupo de **3 dígitos** se convierte en el carácter con ese código ASCII;
- el resultado se compara con `delabere` (el 2º argumento).

(El `?? ()` solo significa que la libc no tiene símbolos de depuración; no
importa.)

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

**Contraseña: `00101108097098101114101`**

Para sacar la contraseña ha bastado gdb y unas pruebas, sin entender el
ensamblado entero (análisis de "caja negra"). Pero para el `source.c` hay que
saber exactamente **cómo** se construye la clave: cuándo para el bucle, qué
función convierte los dígitos, qué pasa con los números grandes. Eso está en
el desensamblado.

### Paso 5: el bucle, en el desensamblado

Mismo comando que en el paso 2, ahora fijándonos en lo que va **después** de
las guardas y antes del `strcmp`:

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level2
```

Para comprobar a qué cadena apunta el `strcmp` (la dirección `0x2d33` que sale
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

(`ebx` se calcula igual que en level1: `0x12dc + 0x5d24 = 0x7000`;
`strings -t x` confirma que `delabere` está en `0x2d33`.)

### Otras contraseñas válidas

Conocer el algoritmo explica por qué el enunciado dice que hay varias. Todas
comprobadas con el binario original:

| Contraseña | Por qué funciona |
|---|---|
| `00357108097098101114101` | `(char)357` = 357 - 256 = 101 = `e`: al guardar en un `char` solo cuenta el byte bajo |
| `00101108+97098101114101` | `atoi("+97")` = 97: `atoi` acepta un signo delante |
| `00101108097098101114101999` | `%23s` solo lee 23 caracteres: lo que sobra ni se lee |

### Funciones señuelo

El binario tiene `xd`, `xxd`, `xxxd`, `xyxxd`, `n`, `ww`, que solo imprimen el
latín que se ve en `strings`. **No las llama nadie**: en el desensamblado de
`main` solo hay `call` a `printf`, `scanf`, `fflush`, `memset`, `strlen`,
`atoi`, `strcmp`, `no` y `ok`. Son ruido para despistar; el `source.c` no las
necesita.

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
$ strings -t x binary/level3        # unas 100 líneas; estas son las de .rodata
 ...
   2004 ********
   2033 Nope.
   2039 Good job.
   2043 Please enter key:
   2056 %23s
```

Esta vez no hay ninguna palabra candidata, solo ocho asteriscos. Y en
`objdump` las funciones con nombre sospechoso: `___syscall_malloc` y
`____syscall_malloc` (3 y 4 guiones bajos).

### Paso 2: ¿se parece a level2?

```sh
objdump -d -M intel --no-show-raw-insn --disassemble=main binary/level3
```

El desensamblado de `main` tiene la misma forma que el de level2: `scanf`,
tres guardas, `memset`, un bucle con `strlen` y `atoi`, y `strcmp`. Cambian
las constantes:

```
1365:  movsx  ecx,BYTE PTR [rbp-0x3f]    ; input[1]
1369:  mov    eax,0x32                   ; '2'
 ...
137b:  movsx  ecx,BYTE PTR [rbp-0x40]    ; input[0]
137f:  mov    eax,0x34                   ; '4'
 ...
13b0:  mov    BYTE PTR [rbp-0x21],0x2a   ; key[0] = '*'  (0x2a = 42)
 ...
146a:  lea    rsi,[rip+0xb93]        # 2004 <_IO_stdin_used+0x4>
1471:  lea    rdi,[rbp-0x21]
1475:  call   1070 <strcmp@plt>          ; strcmp(key, "********")
```

Una diferencia práctica de 64 bits: los datos se direccionan relativos a
`rip`, y **objdump calcula la dirección por nosotros** (el comentario
`# 2004`). No hace falta el cálculo con `ebx` de 32 bits.

Hipótesis: igual que level2, pero la entrada empieza por `42`, la clave empieza
por `*` y el objetivo es `********`.

### Paso 3: comprobarlo con gdb

Aquí `break strcmp` **no sirve tal cual**: en 64 bits, gdb pone el breakpoint
también en el `strcmp` interno del cargador dinámico (`ld.so`), que se ejecuta
al arrancar, antes de `main`. Se para ahí, con cadenas que no tienen nada que
ver (`"/lib64/ld-linux-x86-64.so.2"`). La solución es parar en **la propia
llamada** de `main`, en `0x1475`, es decir, `main+341` (`0x1475 - 0x1320`):

```
$ gdb ./binary/level3
(gdb) break *main+341
(gdb) run
Please enter key: 42097098
=> 0x555555555475 <main+341>:  call   0x555555555070 <strcmp@plt>
(gdb) x/s $rdi                 # 1er argumento
0x7fffffffe4df:  "*ab"
(gdb) x/s $rsi                 # 2º argumento
0x555555556004:  "********"
```

En 64 bits los argumentos van en **registros**, no en la pila: el 1º en
`rdi`, el 2º en `rsi`. La hipótesis se confirma: `*` puesto, `097` → `a`,
`098` → `b`.

### Paso 4: construir la contraseña

`'*'` es el ASCII 42. La clave es ocho asteriscos: el primero ya está puesto,
faltan 7, cada uno del grupo `042`.

```
42  042 042 042 042 042 042 042
^^ prefijo obligatorio (input[0]='4', input[1]='2')
```

**Contraseña: `42042042042042042042042`**

Por los mismos motivos que en level2 también valen, por ejemplo,
`42298298298298298298298` (298 - 256 = 42) y `42+42+42+42+42+42+42+42`.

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
caracteres distintos. Se ve en gdb ejecutando la llamada (`nexti`) y mirando
`eax`:

```
(gdb) break *main+341
(gdb) run
Please enter key: 42097098
(gdb) nexti
(gdb) p $eax
$1 = 55            # 'a' (97) - '*' (42) = 55
```

Con la contraseña buena, `p $eax` da `0`.

¿Qué hacen las dos funciones? Desensamblándolas:

```
<___syscall_malloc>:              <____syscall_malloc>:
  lea  rdi,[rip+...]  # 2033        lea  rdi,[rip+...]  # 2039
  call puts           ; "Nope."     call puts           ; "Good job."
  mov  edi,0x1                      ret
  call exit           ; exit(1)
```

Los nombres son una trampa: no tienen nada que ver con malloc ni con syscalls.
Con 3 guiones bajos es el fallo; con 4, el éxito. Y solo el `case 0` llama al
éxito. Todo el `switch` equivale a un `if (strcmp(...) == 0)`; está ahí para
que el salto decisivo no sea evidente.

Igual que en level2, hay funciones señuelo (`wt`, `nice`, `try`, `but`, `this`,
`it`, `not`, `that`, `easy`) que solo imprimen una palabra y nadie llama.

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
después del `strcmp`. Si ese salto no se toma, el programa cae en `Good job.`.

### Paso 2: probarlo en vivo con gdb

Antes de tocar el fichero, comprobamos la idea con gdb. Paramos **en** el
`jne` y cambiamos el flag que lo controla: `jne` salta si `ZF` (zero flag,
bit `0x40` de `eflags`) es 0. Si lo ponemos a 1, no salta.

```
$ gdb ./binary/level1
(gdb) break *main+132              # 0x1244 - 0x11c0
(gdb) run
Please enter key: AAAA
=> 0x56556244 <main+132>:  jne    0x56556260 <main+160>
(gdb) p $eflags
$1 = [ PF SF IF ]                  # ZF a 0: saltaría a Nope
(gdb) set $eflags |= 0x40
(gdb) p $eflags
$2 = [ PF ZF SF IF ]
(gdb) continue
Good job.
```

Con una clave mala y sin tocar el fichero, `Good job.`. Esa es la decisión.
El parche hace lo mismo, pero de forma permanente.

En level2 y level3 hay **varias** decisiones (las tres guardas y la
comparación final). Con gdb habría que forzar cada una: si solo se fuerza la
primera guarda, la siguiente sigue mandando a `no()`.

### Paso 3: de dirección a byte del fichero

Para escribir en el fichero hay que saber en qué byte está la instrucción. En
estos binarios PIE el segmento de código se mapea en el mismo offset que tiene
en el fichero (`LOAD off 0x1000 -> vaddr 0x1000`), así que **la dirección que
muestra objdump es también el offset en el fichero**:

```
$ xxd -s 0x1244 -l 6 binary/level1
00001244: 0f85 1600 0000      ......
```

`0F 85` + 4 bytes de desplazamiento = `jne rel32`. Es nuestro salto.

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
coinciden, aborta sin escribir.

```
$ sh bonus/patch.sh
level1 (i386)
  0x1244  0f 85 16 00 00 00    -> 90 90 90 90 90 90    jne Nope  -> nop x6 (always Good job)
level2 (i386)
  0x131e  0f 84 08 00 00 00    -> 90 e9 08 00 00 00    je  -> jmp (ignore scanf result)
  ...
Patched binaries written to /rev/bonus/patched
  level1: 6 bytes changed
  level2: 12 bytes changed
  level3: 15 bytes changed
```

Para comprobar en el fichero qué bytes cambiaron:

```
$ cmp -l binary/level1 bonus/patched/level1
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
(`0f 85 16 00 00 00`) convertidos en 6 `nop`. Y el resultado:

```
$ echo xx | ./bonus/patched/level1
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

## 5. El tester: la clave buena abre, las malas no

### El problema: probar solo "la buena funciona" no demuestra nada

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

### Comprobar que la pareja hace falta

En `tester/fake/` hay tres `source.c` falsos y convincentes (mismo prompt,
mismos mensajes y códigos de salida). Cada uno se escapa por una mitad
distinta:

```
$ docker exec reverse_me rev-compare level1 tester/fake/level1.c
...
RESULT: identical on the only key
$ docker exec reverse_me rev-compare level1 tester/fake/level1.c --wrong
...
  DIFF '__stack_check_'             original: Nope. (exit 0)           level1.c: Good job. (exit 0)
...
RESULT: 1 of 8 keys differ
$ docker exec reverse_me rev-compare level2 tester/fake/level2.c
...
  DIFF '00357108097098101114101'    original: Good job. (exit 0)       level2.c: Nope. (exit 1)
  DIFF '00101108+97098101114101'    original: Good job. (exit 0)       level2.c: Nope. (exit 1)
RESULT: 2 of 4 keys differ
$ docker exec reverse_me rev-compare level2 tester/fake/level2.c --wrong
...
RESULT: identical on all 9 keys
```

- El falso de level1 usa `strncmp(input, key, 13)`: acepta **de más**
  (`__stack_check_`). Pasa las claves válidas; lo pilla la contraprueba.
- Los de level2 y level3 solo comparan con la contraseña conocida: aceptan
  **de menos**. Pasan las claves malas; los pillan las contraseñas
  alternativas.

Con una sola de las dos mitades, alguno de los tres habría pasado. Y del
mismo modo, un binario que lo acepta todo no pasa la contraprueba:

```
$ docker exec reverse_me rev-wrong level2 bonus/patched/level2
...
  NO   '00101108097098101114100'    Good job. (exit 0)
...
```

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

**¿Cómo sé que las funciones con nombres raros son señuelo?**
Buscando cualquier `call` a ellas en todo el binario:

```sh
objdump -d binary/level2 | grep -E "call.*<(xd|xxd|xxxd|xyxxd|n|ww)>"
objdump -d binary/level3 | grep -E "call.*<(wt|nice|try|but|this|it|not|that|easy)>"
```

Ninguno de los dos devuelve nada: nunca se llaman. Solo `main`, `no`, `ok` (y en level3 las `_syscall_malloc`)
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
