"""Interface moderna (CustomTkinter) do NovelBook."""
from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from novelbook import core
from novelbook.i18n import LANGS, get_lang, set_lang, t

CONFIG = Path.home() / ".novelbook.json"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class LinhaVolume(ctk.CTkFrame):
    def __init__(self, master, idx: int, ao_testar):
        super().__init__(master, fg_color="transparent")
        self.lbl = ctk.CTkLabel(self, text=t("vol", n=idx), width=50)
        self.nome = ctk.CTkEntry(self, placeholder_text=t("vol_name_ph"), width=150)
        self.cap = ctk.CTkEntry(self, placeholder_text=t("cap_end_ph"), width=80)
        self.capa = ctk.CTkEntry(self, placeholder_text=t("cover_ph"), width=230)
        self.btn = ctk.CTkButton(self, text="…", width=30, command=self._escolher)
        self.teste = ctk.CTkButton(self, text=t("test_cover"), width=60, fg_color="gray30",
                                   command=lambda: ao_testar(self))
        for w in (self.lbl, self.nome, self.cap, self.capa, self.btn, self.teste):
            w.pack(side="left", padx=3, pady=2)
        self.capa.bind("<FocusOut>", lambda _e: self.capa.get().strip() and ao_testar(self))

    def _escolher(self):
        p = filedialog.askopenfilename(filetypes=[("Images", "*.jpg *.jpeg *.png *.webp")])
        if p:
            self.capa.delete(0, "end")
            self.capa.insert(0, p)
            self.teste.invoke()

    def marcar(self, ok: bool | None):
        cor = {True: "#2e8b57", False: "#b03a3a", None: ("#979da2", "#565b5e")}[ok]
        self.capa.configure(border_color=cor)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.geometry("820x760")
        self.minsize(780, 680)
        self.fila: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None
        self.site_detectado: core.Site | None = None
        self.linhas: list[LinhaVolume] = []

        d = self._ler_config()
        set_lang(d.get("lang", "en"))
        self.build_ui()
        self.restaurar(d)
        if not self.linhas:
            self.add_linha()
        self.after(100, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.fechar)

    # ---- construção da interface (refeita ao trocar o idioma)
    def build_ui(self):
        self.title("NovelBook")
        self.linhas = []
        ctk.CTkLabel(self, text="📚 NovelBook", font=ctk.CTkFont(size=26, weight="bold")).pack(pady=(16, 0))
        ctk.CTkLabel(self, text=t("subtitle"), text_color="gray").pack()
        self.idioma = ctk.CTkOptionMenu(self, values=list(LANGS.values()), width=110, command=self.trocar_idioma)
        self.idioma.set(LANGS[get_lang()])
        self.idioma.place(relx=1.0, x=-16, y=16, anchor="ne")

        topo = ctk.CTkFrame(self)
        topo.pack(fill="x", padx=16, pady=12)
        topo.columnconfigure(0, weight=1)
        self.site = ctk.CTkOptionMenu(topo, values=[*core.PRESETS, t("site_custom")], command=self._site_mudou)
        self.site.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        ctk.CTkLabel(topo, text=t("site"), width=110).grid(row=0, column=1)
        self.exemplo = ctk.CTkEntry(topo, placeholder_text=t("example_ph"))
        self.exemplo.bind("<KeyRelease>", lambda _e: setattr(self, "site_detectado", None))
        self.btn_detectar = ctk.CTkButton(topo, text=t("detect"), width=110, command=self.detectar)
        self.nome = ctk.CTkEntry(topo, placeholder_text=t("work_ph"))
        self.nome.grid(row=2, column=0, padx=8, pady=(0, 8), sticky="ew")
        ctk.CTkButton(topo, text=t("find_author"), width=110, command=self.buscar).grid(row=2, column=1, padx=8)
        self.autor = ctk.CTkEntry(topo, placeholder_text=t("author_ph"))
        self.autor.grid(row=3, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="ew")
        self.destino = ctk.CTkEntry(topo, placeholder_text=t("dest_ph"))
        self.destino.grid(row=4, column=0, padx=8, pady=(0, 8), sticky="ew")
        ctk.CTkButton(topo, text=t("choose"), width=110, command=self.escolher_pasta).grid(row=4, column=1, padx=8)
        self._topo = topo

        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=16)
        ctk.CTkLabel(cab, text=t("volumes"), font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(cab, text="＋", width=32, command=self.add_linha).pack(side="right", padx=2)
        ctk.CTkButton(cab, text="－", width=32, fg_color="#8a3b3b", hover_color="#a84a4a",
                      command=self.rem_linha).pack(side="right", padx=2)
        self.lista = ctk.CTkScrollableFrame(self, height=150)
        self.lista.pack(fill="x", padx=16, pady=6)

        self.btn = ctk.CTkButton(self, text=t("generate"), height=40, command=self.gerar)
        self.btn.pack(pady=(10, 4))
        linha = ctk.CTkFrame(self, fg_color="transparent")
        linha.pack()
        self.btn_cancel = ctk.CTkButton(linha, text=t("cancel"), fg_color="gray30", width=90,
                                        command=self.cancel.set, state="disabled")
        self.btn_cancel.pack(side="left", padx=4)
        ctk.CTkButton(linha, text=t("fix_cover"), fg_color="gray30", command=self.capa_em_epub).pack(side="left", padx=4)
        self.barra = ctk.CTkProgressBar(self)
        self.barra.set(0)
        self.barra.pack(fill="x", padx=16, pady=10)
        self.log = ctk.CTkTextbox(self, state="disabled")
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self._site_mudou(self.site.get())

    def trocar_idioma(self, nome: str):
        if self.thread and self.thread.is_alive():
            self.idioma.set(LANGS[get_lang()])
            return
        d = self.estado()
        set_lang(next(k for k, v in LANGS.items() if v == nome))
        for w in self.winfo_children():
            w.destroy()
        self.build_ui()
        self.restaurar(d)

    def _site_mudou(self, valor: str):
        if valor == t("site_custom"):
            self.exemplo.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="ew")
            self.btn_detectar.grid(row=1, column=1, padx=8)
        else:
            self.exemplo.grid_remove()
            self.btn_detectar.grid_remove()

    def _custom(self) -> bool:
        return self.site.get() == t("site_custom")

    # ---- volumes
    def add_linha(self, nome="", cap="", capa=""):
        l = LinhaVolume(self.lista, len(self.linhas) + 1, self.testar_capa)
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

    # ---- site / autor / capa
    def _site_atual(self) -> core.Site | None:
        if not self._custom():
            return core.PRESETS[self.site.get()]
        return self.site_detectado

    def _referer(self) -> str:
        s = self._site_atual()
        return s.base if s else ""

    def detectar(self):
        url = self.exemplo.get().strip()
        if not url:
            return messagebox.showerror(t("error"), t("err_example"))
        self.escrever(t("detecting"))

        def tarefa():
            try:
                site, info = core.detectar_site(url)
                self.fila.put(("site", (site, info)))
            except Exception as e:
                self.fila.put(("log", t("error_prefix", e=e)))
        threading.Thread(target=tarefa, daemon=True).start()

    def buscar(self):
        nome, site = self.nome.get().strip(), self._site_atual()
        if not nome or not site:
            return

        def tarefa():
            self.fila.put(("info", core.buscar_info(nome, site)))
        threading.Thread(target=tarefa, daemon=True).start()

    def testar_capa(self, linha: LinhaVolume):
        cands, ref = linha.capa.get().strip(), self._referer()
        if not cands:
            return linha.marcar(None)
        self.escrever(t("cover_testing"))

        def tarefa():
            try:
                _, _, (w, h), src = core.obter_capa(cands, ref)
                self.fila.put(("capa", (linha, True, t("cover_ok", src=src[:60], w=w, h=h))))
            except Exception as e:
                self.fila.put(("capa", (linha, False, t("cover_fail", e=e))))
        threading.Thread(target=tarefa, daemon=True).start()

    def capa_em_epub(self):
        arq = filedialog.askopenfilename(title=t("pick_epub"), filetypes=[("EPUB", "*.epub")])
        if not arq:
            return
        dlg = ctk.CTkInputDialog(title=t("cover_dialog_title"), text=t("cover_dialog_text"))
        cands = (dlg.get_input() or "").strip()
        if not cands:
            return
        ref = self._referer()

        def tarefa():
            try:
                core.trocar_capa(Path(arq), cands, ref)
                self.fila.put(("log", t("cover_set", path=arq)))
            except Exception as e:
                self.fila.put(("log", t("cover_fail", e=e)))
        threading.Thread(target=tarefa, daemon=True).start()

    # ---- gerar
    def gerar(self):
        try:
            vols = [core.Volume(l.nome.get().strip() or f"Volume {i+1}", int(l.cap.get()), l.capa.get().strip())
                    for i, l in enumerate(self.linhas)]
        except ValueError:
            return messagebox.showerror(t("error"), t("err_numbers"))
        nome, destino = self.nome.get().strip(), self.destino.get().strip()
        if not nome or not destino:
            return messagebox.showerror(t("error"), t("err_fill"))
        exemplo = self.exemplo.get().strip()
        if self._custom() and not (self.site_detectado or exemplo):
            return messagebox.showerror(t("error"), t("err_example"))
        self.salvar()
        self.cancel.clear()
        self.btn.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.barra.set(0)
        site = self._site_atual()
        autor = self.autor.get().strip()

        def tarefa():
            try:
                s = site
                if s is None:  # site "outro" ainda não detectado
                    s, _ = core.detectar_site(exemplo)
                obra = core.Obra(nome, vols, Path(destino), s, autor, cache_dir=Path.home() / ".novelbook_cache")
                core.gerar_obra(obra, lambda m: self.fila.put(("log", m)),
                                lambda a, b: self.fila.put(("prog", a / b)), self.cancel.is_set)
                self.fila.put(("fim", t("done")))
            except core.Cancelado:
                self.fila.put(("fim", t("cancelled")))
            except Exception as e:
                self.fila.put(("fim", t("error_prefix", e=e)))
        self.thread = threading.Thread(target=tarefa, daemon=True)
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
                    self.escrever(t("author_found") if v.get("autor") else t("author_none"))
                elif k == "site":
                    self.site_detectado, info = v
                    self.escrever(t("detected", **info))
                    if info["aviso"]:
                        self.escrever(info["aviso"])
                elif k == "capa":
                    linha, ok, msg = v
                    try:
                        linha.marcar(ok)
                    except Exception:
                        pass
                    self.escrever(msg)
                elif k == "fim":
                    self.escrever(v)
                    self.btn.configure(state="normal")
                    self.btn_cancel.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self.poll)

    # ---- perfil
    def estado(self) -> dict:
        return {"lang": get_lang(), "site": "custom" if self._custom() else self.site.get(), "exemplo": self.exemplo.get(),
                "nome": self.nome.get(), "autor": self.autor.get(), "destino": self.destino.get(),
                "volumes": [[l.nome.get(), l.cap.get(), l.capa.get()] for l in self.linhas]}

    def salvar(self):
        d = self.estado()
        try:
            CONFIG.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _ler_config() -> dict:
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def restaurar(self, d: dict):
        s = d.get("site")
        if s == "custom":
            self.site.set(t("site_custom"))
        elif s in core.PRESETS:
            self.site.set(s)
        self._site_mudou(self.site.get())
        for e, k in ((self.exemplo, "exemplo"), (self.nome, "nome"), (self.autor, "autor"),
                     (self.destino, "destino")):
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
