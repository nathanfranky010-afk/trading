.PHONY: desk desk-check telegram-test

telegram-test:
	python -m app.workers.telegram --test

desk:
	cd desk && npm ci && npm run build

desk-check:
	cd desk && npm ci && npm test && npx tsc --noEmit && npm run svelte-check && npm run build
