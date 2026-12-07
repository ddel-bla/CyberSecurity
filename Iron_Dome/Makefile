NAME = irondome
EXEC = docker exec $(NAME)

.PHONY: all up shell start stop status log test data down re clean

all: up

up:          ## build the image and start the container
	docker compose up -d --build
	@echo "Ready. 'make start' runs the daemon, 'make log' follows the alerts."

shell:       ## root shell inside the container
	docker exec -it $(NAME) bash

start:       ## start the daemon on /home (the default path)
	$(EXEC) irondome

stop:        ## stop the daemon
	$(EXEC) irondome --stop

status:      ## daemon process, memory and limits
	@$(EXEC) sh -c 'p=$$(cat /run/irondome.pid 2>/dev/null) && ps -o pid,ppid,stat,rss,vsz,args -p $$p && grep -E "VmPeak|VmHWM" /proc/$$p/status && grep "address space" /proc/$$p/limits || echo "not running"'

log:         ## follow the alerts
	docker exec -it $(NAME) tail -n 30 -f /var/log/irondome/irondome.log

data:        ## recreate the sample files in /home/user/documents
	$(EXEC) /opt/irondome/make_data.sh

test:        ## run the test suite (about 2 minutes)
	$(EXEC) /opt/irondome/test.sh

down:        ## stop the container
	docker compose down

re: down up

clean:       ## remove the container, the image and the /data volume
	docker compose down -v --rmi local
