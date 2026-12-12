# K.I.R.A. — A local-first Python voice assistant

<p align="center"><b>Knowledge Interface & Responsive Assistant</b><br>Modernized Windows desktop assistant with a polished GUI, offline voice pipeline, optional local LLM, web search, and private persistent memory.</p>

<p align="center"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"> <img alt="Local first" src="https://img.shields.io/badge/AI-local--first-00a6a6"> <img alt="License" src="https://img.shields.io/badge/License-MIT-8b5cf6"></p>

## Highlights

- **Desktop dashboard:** dark, responsive Tkinter interface with chat, microphone controls, status, and memory access.
- **Offline speech recognition:** Vosk with a local model; no speech API account required.
- **Spoken responses:** Windows system voice through SAPI/pyttsx3, with no API key. Voice quality depends on installed Windows voices.
- **Optional local AI:** Ollama can provide open-ended chat on your own computer. No cloud API key is needed.
- **Web search:** launches DuckDuckGo in your browser; searches require an internet connection.
- **Persistent memory:** appends conversations to `data/history.md` and supplies recent history as context. This is retrieval/context, not model training. Clear it in the app or delete the file.
- **Simple offline commands:** time, help, open common sites, and search the web.

## Quick start (Windows)

1. Install Python 3.10 or newer (the KIRA core uses the Python standard library).
2. Open PowerShell in this folder and run:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   Copy-Item .env.example .env
   python main.py
   ```

The GUI and typed commands work without installing packages. Windows speech output uses the built-in System.Speech voice; if it is unavailable, KIRA shows the answer as text and reports the speech error. You can optionally install `pyttsx3` for voice selection.

## Enable offline voice input

Install the optional audio packages and a Vosk English model:

```powershell
python -m pip install -r requirements-voice.txt
```

Download a small English model from [Vosk Models](https://alphacephei.com/vosk/models), extract it somewhere on your computer, then set its folder in `.env`:

```dotenv
KIRA_VOSK_MODEL=C:/models/vosk-model-small-en-us-0.15
```

Restart KIRA and select **LISTEN**. The microphone audio stays on your computer.

## Enable local conversational AI (optional)

Install [Ollama](https://ollama.com), download a model such as `qwen2.5:3b`, then add this to `.env`:

```dotenv
KIRA_OLLAMA_MODEL=qwen2.5:3b
OLLAMA_HOST=http://localhost:11434
```

Model memory and speed depend on your hardware. Without a configured model, KIRA still handles its built-in commands and tells you how to enable local chat.

## API keys

**None are required by the default project.** Ollama runs locally. Vosk and Windows SAPI run locally. DuckDuckGo search opens in a browser. The core has no third-party Python package requirement and no secret key is included or needed. If you later add a cloud model or hosted speech service, create your own provider key and store it only in your ignored `.env`; never commit it.

## Privacy and memory

All conversation history is stored in the ignored local file `data/history.md`. KIRA reads a bounded recent portion for optional Ollama context. It does not train or fine-tune itself. Use **CLEAR MEMORY** to delete the log. Do not share this file when publishing the project.

## Run the scenario checks

```powershell
python -m unittest discover -s tests -v
```

The suite exercises commands, memory persistence and clearing, Ollama success/failure paths, search/open behavior, and simulated speech input/output. Real microphone recognition also needs an audio device and the downloaded Vosk model.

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

Built with Python, Tkinter, Vosk, pyttsx3, and Ollama (optional). This modernization replaces the 2023 prototype's brittle absolute paths, browser scraping, expired model calls, and hard-coded credentials.
