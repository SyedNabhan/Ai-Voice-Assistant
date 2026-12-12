from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from kira.assistant import Assistant

BG = "#07111f"
PANEL = "#0d1b2a"
CYAN = "#55e6e0"
TEXT = "#e4f2ff"
MUTED = "#8fa9bf"


class KiraApp:
    def __init__(self, root, *, start_wake_word: bool = False, warm_models: bool = False):
        self.root = root
        self.root.title("K.I.R.A. | Voice Assistant")
        self.root.geometry("1000x700")
        self.root.minsize(760, 560)
        self.root.configure(bg=BG)
        self.ai = Assistant()
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.wake_enabled = False
        self._stream_open = False
        self._poll_after = None
        self._next_source = "typed"
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._style()
        self._layout()
        self._poll_after = self.root.after(100, self._poll)
        if warm_models:
            threading.Thread(target=self._warm_models, daemon=True).start()
        if start_wake_word:
            self.root.after(250, self.toggle_wake_word)

    def _style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 11))
        style.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI", 9))
        style.configure("TButton", background="#15364b", foreground=TEXT, borderwidth=0,
                        padding=10, font=("Segoe UI Semibold", 10))
        style.map("TButton", background=[("active", "#20526b")])
        style.configure("Accent.TButton", background="#087f83", foreground="white")
        style.map("Accent.TButton", background=[("active", "#0aa3a5")])

    def _layout(self):
        header = ttk.Frame(self.root, padding=(28, 20))
        header.pack(fill="x")
        ttk.Label(header, text="K.I.R.A.", font=("Segoe UI Semibold", 25),
                  foreground=CYAN).pack(side="left")
        ttk.Label(header, text="KNOWLEDGE INTERFACE  /  RESPONSIVE ASSISTANT",
                  style="Muted.TLabel").pack(side="left", padx=18, pady=(11, 0))
        self.status = tk.StringVar(value="LOCAL SYSTEM READY")
        ttk.Label(header, textvariable=self.status, style="Muted.TLabel").pack(side="right", pady=(11, 0))

        self.chat = tk.Text(
            self.root, bg=PANEL, fg=TEXT, insertbackground=CYAN, relief="flat", wrap="word",
            font=("Segoe UI", 12), padx=22, pady=20, spacing1=7, spacing3=10, height=12,
        )
        self.chat.pack(fill="both", expand=True, padx=24, pady=(0, 14))
        self.chat.tag_configure("user", foreground=CYAN, font=("Segoe UI Semibold", 11))
        self.chat.tag_configure("kira", foreground="#a5c9e8", font=("Segoe UI Semibold", 11))
        self.chat.tag_configure("body", foreground=TEXT)
        self._line("KIRA", "Ready. Say ‘Kira’, ‘Hey Kira’, or ‘Hello Kira’ and speak naturally.")

        row = ttk.Frame(self.root, padding=(24, 0, 24, 10))
        row.pack(fill="x")
        self.input = tk.Entry(row, bg="#102337", fg=TEXT, insertbackground=CYAN,
                              relief="flat", font=("Segoe UI", 12))
        self.input.pack(side="left", fill="x", expand=True, ipady=13, padx=(0, 10))
        self.input.bind("<Return>", lambda _event: self.send())
        ttk.Button(row, text="SEND", style="Accent.TButton", command=self.send).pack(side="left", padx=4)
        self.wake_button = ttk.Button(row, text="ENABLE WAKE WORD", command=self.toggle_wake_word)
        self.wake_button.pack(side="left", padx=4)
        ttk.Button(row, text="CLEAR MEMORY", command=self.clear_memory).pack(side="left", padx=(4, 0))

        foot = ttk.Frame(self.root, padding=(24, 5, 24, 4))
        foot.pack(fill="x")
        ttk.Label(foot, text="Local wake word · Silence ends speech · Memory stays on this computer",
                  style="Muted.TLabel").pack(side="left")
        self.history_button = ttk.Button(foot, text="Conversation log",
                                         command=lambda: os.startfile(self.ai.memory.path))
        self.history_button.pack(side="right")
        self.input.focus_set()

    def _line(self, who: str, text: str):
        self.chat.configure(state="normal")
        self.chat.insert("end", who + "\n", "user" if who == "YOU" else "kira")
        self.chat.insert("end", text + "\n\n", "body")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def send(self):
        source = self._next_source
        self._next_source = "typed"
        self.send_text(self.input.get(), source=source)

    def send_text(self, text: str, *, source: str = "typed"):
        text = text.strip()
        if not text:
            return
        self.input.delete(0, "end")
        self._line("YOU", text)
        self.status.set("THINKING…")
        threading.Thread(target=self._respond, args=(text, source), daemon=True).start()

    def _respond(self, text: str, source: str = "typed"):
        try:
            answer = self.ai.respond(
                text, on_token=lambda token: self.events.put(("answer_token", token)), source=source,
            )
        except Exception as exc:
            self.events.put(("error", f"I couldn't complete that request: {exc}"))
            return
        self.events.put(("answer_done", answer))
        try:
            self.ai.speak(answer)
        except Exception as exc:
            self.events.put(("status", f"TEXT READY · SPEECH OUTPUT UNAVAILABLE: {exc}"))

    def toggle_wake_word(self):
        if self.wake_enabled:
            self.ai.stop_wake_listener()
            self.wake_enabled = False
            self.wake_button.configure(text="ENABLE WAKE WORD")
            self.status.set("WAKE WORD OFF · TEXT INPUT READY")
            return
        self.wake_enabled = True
        self.wake_button.configure(text="DISABLE WAKE WORD")
        self.status.set("STARTING LOCAL WAKE WORD…")
        self.ai.start_wake_listener(lambda kind, message: self.events.put((kind, message)))

    def _warm_models(self):
        try:
            if self.ai.llm_provider == "local":
                self.ai.llm.start()
            self.ai.preload_whisper()
            self.events.put(("warm_ready", ""))
        except Exception as exc:
            self.events.put(("warm_error", str(exc)))

    def _poll(self):
        try:
            while True:
                kind, message = self.events.get_nowait()
                if kind == "answer":
                    self._line("KIRA", message)
                    self.status.set('WAKE WORD ACTIVE · SAY “KIRA”' if self.wake_enabled else "LOCAL SYSTEM READY")
                elif kind == "voice_command":
                    self.input.delete(0, "end")
                    self.input.insert(0, message)
                    self._next_source = "voice"
                    self.status.set("VOICE PROMPT READY · SENDING…")
                    self.root.after(350, self.send)
                elif kind == "voice_heard":
                    self.input.delete(0, "end")
                    self.input.insert(0, message)
                    self.status.set("HEARD · WAITING FOR SPEECH TO END")
                elif kind == "answer_token":
                    self._append_stream_token(message)
                elif kind == "answer_done":
                    if not self._stream_open:
                        self._line("KIRA", message)
                    else:
                        self.chat.configure(state="normal")
                        self.chat.insert("end", "\n\n")
                        self.chat.configure(state="disabled")
                        self.chat.see("end")
                        self._stream_open = False
                    self.status.set('WAKE WORD ACTIVE · SAY “KIRA”' if self.wake_enabled else "LOCAL SYSTEM READY")
                elif kind == "wake_error":
                    self.wake_enabled = False
                    self.wake_button.configure(text="ENABLE WAKE WORD")
                    self.status.set("VOICE INPUT UNAVAILABLE")
                    messagebox.showinfo("KIRA voice input", message)
                elif kind == "wake_stopped":
                    if self.wake_enabled:
                        self.wake_enabled = False
                        self.wake_button.configure(text="ENABLE WAKE WORD")
                elif kind == "warm_error":
                    self.status.set("LOCAL AI STARTUP ISSUE · TEXT INPUT READY")
                elif kind == "warm_ready":
                    if not self.wake_enabled:
                        self.status.set("LOCAL SYSTEM READY")
                elif kind == "status":
                    self.status.set(message)
                elif kind in {"wake_ready", "wake_heard", "wake_armed", "transcribing"}:
                    self.status.set(message)
                elif kind == "error":
                    messagebox.showinfo("KIRA", message)
                    self.status.set("LOCAL SYSTEM READY")
        except queue.Empty:
            pass
        self._poll_after = self.root.after(100, self._poll)

    def _append_stream_token(self, token: str):
        self.chat.configure(state="normal")
        if not self._stream_open:
            self.chat.insert("end", "KIRA\n", "kira")
            self._stream_open = True
        self.chat.insert("end", token, "body")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def clear_memory(self):
        if messagebox.askyesno("Clear memory", "Delete KIRA's local conversation history?"):
            self.ai.memory.clear()
            self._line("KIRA", "Local conversation memory cleared.")

    def run(self):
        self.root.mainloop()

    def close(self):
        if self._poll_after is not None:
            try:
                self.root.after_cancel(self._poll_after)
            except tk.TclError:
                pass
        self.ai.close()
        self.root.destroy()


if __name__ == "__main__":
    KiraApp(tk.Tk()).run()
