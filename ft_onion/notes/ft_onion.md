# ft_onion: de "una web en Tor" a un servicio oculto endurecido

Esta guía no parte de la solución. Sigue el camino: qué pide el enunciado,
qué problema aparece en cada paso, qué se prueba, qué se observa y solo
entonces qué directiva lo resuelve. Las tablas de configuración aparecen al
final de cada paso, como conclusión.

**Dónde se lanzan los comandos.** Todos desde la carpeta `ft_onion/` del
repositorio, en una terminal Linux con Docker (aquí: WSL con Ubuntu 24.04,
Docker 28.1, Compose v2.35), con los dos contenedores en marcha (`make up`).
El prefijo dice **dónde** se ejecuta cada uno:

| Prefijo | Dónde corre | Qué es |
|---|---|---|
| `make ...`, `curl ...`, `docker ...` sin `exec` | el anfitrión | |
| `docker exec ft_onion ...` | dentro del contenedor del **servicio** | **la solución** |
| `docker exec ft_onion_tester ...` | dentro del contenedor del **evaluador** | **la herramienta de evaluación** |

Todas las salidas son reales. **Cambian de una máquina a otra**: la dirección
`.onion` (aquí `w6ycz…mzjid.onion`; cada `make clean` crea otra), las huellas
de las claves (`SHA256:AD7j…`, `SHA256:Im5K…`), los puertos efímeros y PIDs de
los logs, el puerto del DNS de Docker (`127.0.0.11:xxxxx`), las IPs de los
relays, las fechas y todos los tiempos. Los atajos `onion-*` del tester
imprimen antes el comando real que ejecutan (líneas que empiezan por `+`).

Algunos pasos **rompen algo a propósito** dentro del contenedor en marcha para
ver la diferencia; cada uno va seguido del comando que lo deshace. `make re`
también lo deshace todo: arranca de nuevo desde la imagen.

---

## 0. Antes de nada: la solución y la herramienta de evaluación son cosas distintas

El repositorio contiene **dos contenedores** con papeles opuestos. Mezclarlos
es el error más fácil:

| | `ft_onion` = **la solución** | `ft_onion_tester` = **la herramienta de evaluación** |
|---|---|---|
| Archivos | `index.html`, `nginx.conf`, `sshd_config`, `torrc` (los entregables) + `Dockerfile`, `entrypoint.sh` | todo lo que hay en `tester/` |
| Tor | **publica** el servicio oculto (`SocksPort 0`) | es un **cliente** (`SocksPort 9050`) |
| SSH | **servidor** `sshd`, configurado por `sshd_config` | **cliente** `ssh`, configurado por `tester/ssh_config` |
| Puertos publicados | **ninguno** | 8080, 8081 y 9050, solo en `127.0.0.1` |
| Para qué | lo que pide el enunciado | sustituir a Tor Browser para evaluar sin instalar nada |

**`sshd_config` ≠ `ssh_config`.** La `d` es de *daemon*: `sshd_config` dice
**quién puede entrar y cómo** al servidor; ahí (y en `Dockerfile` y
`entrypoint.sh`) está todo el endurecimiento del bonus. `tester/ssh_config`
solo dice **cómo se conecta el evaluador**: por qué proxy, a qué puerto, con
qué usuario y qué clave. No endurece nada. Se ve preguntando a cada programa
qué configuración usa de verdad:

```
$ docker exec ft_onion_tester sh -c 'ssh -G "$(onion)" 2>/dev/null' | grep -E '^(user|port|identityfile|proxycommand) '
user onion
port 4242
identityfile /shared/id_ed25519
proxycommand nc -X 5 -x 127.0.0.1:9050 %h %p

$ docker exec ft_onion sh -c "sshd -T | grep -E '^(port|listenaddress|permitrootlogin|passwordauthentication|authenticationmethods|disableforwarding) '"
port 4242
listenaddress 127.0.0.1:4242
permitrootlogin no
passwordauthentication no
disableforwarding yes
authenticationmethods publickey
```

(`ssh -G` imprime la configuración **del cliente** para un destino; `sshd -T`
la **del servidor**.) Ojo: dentro de `ft_onion` también existe
`/etc/ssh/ssh_config`, pero es el archivo por defecto de Debian (viene con el
paquete del cliente), no forma parte del proyecto.

---

## 1. El problema: qué pide el enunciado

- Un servidor web que muestre **una página estática** (`index.html`, un solo
  archivo) en la red Tor, con una dirección del tipo `xxxxxxxxx.onion`.
- **Nginx**, ningún otro servidor.
- **HTTP en el puerto 80** y **SSH en el puerto 4242**.
- **No abrir ningún puerto ni poner reglas de firewall.**
- Entregar `index.html`, `nginx.conf`, `sshd_config`, `torrc`, y **justificar**
  el entorno elegido (Docker, VM…).
- Bonus: **SSH fortificado** ("se probará a fondo") o una aplicación interactiva.
  Aquí se ha hecho el SSH.

La pregunta que lo ordena todo: **¿cómo se accede a un servidor por el puerto
80 y el 4242 sin abrir ni el 80 ni el 4242?**

---

## 2. Lo que hay que entender antes: Tor y los servicios ocultos

### Qué es Tor
Una red de miles de servidores voluntarios (**relays**). Tu tráfico no va
directo al destino: pasa por un **circuito de 3 relays** y va cifrado en
**capas**, como una cebolla (*onion routing*):
- El primero (**guard**) sabe quién eres, pero no adónde vas.
- El del medio no sabe ninguna de las dos cosas.
- El último (**exit**) sabe adónde vas, pero no quién eres.

Cada relay solo quita su capa de cifrado y ve el siguiente salto.

### Qué es un servicio oculto (*onion service*)
Un servidor accesible **solo desde dentro de Tor**, sin IP pública conocida.
Ni el visitante sabe dónde está el servidor ni el servidor sabe quién es el
visitante. Funcionamiento simplificado:

1. Al arrancar, el Tor del servicio elige unos relays como **puntos de
   introducción** y monta circuitos hasta ellos.
2. Publica un **descriptor** (firmado con su clave) en unos relays especiales
   (**HSDir**) que hacen de "directorio": "para hablar conmigo, pregunta en
   estos puntos de introducción".
3. El visitante lee el descriptor, elige un relay como **punto de encuentro**
   (*rendezvous*) y avisa al servicio a través de un punto de introducción.
4. Visitante y servicio montan cada uno **su propio circuito** hasta el punto
   de encuentro, que los une. El del visitante tiene 3 saltos y el punto de
   encuentro es el tercero; el del servicio tiene 4, uno más antes de llegar,
   porque el punto de encuentro lo ha elegido el visitante (si fuera un relay
   malicioso, seguiría habiendo 3 relays entre él y el servicio).

```
visitante ─ G ─ M ─ RP ─ M ─ M ─ G ─ servicio      G guard · M middle · RP rendezvous
```

Resultado: **6 relays** entre los dos, **cifrado de extremo a extremo** y
**ningún exit**: el tráfico nunca sale a internet.

### La respuesta a la pregunta del enunciado
El Tor del servicio **solo hace conexiones salientes** hacia la red Tor. Los
visitantes llegan **por esos mismos circuitos**, que el servicio ha abierto
él mismo. No hay nada escuchando hacia fuera: ni se puede escanear ni hay que
abrir nada en el router o el firewall. Los "puertos 80 y 4242" son puertos
**de la dirección `.onion`**, no de la máquina (se comprueba en el paso 2).

### La dirección `.onion` (v3)
56 caracteres en **base32** (5 bits por carácter = 35 bytes):
- **32 bytes**: la **clave pública** ed25519 del servicio,
- **2 bytes**: checksum (detecta errores al escribirla),
- **1 byte**: versión (`3`).

La dirección **es** la clave pública: nadie puede suplantar el servicio sin la
clave privada (`hs_ed25519_secret_key`). No hace falta DNS ni autoridad de
certificados: la dirección se verifica sola (se comprueba en el paso 2).

### Qué hace falta para visitarlo
Un **cliente Tor** (proxy SOCKS) que resuelva el nombre: el DNS normal no
conoce `.onion`. Tor Browser es uno, pero no es el único (paso 3).

---

## 3. El camino

### Paso 1: servir la página con Nginx… pero ¿quién más puede llegar?

Lo primero es lo obvio: Nginx sirviendo `index.html` en el puerto 80. Pero un
servidor web normal escucha en **todas** las interfaces, y entonces cualquiera
que llegue a la red del contenedor lo visita **sin pasar por Tor**: el
servicio deja de estar "oculto" y además ve la IP real del visitante.

**Probarlo.** Hacemos que Nginx escuche también en la interfaz de red del
contenedor (rompiendo `nginx.conf` dentro del contenedor en marcha) y lo
visitamos desde un contenedor puesto a propósito en la red de `ft_onion`
(`ft_onion_onion_net`: Compose antepone el nombre de la carpeta):

```
$ docker exec ft_onion sh -c 'sed -i "s/listen 127.0.0.1:80 default_server;/&\n        listen $(hostname -i):80;  #BREAK/" /etc/nginx/nginx.conf && nginx -s reload'
2026/12/12 12:45:35 [notice] 315#315: signal process started
$ docker exec ft_onion ss -tln
State  Recv-Q Send-Q Local Address:Port  Peer Address:PortProcess
LISTEN 0      128        127.0.0.1:4242       0.0.0.0:*
LISTEN 0      4096      127.0.0.11:42179      0.0.0.0:*
LISTEN 0      511        127.0.0.1:80         0.0.0.0:*
LISTEN 0      511       172.19.0.2:80         0.0.0.0:*
$ docker run --rm --network ft_onion_onion_net ft_onion_tester curl -sS -o /dev/null -w "%{http_code}\n" --max-time 5 http://ft_onion/
200
$ docker logs --since 1m ft_onion 2>&1 | grep 'GET / '
172.19.0.3 - - [12/Dec/2026:12:45:37 +0000] "GET / HTTP/1.1" 200 6270 "-" "curl/7.88.1"
```

Se llega sin Tor, y el log tiene la IP del visitante (`172.19.0.3`). Lo
deshacemos y repetimos:

```
$ docker exec ft_onion sh -c 'sed -i "/#BREAK$/d" /etc/nginx/nginx.conf && nginx -s reload'
2026/12/12 12:45:37 [notice] 345#345: signal process started
$ docker run --rm --network ft_onion_onion_net ft_onion_tester curl -sS -o /dev/null -w "%{http_code}\n" --max-time 5 http://ft_onion/
curl: (7) Failed to connect to ft_onion port 80 after 1 ms: Couldn't connect to server
000
```

(Para romperlo se **añade** un `listen` en la IP del contenedor en vez de
cambiar el existente por `listen 80`: con `nginx -s reload`, `0.0.0.0:80`
choca con el `127.0.0.1:80` que ya está abierto y Nginx lo rechaza con
`bind() to 0.0.0.0:80 failed (98: Address already in use)`.)

**Conclusión:** `listen 127.0.0.1:80`. Solo un proceso **del mismo
contenedor** puede hablar con Nginx, y ese proceso será Tor.

Hay una segunda barrera, independiente: el tester está en **otra red Docker**
(`tester_net`), así que ni siquiera resuelve el nombre:

```
$ docker inspect -f '{{.Name}} {{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' ft_onion ft_onion_tester
/ft_onion ft_onion_onion_net
/ft_onion_tester ft_onion_tester_net
$ docker exec ft_onion_tester curl -sS --max-time 5 http://ft_onion/
curl: (6) Could not resolve host: ft_onion
```

Si alguien juntara las redes, seguiría chocando con `127.0.0.1` (el
`Couldn't connect` de arriba). **El único camino entre los dos contenedores
es la red Tor.**

### Paso 2: publicarlo en Tor (`torrc`)

Nginx ya solo escucha en loopback. Ahora hace falta un Tor **en el mismo
contenedor** que publique el servicio y reenvíe lo que llegue a la dirección
`.onion` hacia `127.0.0.1`. Eso es `HiddenServicePort`:

```
HiddenServicePort 80    127.0.0.1:80      # puerto 80 del .onion   -> Nginx
HiddenServicePort 4242  127.0.0.1:4242    # puerto 4242 del .onion -> sshd (paso 5)
```

Tor crea las claves y la dirección en `HiddenServiceDir` y `entrypoint.sh` la
copia a los logs:

```
$ docker logs ft_onion 2>&1 | grep "Onion address"
 Onion address: http://w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion/
$ make onion
w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion
```

**¿De verdad no escucha nada hacia fuera?** Este Tor no es cliente de nadie,
así que `SocksPort 0`: no ofrece proxy y no abre ningún puerto. Lo que escucha
el contenedor:

```
$ docker exec ft_onion ss -tlnp
State  Recv-Q Send-Q Local Address:Port  Peer Address:PortProcess
LISTEN 0      511        127.0.0.1:80         0.0.0.0:*    users:(("nginx",pid=16,fd=5))
LISTEN 0      128        127.0.0.1:4242       0.0.0.0:*    users:(("sshd",pid=17,fd=3))
LISTEN 0      4096      127.0.0.11:44021      0.0.0.0:*
```

Solo Nginx y sshd en loopback (`127.0.0.11` es el DNS interno de Docker). Tor
no aparece: no escucha. Lo que sí tiene son conexiones **salientes** a relays:

```
$ docker exec ft_onion ss -tnp state established | head -3
Recv-Q Send-Q Local Address:Port    Peer Address:PortProcess
0      0         172.19.0.2:38990 172.103.94.104:993
0      0         172.19.0.2:41932  51.159.195.41:80
```

Y desde Docker, ningún puerto publicado:

```
$ docker port ft_onion
$ docker inspect -f '{{.HostConfig.PortBindings}}' ft_onion
map[]
$ docker exec ft_onion sh -c "ls /usr/sbin /sbin | grep -xE 'iptables|nft|ufw' || echo 'no firewall tool installed'"
no firewall tool installed
```

(`docker port` no imprime nada.) `make status` reúne `docker compose ps`,
`docker port` y `ss -tln` en un solo comando.

**¿La dirección es de verdad la clave pública?** Decodificamos la dirección
en el tester y la comparamos con la clave que Tor guardó en el servicio (los
últimos 32 bytes de `hs_ed25519_public_key`):

```
$ docker exec -i ft_onion_tester sh -c 'python3 - "$(onion)"' <<'PY'
import base64, hashlib, sys
nombre = sys.argv[1].removesuffix(".onion")
raw = base64.b32decode(nombre.upper())
clave, checksum, version = raw[:32], raw[32:34], raw[34]
print(len(nombre), "caracteres ->", len(raw), "bytes")
print("clave    ", clave.hex())
print("checksum ", checksum.hex(), "| calculado:",
      hashlib.sha3_256(b".onion checksum" + clave + bytes([version])).digest()[:2].hex())
print("versión  ", version)
PY
56 caracteres -> 35 bytes
clave     b7b02cbcae0e195ac9f18cf10c9f288807e591b184b252f3152e8fd1051fa016
checksum  cca5 | calculado: cca5
versión   3
$ docker exec ft_onion sh -c 'tail -c 32 /var/lib/ft_onion/tor/hidden_service/hs_ed25519_public_key | od -An -tx1 | tr -d " \n"; echo'
b7b02cbcae0e195ac9f18cf10c9f288807e591b184b252f3152e8fd1051fa016
```

Coinciden. El checksum son los 2 primeros bytes de
`SHA3-256(".onion checksum" + clave + versión)`.

**¿Dónde guardar las claves?** Si `DataDirectory` estuviera en la capa del
contenedor, cada contenedor nuevo generaría otra clave = **otra dirección**.
Por eso está en el volumen `onion_data` (`/var/lib/ft_onion`). Y Tor es
exigente con esa carpeta. En un contenedor de usar y tirar (sin el volumen):

```
$ docker run --rm ft_onion timeout 15 tor -f /etc/tor/torrc 2>&1 | grep -E 'warn|err'
Dec 12 12:51:25.446 [warn] Error creating directory /var/lib/ft_onion/tor: No such file or directory
Dec 12 12:51:25.446 [warn] Failed to parse/validate config: Couldn't create private data directory "/var/lib/ft_onion/tor"
Dec 12 12:51:25.446 [err] Reading config failed--see warnings above.
$ docker run --rm ft_onion sh -c 'mkdir -p /var/lib/ft_onion/tor && chmod 700 /var/lib/ft_onion/tor && timeout 15 tor -f /etc/tor/torrc' 2>&1 | grep -E 'warn|err'
Dec 12 12:51:25.648 [warn] Directory /var/lib/ft_onion/tor cannot be read: Permission denied
Dec 12 12:51:25.648 [warn] Failed to parse/validate config: Couldn't create private data directory "/var/lib/ft_onion/tor"
Dec 12 12:51:25.648 [err] Reading config failed--see warnings above.
$ docker run --rm ft_onion sh -c 'mkdir -p /var/lib/ft_onion/tor && chown debian-tor /var/lib/ft_onion/tor && chmod 755 /var/lib/ft_onion/tor && timeout 15 tor -f /etc/tor/torrc' 2>&1 | grep -E 'warn|Bootstrapped 0'
Dec 12 12:51:25.878 [warn] Fixing permissions on directory /var/lib/ft_onion/tor
Dec 12 12:51:25.000 [notice] Bootstrapped 0% (starting): Starting
```

Lo que importa es el **propietario**: Tor baja a `debian-tor` (`User
debian-tor`) y no puede leer una carpeta de root con 700. Los permisos
demasiado abiertos los corrige él mismo. Por eso `entrypoint.sh` crea la
carpeta, hace `chown debian-tor` y `chmod 700`.

**Conclusión: `torrc`.**

| Directiva | Problema que resuelve |
|---|---|
| `User debian-tor` | Tor arranca como root (para leer su configuración) y luego **baja a un usuario sin privilegios**. |
| `DataDirectory /var/lib/ft_onion/tor` | Estado y claves en el volumen persistente: misma dirección al recrear el contenedor. |
| `SocksPort 0` | Este Tor no es cliente de nadie: **no escucha en ningún puerto**. |
| `HiddenServiceDir .../hidden_service/` | Donde Tor genera `hostname` y las claves (`hs_ed25519_secret_key`: quien la tenga es dueño de la dirección). |
| `HiddenServicePort 80 127.0.0.1:80`, `4242 127.0.0.1:4242` | Puerto del `.onion` → servicio en loopback. |
| `HiddenServiceMaxStreams 64` + `...CloseCircuit 1` | Límite de conexiones por circuito; si un circuito lo supera, se cierra (anti-DoS). |
| `Log notice stdout` | Logs en `docker logs ft_onion`. |

La versión 3 es la única que admite Tor actualmente, así que no hace falta
`HiddenServiceVersion`.

### Paso 3: visitarlo (aquí entra la herramienta de evaluación)

Para visitar el `.onion` hace falta un **cliente Tor**. El enunciado obliga a
no instalar nada en la máquina de evaluación, así que el cliente va en otro
contenedor: `ft_onion_tester`. Su `torrc` es el contrario del servicio:
`SocksPort 0.0.0.0:9050` (proxy SOCKS) y ningún servicio oculto. Docker
publica ese 9050 en `127.0.0.1` del anfitrión, así que se puede usar desde
fuera. Tres intentos desde el anfitrión:

```
$ curl -sS -I http://$(make -s onion)/
curl: (6) Not resolving .onion address (RFC 7686)
$ curl -sS -I --socks5 127.0.0.1:9050 http://$(make -s onion)/
curl: (97) Not resolving .onion address (RFC 7686)
$ curl -sS -I --socks5-hostname 127.0.0.1:9050 http://$(make -s onion)/ | head -2
HTTP/1.1 200 OK
Server: nginx
```

- Sin proxy: el DNS normal no conoce `.onion` (este curl 8.5 ni lo intenta).
- `--socks5`: va por Tor, pero **resuelve el nombre en local** antes de
  enviarlo: el mismo fallo.
- `--socks5-hostname` (SOCKS5h): **manda el nombre a Tor**, que es el único
  que sabe resolverlo. Funciona.

Dentro del tester, `onion-curl` hace exactamente eso (y `-i` muestra las
cabeceras):

```
$ docker exec ft_onion_tester onion-curl -sS -i
+ exec curl --socks5-hostname 127.0.0.1:9050 --max-time 180 -sS -i http://w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion/
HTTP/1.1 200 OK
Server: nginx
Date: Sat, 12 Dec 2026 12:44:35 GMT
Content-Type: text/html; charset=utf-8
Content-Length: 6270
Last-Modified: Sun, 06 Dec 2026 13:41:25 GMT
Connection: keep-alive
ETag: "6b156605-187e"
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
Accept-Ranges: bytes

<!DOCTYPE html>
...
<title>ft_onion - hidden in plain sight</title>
...
```

**Con un navegador.** Dos caminos:
- La **pasarela** `http://localhost:8081`: `socat` en el tester reenvía cada
  conexión por Tor (SOCKS4A, que también manda el nombre) al puerto 80 del
  `.onion`. Funciona en cualquier navegador:

  ```
  $ curl -sS -I http://localhost:8081 | head -2
  HTTP/1.1 200 OK
  Server: nginx
  ```

- Firefox con proxy SOCKS v5 `127.0.0.1:9050` y "Proxy DNS when using SOCKS
  v5" abre la dirección `.onion` real. **Chrome y Edge** la bloquean aunque
  tengan el proxy (`ERR_BLOCKED_BY_CLIENT`). Esto se comprobó a mano en los
  navegadores; no hay comando que lo reproduzca.

### Paso 4: endurecer Nginx (qué ve y qué intenta un visitante)

Ya funciona. Ahora, mirando con ojos de atacante: **qué información da** y
**qué se le puede pedir**.

**La versión.** Por defecto Nginx la anuncia. Rompiéndolo:

```
$ docker exec ft_onion sh -c "sed -i 's/server_tokens off/server_tokens on/' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:02 [notice] 310#310: signal process started
$ docker exec ft_onion_tester onion-curl -sS -I 2>/dev/null | grep -i ^server
Server: nginx/1.22.1
$ docker exec ft_onion sh -c "sed -i 's/server_tokens on/server_tokens off/' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:02 [notice] 334#334: signal process started
```

Con la versión se buscan vulnerabilidades conocidas. → `server_tokens off`
(la cabecera queda en `Server: nginx`, como en el paso 3).

**Archivos fuera de la página.** Hay que pedir rutas que **existen** en el
contenedor (un nombre inventado da 404 en cualquier servidor y no prueba
nada):

```
$ docker exec ft_onion_tester onion-status / /index.html /secret.html /etc/passwd /.git/config /../../etc/passwd
+ curl --socks5-hostname 127.0.0.1:9050 --max-time 120 -sS --path-as-is -w '%{http_code} %{url_effective}\n' http://w6ycz…mzjid.onion/ -o /dev/null ...
+ sed 's|http://w6ycz…mzjid.onion||'
200 /
200 /index.html
404 /secret.html
404 /etc/passwd
403 /.git/config
400 /../../etc/passwd
```

(Las líneas `+` están acortadas aquí; en la terminal salen con la dirección
completa. `--path-as-is` hace que `/../` llegue tal cual a Nginx: curl lo
quitaría antes de enviarlo.) ¿Y si `root` apuntara a `/`?

```
$ docker exec ft_onion sh -c "sed -i 's|root  /var/www/ft_onion;|root  /;|' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:05 [notice] 358#358: signal process started
$ docker exec ft_onion_tester onion-status /etc/passwd 2>/dev/null
200 /etc/passwd
$ docker exec ft_onion sh -c "sed -i 's|root  /;|root  /var/www/ft_onion;|' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:06 [notice] 382#382: signal process started
```

Conclusión: `root /var/www/ft_onion` con `try_files $uri $uri/ =404` (solo
existe `index.html`), Nginx rechaza salir de `root` con 400, y `location ~ /\.
{ deny all; }` da 403 a cualquier archivo oculto (`.git`, `.htaccess`…),
exista o no.

**Métodos que no sean de lectura.** Una página estática solo necesita `GET` y
`HEAD`. La regla `if ($request_method !~ ^(GET|HEAD)$) { return 405; }`
parece fácil de probar con `POST /`… pero es una trampa:

```
$ docker exec ft_onion sh -c "sed -i '/request_method/,/}/s/^/#BREAK /' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:06 [notice] 406#406: signal process started
$ docker exec ft_onion_tester onion-curl -sS -i -X POST / 2>/dev/null | head -1
HTTP/1.1 405 Not Allowed
$ docker exec ft_onion_tester onion-curl -sS -i -X POST /nope 2>/dev/null | head -1
HTTP/1.1 404 Not Found
$ docker exec ft_onion sh -c "sed -i 's/^#BREAK //' /etc/nginx/nginx.conf && nginx -s reload"
2026/12/12 12:58:07 [notice] 430#430: signal process started
$ docker exec ft_onion_tester onion-curl -sS -i -X POST /nope 2>/dev/null | head -1
HTTP/1.1 405 Not Allowed
```

**Sin** la regla, `POST /` ya da 405: el módulo de archivos estáticos de Nginx
rechaza POST sobre un archivo. Solo una ruta que **no existe** distingue: sin
la regla, `try_files` contesta antes (404); con ella, 405 antes de buscar
ningún archivo. **Una prueba solo vale si da KO cuando la regla falta.**

**El contenido.** Un recurso externo (script, fuente, imagen de otro dominio)
haría que el navegador saliera de Tor o hablara con terceros y podría
desanonimizar al visitante. Por eso `index.html` es **un único archivo sin
JavaScript ni recursos externos**, y la CSP (`default-src 'none'`) lo impone
aunque alguien añadiera uno.

**Conclusión: `nginx.conf`.**

| Parte | Problema que resuelve |
|---|---|
| `listen 127.0.0.1:80 default_server` + `server_name _` | Solo Tor llega (paso 1). Responde a cualquier `Host` (el `.onion` o `localhost:8081`). |
| `user www-data` | Los procesos que atienden peticiones no son root. |
| `server_tokens off` | No anunciar la versión. |
| `access_log /dev/stdout` | Logs en `docker logs`. Todas las IPs son `127.0.0.1`: el servidor **no conoce a sus visitantes**. |
| `client_max_body_size 1k`, timeouts | Una página estática no necesita recibir datos. Limita abusos. |
| `nosniff`, `X-Frame-Options DENY`, `Referrer-Policy no-referrer`, CSP | No adivinar tipos, no incrustarse en otra web, no filtrar de dónde vienes, ningún recurso externo. |
| `if ($request_method ...) { return 405; }` | Solo lectura, comprobado antes de buscar archivos. |
| `try_files $uri $uri/ =404`, `location ~ /\. { deny all; }` | Solo `index.html`; nunca archivos ocultos. |

### Paso 5: SSH en el 4242 (bonus: fortificarlo)

El mismo patrón que con Nginx: sshd en loopback y
`HiddenServicePort 4242 127.0.0.1:4242`. Pero antes de configurar nada,
¿qué haría un sshd **sin configurar**? `sshd -T -f /dev/null` imprime los
valores por defecto (en un contenedor de usar y tirar, que necesita claves de
host para arrancar):

```
$ docker run --rm ft_onion sh -c 'ssh-keygen -A >/dev/null && sshd -T -f /dev/null' | grep -E '^(port|listenaddress|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|allowtcpforwarding|x11forwarding|maxauthtries|logingracetime|ciphers|kexalgorithms|macs|hostkeyalgorithms) '
port 22
listenaddress [::]:22
listenaddress 0.0.0.0:22
logingracetime 120
maxauthtries 6
permitrootlogin without-password
passwordauthentication yes
kbdinteractiveauthentication yes
x11forwarding no
allowtcpforwarding yes
ciphers chacha20-poly1305@openssh.com,aes128-ctr,aes192-ctr,aes256-ctr,aes128-gcm@openssh.com,aes256-gcm@openssh.com
macs umac-64-etm@openssh.com,umac-128-etm@openssh.com,hmac-sha2-256-etm@openssh.com,hmac-sha2-512-etm@openssh.com,hmac-sha1-etm@openssh.com,umac-64@openssh.com,umac-128@openssh.com,hmac-sha2-256,hmac-sha2-512,hmac-sha1
kexalgorithms sntrup761x25519-sha512,sntrup761x25519-sha512@openssh.com,curve25519-sha256,curve25519-sha256@libssh.org,ecdh-sha2-nistp256,ecdh-sha2-nistp384,ecdh-sha2-nistp521,diffie-hellman-group-exchange-sha256,diffie-hellman-group16-sha512,diffie-hellman-group18-sha512,diffie-hellman-group14-sha256
hostkeyalgorithms ssh-ed25519-cert-v01@openssh.com,...,rsa-sha2-512,rsa-sha2-256
```

Cada línea es un problema: escucha en todas partes (y en IPv6), acepta
contraseñas, root puede entrar con clave, permite túneles TCP, admite
algoritmos antiguos. Los vamos cerrando uno a uno y comprobando cada cierre
**a través de Tor**, desde el tester, como un cliente real.

**El punto de partida: el login bueno funciona.**

```
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -- whoami
+ exec ssh -o BatchMode=yes w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion whoami
*************************************************
*  ft_onion - authorized access only            *
*  Every connection is logged.                  *
*************************************************
onion
```

(`BatchMode=yes`: nunca preguntar nada, fallar en su lugar. Para una sesión
interactiva: `make ssh`, que es `docker exec -it ft_onion_tester onion-ssh`.)
El tester entra con la clave `/shared/id_ed25519`, que `entrypoint.sh` del
servicio genera en el primer arranque y autoriza para el usuario `onion`.

#### 5.1 Alcance de red
Por defecto escucha en `0.0.0.0:22` y `[::]:22`. → `Port 4242`,
`ListenAddress 127.0.0.1`, `AddressFamily inet`: solo loopback, solo IPv4,
solo a través del `.onion` (comprobado con `ss` en el paso 2).

#### 5.2 Contraseñas → fuerza bruta
Por defecto `passwordauthentication yes`. Si sshd ofreciera contraseña, el
cliente lo vería en la lista de métodos. Rompiéndolo:

```
$ docker exec ft_onion sh -c '[ -f /etc/ssh/sshd_config.orig ] || cp /etc/ssh/sshd_config /etc/ssh/sshd_config.orig; sed -i "s/^AuthenticationMethods publickey/AuthenticationMethods any/; s/^PasswordAuthentication no/PasswordAuthentication yes/" /etc/ssh/sshd_config && sshd -t && kill -HUP $(cat /run/sshd.pid)'
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -o PubkeyAuthentication=no -- true 2>&1 | tail -1
onion@w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion: Permission denied (publickey,password).
$ docker exec ft_onion sh -c 'mv /etc/ssh/sshd_config.orig /etc/ssh/sshd_config && kill -HUP $(cat /run/sshd.pid)'
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -o PubkeyAuthentication=no -- true 2>&1 | tail -1
onion@w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion: Permission denied (publickey).
```

Con la configuración real solo queda `publickey`: sin contraseñas no hay
fuerza bruta posible. En el log del servidor (`docker logs ft_onion`):
`Connection closed by authenticating user onion 127.0.0.1 port … [preauth]`.
→ `AuthenticationMethods publickey`, `PasswordAuthentication no`,
`KbdInteractiveAuthentication no`, `PermitEmptyPasswords no`, y
`UsePAM no` (sin PAM no hay otros caminos de autenticación).

Segunda capa: aunque se activaran las contraseñas, **la cuenta no tiene**.
El `Dockerfile` pone `*` en `/etc/shadow`:

```
$ docker exec ft_onion grep onion /etc/shadow
onion:*:20796:0:99999:7:::
```

¿Por qué `*` y no `!` (lo que pone `passwd -l`)? Probándolo:

```
$ docker exec ft_onion usermod -p '!' onion
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -- whoami 2>&1 | tail -1
onion@w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion: Permission denied (publickey).
$ docker logs --since 1m ft_onion 2>&1 | grep -i locked
User onion not allowed because account is locked
$ docker exec ft_onion usermod -p '*' onion
$ docker exec ft_onion chage -d 20796 onion
```

`!` **bloquea** la cuenta y sshd rechaza también la clave; `*` solo significa
"no existe contraseña". (El tercer campo de `/etc/shadow` es la fecha del
último cambio, en días desde 1970; `usermod` la actualiza y `chage -d` la deja
como estaba. Es la fecha de construcción de la imagen: varía.)

#### 5.3 Root
Por defecto `permitrootlogin without-password`: root puede entrar con clave.

```
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -l root -- true 2>&1 | tail -1
root@w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion: Permission denied (publickey).
$ docker logs ft_onion 2>&1 | grep "not listed in AllowUsers"
User root from 127.0.0.1 not allowed because not listed in AllowUsers
```

→ `AllowUsers onion` (lista blanca: cualquier otro usuario, rechazado aunque
exista) y `PermitRootLogin no`. Además root no tiene clave autorizada: son
tres capas, por eso no hay un solo cambio que haga fallar esta prueba.

#### 5.4 Fuerza bruta y DoS, y por qué no fail2ban
La reacción habitual sería fail2ban: banear IPs que fallan. Mirando el log:

```
$ docker logs ft_onion 2>&1 | grep -E '"GET / |Accepted publickey' | tail -3
127.0.0.1 - - [12/Dec/2026:12:50:59 +0000] "GET / HTTP/1.1" 200 6270 "-" "curl/7.88.1"
Accepted publickey for onion from 127.0.0.1 port 60060 ssh2: ED25519 SHA256:Im5KkVIj6ojgAUiWX8iln8Agcq+fbERE8rEVKl7h7WM
Accepted publickey for onion from 127.0.0.1 port 38124 ssh2: ED25519 SHA256:Im5KkVIj6ojgAUiWX8iln8Agcq+fbERE8rEVKl7h7WM
```

Por Tor **todo** llega desde `127.0.0.1`: banear por IP bloquearía a todo el
mundo. La protección tiene que ser por conexión:

```
$ docker exec ft_onion sh -c "sshd -T | grep -iE 'maxauthtries|logingracetime|maxsessions|maxstartups'"
logingracetime 20
maxauthtries 3
maxsessions 2
maxstartups 3:50:10
persourcemaxstartups none
```

| Directiva | Por defecto → aquí |
|---|---|
| `MaxAuthTries 3` | 6 → 3 intentos por conexión. |
| `LoginGraceTime 20` | 120 s → 20 s para autenticarse. |
| `MaxSessions 2` | Sesiones por conexión. |
| `MaxStartups 3:50:10` | Con más de 3 conexiones sin autenticar, descarta el 50 % de las nuevas; con 10, todas. |

Y en el lado de Tor, `HiddenServiceMaxStreams` (paso 2). (Estos límites se
comprueban leyendo la configuración efectiva; no se han provocado con un
ataque real.)

#### 5.5 Túneles: usar el servidor como trampolín
Por defecto `allowtcpforwarding yes`. ¿Qué significa? Con una cuenta SSH se
podría llegar a cualquier cosa que el servidor alcance, por ejemplo al Nginx
de loopback. Rompiéndolo (`-W` conecta la entrada/salida de ssh a un destino
**visto desde el servidor**):

```
$ docker exec ft_onion sh -c '[ -f /etc/ssh/sshd_config.orig ] || cp /etc/ssh/sshd_config /etc/ssh/sshd_config.orig; sed -i "s/^DisableForwarding yes/AllowTcpForwarding yes/" /etc/ssh/sshd_config && sshd -t && kill -HUP $(cat /run/sshd.pid)'
$ printf 'HEAD / HTTP/1.0\r\n\r\n' | docker exec -i ft_onion_tester onion-ssh -o BatchMode=yes -W 127.0.0.1:80 2>/dev/null | head -2
HTTP/1.1 200 OK
Server: nginx
$ docker exec ft_onion sh -c 'mv /etc/ssh/sshd_config.orig /etc/ssh/sshd_config && kill -HUP $(cat /run/sshd.pid)'
$ printf 'HEAD / HTTP/1.0\r\n\r\n' | docker exec -i ft_onion_tester onion-ssh -o BatchMode=yes -W 127.0.0.1:80 2>&1 | tail -2
channel 0: open failed: administratively prohibited: open failed
stdio forwarding failed
```

Con la configuración real, también el reenvío inverso:

```
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -o ExitOnForwardFailure=yes -R 9999:127.0.0.1:80 -N 2>&1 | tail -1
Error: remote port forwarding failed for listen port 9999
```

→ `DisableForwarding yes`: una sola directiva que desactiva X11, agente, TCP,
StreamLocal y túnel `tun`, y **anula** cualquier otra opción de reenvío. Ojo
al leer `sshd -T`: sigue mostrando `allowtcpforwarding yes` (el valor por
defecto), pero junto a `disableforwarding yes`, que manda. Tampoco se habilita
el subsistema **sftp**: solo shell, menos superficie.

#### 5.6 Criptografía
La lista por defecto (arriba) incluye modos CTR, MAC `hmac-sha1` y sin
*encrypt-then-MAC*, ECDH con curvas NIST, Diffie-Hellman clásico y claves de
host RSA/ECDSA. Se deja solo lo moderno:

```
$ docker exec ft_onion sh -c "sshd -T | grep -E '^(ciphers|macs|kexalgorithms|hostkeyalgorithms) '"
ciphers chacha20-poly1305@openssh.com,aes256-gcm@openssh.com,aes128-gcm@openssh.com
macs hmac-sha2-512-etm@openssh.com,hmac-sha2-256-etm@openssh.com
kexalgorithms sntrup761x25519-sha512@openssh.com,curve25519-sha256,curve25519-sha256@libssh.org
hostkeyalgorithms ssh-ed25519
```

Lo que se negocia de verdad:

```
$ docker exec ft_onion_tester onion-ssh -v -o BatchMode=yes -- true 2>&1 | grep -E "remote software version|kex: algorithm:|kex: host key algorithm|kex: server->client cipher|Authenticated "
debug1: Remote protocol version 2.0, remote software version OpenSSH_9.2p1
debug1: kex: algorithm: sntrup761x25519-sha512@openssh.com
debug1: kex: host key algorithm: ssh-ed25519
debug1: kex: server->client cipher: chacha20-poly1305@openssh.com MAC: <implicit> compression: none
Authenticated to w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion (via proxy) using "publickey".
```

Un cliente que solo ofrezca algo antiguo no llega a negociar:

```
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -o KexAlgorithms=diffie-hellman-group14-sha256 -- true 2>&1 | tail -1
Unable to negotiate with UNKNOWN port 65535: no matching key exchange method found. Their offer: sntrup761x25519-sha512@openssh.com,curve25519-sha256,curve25519-sha256@libssh.org,kex-strict-s-v00@openssh.com
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -c aes128-ctr -- true 2>&1 | tail -1
Unable to negotiate with UNKNOWN port 65535: no matching cipher found. Their offer: chacha20-poly1305@openssh.com,aes256-gcm@openssh.com,aes128-gcm@openssh.com
```

(`UNKNOWN port 65535`: ssh no ve el destino real porque la conexión la abre
el `ProxyCommand`.)

Ojo con **qué demuestra** cada prueba: solo sirve si un sshd *sin* nuestra
configuración la aceptaría. `diffie-hellman-group14` está en la lista por
defecto, así que su rechazo se debe a `KexAlgorithms`. Para el cifrado, la
primera versión del tester probaba `aes128-cbc`, que parece el ejemplo
obvio de "cifrado débil". Pero quitando la línea `Ciphers` (vuelta a los
valores por defecto):

```
$ docker exec ft_onion sh -c 'cp /etc/ssh/sshd_config /etc/ssh/sshd_config.orig; sed -i "/^Ciphers /d" /etc/ssh/sshd_config && sshd -t && kill -HUP $(cat /run/sshd.pid)'
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -c aes128-cbc -- true 2>&1 | tail -1
Unable to negotiate with UNKNOWN port 65535: no matching cipher found. Their offer: chacha20-poly1305@openssh.com,aes128-ctr,aes192-ctr,aes256-ctr,aes128-gcm@openssh.com,aes256-gcm@openssh.com
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -c aes128-ctr -- true 2>&1 | tail -1
*************************************************
$ docker exec ft_onion sh -c 'mv /etc/ssh/sshd_config.orig /etc/ssh/sshd_config && kill -HUP $(cat /run/sshd.pid)'
```

CBC se rechaza **igual** sin configurar nada (OpenSSH 9.2 ya lo quitó de sus
valores por defecto): esa prueba no podía fallar. En cambio `aes128-ctr` entra
(sale el banner): es el que de verdad depende de nuestra línea `Ciphers`. Por
eso la prueba del tester usa `aes128-ctr`, y su *Break it* es justo borrar esa
línea.

| Directiva | Qué deja |
|---|---|
| `KexAlgorithms` | `sntrup761x25519` (híbrido clásico + **post-cuántico**) y `curve25519`. |
| `Ciphers` | `chacha20-poly1305`, `aes-gcm`: los tres **AEAD** (cifran y autentican a la vez). |
| `MACs` | Solo `-etm` (*encrypt-then-MAC*). |
| `HostKeyAlgorithms`, `PubkeyAcceptedAlgorithms` | Solo `ssh-ed25519`. |

**¿Por qué `ssh -m hmac-sha1` conecta?**

```
$ docker exec ft_onion_tester onion-ssh -v -o BatchMode=yes -m hmac-sha1 -- true 2>&1 | grep -E "MAC:|Authenticated"
debug1: kex: server->client cipher: chacha20-poly1305@openssh.com MAC: <implicit> compression: none
debug1: kex: client->server cipher: chacha20-poly1305@openssh.com MAC: <implicit> compression: none
Authenticated to w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion (via proxy) using "publickey".
```

No se acepta un MAC débil: se negocia un cifrado AEAD, que no usa MAC aparte
(`MAC: <implicit>`). Con los cifrados permitidos, la línea `MACs` no se llega
a usar nunca.

#### 5.7 La identidad del servidor (clave de host)
El cliente recuerda la clave del servidor la primera vez (`known_hosts`). Si
cambia, ssh se niega a conectar, porque es justo lo que se vería en un ataque
*man-in-the-middle*. Simulándolo con un `known_hosts` temporal que tiene otra
clave:

```
$ docker exec ft_onion_tester sh -c 'ssh-keygen -q -t ed25519 -N "" -f /tmp/fake && echo "[$(onion)]:4242 $(cut -d" " -f1,2 /tmp/fake.pub)" > /tmp/kh'
$ docker exec ft_onion_tester onion-ssh -o BatchMode=yes -o UserKnownHostsFile=/tmp/kh -- true
+ exec ssh -o BatchMode=yes -o UserKnownHostsFile=/tmp/kh w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion true
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
...
The fingerprint for the ED25519 key sent by the remote host is
SHA256:AD7jWvMc5PRt3+NxZT4So+lhNbFN4eLYAb/DrwA5vxc.
...
Host key verification failed.
$ docker exec ft_onion_tester rm -f /tmp/fake /tmp/fake.pub /tmp/kh
```

Eso es lo que verían todos los clientes si el servidor estrenara clave en cada
reconstrucción. Dos decisiones:

- **Dónde vive**: `HostKey /var/lib/ft_onion/ssh/ssh_host_ed25519_key`, en el
  volumen persistente, como las claves de Tor.
- **Cuándo se crea**: en el **primer arranque** (`entrypoint.sh`), no en la
  imagen. El `Dockerfile` borra las que genera el paquete; si estuvieran en la
  imagen, cualquiera que la tuviera tendría la clave privada del servidor.

```
$ docker exec ft_onion ls /etc/ssh
banner.txt
moduli
ssh_config
ssh_config.d
sshd_config
sshd_config.d
$ docker exec ft_onion ssh-keygen -lf /var/lib/ft_onion/ssh/ssh_host_ed25519_key.pub
256 SHA256:AD7jWvMc5PRt3+NxZT4So+lhNbFN4eLYAb/DrwA5vxc ft_onion host key (ED25519)
```

Ninguna `ssh_host_*` en `/etc/ssh`, y la huella del volumen es la que recibe
el cliente. Que sobrevive a recrear el contenedor se comprueba en el paso 6.

#### 5.8 El resto: permisos, sesión, información
- `StrictModes yes`: sshd rechaza la clave si `~/.ssh` o `authorized_keys`
  los puede escribir otro usuario. Por eso `entrypoint.sh` los crea 700/600 y
  del usuario `onion`:

  ```
  $ docker exec ft_onion ls -la /home/onion/.ssh
  total 12
  drwx------ 2 onion onion 4096 Dec 12 11:10 .
  drwxr-xr-x 1 onion onion 4096 Dec 12 11:10 ..
  -rw------- 1 onion onion   91 Dec 12 11:10 authorized_keys
  ```

- `ClientAliveInterval 300` + `ClientAliveCountMax 2`: sesión sin respuesta →
  se cierra a los 10 minutos.
- `PermitUserEnvironment no`, `PermitUserRC no`: el usuario no puede alterar
  el entorno con el que sshd lanza su sesión.
- `HostbasedAuthentication no`, `IgnoreRhosts yes`: métodos antiguos de
  confianza entre máquinas, desactivados.
- `DebianBanner no`: la identificación dice `OpenSSH_9.2p1`, sin la versión
  de Debian (se ve en la salida de `-v` de 5.6).
- `Banner`: el aviso legal que sale antes de autenticar.
- `LogLevel VERBOSE`: registra la **huella de la clave** usada en cada login
  (las líneas `Accepted publickey … SHA256:Im5K…` de 5.4). Es la del
  evaluador:

  ```
  $ docker exec ft_onion_tester ssh-keygen -lf /shared/id_ed25519.pub
  256 SHA256:Im5KkVIj6ojgAUiWX8iln8Agcq+fbERE8rEVKl7h7WM evaluator (ED25519)
  ```

#### 5.9 Visto en conjunto: el orden en que sshd aplica las capas
Cualquiera que conozca la dirección `.onion` llega al 4242, desde cualquier
sitio y de forma anónima. Y como por Tor todos llegan como `127.0.0.1`, no se
puede filtrar nada por IP: **toda la protección vive en `sshd_config`**. Una
conexión atraviesa las capas de 5.1–5.8 en este orden:

```
cliente ──► Tor ──► sshd 127.0.0.1:4242
                    │
                    ├─ 1 conexión          MaxStartups 3:50:10, LoginGraceTime 20       inundaciones y clientes lentos fuera
                    ├─ 2 intercambio       KexAlgorithms, Ciphers, HostKeyAlgorithms    cripto antigua: "no matching …"
                    ├─ 3 usuario           AllowUsers onion, PermitRootLogin no         root y otros usuarios fuera
                    ├─ 4 método            AuthenticationMethods publickey              nunca se ofrece contraseña
                    │                      MaxAuthTries 3, StrictModes yes
                    └─ 5 sesión            DisableForwarding yes, sin sftp              sin túneles, solo shell
                                           ClientAlive 300 × 2, MaxSessions 2           sesión inactiva cerrada a los 10 min
```

El orden explica los resultados de 5.6: un cifrado débil se rechaza en la capa
2, **antes** de mirar siquiera el usuario o la clave. Por eso el log dice
`Unable to negotiate` y no `Connection closed by authenticating user`.

### Paso 6: empaquetarlo (`Dockerfile`, `entrypoint.sh`, Compose)

**Por qué Docker** (el enunciado pide justificarlo): en la máquina de
evaluación no se puede instalar nada, y con Docker todo (incluido el cliente
Tor de pruebas) va dentro de las imágenes; es reproducible
(`make clean && make up` en cualquier máquina) y no toca el anfitrión (ni
paquetes, ni firewall, ni puertos).

Meter Nginx, sshd y Tor en un contenedor plantea problemas propios:

**Tres procesos y un solo contenedor.** Docker vigila un proceso, el 1. Si
Tor muriera y el contenedor siguiera "Up", el servicio estaría caído sin que
nadie lo supiera. → `entrypoint.sh` lanza los tres en segundo plano y hace
`wait -n $NGINX_PID $SSHD_PID $TOR_PID`: si **cualquiera** termina, el
contenedor termina y `restart: unless-stopped` lo levanta. Se pasan los PID
para que no cuente el subproceso que publica la dirección, que termina a
propósito.

**Un error de configuración.** Mejor que el contenedor no arranque a que
arranque a medias. → `nginx -t -q` y `sshd -t` antes de lanzar nada (con
`set -euo pipefail`, un fallo para el script).

**`docker stop` y el proceso 1.** `docker stop` envía `SIGTERM` al proceso 1
del contenedor. El kernel **no** entrega a un proceso 1 las señales para las
que no tiene manejador. Un bash como proceso 1 sin `trap`:

```
$ docker run --rm -d --name pid1test ft_onion bash -c 'sleep infinity & wait'
341d50637b73ff30e3b5d5dae7624ee5e34409052679d8b91a281b1a909f4e0f
$ time docker stop pid1test
pid1test

real	0m10.143s
```

Ignora la señal; Docker espera 10 s y lo mata con `SIGKILL`. Con el
`trap stop TERM INT` de `entrypoint.sh`, que para Nginx, sshd y Tor
ordenadamente:

```
$ time docker stop ft_onion
ft_onion

real	0m0.152s
$ docker logs ft_onion 2>&1 | tail -2
Received signal 15; terminating.
Dec 12 12:50:41.000 [notice] Catching signal TERM, exiting cleanly.
```

(Por lo mismo, `tester/server.py` instala un manejador de `SIGTERM`.)

**¿Sobreviven la dirección y la clave de host?** Recreamos el contenedor desde
la imagen (contenedor nuevo, mismos volúmenes; es lo que pasa con
`make re`):

```
$ docker compose up -d --force-recreate onion
 Container ft_onion  Recreate
 Container ft_onion  Recreated
 Container ft_onion  Starting
 Container ft_onion  Started
$ docker logs ft_onion 2>&1 | grep "Onion address"
 Onion address: http://w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion/
```

La misma dirección. ¿Cuánto tarda en responder?

```
$ start=$(date +%s); until docker exec ft_onion_tester onion-curl -s -o /dev/null --max-time 60 >/dev/null 2>&1; do sleep 5; done; echo "reachable after $(( $(date +%s) - start ))s"
reachable after 7s
$ docker exec ft_onion_tester onion-ssh -v -o BatchMode=yes -- true 2>&1 | grep -E "Server host key|Found key|Authenticated"
debug1: Server host key: ssh-ed25519 SHA256:AD7jWvMc5PRt3+NxZT4So+lhNbFN4eLYAb/DrwA5vxc
debug1: Found key in /root/.ssh/known_hosts:1
Authenticated to w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion (via proxy) using "publickey".
```

La clave de host es la misma y el `known_hosts` del tester la acepta sin
aviso. Aquí respondió en 7 s; repitiendo exactamente lo mismo unos minutos
después, `reachable after 321s`. **Varía mucho** (el README habla de hasta
unos 4 minutos tras un reinicio): la dirección es la misma, pero los puntos de
introducción son nuevos, y hasta que Tor publica el descriptor nuevo la red
solo conoce el viejo, que apunta a puntos que ya no existen. Solo
`make clean` (borra los volúmenes) cambia la dirección.

**Conclusión: los archivos de empaquetado.**

- `Dockerfile`: `debian:bookworm-slim`; `nginx`, `tor`, `openssh-server` e
  `iproute2` (para `ss`) con `--no-install-recommends`; usuario `onion` con
  contraseña `*` (5.2); borra el sitio por defecto de Nginx y las claves de
  host del paquete (5.7); copia los 4 entregables y el entrypoint. **Sin
  `EXPOSE`.**
- `entrypoint.sh`: carpetas y propietario de Tor (paso 2) → clave de host si
  no existe (5.7) → par de claves del evaluador en `/shared` si no existe y su
  pública en `authorized_keys` 700/600 (5.8) → `nginx -t`, `sshd -t` → los
  tres servicios → `trap` → publica la dirección en `/shared` y en los logs →
  `wait -n`.
- `docker-compose.yml`: `onion` **sin `ports:`**, red `onion_net`, volúmenes
  `onion_data` (claves de Tor y de host) y `shared`. `tester` en otra red
  (`tester_net`), `shared` en **solo lectura**, puertos solo en `127.0.0.1`.
  El volumen `shared` solo lleva la dirección y la clave del evaluador, para
  configurar las herramientas: el tráfico va siempre por Tor.
- `Makefile`: `up`, `down`, `logs`, `onion`, `ssh`, `status`, `re`, `clean`.

---

## 4. La herramienta de evaluación (`tester/`)

Nada de esto es parte de la solución ni del endurecimiento: es lo que usa el
evaluador para comprobarla sin instalar Tor Browser.

```
            máquina del tester                  red Tor (6 relays, sin exit)            contenedor ft_onion
navegador ─ localhost:8081 ─┐
navegador ─ SOCKS :9050 ────┤ tester                                                      tor ─► nginx 127.0.0.1:80
manual    ─ localhost:8080 ─┘ (cliente Tor) ═ G ═══ M ═══ RP ═══ M ═══ M ═══ G ═           └─► sshd  127.0.0.1:4242
                                              └ cliente: 3 ┘
                                                          └── servicio: 4 ───┘
```

| Pieza | Qué hace |
|---|---|
| `torrc` | Tor como **cliente**: `SocksPort 0.0.0.0:9050` con `SocksPolicy` (solo loopback y redes privadas). |
| `entrypoint.sh` | Arranca Tor; cuando aparece la dirección en `/shared`, lanza la **pasarela** (`socat` en 8081 → SOCKS4A → `.onion:80`); luego el servidor del manual. |
| `ssh_config` → `/root/.ssh/config` | **Configuración del cliente** ssh para `*.onion`: `ProxyCommand nc -X 5 -x 127.0.0.1:9050 %h %p` (ssh no habla SOCKS; netcat abre la conexión por Tor), puerto 4242, usuario `onion`, clave `/shared/id_ed25519`, `StrictHostKeyChecking accept-new`. No endurece el servidor. |
| `bin/onion`, `onion-curl`, `onion-status`, `onion-ssh` | Atajos que imprimen el comando real que ejecutan (`set -x`). |
| `server.py` | Sirve el manual en `localhost:8080` y ejecuta las comprobaciones. **Los comandos son fijos**: el navegador solo elige cuál por su nombre (sin inyección). Cada una se corta a los **30 s** matando todo su grupo de procesos (también el `nc` del `ProxyCommand`), así un servicio parado da KO enseguida. Un hilo pide la página por Tor hasta que responde, y vuelve a empezar cada vez que el servicio se reinicia: el manual solo marca *reachable* cuando de verdad se llega. |
| `manual/` | Cada prueba tiene **Watch** (siempre `docker logs -f --tail 0 ft_onion`), **Run** (botón o el mismo comando para la terminal), **Expect** y, en varias, **Break it** / **Restore it**: los mismos `sed` + `nginx -s reload` o `sshd -t` + `kill -HUP` de esta guía, dentro del contenedor en marcha. |

**Qué pasa al pulsar "Run here"**, con la prueba *Static page: no POST*:

1. La página envía al tester **solo el nombre** de la prueba: `http_post`.
2. `server.py` busca ese nombre en su lista fija y ejecuta el comando que hay
   escrito ahí, el mismo que la tarjeta muestra para la terminal
   (`onion-curl -sS -i -X POST /nope`, por Tor).
3. Compara la respuesta con la esperada (`HTTP/1.1 405` → OK; otra cosa, o
   nada en 30 s → KO) y devuelve el veredicto con la línea que lo decidió.

Como la página solo manda un nombre, no puede hacer que el tester ejecute
otro comando. La respuesta en bruto (abreviada; la fecha y la dirección
varían):

```
$ curl -s http://localhost:8080/api/check/http_post
{"id": "http_post", "command": "docker exec ft_onion_tester onion-curl -sS -i -X POST /nope", "passed": true, "exit_code": 0, "seconds": 0.6, "keys": ["HTTP/1.1 405 Not Allowed"], "output": "+ exec curl --socks5-hostname 127.0.0.1:9050 --max-time 180 -sS -i -X POST http://w6ycz…mzjid.onion/nope\nHTTP/1.1 405 Not Allowed\nServer: nginx\n…"}
```

El estado que muestra el manual sale de:

```
$ curl -s http://localhost:8080/api/status
{"tor_percent": 100, "tor_message": "Done", "onion": "w6yczpfobymvvsprrtyqzhzirad6lenrqszff4yvf2h5cbi7ualmzjid.onion", "reachable": true, "key": true, "check_timeout": 30}
```

Sus puertos (8080, 8081, 9050) son **de la herramienta**, no del servicio, y
solo en `127.0.0.1`: no se llega a ellos desde otra máquina.

---

## 5. Resumen: de cada amenaza a su respuesta

| Amenaza | Respuesta | Comprobado en |
|---|---|---|
| Llegar al servidor sin Tor | `listen 127.0.0.1`, `ListenAddress 127.0.0.1`, redes Docker separadas | paso 1, 5.1 |
| Exponer puertos | `SocksPort 0`, sin `ports:` ni `EXPOSE`; solo conexiones salientes | paso 2 |
| Suplantar la dirección | la dirección es la clave pública; clave privada en el volumen | paso 2 |
| Pistas de versión | `server_tokens off`, `DebianBanner no` | paso 4, 5.8 |
| Leer archivos del servidor | `root`, `try_files`, `deny` de ocultos | paso 4 |
| Métodos de escritura | `return 405` | paso 4 |
| Desanonimizar al visitante | página sin recursos externos + CSP | paso 4 |
| Fuerza bruta de contraseñas | solo `publickey`, cuenta con `*` | 5.2 |
| Entrar como root | `AllowUsers onion`, `PermitRootLogin no` | 5.3 |
| Inundar sshd | `MaxAuthTries`, `LoginGraceTime`, `MaxStartups`, `HiddenServiceMaxStreams` | 5.4 |
| Pivotar por túneles | `DisableForwarding yes`, sin sftp | 5.5 |
| Algoritmos débiles | listas `KexAlgorithms`, `Ciphers`, `MACs`, ed25519 | 5.6 |
| Cambio de identidad / MITM | clave de host persistente, creada en el primer arranque | 5.7, paso 6 |

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Qué es un servicio oculto? | Un servidor solo accesible dentro de Tor; ni él conoce al visitante ni el visitante su ubicación. |
| ¿Por qué no hay que abrir puertos? | Tor solo hace conexiones salientes; los visitantes llegan por esos circuitos. Los puertos 80 y 4242 son del `.onion`, no de la máquina. |
| ¿Cómo llega la petición? | Visitante → 2 relays → punto de encuentro ← 3 relays ← servicio (6 relays; el circuito del servicio tiene un salto más). Tor reenvía al `127.0.0.1:80` de Nginx. |
| ¿De dónde sale la dirección? | Es la clave pública ed25519 del servicio (+ checksum + versión) en base32. |
| ¿Se puede suplantar? | No sin la clave privada (`hs_ed25519_secret_key`). |
| ¿Es seguro usar HTTP sin S? | Sí: Tor ya cifra de extremo a extremo y la dirección autentica al servidor. |
| ¿Por qué Nginx en 127.0.0.1? | Para que solo Tor pueda hablarle: no es accesible ni desde la red de Docker. |
| ¿Qué IPs ve Nginx? | Solo `127.0.0.1`: no conoce a los visitantes. |
| ¿`ssh_config` o `sshd_config`? | `sshd_config` es el servidor (el endurecimiento). `tester/ssh_config` es el cliente del evaluador. |
| ¿Por qué la contraseña es `*` y no `!`? | `!` bloquea la cuenta (sshd rechazaría la clave); `*` solo significa "no hay contraseña". |
| ¿Por qué no fail2ban? | Todo llega desde `127.0.0.1`: banearía a todos. |
| ¿Qué es `sntrup761x25519`? | Intercambio de claves híbrido: clásico (curve25519) + post-cuántico. |
| ¿Por qué `ssh -m hmac-sha1` conecta? | Los cifrados permitidos son AEAD: el MAC no se usa (`MAC: <implicit>`). |
| ¿El tester no abre puertos? | Los del tester (8080, 8081, 9050) son de la herramienta de evaluación, no del servicio, y solo en `127.0.0.1`. El servicio no publica ninguno. |
| ¿Por qué dos contenedores? | Uno es el proyecto; el otro sustituye a Tor Browser para evaluar sin instalar nada. |
| ¿Por qué redes separadas? | Para demostrar que el único camino entre ellos es Tor. |
| ¿Por qué tras reiniciar a veces tarda en responder? | La dirección es la misma, pero los puntos de introducción son nuevos. Hasta que Tor publica el descriptor nuevo, la red solo conoce el viejo. |
| ¿La dirección cambia al reiniciar? | No: las claves están en el volumen `onion_data`. Solo `make clean` la cambia. |
| ¿Por qué Chrome no abre el `.onion`? | Lo bloquea aunque tenga proxy. Firefox sí (con DNS por SOCKS) o la pasarela. |

---

## Para qué sirve en el mundo real

**Caso de uso.** Dos técnicas: publicar un servicio **sin revelar su IP ni su
ubicación** (anonimato del servidor, resistencia a la censura) y **endurecer el
acceso remoto por SSH**.

**Quién la usa.** Activistas, periodistas y proyectos como SecureDrop usan los
servicios ocultos de Tor; y cualquier administrador de sistemas aplica el
endurecimiento de SSH en sus servidores.

**Dónde SÍ y dónde NO.** Sí: servicios legítimos que necesitan privacidad o
resistir el bloqueo; el *hardening* de SSH vale para cualquier servidor de
producción. No: usar `.onion` para ocultar actividad ilícita.

**Por qué importa aprenderlo.** El anonimato de servidor es un concepto potente,
pero lo más transferible es el endurecimiento de SSH (solo clave pública, sin
root, criptografía moderna, sin reenvíos) que se usa a diario en producción.
