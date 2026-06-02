.PHONY: setup whisper model doctor clean

PYTHON := python3
VENV := .venv
WHISPER_DIR := vendor/whisper.cpp
MODEL := ggml-large-v3-turbo.bin
MODELS_DIR := models

setup: $(VENV) whisper model
	@echo "✓ Setup completo. Activa con: source $(VENV)/bin/activate"
	@echo "  Luego corre: weave doctor"

$(VENV):
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -U pip
	$(VENV)/bin/pip install -e .[dev]

whisper: $(WHISPER_DIR)/build/bin/whisper-cli

$(WHISPER_DIR)/build/bin/whisper-cli:
	@if [ ! -d "$(WHISPER_DIR)" ]; then \
		echo "Clonando whisper.cpp..."; \
		git clone --depth 1 https://github.com/ggerganov/whisper.cpp.git $(WHISPER_DIR); \
	fi
	cd $(WHISPER_DIR) && cmake -B build -DGGML_METAL=1 && cmake --build build --config Release -j

model: $(MODELS_DIR)/$(MODEL)

$(MODELS_DIR)/$(MODEL):
	mkdir -p $(MODELS_DIR)
	curl -L -o $(MODELS_DIR)/$(MODEL) \
		https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$(MODEL)

doctor:
	$(VENV)/bin/weave doctor

clean:
	rm -rf $(VENV) $(WHISPER_DIR)/build
	find . -type d -name __pycache__ -exec rm -rf {} +
