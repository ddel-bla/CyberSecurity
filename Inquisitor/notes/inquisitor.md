# inquisitor: cómo funciona, y qué responder en la defensa

Programa: [`inquisitor`](../inquisitor). Hace **ARP poisoning** entre dos
máquinas de la red local, se pone en medio (full duplex) y enseña en tiempo
real los **nombres de los ficheros que se intercambian por FTP**. Con Ctrl+C
restaura las tablas ARP.

Solo biblioteca estándar de Python: **sockets `AF_PACKET` en crudo**, sin scapy
ni libpcap.

---

## 0. La idea en una frase

Una máquina de la LAN puede **mentir con ARP** y hacerse pasar por otra (por el
router, por ejemplo). Si convence a la víctima de que "el router soy yo" y al
router de que "la víctima soy yo", todo el tráfico entre ambos pasa por ella:
lo ve, lo puede modificar o bloquear. Es un *man in the middle* de nivel 2.

## 1. Qué es ARP y por qué se puede envenenar

- IP es de nivel 3 (lógico); Ethernet es de nivel 2 (físico, direcciones MAC).
  Para enviar un paquete IP a una máquina de **tu misma red**, necesitas su MAC.
- **ARP** (Address Resolution Protocol) la averigua: "¿quién tiene 10.42.0.10?"
  (broadcast), y el dueño responde "soy yo, mi MAC es ...". La respuesta se
  guarda en la **caché ARP** (`ip neigh`).
- El fallo de diseño: ARP **no tiene autenticación**. Cualquiera puede mandar
  una respuesta no solicitada ("10.42.0.10 está en MI MAC") y el que la recibe
  **actualiza su caché** si ya tenía una entrada para esa IP. Eso es el
  envenenamiento.

> Detalle de Linux que salió en las pruebas: una respuesta ARP no solicitada
> **actualiza** una entrada que ya existe, pero por defecto **no crea** una
> nueva (`arp_accept=0`). Por eso las pruebas hacen primero un `ping` entre
> víctima y servidor: así existe la entrada que el veneno sobrescribe.

## 2. Requisitos del enunciado y cómo se cumplen

| Requisito | Cómo |
|---|---|
| Linux | Sockets `AF_PACKET`, `/proc/sys`, ioctl: todo Linux. |
| 4 parámetros `IP-src MAC-src IP-target MAC-target` | `argparse`. |
| Solo IPv4 | `inet_pton(AF_INET, ...)`: rechaza IPv6 (`::1`) y basura. |
| No parar nunca, manejar errores | Validación de todo al arrancar; el bucle captura `OSError` y los paquetes mal formados sin morir. |
| Full duplex | Se envenena a los dos a la vez (ver 3). |
| Restaurar al parar (Ctrl+C) | `SIGINT`/`SIGTERM` → se reponen las MAC reales. |
| Ver ficheros FTP en tiempo real | Se lee el canal de control (puerto 21) y se sacan los nombres. |
| Prueba con FTP | `make test` monta servidor + cliente + atacante y hace una sesión FTP real. |

Hace falta **root** (sockets en crudo): si no, error y salida 1.

## 3. El envenenamiento (full duplex)

Se construye a mano la trama Ethernet + el mensaje ARP (`struct`):

- **A la víctima (target):** respuesta ARP "IP-src está en MI MAC". Su caché
  pasa a mandar al servidor... a través de mí.
- **Al servidor (source):** respuesta ARP "IP-target está en MI MAC". Su caché
  pasa a mandar a la víctima... a través de mí.

Las dos direcciones envenenadas → **full duplex**. Se reenvían cada 2 s porque
el tráfico legítimo (o el propio ARP) las iría corrigiendo.

### MITM transparente, no denegación de servicio
Si me pongo en medio pero no reenvío, las dos máquinas se quedan sin
conexión (un DoS). Para que **sigan funcionando** (y poder espiar sin que se
note), el programa:
- pone `net.ipv4.ip_forward=1`: el kernel reenvía los paquetes que no son para
  mí hacia su destino real;
- pone `send_redirects=0`: si no, el kernel mandaría un *ICMP redirect*
  diciéndole a la víctima "habla directamente con el router", deshaciendo el
  ataque.

Ambos se **restauran** a su valor anterior al salir.

## 4. El sniffing de FTP

FTP tiene dos canales: el de **control** (puerto 21, texto plano: `USER`,
`PASS`, `RETR fichero`, `STOR fichero`...) y el de **datos** (el contenido). Los
**nombres** viajan en el de control, en claro. Por eso FTP es el ejemplo: se ve
todo sin descifrar nada.

- Un segundo socket `AF_PACKET` (`ETH_P_ALL`) captura todas las tramas.
- Se parsea a mano: Ethernet → IPv4 (se salta el IHL) → TCP (se salta el *data
  offset*) → payload. Solo se mira el tráfico **entre las dos víctimas** y con
  puerto 21.
- El payload se reensambla **por líneas** (`\r\n`) con un buffer por conexión,
  por si un comando llega partido en dos paquetes.
- De cada comando del cliente se saca el nombre: `RETR`→descarga,
  `STOR`→subida, `DELE`, `RNFR`/`RNTO`, `MKD`, `CWD`, `LIST`...
- **Bonus `-v`**: imprime *todas* las líneas, peticiones (`-->`) y respuestas
  (`<--`), incluido el login (`USER`/`PASS`).

### Por qué cada paquete se veía dos veces
Al reenviar, el atacante ve cada trama **dos veces**: cuando entra (destinada a
su MAC) y cuando la vuelve a sacar ya reenviada. `AF_PACKET` entrega las dos.
Se descartan las salientes (`PACKET_OUTGOING`) y así cada línea se cuenta una
vez. (Fue un bug real: salía todo duplicado.)

## 5. La interfaz y las direcciones

- La interfaz se autodetecta (`SIOCGIFFLAGS`: la primera que esté `UP`, no sea
  `lo` y tenga IPv4). Se puede forzar con `-i`.
- La MAC propia se lee con el ioctl `SIOCGIFHWADDR`. Si una de las MAC que te
  pasan es la tuya, avisa (te estarías envenenando a ti mismo).

## 6. El entorno de pruebas (3 contenedores)

El ARP solo funciona dentro del **mismo segmento Ethernet**, así que los tres
contenedores comparten una red bridge:

- `server` (10.42.0.10): vsftpd con un usuario, un fichero para descargar
  (`pub/report.txt`) y una carpeta para subir (`upload/`).
- `victim` (10.42.0.20): cliente FTP (`tools/ftp_session.py` con `ftplib`).
- `attacker` (10.42.0.30): corre `inquisitor`. Es el único con `NET_RAW`
  (sockets crudos) y `NET_ADMIN` (`ip_forward`).

Las MAC se fijan en el compose para que los ejemplos sean reproducibles.

> **vsftpd**: rechazaba el login con `530` porque la shell del usuario
> (`nologin`) no estaba en `/etc/shells` (lo exige su PAM). El entrypoint la
> añade. Y `seccomp_sandbox=NO`, que vsftpd suele necesitar en contenedor.

## 7. Pruebas (`make test`)

`tools/test.sh` se ejecuta en el **host** y dirige los tres contenedores con
`docker exec` (el ataque abarca los tres, no cabe en uno solo). Comprueba:

- Errores: IPv4 mala, IPv6, MAC mala, IP origen = destino, faltan argumentos,
  no root, `-V`.
- Envenenamiento: la caché de la víctima pasa a tener la MAC del atacante para
  la IP del servidor, **y** la del servidor para la IP de la víctima (duplex).
  `ip_forward` activo durante el ataque.
- Sniffing: una sesión FTP real (descarga `report.txt`, sube `loot.txt`) y el
  log del atacante muestra ambos nombres. La víctima sigue llegando al servidor
  (MITM transparente).
- Restauración: al parar, lo registra, la caché de la víctima vuelve a la MAC
  real del servidor, e `ip_forward` vuelve a su valor anterior.
- Bonus `-v`: el log muestra `USER`, `PASS` y una respuesta del servidor.

## 8. Preguntas que te pueden hacer

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué funciona ARP poisoning? | ARP no autentica: cualquiera puede responder y te actualiza la caché. |
| ¿Qué es "full duplex" aquí? | Envenenar a los dos extremos, no solo a uno, para ver las dos direcciones. |
| ¿Por qué `ip_forward`? | Para reenviar el tráfico y que las víctimas no se queden sin red (MITM, no DoS). |
| ¿Por qué se ve el FTP en claro? | El canal de control (puerto 21) es texto plano; los nombres viajan sin cifrar. |
| ¿Cómo lo evitarías? | ARP estático, *Dynamic ARP Inspection* en el switch, y cifrado (FTPS/SFTP) para que, aun en medio, no se vea nada. |
| ¿Por qué no scapy? | No hace falta: con `AF_PACKET` y `struct` se construye y se lee la trama a mano. |
| ¿Y si la MAC que me pasan es la mía? | Avisa: te estarías envenenando a ti mismo. |
| ¿Restaura de verdad? | Sí: manda varias respuestas con las MAC reales a los dos extremos al salir. |

---

## Para qué sirve en el mundo real

**Caso de uso.** Un ataque **man-in-the-middle (MITM)** en una red local: te
colocas entre dos máquinas y todo su tráfico pasa por ti. Demuestra por qué los
protocolos **sin cifrar** (FTP, HTTP, Telnet) son peligrosos en una LAN: aquí se
ven en claro los nombres de ficheros y las credenciales de FTP.

**Quién la usa.** *Pentesters* en pruebas internas y *red team*; y, en el
reverso, el *blue team* que debe detectarlo y prevenirlo.

**Dónde SÍ y dónde NO.** Sí: en una red de laboratorio o en un *pentest* con
autorización por escrito. No: en cualquier red ajena (WiFi pública, la oficina)
— interceptar tráfico sin permiso es ilegal.

**Contramedida.** Cifrar todo (SFTP/FTPS, HTTPS, SSH), *Dynamic ARP Inspection*
en los switches, 802.1X y detección de cambios anómalos en las tablas ARP.

**Por qué importa aprenderlo.** Ves de primera mano por qué "cifra todo" no es
un eslogan, y cómo se detecta y se frena un MITM en una red real.
