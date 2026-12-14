"""Núcleo do NovelBook: baixa capítulos do centralnovel.com e gera EPUBs.

Não depende de interface nem do Calibre (usa EbookLib).
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import requests
from bs4 import BeautifulSoup
from ebooklib import epub

BASE_URL = "https://centralnovel.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (NovelBook)"}

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int], None]


class Cancelado(Exception):
    pass


@dataclass
class Volume:
    nome: str
    cap_final: int
    capa: str = ""  # URL ou caminho local (opcional)


@dataclass
class Obra:
    nome: str
    volumes: list[Volume]
    destino: Path
    autor: str = ""
    delay: float = 0.5
    cache_dir: Path = field(default_factory=lambda: Path("cache"))


def slugify(nome: str) -> str:
    s = nome.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"[\s_]+", "-", s)


def _get(url: str, tentativas: int = 4, timeout: int = 20) -> requests.Response:
    ultimo: Exception | None = None
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            ultimo = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"Falha ao acessar {url}: {ultimo}")


def buscar_info(nome: str) -> dict:
    """Busca autor e capa na página da série. Retorna {} se não achar."""
    try:
        soup = BeautifulSoup(_get(f"{BASE_URL}/series/{slugify(nome)}/").content, "lxml")
    except RuntimeError:
        return {}
    info: dict = {}
    spe = soup.find(class_="spe")
    if spe:
        for el in spe.find_all(["span", "li"]):
            txt = el.get_text(" ", strip=True)
            if txt.lower().startswith("autor"):
                info["autor"] = re.sub(r"^autor:?\s*", "", txt, flags=re.I).replace(" ,", ",")
                break
    img = soup.select_one(".thumb img")
    if img and img.get("src"):
        info["capa"] = img["src"]
    return info


def baixar_capitulo(slug: str, n: int, cache_dir: Path) -> tuple[str, str]:
    """Retorna (titulo, html_do_corpo). Usa cache em disco."""
    arq = cache_dir / slug / f"{n}.html"
    if arq.exists():
        soup = BeautifulSoup(arq.read_text(encoding="utf-8"), "lxml")
    else:
        r = _get(f"{BASE_URL}/{slug}-capitulo-{n}/")
        soup = BeautifulSoup(r.content, "lxml")
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(str(soup), encoding="utf-8")
    h1 = soup.select_one("h1.entry-title")
    corpo = soup.select_one("div.epcontent")
    if not h1 or not corpo:
        raise RuntimeError(f"Capítulo {n} não encontrado ou layout mudou")
    titulo = h1.get_text(" ", strip=True)
    sub = soup.select_one("div.cat-series")
    if sub:
        titulo = f"{titulo} - {sub.get_text(' ', strip=True)}"
    for t in corpo.find_all(["script", "style", "ins", "iframe"]):
        t.decompose()
    return titulo, corpo.decode_contents().replace("\u3137", "C")


def _carregar_capa(capa: str) -> Optional[bytes]:
    if not capa:
        return None
    p = Path(capa)
    if p.exists():
        return p.read_bytes()
    r = _get(capa)
    if not r.headers.get("content-type", "").startswith("image/"):
        raise RuntimeError("A URL da capa não é uma imagem")
    return r.content


def gerar_epub(obra: Obra, vol_idx: int, ini: int, fim: int,
               log: LogFn, progresso: ProgressFn, cancelado: Callable[[], bool],
               feitos: int, total: int) -> tuple[Path, int]:
    vol = obra.volumes[vol_idx]
    slug = slugify(obra.nome)
    livro = epub.EpubBook()
    livro.set_identifier(hashlib.md5(f"{obra.nome}{vol_idx}".encode()).hexdigest())
    livro.set_title(f"{obra.nome} - {vol.nome}")
    livro.set_language("pt-BR")
    if obra.autor:
        livro.add_author(obra.autor)
    livro.add_metadata("OPF", "meta", "", {"name": "calibre:series", "content": obra.nome})
    livro.add_metadata("OPF", "meta", "", {"name": "calibre:series_index", "content": str(vol_idx + 1)})

    try:
        capa = _carregar_capa(vol.capa)
        if capa:
            livro.set_cover("cover.jpg", capa)
    except Exception as e:  # capa é opcional
        log(f"  ! capa ignorada: {e}")

    caps = []
    for n in range(ini, fim + 1):
        if cancelado():
            raise Cancelado()
        titulo, html = baixar_capitulo(slug, n, obra.cache_dir)
        c = epub.EpubHtml(title=titulo, file_name=f"cap{n}.xhtml", lang="pt-BR")
        c.content = f"<h1>{titulo}</h1>{html}"
        livro.add_item(c)
        caps.append(c)
        feitos += 1
        progresso(feitos, total)
        log(f"  cap {n} ok")
        time.sleep(obra.delay)

    livro.toc = caps
    livro.add_item(epub.EpubNcx())
    livro.add_item(epub.EpubNav())
    livro.spine = ["nav", *caps]
    obra.destino.mkdir(parents=True, exist_ok=True)
    saida = obra.destino / f"{obra.nome} - Volume {vol_idx + 1}.epub"
    epub.write_epub(str(saida), livro)
    return saida, feitos


def gerar_obra(obra: Obra, log: LogFn, progresso: ProgressFn,
               cancelado: Callable[[], bool] = lambda: False) -> list[Path]:
    faixas, ini = [], 1
    for v in obra.volumes:
        if v.cap_final < ini:
            raise ValueError(f"Cap. final do volume '{v.nome}' deve ser >= {ini}")
        faixas.append((ini, v.cap_final))
        ini = v.cap_final + 1
    total = sum(f - i + 1 for i, f in faixas)
    feitos, saidas = 0, []
    for idx, (i, f) in enumerate(faixas):
        log(f"Volume {idx + 1}: {obra.volumes[idx].nome} (caps {i}-{f})")
        saida, feitos = gerar_epub(obra, idx, i, f, log, progresso, cancelado, feitos, total)
        log(f"  ✔ {saida}")
        saidas.append(saida)
    return saidas
