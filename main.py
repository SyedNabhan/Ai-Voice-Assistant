import os
import tkinter as tk

from kira.gui import KiraApp

if __name__ == "__main__":
    enabled = {"1", "true", "yes", "on"}
    wake_word = os.getenv("KIRA_WAKE_WORD", "1").casefold() in enabled
    warm_models = os.getenv("KIRA_WARM_MODELS", "1").casefold() in enabled
    KiraApp(tk.Tk(), start_wake_word=wake_word, warm_models=warm_models).run()
