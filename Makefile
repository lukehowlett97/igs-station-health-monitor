.PHONY: build-data run-local deploy test

PORT ?= 8088

build-data:
	python3 build_health_data.py
	python3 export_observability_data.py

build:
	npm run build

run-local: build-data
	python3 -m http.server $(PORT) --directory site

deploy: build-data
	@test -n "$$DEPLOY_HOST" || (echo "DEPLOY_HOST is required, for example user@example.com" && exit 1)
	@test -n "$$DEPLOY_PATH" || (echo "DEPLOY_PATH is required, for example /var/www/igs-health.techlett.xyz" && exit 1)
	rsync -az --delete site/ "$$DEPLOY_HOST:$$DEPLOY_PATH/"

test:
	python3 -m unittest discover -s tests
