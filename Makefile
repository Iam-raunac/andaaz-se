# Andaaz Se - common commands (macOS / Linux / WSL)
PY ?= python3
STACK ?= AndaazSe

.PHONY: install test build build-lambdas build-web deploy destroy dev check clean

install:            ## one-time: python deps (in .venv) + frontend deps
	$(PY) -m venv .venv
	. .venv/bin/activate && pip install -U pip && pip install -r infra/requirements.txt -r backend/requirements/dev.txt
	cd frontend && npm install

check:              ## is Bedrock / Transcribe / Polly reachable?
	. .venv/bin/activate && python scripts/check_aws.py

test:               ## backend unit tests (no AWS needed)
	. .venv/bin/activate && cd backend && python -m pytest -q

build-lambdas:
	. .venv/bin/activate && PYTHON=python ./scripts/build_lambdas.sh

build-web:
	cd frontend && npm run build

build: build-lambdas build-web

deploy: build       ## build everything and deploy the CDK stack
	. .venv/bin/activate && cd infra && cdk deploy $(STACK) --require-approval never --outputs-file ../cdk-outputs.json

dev:                ## run the frontend locally against the deployed backend
	@test -f frontend/public/config.json || (echo "Pehle: curl -s \$$(jq -r '.$(STACK).SiteUrl' cdk-outputs.json)/config.json > frontend/public/config.json" && exit 1)
	cd frontend && npm run dev

destroy:            ## delete everything from AWS (buckets are emptied automatically)
	. .venv/bin/activate && cd infra && cdk destroy $(STACK)

clean:
	rm -rf infra/.build infra/cdk.out frontend/dist
