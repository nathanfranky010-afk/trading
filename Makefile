.PHONY: desk desk-check handoff telegram-test

AS_OF ?=
HANDOFF_DIR ?= exports/btas

handoff:
	@test -n "$(AS_OF)" || { echo "AS_OF is required, for example make handoff AS_OF=9600402"; exit 2; }
	python -m app.workers.handoff --as-of-block $(AS_OF) --output $(HANDOFF_DIR)

telegram-test:
	python -m app.workers.telegram --test

desk:
	cd desk && npm ci && npm run build

desk-check:
	cd desk && npm ci && npm test && npx tsc --noEmit && npm run svelte-check && npm run lint && npm run format:check && npm run build && npm run bundle:check
