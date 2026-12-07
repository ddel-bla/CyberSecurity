COMPOSE = docker compose

.PHONY: all up down logs onion ssh status re clean

all: up

up:            ## build and start both containers
	$(COMPOSE) up -d --build
	@echo "Manual: http://localhost:8080  (the .onion address appears there in about a minute)"

down:          ## stop both containers (the .onion address is kept)
	$(COMPOSE) down

logs:          ## follow the logs of both containers
	$(COMPOSE) logs -f

onion:         ## print the .onion address
	@docker exec ft_onion_tester onion

ssh:           ## open an SSH session on the hidden service, through Tor
	docker exec -it ft_onion_tester onion-ssh

status:        ## containers, published ports and listening sockets
	$(COMPOSE) ps
	@echo "--- published ports of ft_onion (must be empty):"
	@docker port ft_onion || true
	@echo "--- sockets listening inside ft_onion (only 127.0.0.1):"
	@docker exec ft_onion ss -tln

re: down up    ## restart everything

clean:         ## remove containers, images and volumes (new .onion address and keys)
	$(COMPOSE) down -v --rmi local
