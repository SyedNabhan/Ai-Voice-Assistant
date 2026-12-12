# K.I.R.A. — A local-first Python voice assistant

<p align="center"><b>Knowledge Interface & Responsive Assistant</b><br>A private Windows desktop assistant with local AI, high quality offline speech, web search, and persistent conversation memory.</p>

<p align="center"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"> <img alt="Local first" src="https://img.shields.io/badge/AI-local--first-00a6a6"> <img alt="License" src="https://img.shields.io/badge/License-MIT-8b5cf6"></p>

## Highlights

- **Desktop dashboard:** dark, responsive Tkinter interface with chat, microphone controls, status, and memory access.
- **Offline speech recognition:** Faster Whisper small English transcribes push-to-talk audio on your computer.
- **Natural offline voice:** Kokoro neural TTS provides multiple realistic voices locally; Piper and Windows speech remain fallbacks.
- **Local conversational AI:** Qwen3.5 9B at Q4_K_M (4-bit quantized) runs through the bundled llama.cpp Vulkan server. No cloud account or Ollama install is needed.
- **Web search:** launches DuckDuckGo in your browser; searches require an internet connection.
- **Persistent memory:** appends conversations to `data/history.md` and supplies recent history as context. This is retrieval/context, not model training. Clear it in the app or delete the file.
- **Simple offline commands:** time, help, open common sites, and search the web.

## Quick start (Windows)

1. Install Python 3.10 or newer.
2. Open PowerShell in this folder and run:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   Copy-Item .env.example .env
   .\scripts\setup-local.ps1
   python main.py
   ```

The setup script installs local speech packages and downloads the llama.cpp runtime, Qwen3.5 9B Q4_K_M model, Faster Whisper small English model, and Kokoro voice. It writes local paths to `.env`. Downloads happen once; chat, voice recognition, and speech then run offline. The Qwen model is about 5.7 GB; keep at least 8 GB available for downloads and runtime files.

## Voice setup details

The setup script above installs and downloads the local voice engines. To install the Python packages manually:

```powershell
python -m pip install -r requirements-voice.txt
```

Press **LISTEN**, speak, and press **STOP LISTENING** to transcribe and submit. Whisper uses English speech recognition; audio is recorded locally and never uploaded.

## Local language model and GPU memory

KIRA uses Qwen3.5 9B Q4_K_M from the [Unsloth GGUF release](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) with the official [llama.cpp runtime](https://github.com/ggml-org/llama.cpp). The quantized weights are approximately 5.7 GB. On a PC with 8 GB VRAM, KIRA uses the Vulkan GPU backend and a 4,096-token context to leave room for runtime memory. If full GPU offload does not fit, KIRA retries with fewer GPU layers and then CPU-only inference. CPU fallback works, but is slower.

The GGUF model, runtime, Whisper model, and Kokoro voice are stored under `.models/`. They are ignored by Git because the model weights are several gigabytes. Do not commit or upload `.models/`.

## API keys

**None are required.** Chat, speech recognition, and speech output run locally. DuckDuckGo search opens in a browser and needs internet access.

## Privacy and memory

All conversation history is stored in the ignored local file `data/history.md`. KIRA supplies a bounded recent portion to its local Qwen model as context, so it can refer to facts from prior messages. It does not train or fine-tune itself. Use **CLEAR MEMORY** to delete the log. Do not share this file when publishing the project.

## Run the scenario checks

```powershell
python -m unittest discover -s tests -v
```

The suite exercises commands, memory persistence and clearing, local model success/failure paths, search/open behavior, and simulated speech input/output. Real microphone use needs Windows microphone permission, an audio device, and the downloaded Whisper model.

## Project structure

```text
kira/assistant.py     Assistant, command handling, memory, local voice adapters
kira/gui.py           Desktop user interface
main.py               Application entry point
requirements.txt      Core dependencies
requirements-voice.txt Optional offline microphone dependencies
data/history.md       Local-only conversation memory (created on first run)
```

## Credits

Built with Python, Tkinter, llama.cpp, Qwen, Faster Whisper, Kokoro, and sounddevice. This modernization replaces the 2023 prototype's brittle absolute paths, browser scraping, expired model calls, and hard-coded credentials.

