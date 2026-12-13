NAME = stockholm
EXEC = docker exec $(NAME)

.PHONY: all help up shell demo infection test show down re clean

all: up

help:        ## the make targets, and the commands to use inside the container
	@echo "Evaluation: make  ->  make demo (guided tour)  ->  make shell (try anything)"
	@echo
	@awk -F':.*## ' '/^[a-z]+:.*## /{printf "  make %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo "Inside the container (make shell):"
	@echo "  stockholm -h | -v          help | version"
	@echo "  stockholm -k KEY           encrypt ~/infection (KEY: 16+ characters)"
	@echo "  stockholm                  encrypt with ~/stockholm.key (created if missing)"
	@echo "  stockholm -r KEY           restore the files"
	@echo "  stockholm -s ...           silent: no output (check with: echo \$$?)"
	@echo "  ls -lA infection           see the files"

up:          ## build the image and start the container
	docker compose up -d --build
	@echo "Ready. 'make shell' opens a shell where stockholm can be run."

shell:       ## shell inside the container, in the HOME of the user
	docker exec -it $(NAME) bash

demo: up    ## guided tour: each requirement of the subject, step by step
	docker exec -it $(NAME) /opt/stockholm/demo.sh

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
