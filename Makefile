IMAGE := aws-emulator-lab
CONTAINER := aws-emulator-lab
PORT := 9297

.PHONY: build up down logs test clean publish

build:
	podman build -t $(IMAGE) .

up:
	mkdir -p ~/.aws/emulator
	podman run -d \
		--name $(CONTAINER) \
		--userns=keep-id \
		--memory=2g \
		--memory-swap=2g \
		-p 127.0.0.1:$(PORT):$(PORT) \
		-e HOME="$(HOME)" \
		-v "$(HOME)/.aws/emulator:$(HOME)/.aws/emulator:Z" \
		$(IMAGE) -p $(PORT)

down:
	podman stop $(CONTAINER) || true
	podman rm $(CONTAINER) || true

logs:
	podman logs -f $(CONTAINER)

test:
	pytest -v

clean: down
	podman rmi $(IMAGE) || true

publish:
	gh repo create aws-emulator-lab --public --source=. --remote=origin --push
