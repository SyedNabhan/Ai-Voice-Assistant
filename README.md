# K.I.R.A. — A local-first Python voice assistant

<p align="center"><b>Knowledge Interface & Responsive Assistant</b><br>A private Windows desktop assistant with local AI, high quality offline speech, web search, and persistent conversation memory.</p>

<p align="center"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"> <img alt="Local first" src="https://img.shields.io/badge/AI-local--first-00a6a6"> <img alt="License" src="https://img.shields.io/badge/License-MIT-8b5cf6"></p>

## Highlights

- **Desktop dashboard:** dark, responsive Tkinter interface with chat, hands-free voice controls, status, and memory access.
- **Offline speech recognition:** local Vosk wake-word detection listens for “Kira”, “Hey Kira”, or “Hello Kira”; Faster Whisper small English transcribes each utterance after 650 ms of silence.
- **Natural offline voice:** Kokoro neural TTS provides multiple realistic voices locally; Piper and Windows speech remain fallbacks.
- **Local conversational AI:** Qwen3.5 4B at Q4_K_M (4-bit quantized) runs through the bundled llama.cpp Vulkan server. Its smaller footprint improves response speed on 8 GB graphics cards. No cloud account or Ollama install is needed.
- **Optional stronger cloud chat:** switch `KIRA_LLM_PROVIDER=groq` and add a Groq API key to `.env`. KIRA defaults to OpenAI GPT-OSS 120B hosted by Groq, using its OpenAI-compatible Chat Completions API. Groq offers free, rate-limited usage; stay on its Free plan to avoid paid usage. Cloud requests send conversation text to Groq. Local mode remains the default.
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

The setup script installs local speech packages and downloads the llama.cpp runtime, Qwen3.5 4B Q4_K_M model, Faster Whisper small English model, and Kokoro voice. It writes local paths to `.env`. Downloads happen once; chat, voice recognition, and speech then run offline. The Qwen model is about 2.8 GB. Smaller local models are faster but do not match hosted models such as Claude Sonnet in complex reasoning.

## Voice setup details

The setup script above installs and downloads the local voice engines. To install the Python packages manually:

```powershell
python -m pip install -r requirements-voice.txt
```

Wake-word listening starts automatically. Say “Kira”, “Hey Kira”, or “Hello Kira”, then give a request. You can pause briefly after the wake word or say the whole request in one go. KIRA checks that the wake phrase is clear, then ends capture after about 750 ms of silence. Unconfirmed speech is not copied into the prompt. Use **DISABLE WAKE WORD** whenever you want the microphone off. Audio is processed on your computer and never uploaded. The first launch warms the models; later requests are quicker while the app stays open.

If background noise keeps triggering capture, raise `KIRA_VAD_THRESHOLD` in `.env`; if quiet speech is missed, lower it. Adjust `KIRA_SILENCE_MS` to change how long KIRA waits before transcribing. KIRA briefly shows the phrase it heard in the text box while it finishes transcription, then submits it to the assistant.

## Local language model and GPU memory

KIRA uses Qwen3.5 4B Q4_K_M from the [ggml-org GGUF release](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) with the official [llama.cpp runtime](https://github.com/ggml-org/llama.cpp). The quantized weights are approximately 2.8 GB. On a PC with 8 GB VRAM, KIRA uses the Vulkan GPU backend and a 16,384-token context. If full GPU offload does not fit, KIRA retries with fewer GPU layers and then CPU-only inference. CPU fallback works, but is slower. Replies stream into the chat as the local model generates them.

The GGUF model, runtime, Whisper model, and Kokoro voice are stored under `.models/`. They are ignored by Git because the model weights are several gigabytes. Do not commit or upload `.models/`.

## Optional Groq online model

Local mode needs no API key and keeps chat, speech recognition, and speech output on the computer. To use the Groq-hosted GPT-OSS 120B online model, create a Groq API key and set these values in `.env`:

```dotenv
KIRA_LLM_PROVIDER=groq
KIRA_GROQ_API_KEY=your_groq_api_key_here
KIRA_GROQ_MODEL=openai/gpt-oss-120b
```

Create the key in the [Groq Console](https://console.groq.com/keys). The default model is included in Groq's [supported models](https://console.groq.com/docs/models); free-tier [rate limits](https://console.groq.com/docs/rate-limits) apply and vary by account. Keep the account on the Free plan—upgrading to its Developer plan changes usage to paid billing. Restart KIRA after changing `.env`. Never share or commit `.env`; it is ignored by Git. Set `KIRA_LLM_PROVIDER=local` to return to offline chat.

## Privacy and memory

All conversation history is stored in the ignored local file `data/history.md`. KIRA supplies a bounded recent portion to its local Qwen model as context, so it can refer to facts from prior messages. It does not train or fine-tune itself. Use **CLEAR MEMORY** to delete the log. Do not share this file when publishing the project.

## Run text answer checks

With the local model downloaded and configured, run a 20-question text-only regression check (no microphone is opened):

```powershell
python scripts/evaluate_text.py
```

It checks stable facts, basic reasoning, a false premise, and a question KIRA cannot know without user-provided information. These checks catch regressions; they cannot prove that an LLM will never hallucinate.

## Run the scenario checks

```powershell
python -m unittest discover -s tests -v
```

The suite exercises commands, memory persistence and clearing, wake phrase handling, local model success/failure paths, search/open behavior, and simulated speech input/output. Real microphone use needs Windows microphone permission, an audio device, Vosk, and the downloaded Whisper model.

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
