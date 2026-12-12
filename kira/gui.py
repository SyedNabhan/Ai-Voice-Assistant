from __future__ import annotations
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from kira.assistant import Assistant

BG = "#07111f"; PANEL = "#0d1b2a"; CYAN = "#55e6e0"; TEXT = "#e4f2ff"; MUTED = "#8fa9bf"

class KiraApp:
    def __init__(self, root):
        self.root = root; self.root.title("K.I.R.A. | Voice Assistant"); self.root.geometry("1000x700"); self.root.minsize(760,560); self.root.configure(bg=BG)
        self.ai = Assistant(); self.events = queue.Queue(); self.listening = False
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._style(); self._layout(); self.root.after(100, self._poll)

    def _style(self):
        s=ttk.Style(); s.theme_use("clam"); s.configure("TFrame", background=BG); s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI",11)); s.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI",9))
        s.configure("TButton", background="#15364b", foreground=TEXT, borderwidth=0, padding=10, font=("Segoe UI Semibold",10)); s.map("TButton", background=[("active", "#20526b")])
        s.configure("Accent.TButton", background="#087f83", foreground="white"); s.map("Accent.TButton", background=[("active", "#0aa3a5")])

    def _layout(self):
        header=ttk.Frame(self.root, padding=(28,20)); header.pack(fill="x")
        ttk.Label(header,text="K.I.R.A.",font=("Segoe UI Semibold",25),foreground=CYAN).pack(side="left")
        ttk.Label(header,text="KNOWLEDGE INTERFACE  /  RESPONSIVE ASSISTANT",style="Muted.TLabel").pack(side="left",padx=18,pady=(11,0))
        self.status=tk.StringVar(value="LOCAL SYSTEM READY")
        ttk.Label(header,textvariable=self.status,style="Muted.TLabel").pack(side="right",pady=(11,0))
        self.chat=tk.Text(self.root,bg=PANEL,fg=TEXT,insertbackground=CYAN,relief="flat",wrap="word",font=("Segoe UI",12),padx=22,pady=20,spacing1=7,spacing3=10,height=12)
        self.chat.pack(fill="both",expand=True,padx=24,pady=(0,14)); self.chat.tag_configure("user",foreground=CYAN,font=("Segoe UI Semibold",11)); self.chat.tag_configure("kira",foreground="#a5c9e8",font=("Segoe UI Semibold",11)); self.chat.tag_configure("body",foreground=TEXT)
        self._line("KIRA", "Online. Type a message or configure offline voice input in the README.")
        row=ttk.Frame(self.root,padding=(24,0,24,10)); row.pack(fill="x")
        self.input=tk.Entry(row,bg="#102337",fg=TEXT,insertbackground=CYAN,relief="flat",font=("Segoe UI",12)); self.input.pack(side="left",fill="x",expand=True,ipady=13,padx=(0,10)); self.input.bind("<Return>",lambda e:self.send())
        ttk.Button(row,text="SEND",style="Accent.TButton",command=self.send).pack(side="left",padx=4)
        self.listen_button=ttk.Button(row,text="🎙 LISTEN",command=self.toggle_voice); self.listen_button.pack(side="left",padx=4)
        ttk.Button(row,text="CLEAR MEMORY",command=self.clear_memory).pack(side="left",padx=(4,0))
        foot=ttk.Frame(self.root,padding=(24,5,24,4)); foot.pack(fill="x")
        ttk.Label(foot,text="Runs locally · Memory stays in data/history.md · No API key required",style="Muted.TLabel").pack(side="left")
        self.history_button=ttk.Button(foot,text="Conversation log",command=lambda:__import__('os').startfile(self.ai.memory.path)); self.history_button.pack(side="right")
        self.input.focus_set()

    def _line(self, who, text):
        self.chat.configure(state="normal"); self.chat.insert("end",who+"\n", "user" if who=="YOU" else "kira"); self.chat.insert("end",text+"\n\n","body"); self.chat.configure(state="disabled"); self.chat.see("end")
    def send(self):
        text=self.input.get().strip()
        if not text:return
        self.input.delete(0,"end"); self._line("YOU",text); self.status.set("THINKING…")
        threading.Thread(target=self._respond,args=(text,),daemon=True).start()
    def _respond(self,text):
        try:
            ans=self.ai.respond(text)
        except Exception as exc:
            self.events.put(("error",f"I couldn't complete that request: {exc}")); return
        self.events.put(("answer",ans))
        try:
            self.ai.speak(ans)
        except Exception as exc:
            self.events.put(("status",f"TEXT READY · SPEECH OUTPUT UNAVAILABLE: {exc}"))
    def toggle_voice(self):
        if self.listening:
            self.ai.stop_event.set(); self.listen_button.configure(text="🎙 LISTEN"); self.status.set("STOPPING MICROPHONE…"); return
        self.listening=True; self.status.set("LISTENING · SPEAK NATURALLY")
        self.listen_button.configure(text="⏹ STOP LISTENING")
        threading.Thread(target=self._listen,daemon=True).start()
    def _listen(self):
        try:
            text=self.ai.listen_once()
            if text:self.events.put(("heard",text))
            else:self.events.put(("status","No speech detected. Try again."))
        except Exception as exc:self.events.put(("error",str(exc)))
        finally:
            self.listening=False
            self.events.put(("listen_stopped",""))
    def _poll(self):
        try:
            while True:
                kind,msg=self.events.get_nowait()
                if kind=="answer":self._line("KIRA",msg); self.status.set("LOCAL SYSTEM READY")
                elif kind=="heard":self.input.delete(0,"end"); self.input.insert(0,msg); self.send()
                elif kind=="error":messagebox.showinfo("KIRA",msg); self.status.set("LOCAL SYSTEM READY")
                elif kind=="listen_stopped":self.listen_button.configure(text="🎙 LISTEN"); self.status.set("LOCAL SYSTEM READY")
                else:self.status.set(msg)
        except queue.Empty:pass
        self.root.after(100,self._poll)
    def clear_memory(self):
        if messagebox.askyesno("Clear memory","Delete KIRA's local conversation history?"):
            self.ai.memory.clear(); self._line("KIRA","Local conversation memory cleared.")
    def run(self):self.root.mainloop()
    def close(self):
        self.ai.stop_event.set()
        self.root.destroy()

if __name__=="__main__":KiraApp(tk.Tk()).run()
