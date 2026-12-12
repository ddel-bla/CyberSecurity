NAME = inquisitor

.PHONY: all up attack victim server-log shell test down re clean

all: up

up:          ## build the images and start server, victim and attacker
	docker compose up -d --build
	@echo "Ready. 'make test' runs the suite, 'make attack' starts the attack."

attack:      ## run inquisitor on the attacker against victim <-> server
	@# Linux only updates ARP entries that already exist (arp_accept=0): one
	@# ping creates them on both sides, so the poison has something to overwrite
	@docker exec inquisitor_victim ping -c1 -W2 10.42.0.10 >/dev/null
	@SMAC=$$(docker exec inquisitor_server cat /sys/class/net/eth0/address); \
	 VMAC=$$(docker exec inquisitor_victim cat /sys/class/net/eth0/address); \
	 echo "inquisitor 10.42.0.10 $$SMAC 10.42.0.20 $$VMAC"; \
	 docker exec -it inquisitor_attacker inquisitor 10.42.0.10 $$SMAC 10.42.0.20 $$VMAC

victim:      ## run one sample FTP session from the victim (download + upload)
	docker exec -it inquisitor_victim python3 /opt/inquisitor/ftp_session.py 10.42.0.10

server-log:  ## follow the FTP server log
	docker logs -f inquisitor_server

shell:       ## root shell in the attacker container
	docker exec -it inquisitor_attacker bash

test:        ## run the test suite (drives the three containers)
	@bash tools/test.sh

down:        ## stop the containers
	docker compose down

re: down up

clean:       ## remove the containers, the images and the network
	docker compose down --rmi local
