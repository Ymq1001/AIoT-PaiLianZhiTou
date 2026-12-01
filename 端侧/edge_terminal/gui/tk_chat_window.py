import queue
from tkinter import END, Frame, Label, StringVar, Tk
from tkinter import scrolledtext
from tkinter.font import Font


class TkChatWindow:
    def __init__(self, fullscreen=True):
        self.root = Tk()
        self.root.title("ETF 智能终端")
        self.root.geometry("1024x600")
        if fullscreen:
            self.root.attributes("-fullscreen", True)
            self.root.bind("<Escape>", lambda event: self.root.attributes("-fullscreen", False))

        self.update_queue = queue.Queue()
        self.status_var = StringVar(value="待命")
        self.risk_var = StringVar(value="风险等级：--")

        self._build_layout()
        self.root.after(100, self._drain_updates)

    def _build_layout(self):
        title_font = Font(family="WenQuanYi Zen Hei", size=22)
        body_font = Font(family="WenQuanYi Zen Hei", size=18)

        top_frame = Frame(self.root)
        top_frame.pack(fill="x", padx=16, pady=16)

        self.status_label = Label(top_frame, textvariable=self.status_var, font=title_font, anchor="w")
        self.status_label.pack(fill="x")

        self.risk_label = Label(top_frame, textvariable=self.risk_var, font=body_font, anchor="w")
        self.risk_label.pack(fill="x", pady=(8, 0))

        content_frame = Frame(self.root)
        content_frame.pack(expand=True, fill="both", padx=16, pady=(0, 16))

        self.text_area = scrolledtext.ScrolledText(
            content_frame,
            wrap="word",
            font=body_font,
            state="disabled",
            padx=16,
            pady=16,
        )
        self.text_area.pack(expand=True, fill="both")

        self.text_area.tag_config("user", foreground="blue")
        self.text_area.tag_config("system", foreground="green")
        self.text_area.tag_config("error", foreground="red")
        self.text_area.tag_config("assistant", foreground="#8a2be2")

    def set_status(self, status):
        self.update_queue.put(("status", status))

    def set_risk_level(self, risk_level):
        self.update_queue.put(("risk", risk_level))

    def add_message(self, text, tag="system"):
        self.update_queue.put(("message", (text, tag)))

    def show_assistant_reply(self, text):
        self.update_queue.put(("assistant_reply", text))

    def show_question_answer(self, question, answer, risk_level):
        self.update_queue.put(("qa", (question, answer, risk_level)))

    def _drain_updates(self):
        while not self.update_queue.empty():
            kind, payload = self.update_queue.get()
            if kind == "status":
                self.status_var.set(payload)
            elif kind == "risk":
                self.risk_var.set(f"风险等级：{payload}")
            elif kind == "message":
                self._append_message(*payload)
            elif kind == "assistant_reply":
                self._append_message(f"语音入口原生回复：{payload}", "assistant")
            elif kind == "qa":
                question, answer, risk_level = payload
                self.risk_var.set(f"风险等级：{risk_level}")
                self._append_message(f"你：{question}", "user")
                self._append_message(f"后端实时答案：{answer}", "system")
        self.root.after(100, self._drain_updates)

    def _append_message(self, text, tag):
        self.text_area.configure(state="normal")
        self.text_area.insert(END, text + "\n\n", tag)
        self.text_area.configure(state="disabled")
        self.text_area.see(END)

    def run(self):
        self.root.mainloop()
