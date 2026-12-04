IMAGE ?= yubi-challenge:local

.PHONY: build run test bench
build:
	docker build -t $(IMAGE) .
run: build
	docker run --rm $(IMAGE)
test: build
	docker run --rm --entrypoint python $(IMAGE) -m unittest discover -s /app/tests -v
bench: build
	docker run --rm --entrypoint python $(IMAGE) /app/bench.py --calls 1000 --batch 1
