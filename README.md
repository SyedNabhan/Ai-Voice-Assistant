# K.I.R.A. — A local-first Python voice assistant

<p align="center"><b>Knowledge Interface & Responsive Assistant</b><br>A Windows desktop assistant with local conversation, offline speech input and output, web search, and private persistent memory.</p>

<p align="center"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"> <img alt="Local first" src="https://img.shields.io/badge/AI-local--first-00a6a6"> <img alt="License" src="https://img.shields.io/badge/License-MIT-8b5cf6"></p>

## Highlights

- **Desktop dashboard:** dark, responsive Tkinter interface with chat, microphone controls, status, and memory access.
- **Offline speech recognition:** Vosk with a local English model; no speech API account required.
- **Natural offline speech:** Piper neural voice runs locally. A Windows SAPI fallback is available.
- **Local conversational AI:** Qwen 3 4B through Ollama answers open-ended questions locally. No cloud API key is needed.
- **Web search:** launches DuckDuckGo in your browser; searches require an internet connection.
- **Persistent memory:** appends conversations to `data/history.md` and supplies recent history as context. This is retrieval/context, not model training. Clear it in the app or delete the file.
- **Simple offline commands:** time, help, open common sites, and search the web.

## Quick start (Windows)

1. Install Python 3.10 or newer and [Ollama for Windows](https://ollama.com/download/windows).
2. Open PowerShell in this folder and run:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   Copy-Item .env.example .env
   .\scripts\setup-local.ps1
   python main.py
   ```

The setup script installs the speech packages, downloads the small Vosk speech model and Piper voice, starts Ollama, downloads the Qwen 3 4B chat model, and fills in local `.env` settings. These model downloads happen once; voice recognition, speech, and chat then run locally. The Qwen model download is about 2.5 GB.

## Voice setup details

The setup script above handles Vosk and Piper automatically. To install them manually:

```powershell
python -m pip install -r requirements-voice.txt
```

Download the Vosk model from [Vosk Models](https://alphacephei.com/vosk/models), extract it, and set its path in `.env`. Piper voices can be downloaded from the [official Piper guide](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/CLI.md).

```dotenv
KIRA_VOSK_MODEL=C:/models/vosk-model-small-en-us-0.15
```

Restart KIRA and select **LISTEN**. Speak, then select **STOP LISTENING** to submit the transcription. Microphone audio stays on your computer.

## Local conversational AI

Install [Ollama](https://ollama.com), download `qwen3:4b-instruct`, then add this to `.env`:

```dotenv
KIRA_OLLAMA_MODEL=qwen3:4b-instruct
OLLAMA_HOST=http://127.0.0.1:11434
```

The model needs about 2.5 GB on disk. Response speed depends on your hardware.

## API keys

**None are required.** Ollama, Piper, and Vosk run locally. DuckDuckGo search opens in a browser. No secret key is included or needed.

## Privacy and memory

All conversation history is stored in the ignored local file `data/history.md`. KIRA reads a bounded recent portion as context for Ollama, so it can refer to details in recent conversations. It does not train or fine-tune itself. Use **CLEAR MEMORY** to delete the log. Do not share this file when publishing the project.

## Run the scenario checks

```powershell
python -m unittest discover -s tests -v
```

The suite exercises commands, memory persistence and clearing, Ollama success/failure paths, search/open behavior, and simulated speech input/output. On Windows, real microphone input additionally needs microphone permission, an audio device, and the downloaded Vosk model. Press **LISTEN**, speak, then press **STOP LISTENING**; KIRA transcribes and submits the recognized text. Replies are spoken using the Piper voice.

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

Built with Python, Tkinter, Vosk, Piper, sounddevice, and Ollama. This modernization replaces the 2023 prototype's brittle absolute paths, browser scraping, expired model calls, and hard-coded credentials.

