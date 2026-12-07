NAME = reverse_me

up:
	docker compose up -d --build
	@echo "Manual: http://localhost:8000"

down:
	docker compose down

re: down up

logs:
	docker compose logs -f

shell:
	docker compose exec rev bash

patch:
	docker compose exec rev sh /rev/bonus/patch.sh /rev/binary /rev/bonus/patched

clean:
	docker compose down --rmi local

.PHONY: up down re logs shell patch clean
