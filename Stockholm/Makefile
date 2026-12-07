NAME = stockholm
EXEC = docker exec $(NAME)

.PHONY: all up shell infection test show down re clean

all: up

up:          ## build the image and start the container
	docker compose up -d --build
	@echo "Ready. 'make shell' opens a shell where stockholm can be run."

shell:       ## shell inside the container, in the HOME of the user
	docker exec -it $(NAME) bash

infection:   ## (re)create the sample files in ~/infection
	$(EXEC) /opt/stockholm/make_infection.sh

show:        ## list ~/infection
	$(EXEC) find infection -printf '%M %8s  %p\n'

test:        ## run the automatic checks (they recreate ~/infection)
	$(EXEC) /opt/stockholm/test.sh

down:        ## stop the container
	docker compose down

re: down up

clean:       ## remove the container and the image
	docker compose down --rmi local
