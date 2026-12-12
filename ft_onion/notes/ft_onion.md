# ft_onion: cómo funciona (lo importante a entender)

Una página estática servida por **Nginx** como **servicio oculto de Tor**
(dirección `.onion`), con **HTTP en el puerto 80** y **SSH en el 4242**, sin
abrir puertos ni tocar el firewall. Bonus hecho: **SSH fortificado**.

---

## 0. Conceptos (lo primero que hay que entender)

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

### Por qué no hace falta abrir puertos
El Tor del servicio **solo hace conexiones salientes** hacia la red Tor. Los
visitantes llegan **por esos mismos circuitos**, que el servicio ha abierto
él mismo. No hay nada escuchando hacia fuera: ni se puede escanear ni hay que
abrir nada en el router o el firewall. Por eso el enunciado dice "no abras
ningún puerto".

### La dirección `.onion` (v3)
56 caracteres en **base32** (5 bits por carácter = 35 bytes):
- **32 bytes**: la **clave pública** ed25519 del servicio,
- **2 bytes**: checksum (detecta errores al escribirla),
- **1 byte**: versión (`3`).

La dirección **es** la clave pública: nadie puede suplantar el servicio sin la
clave privada (`hs_ed25519_secret_key`). No hace falta DNS ni autoridad de
certificados: la dirección se verifica sola.

### ¿Hace falta Tor Browser?
No. Cualquier programa que envíe su tráfico a través de un **cliente Tor**
(proxy SOCKS) puede abrir un `.onion`. La clave es que **el nombre lo resuelva
Tor**, no el DNS normal (que no conoce `.onion`):
- `curl --socks5-hostname` (no `--socks5`, que resolvería el nombre en local).
- Firefox con proxy SOCKS v5 y "Proxy DNS when using SOCKS v5".
- **Chrome y Edge** bloquean los `.onion` aunque tengan el proxy
  (`ERR_BLOCKED_BY_CLIENT`), comprobado. Por eso existe la pasarela
  `localhost:8081`.

---

## 1. Arquitectura del proyecto

```
            máquina del tester                  red Tor (6 relays, sin exit)            contenedor ft_onion
navegador ─ localhost:8081 ─┐
navegador ─ SOCKS :9050 ────┤ tester                                                      tor ─► nginx 127.0.0.1:80
manual    ─ localhost:8080 ─┘ (cliente Tor) ═ G ═══ M ═══ RP ═══ M ═══ M ═══ G ═           └─► sshd  127.0.0.1:4242
                                              └ cliente: 3 ┘
                                                          └── servicio: 4 ───┘
```

- **`ft_onion`** (el proyecto): Nginx + OpenSSH + Tor en un contenedor.
  **Ningún puerto publicado.** Nginx y sshd escuchan solo en `127.0.0.1`: solo
  el Tor de su propio contenedor puede hablar con ellos.
- **`ft_onion_tester`** (la herramienta de pruebas): un cliente Tor, el
  manual con comprobaciones en directo, la pasarela al `.onion`, y curl/ssh
  configurados para ir por Tor. Sustituye a "instalar Tor Browser".
- **Redes Docker separadas** (`onion_net` y `tester_net`): los contenedores
  no pueden hablar directamente. **El único camino es la red Tor.** La
  comprobación "No way in without Tor" lo demuestra.
- **Volúmenes**:
  - `onion_data`: claves del servicio oculto y clave de host SSH. Por eso la
    dirección `.onion` **no cambia** al reiniciar o reconstruir.
  - `shared`: la dirección `.onion` y el par de claves del tester, en solo
    lectura para el tester. **Solo sirve para configurar** las herramientas: el
    tráfico va siempre por Tor.

### Por qué Docker (el enunciado pide justificarlo)
- En la máquina de evaluación **no se puede instalar nada**: con Docker todo
  (incluido el cliente Tor de pruebas) va dentro de las imágenes.
- **Reproducible**: mismo resultado en cualquier máquina, `make clean && make up`.
- **Aislado**: no toca el sistema anfitrión (ni paquetes, ni firewall, ni puertos).

---

## 2. `torrc` (el del servicio)

| Directiva | Qué hace |
|---|---|
| `User debian-tor` | Tor arranca como root (para leer su configuración) y luego **baja a un usuario sin privilegios**. |
| `DataDirectory /var/lib/ft_onion/tor` | Estado de Tor, dentro del volumen persistente. |
| `SocksPort 0` | **No** ofrece proxy SOCKS: este Tor no es cliente de nadie, solo publica el servicio. Así no escucha en ningún puerto. |
| `HiddenServiceDir .../hidden_service/` | Carpeta donde Tor genera las claves y el archivo `hostname` con la dirección. Tor exige que tenga permisos 700 y sea del usuario de Tor (lo hace `entrypoint.sh`). |
| `HiddenServicePort 80 127.0.0.1:80` | Lo que llegue al **puerto 80 del .onion** se reenvía a Nginx. |
| `HiddenServicePort 4242 127.0.0.1:4242` | Lo que llegue al **puerto 4242 del .onion** se reenvía a sshd. |
| `HiddenServiceMaxStreams 64` + `...CloseCircuit 1` | Límite de conexiones por circuito; si un circuito lo supera, se cierra (anti-DoS). |
| `Log notice stdout` | Logs a la salida del contenedor (`docker logs ft_onion`). |

La versión 3 es la única que admite Tor actualmente, así que no hace falta
`HiddenServiceVersion`.

## 3. `nginx.conf`

| Parte | Por qué |
|---|---|
| `user www-data` | Los procesos que atienden peticiones no son root. |
| `listen 127.0.0.1:80 default_server` | **Solo loopback**: inaccesible desde fuera del contenedor. `default_server` + `server_name _` responde a cualquier `Host` (la dirección `.onion` o `localhost:8081` de la pasarela). |
| `server_tokens off` | La cabecera `Server` dice `nginx` sin versión. No dar pistas sobre vulnerabilidades. |
| `access_log /dev/stdout` | Se ve en `docker logs`. Todas las IPs son `127.0.0.1`: los visitantes llegan por Tor y el servidor **no conoce sus IPs**. |
| Límites (`client_max_body_size 1k`, timeouts) | Es una página estática: no necesita recibir datos. Limita abusos. |
| Cabeceras de seguridad | `nosniff`, `X-Frame-Options DENY` (no se puede incrustar en otra web), `Referrer-Policy no-referrer` (no filtrar de dónde vienes), `Content-Security-Policy` estricta: **ningún script ni recurso externo**. |
| `if ($request_method !~ ^(GET|HEAD)$) { return 405; }` | Solo lectura. POST, PUT... → 405, **antes** de buscar ningún archivo. |
| `try_files $uri $uri/ =404` | Cualquier cosa que no sea `index.html` → 404. |
| `location ~ /\. { deny all; }` | Nunca servir archivos ocultos (`.git`, `.htaccess`...) → 403, exista o no el archivo. |

**Cómo probar estas reglas de verdad.** Una prueba solo vale si da KO cuando
la regla falta. Dos trampas:

- **`POST /` no prueba la regla del método**: el módulo de archivos estáticos
  de Nginx ya rechaza POST sobre un archivo con 405, haya regla o no. Hay que
  usar una ruta que **no existe** (`POST /nope`): con la regla → 405; sin
  ella, `try_files` contesta antes → 404.
- **Un nombre inventado no prueba "solo existe `index.html`"**: `/secret.html`
  da 404 en cualquier servidor. Lo que importa son archivos que **sí existen**
  en el contenedor pero fuera de `root`: `/etc/passwd` → 404,
  `/../../etc/passwd` → 400 (Nginx no deja salir de `root`), `/.git/config` →
  403. Si `root` apuntara a `/`, `/etc/passwd` daría 200.

## 4. `index.html`

- **Un único archivo**, como exige el enunciado.
- **Sin JavaScript, sin fuentes ni imágenes externas, sin trackers.** En un
  servicio oculto es importante: un recurso externo haría que el navegador
  saliera de Tor (o a otro dominio) y podría desanonimizar al visitante. La
  CSP de Nginx lo refuerza.
- El contenido (libre según el enunciado) explica cómo ha llegado la petición:
  útil para entenderlo.

## 5. `sshd_config` (bonus: SSH fortificado)

### Red
- `Port 4242`, `ListenAddress 127.0.0.1`, `AddressFamily inet`: solo
  accesible a través del `.onion`.
- `HostKey` en el volumen persistente: la **identidad del servidor** no cambia
  al reconstruir (si cambiara, los clientes verían el aviso "host key changed").
  Se genera en el **primer arranque**, no en la imagen: si la imagen se
  compartiera, nadie tendría la clave privada del servidor.

### Quién puede entrar
| Directiva | Por qué |
|---|---|
| `AllowUsers onion` | **Lista blanca**: solo ese usuario. Cualquier otro, rechazado aunque exista. |
| `PermitRootLogin no` | Root nunca. |
| `AuthenticationMethods publickey` + `PasswordAuthentication no` + `KbdInteractiveAuthentication no` | **Solo clave pública**. Sin contraseñas no hay fuerza bruta posible. |
| Contraseña de la cuenta = `*` (Dockerfile) | Ni siquiera existe una contraseña. `*` ≠ `!`: con `!` la cuenta estaría **bloqueada** y sshd rechazaría también la clave. |
| `HostbasedAuthentication no`, `IgnoreRhosts yes` | Métodos antiguos de confianza entre máquinas, desactivados. |
| `UsePAM no` | Sin PAM no hay otros caminos de autenticación (contraseñas del sistema...). |
| `StrictModes yes` | Rechaza la clave si `~/.ssh` o `authorized_keys` los puede escribir otro usuario. |

### Fuerza bruta y DoS
| Directiva | Por qué |
|---|---|
| `MaxAuthTries 3` | 3 intentos por conexión. |
| `LoginGraceTime 20` | 20 s para autenticarse o se corta. |
| `MaxSessions 2` | Sesiones por conexión. |
| `MaxStartups 3:50:10` | Con más de 3 conexiones sin autenticar, descarta el 50 % de las nuevas; con 10, todas. |

> **¿Por qué no fail2ban?** Por Tor **todas** las conexiones llegan desde
> `127.0.0.1`. Banear por IP bloquearía a todo el mundo (y a ti). Lo que
> protege es: solo clave, límites por conexión, y `HiddenServiceMaxStreams`
> en el lado de Tor.

### Criptografía moderna
- `KexAlgorithms`: `sntrup761x25519` (híbrido **post-cuántico**) y
  `curve25519`. Fuera Diffie-Hellman clásico.
- `Ciphers`: `chacha20-poly1305`, `aes-gcm`. Fuera CBC (ataques conocidos).
- `MACs`: solo `-etm` (*encrypt-then-MAC*, la construcción segura). En la
  práctica no se usa nunca: los tres cifrados permitidos son **AEAD** (cifran y
  autentican a la vez), así que el MAC es "implícito" (`ssh -v` muestra
  `MAC: <implicit>`). Por eso `ssh -m hmac-sha1` **conecta igualmente**: no se
  acepta un MAC débil, se negocia un cifrado AEAD que no lo necesita. Si el
  tester lo prueba, esta es la explicación.
- `HostKeyAlgorithms` y `PubkeyAcceptedAlgorithms`: solo `ssh-ed25519`. Fuera
  RSA/SHA-1 y DSA.

### Sin túneles ni sftp
`DisableForwarding yes` lo cubre todo de una vez: desactiva X11, agente, TCP,
StreamLocal y túnel `tun`, y anula cualquier otra opción de reenvío. El
servidor **no puede usarse como proxy** para llegar a otras cosas del contenedor
o de la red Tor. Tampoco se habilita el subsistema **sftp**: solo acceso a
shell, menos superficie.

### Sesión e información
- `ClientAliveInterval 300` + `ClientAliveCountMax 2`: sesión inactiva → se
  cierra a los 10 minutos.
- `PermitUserEnvironment no`, `PermitUserRC no`: el usuario no puede alterar el
  entorno de sshd.
- `DebianBanner no`: la cadena de identificación no dice la versión de Debian.
- `Banner`: aviso legal antes de autenticar.
- `LogLevel VERBOSE`: registra la **huella de la clave** usada en cada login
  (`docker logs ft_onion | grep Accepted`).

## 6. `Dockerfile` (servicio)

1. `debian:bookworm-slim`: base pequeña y estable.
2. Instala `nginx`, `tor`, `openssh-server` e `iproute2` (para `ss`, para
   demostrar qué escucha). `--no-install-recommends` y borrar las listas de
   apt: imagen más pequeña.
3. Crea el usuario `onion` con contraseña `*`.
4. Borra el sitio por defecto de Nginx y las claves de host del paquete.
5. Copia los 4 archivos del enunciado y el entrypoint.
6. **Sin `EXPOSE`.**

## 7. `entrypoint.sh` (servicio)

1. **Carpetas y permisos**: `tor/` del usuario `debian-tor` con 700 (Tor se
   niega a arrancar si no).
2. **Clave de host SSH**: si no existe en el volumen, la crea.
3. **Claves del tester**: crea un par ed25519 en `/shared` si no existe y
   copia la pública a `/home/onion/.ssh/authorized_keys` (700/600, del usuario
   `onion`, por `StrictModes`).
4. **Comprueba la configuración** (`nginx -t`, `sshd -t`): si hay un error,
   el contenedor no arranca.
5. **Arranca los tres servicios** en segundo plano y guarda sus PID.
6. **Publica la dirección**: espera a que Tor cree `hostname`, la copia a
   `/shared` y la muestra en los logs.
7. `wait -n $NGINX_PID $SSHD_PID $TOR_PID`: si **cualquiera** de los tres
   muere, el contenedor termina (y `restart: unless-stopped` lo reinicia). Se
   pasan los PID para no terminar cuando acaba el proceso que publica la
   dirección.
8. `trap stop TERM INT`: `docker stop` envía `SIGTERM` al proceso 1 del
   contenedor, que es este script. El kernel **no** entrega a un proceso 1 las
   señales que no tienen manejador, así que sin el `trap` bash la ignoraría,
   Docker esperaría 10 s y mataría todo con `SIGKILL`. Con el `trap` se paran
   Nginx, sshd y Tor ordenadamente y el contenedor termina al momento. Por lo
   mismo, `tester/server.py` instala un manejador de `SIGTERM`.

## 8. `docker-compose.yml` y `Makefile`

- `onion`: sin `ports:`. Volúmenes `onion_data` y `shared`. Red `onion_net`.
- `tester`: red `tester_net`, `shared` en **solo lectura**, puertos 8080/8081/9050
  publicados **solo en `127.0.0.1`** (no accesibles desde otra máquina).
- `Makefile`: atajos (`up`, `down`, `logs`, `onion`, `ssh`, `status`, `re`,
  `clean`). `make clean` borra también los volúmenes → **nueva dirección**.

## 9. El tester (`tester/`)

| Pieza | Qué hace |
|---|---|
| `torrc` | Tor como **cliente**: `SocksPort 0.0.0.0:9050` con `SocksPolicy` (solo redes privadas). Lo contrario que el del servicio. |
| `entrypoint.sh` | Arranca Tor; cuando hay dirección, lanza la **pasarela** (`socat` en 8081 → SOCKS4A → `.onion:80`); luego el servidor del manual. |
| `ssh_config` | Para `*.onion`: `ProxyCommand nc -X 5 -x 127.0.0.1:9050 %h %p` (ssh no habla SOCKS; netcat abre la conexión por Tor), puerto 4242, usuario `onion`, clave del tester. |
| `bin/onion`, `onion-curl`, `onion-status`, `onion-ssh` | Atajos que imprimen el comando real que ejecutan (`set -x`). `onion-status` pide varias rutas por Tor e imprime `código ruta` por cada una (con `--path-as-is`, para que `/../` llegue tal cual a Nginx). |
| `server.py` | Sirve el manual y ejecuta las comprobaciones. **Los comandos son fijos**: el navegador solo elige cuál por su nombre; no puede mandar comandos (sin inyección). Cada comprobación se corta a los **30 s** matando todo su grupo de procesos (también el `nc` del `ProxyCommand`), así un servicio parado da FAIL enseguida. Un hilo en segundo plano pide la página por Tor hasta que responde y vuelve a empezar cada vez que el servicio se reinicia: así el manual solo marca *reachable through Tor* cuando de verdad se llega. |
| `manual/` | La página del manual. El comando de **Watch** (`docker logs -f --tail 0 ft_onion`) es el mismo para todas las pruebas: se abre una vez y cada prueba solo dice qué línea buscar. Cada prueba tiene **Run** (botón o el mismo comando para la terminal) y **Expect**; algunas añaden **Break it**, un cambio que la pone en rojo. Los Break se hacen **dentro del contenedor en marcha** (`sed` + `nginx -s reload`, o `sshd -t` + `kill -HUP` a sshd guardando `sshd_config.orig`): efecto inmediato, sin tocar el repositorio ni esperar a que Tor vuelva a publicar el servicio. `make re` lo deshace todo, porque arranca de nuevo desde la imagen. |

**SOCKS4A vs SOCKS5h**: las dos variantes mandan **el nombre** al proxy en
lugar de resolverlo en local. Es imprescindible para `.onion`.

---

## Cómo se ha comprobado (todo por la red Tor real)

- HTTP 200 a través de Tor, `Server: nginx` sin versión. `/etc/passwd` → 404,
  `/../../etc/passwd` → 400, `/.git/config` → 403; `POST /nope` → 405.
- Que las pruebas se pueden romper: sin la regla del método, `POST /` sigue
  dando 405 (módulo estático) pero `POST /nope` da 404; con `root /`,
  `/etc/passwd` da 200. Cada *Break it* del manual da KO y su *Restore* vuelve
  a OK, y el contenedor queda idéntico al repositorio.
- Sin Tor no se llega (redes separadas). Y aunque se estuviera en la misma red:
  un contenedor puesto a propósito en la red de `ft_onion` recibe *connection
  refused* en los puertos 80 y 4242, porque solo escuchan en `127.0.0.1`.
- Túneles: `ssh -L` abre en el cliente, pero al usarlo el servidor responde
  `administratively prohibited`.
- `docker stop` para el contenedor al momento (sin esperar los 10 s).
- SSH con clave: OK. Contraseña, root, túneles, cifrado CBC y DH antiguo:
  **rechazados**.
- `docker port ft_onion` vacío, `PortBindings` = `map[]`, `ss` solo muestra
  `127.0.0.1:80` y `127.0.0.1:4242` (+ `127.0.0.11`, el DNS interno de Docker).
- La dirección `.onion` se mantiene tras reconstruir.
- Firefox normal abre la dirección `.onion` real a través del proxy del
  tester; Chrome y Edge la bloquean.

## Preguntas clave

| Pregunta | Respuesta corta |
|---|---|
| ¿Qué es un servicio oculto? | Un servidor solo accesible dentro de Tor; ni él conoce al visitante ni el visitante su ubicación. |
| ¿Por qué no hay que abrir puertos? | Tor solo hace conexiones salientes; los visitantes llegan por esos circuitos. |
| ¿Cómo llega la petición? | Visitante → 2 relays → punto de encuentro ← 3 relays ← servicio (6 relays; el circuito del servicio tiene un salto más). Tor reenvía al `127.0.0.1:80` de Nginx. |
| ¿De dónde sale la dirección? | Es la clave pública ed25519 del servicio (+ checksum + versión) en base32. |
| ¿Se puede suplantar? | No sin la clave privada (`hs_ed25519_secret_key`). |
| ¿Es seguro usar HTTP sin S? | Sí: Tor ya cifra de extremo a extremo y la dirección autentica al servidor. |
| ¿Por qué Nginx en 127.0.0.1? | Para que solo Tor pueda hablarle: no es accesible ni desde la red de Docker. |
| ¿Qué IPs ve Nginx? | Solo `127.0.0.1`: no conoce a los visitantes. |
| ¿Por qué la contraseña es `*` y no `!`? | `!` bloquea la cuenta (sshd rechazaría la clave); `*` solo significa "no hay contraseña". |
| ¿Por qué no fail2ban? | Todo llega desde `127.0.0.1`: banearía a todos. |
| ¿Qué es `sntrup761x25519`? | Intercambio de claves híbrido: clásico (curve25519) + post-cuántico. |
| ¿El tester no abre puertos? | Los del tester (8080, 8081, 9050) son de la herramienta de evaluación, no del servicio, y solo en `127.0.0.1`. El servicio no publica ninguno. |
| ¿Por qué `ssh -m hmac-sha1` conecta? | Los cifrados permitidos son AEAD: el MAC no se usa (`MAC: <implicit>`). |
| ¿Por qué dos contenedores? | Uno es el proyecto; el otro sustituye a Tor Browser para evaluar sin instalar nada. |
| ¿Por qué redes separadas? | Para demostrar que el único camino entre ellos es Tor. |
| ¿Por qué tras reiniciar tarda en responder? | La dirección es la misma, pero los puntos de introducción son nuevos. Hasta que Tor publica el descriptor nuevo, la red solo conoce el viejo, que apunta a puntos que ya no existen. |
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
