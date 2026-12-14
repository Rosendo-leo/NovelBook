"""Interface moderna (CustomTkinter) do NovelBook."""
from __future__ import annotations

import json
import queue
import sys
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from novelbook import core

CONFIG = Path.home() / ".novelbook.json"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class LinhaVolume(ctk.CTkFrame):
    def __init__(self, master, idx: int):
        super().__init__(master, fg_color="transparent")
        self.lbl = ctk.CTkLabel(self, text=f"Vol. {idx}", width=50)
        self.nome = ctk.CTkEntry(self, placeholder_text="Nome do volume", width=200)
        self.cap = ctk.CTkEntry(self, placeholder_text="Cap. final", width=80)
        self.capa = ctk.CTkEntry(self, placeholder_text="Capa (URL ou arquivo, opcional)", width=300)
        self.btn = ctk.CTkButton(self, text="…", width=32, command=self._escolher)
        for w in (self.lbl, self.nome, self.cap, self.capa, self.btn):
            w.pack(side="left", padx=3, pady=2)

    def _escolher(self):
        p = filedialog.askopenfilename(filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp")])
        if p:
            self.capa.delete(0, "end")
            self.capa.insert(0, p)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("NovelBook")
        self.geometry("760x720")
        self.minsize(720, 640)
        self.linhas: list[LinhaVolume] = []
        self.fila: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None

        ctk.CTkLabel(self, text="📚 NovelBook", font=ctk.CTkFont(size=26, weight="bold")).pack(pady=(16, 2))
        ctk.CTkLabel(self, text="Baixa light novels do Central Novel e gera EPUBs", text_color="gray").pack()

        topo = ctk.CTkFrame(self)
        topo.pack(fill="x", padx=16, pady=12)
        self.nome = ctk.CTkEntry(topo, placeholder_text="Nome da obra (ex.: Re Zero)")
        self.nome.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        ctk.CTkButton(topo, text="Buscar autor", width=110, command=self.buscar).grid(row=0, column=1, padx=8)
        self.autor = ctk.CTkEntry(topo, placeholder_text="Autor")
        self.autor.grid(row=1, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="ew")
        self.destino = ctk.CTkEntry(topo, placeholder_text="Pasta de destino")
        self.destino.grid(row=2, column=0, padx=8, pady=(0, 8), sticky="ew")
        ctk.CTkButton(topo, text="Escolher…", width=110, command=self.escolher_pasta).grid(row=2, column=1, padx=8, pady=(0, 8))
        topo.columnconfigure(0, weight=1)

        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=16)
        ctk.CTkLabel(cab, text="Volumes", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(cab, text="＋", width=32, command=self.add_linha).pack(side="right", padx=2)
        ctk.CTkButton(cab, text="－", width=32, fg_color="#8a3b3b", hover_color="#a84a4a",
                      command=self.rem_linha).pack(side="right", padx=2)
        self.lista = ctk.CTkScrollableFrame(self, height=150)
        self.lista.pack(fill="x", padx=16, pady=6)

        self.btn = ctk.CTkButton(self, text="Gerar EPUBs", height=40, command=self.gerar)
        self.btn.pack(pady=(10, 4))
        self.btn_cancel = ctk.CTkButton(self, text="Cancelar", fg_color="gray30", command=self.cancel.set, state="disabled")
        self.btn_cancel.pack()
        self.barra = ctk.CTkProgressBar(self)
        self.barra.set(0)
        self.barra.pack(fill="x", padx=16, pady=10)
        self.log = ctk.CTkTextbox(self, state="disabled")
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        self.carregar()
        if not self.linhas:
            self.add_linha()
        self.after(100, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.fechar)

    # ---- UI helpers
    def add_linha(self, nome="", cap="", capa=""):
        l = LinhaVolume(self.lista, len(self.linhas) + 1)
        l.pack(fill="x")
        for e, v in ((l.nome, nome), (l.cap, cap), (l.capa, capa)):
            if v:
                e.insert(0, v)
        self.linhas.append(l)

    def rem_linha(self):
        if len(self.linhas) > 1:
            self.linhas.pop().destroy()

    def escolher_pasta(self):
        p = filedialog.askdirectory()
        if p:
            self.destino.delete(0, "end")
            self.destino.insert(0, p)

    def escrever(self, txt: str):
        self.log.configure(state="normal")
        self.log.insert("end", txt + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ---- ações
    def buscar(self):
        nome = self.nome.get().strip()
        if not nome:
            return
        def t():
            info = core.buscar_info(nome)
            self.fila.put(("info", info))
        threading.Thread(target=t, daemon=True).start()

    def gerar(self):
        try:
            vols = [core.Volume(l.nome.get().strip() or f"Volume {i+1}", int(l.cap.get()), l.capa.get().strip())
                    for i, l in enumerate(self.linhas)]
        except ValueError:
            return messagebox.showerror("Erro", "Preencha o capítulo final de cada volume com números.")
        nome, destino = self.nome.get().strip(), self.destino.get().strip()
        if not nome or not destino:
            return messagebox.showerror("Erro", "Informe o nome da obra e a pasta de destino.")
        obra = core.Obra(nome, vols, Path(destino), self.autor.get().strip(),
                         cache_dir=Path.home() / ".novelbook_cache")
        self.salvar()
        self.cancel.clear()
        self.btn.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.barra.set(0)

        def t():
            try:
                core.gerar_obra(obra, lambda m: self.fila.put(("log", m)),
                                lambda a, b: self.fila.put(("prog", a / b)), self.cancel.is_set)
                self.fila.put(("fim", "Concluído! ✔"))
            except core.Cancelado:
                self.fila.put(("fim", "Cancelado."))
            except Exception as e:
                self.fila.put(("fim", f"Erro: {e}"))
        self.thread = threading.Thread(target=t, daemon=True)
        self.thread.start()

    def poll(self):
        try:
            while True:
                k, v = self.fila.get_nowait()
                if k == "log":
                    self.escrever(v)
                elif k == "prog":
                    self.barra.set(v)
                elif k == "info":
                    if v.get("autor"):
                        self.autor.delete(0, "end")
                        self.autor.insert(0, v["autor"])
                    self.escrever("Autor encontrado." if v.get("autor") else "Obra não encontrada.")
                elif k == "fim":
                    self.escrever(v)
                    self.btn.configure(state="normal")
                    self.btn_cancel.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self.poll)

    # ---- perfil
    def salvar(self):
        dados = {"nome": self.nome.get(), "autor": self.autor.get(), "destino": self.destino.get(),
                 "volumes": [[l.nome.get(), l.cap.get(), l.capa.get()] for l in self.linhas]}
        try:
            CONFIG.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def carregar(self):
        try:
            d = json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for e, k in ((self.nome, "nome"), (self.autor, "autor"), (self.destino, "destino")):
            if d.get(k):
                e.insert(0, d[k])
        for v in d.get("volumes", []):
            self.add_linha(*v)

    def fechar(self):
        self.cancel.set()
        self.destroy()


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
