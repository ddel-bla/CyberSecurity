NAME = vaccine

.PHONY: all up shell scan-sqlite scan-mysql scan-login test down re clean

all: up

up:          ## build the images and start db, web and scanner
	docker compose up -d --build
	@echo "Ready. Browse the target at http://localhost:8000"
	@echo "'make test' runs the suite; 'make scan-sqlite' tries one scan."

shell:       ## shell in the scanner container
	docker exec -it vaccine_scanner bash

scan-sqlite: ## scan the SQLite GET endpoint
	docker exec vaccine_scanner vaccine "http://web:8000/sqlite/product?id=1"

scan-mysql:  ## scan the MySQL GET endpoint
	docker exec vaccine_scanner vaccine "http://web:8000/mysql/product?id=1"

scan-login:  ## scan the SQLite POST login endpoint
	docker exec vaccine_scanner vaccine -X POST \
		--data "username=admin&password=x" "http://web:8000/sqlite/login"

test:        ## run the test suite
	@bash tools/test.sh

down:        ## stop the containers
	docker compose down

re: down up

clean:       ## remove the containers, images and volumes
	docker compose down -v --rmi local
