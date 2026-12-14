"""Núcleo do NovelBook: baixa capítulos de um site e gera EPUBs.

Não depende de interface nem do Calibre (usa EbookLib).
"""
from __future__ import annotations

import hashlib
import io
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup
from ebooklib import epub
from PIL import Image

from novelbook.i18n import t

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int], None]


class Cancelado(Exception):
    pass


@dataclass(frozen=True)
class Site:
    """Como achar os capítulos de um site.

    chapter_url aceita {slug} e {n}. Os seletores são CSS.
    """
    nome: str
    chapter_url: str
    sel_title: str = "h1"
    sel_content: str = "article"
    sel_sub: str = ""
    series_url: str = ""  # aceita {slug}; usado só para buscar o autor

    @property
    def base(self) -> str:
        p = urlparse(self.chapter_url)
        return f"{p.scheme}://{p.netloc}"


CENTRAL_NOVEL = Site(
    nome="Central Novel",
    chapter_url="https://centralnovel.com/{slug}-capitulo-{n}/",
    sel_title="h1.entry-title",
    sel_content="div.epcontent",
    sel_sub="div.cat-series",
    series_url="https://centralnovel.com/series/{slug}/",
)
PRESETS = {CENTRAL_NOVEL.nome: CENTRAL_NOVEL}


@dataclass
class Volume:
    nome: str
    cap_final: int
    capa: str = ""  # uma ou várias URLs/arquivos separados por espaço


@dataclass
class Obra:
    nome: str
    volumes: list[Volume]
    destino: Path
    site: Site = CENTRAL_NOVEL
    autor: str = ""
    delay: float = 0.5
    cache_dir: Path = field(default_factory=lambda: Path("cache"))


def slugify(nome: str) -> str:
    s = nome.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"[\s_]+", "-", s)


def _get(url: str, tentativas: int = 4, timeout: int = 20, referer: str = "",
         extra: Optional[dict] = None) -> requests.Response:
    h = dict(HEADERS)
    if referer:
        h["Referer"] = referer
    if extra:
        h.update(extra)
    ultimo: Exception | None = None
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=h, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.HTTPError as e:
            ultimo = e
            if e.response is not None and e.response.status_code in (401, 403, 404, 410):
                break  # repetir não adianta
            time.sleep(1.5 * (i + 1))
        except requests.RequestException as e:
            ultimo = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(t("e_access", url=url, e=ultimo))


# ---------------------------------------------------------------- site / URL
def _montar_url(site: Site, slug: str, n: int) -> str:
    return site.chapter_url.replace("{slug}", slug).replace("{n}", str(n))


def _seletor(el) -> str:
    cls = ".".join(c for c in (el.get("class") or []) if re.fullmatch(r"[\w-]+", c))
    if el.get("id") and re.fullmatch(r"[\w-]+", el["id"]):
        return f"{el.name}#{el['id']}"
    return f"{el.name}.{cls}" if cls else ""


_CANDIDATOS = ["div.epcontent", "div.entry-content", "div#chapter-content", "div.chapter-content",
               "div.reading-content", "div.text-left", "div#content", "div.content", "article"]


def _achar_conteudo(soup: BeautifulSoup) -> str:
    for sel in _CANDIDATOS:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) >= 400:
            return sel
    melhor, pontos = None, 2
    for el in soup.find_all(["div", "article", "section", "main"]):
        n = len(el.find_all("p", recursive=False))
        if n > pontos and _seletor(el):
            melhor, pontos = el, n
    if melhor is None:
        raise RuntimeError(t("e_no_content"))
    return _seletor(melhor)


def detectar_site(url_exemplo: str) -> tuple[Site, dict]:
    """Descobre o padrão da URL e os seletores a partir de um capítulo de exemplo."""
    p = urlparse(url_exemplo.strip())
    alvo = p.path + (f"?{p.query}" if p.query else "")
    nums = list(re.finditer(r"\d+", alvo))
    if not nums:
        raise ValueError(t("e_no_number"))
    m = nums[-1]
    n = int(m.group())
    modelo = f"{p.scheme}://{p.netloc}" + alvo[:m.start()] + "{n}" + alvo[m.end():]

    soup = BeautifulSoup(_get(url_exemplo).content, "lxml")
    sel_content = _achar_conteudo(soup)
    sel_title = "h1.entry-title" if soup.select_one("h1.entry-title") else "h1"
    site = Site(nome=p.netloc, chapter_url=modelo, sel_title=sel_title, sel_content=sel_content)
    info = {"tpl": modelo, "sel": sel_content, "title": sel_title, "aviso": ""}
    viz = n + 1 if n < 2 else n - 1
    try:
        _get(_montar_url(site, "", viz), tentativas=1, timeout=10)
    except RuntimeError:
        info["aviso"] = t("detect_warn_neighbor", n=viz)
    return site, info


def buscar_info(nome: str, site: Site = CENTRAL_NOVEL) -> dict:
    """Busca autor e capa na página da série (só sites com series_url)."""
    if not site.series_url:
        return {}
    try:
        soup = BeautifulSoup(_get(site.series_url.replace("{slug}", slugify(nome))).content, "lxml")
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


# ---------------------------------------------------------------- capítulos
def baixar_capitulo(site: Site, slug: str, n: int, cache_dir: Path) -> tuple[str, str]:
    """Retorna (titulo, html_do_corpo). Usa cache em disco."""
    chave = hashlib.md5(f"{site.chapter_url}|{slug}".encode()).hexdigest()[:10]
    arq = cache_dir / chave / f"{n}.html"
    if arq.exists():
        soup = BeautifulSoup(arq.read_text(encoding="utf-8"), "lxml")
    else:
        soup = BeautifulSoup(_get(_montar_url(site, slug, n)).content, "lxml")
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(str(soup), encoding="utf-8")
    h1 = soup.select_one(site.sel_title)
    corpo = soup.select_one(site.sel_content)
    if not h1 or not corpo:
        raise RuntimeError(t("e_chapter", n=n))
    titulo = h1.get_text(" ", strip=True)
    if site.sel_sub:
        sub = soup.select_one(site.sel_sub)
        if sub:
            titulo = f"{titulo} - {sub.get_text(' ', strip=True)}"
    for tag in corpo.find_all(["script", "style", "ins", "iframe"]):
        tag.decompose()
    return titulo, corpo.decode_contents().replace("\u3137", "C")


# ---------------------------------------------------------------- capa
def _normalizar_imagem(dados: bytes) -> tuple[bytes, str, tuple[int, int]]:
    """Valida que são bytes de imagem. Devolve (bytes, ext, (w, h)); WEBP etc. viram JPEG."""
    img = Image.open(io.BytesIO(dados))
    img.load()
    fmt = (img.format or "").upper()
    if fmt in ("JPEG", "PNG"):
        return dados, ("jpg" if fmt == "JPEG" else "png"), img.size
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=92)
    return out.getvalue(), "jpg", img.size


def _imagem_de(candidato: str, referer: str) -> bytes:
    p = Path(candidato)
    if p.exists():
        return p.read_bytes()
    r = _get(candidato, tentativas=2, referer=referer, extra={"Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
    if "html" in r.headers.get("content-type", "").lower():
        # link de página, não da imagem: tenta a imagem de pré-visualização (og:image)
        soup = BeautifulSoup(r.content, "lxml")
        og = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
        if not og or not og.get("content"):
            raise RuntimeError(t("e_not_image"))
        r = _get(urljoin(candidato, og["content"]), tentativas=2, referer=candidato)
    return r.content


def obter_capa(candidatos: str | list[str], referer: str = "") -> tuple[bytes, str, tuple[int, int], str]:
    """Tenta cada candidato até um funcionar. Retorna (bytes, ext, (w,h), origem)."""
    if isinstance(candidatos, str):
        candidatos = candidatos.split()
    candidatos = [c.strip() for c in candidatos if c.strip()]
    if not candidatos:
        raise RuntimeError(t("e_no_cover"))
    erros = []
    for c in candidatos:
        try:
            dados, ext, tam = _normalizar_imagem(_imagem_de(c, referer))
            return dados, ext, tam, c
        except Exception as e:
            erros.append(t("e_cover_try", src=c[:70], e=e))
    raise RuntimeError("; ".join(erros))


def trocar_capa(epub_path: Path, candidatos: str | list[str], referer: str = "") -> Path:
    """Coloca/substitui a capa de um EPUB já existente (edição direta do ZIP)."""
    dados, ext, _, _ = obter_capa(candidatos, referer)
    epub_path = Path(epub_path)
    ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container",
          "o": "http://www.idpf.org/2007/opf"}
    with zipfile.ZipFile(epub_path) as z:
        opf = ET.fromstring(z.read("META-INF/container.xml")).find(".//c:rootfile", ns).get("full-path")
        opf_txt = z.read(opf).decode("utf-8")
        raiz = ET.fromstring(opf_txt)
        itens = raiz.findall(".//o:manifest/o:item", ns)
        alvo = next((i for i in itens if "cover-image" in (i.get("properties") or "")), None)
        if alvo is None:
            meta = next((m for m in raiz.findall(".//o:metadata/o:meta", ns) if m.get("name") == "cover"), None)
            if meta is not None:
                alvo = next((i for i in itens if i.get("id") == meta.get("content")), None)
        if alvo is not None and not alvo.get("media-type", "").startswith("image/"):
            alvo = None

        pasta = Path(opf).parent
        if alvo is not None:  # substitui a imagem, no mesmo formato da antiga
            caminho = (pasta / alvo.get("href")).as_posix()
            img = Image.open(io.BytesIO(dados))
            out = io.BytesIO()
            if alvo.get("media-type") == "image/png":
                img.save(out, "PNG")
            else:
                img.convert("RGB").save(out, "JPEG", quality=92)
            novo, extra, novo_opf = out.getvalue(), None, opf_txt
        else:  # EPUB sem capa: adiciona a imagem e registra no OPF
            caminho = (pasta / f"cover.{ext}").as_posix()
            tipo = "image/png" if ext == "png" else "image/jpeg"
            item = f'<item id="cover-image" href="cover.{ext}" media-type="{tipo}" properties="cover-image"/>'
            meta = '<meta name="cover" content="cover-image"/>'
            novo_opf = re.sub(r"</manifest>", item + "</manifest>", opf_txt, count=1)
            novo_opf = re.sub(r"</(\w+:)?metadata>", lambda m: meta + m.group(0), novo_opf, count=1)
            novo, extra = dados, caminho

        tmp = epub_path.with_suffix(".tmp")
        with zipfile.ZipFile(tmp, "w") as zout:
            for info in z.infolist():
                if info.filename == "mimetype":
                    zout.writestr(info, z.read(info.filename), compress_type=zipfile.ZIP_STORED)
                    continue
                conteudo = z.read(info.filename)
                if info.filename == opf:
                    conteudo = novo_opf.encode("utf-8")
                elif info.filename == caminho:
                    conteudo = novo
                zout.writestr(info, conteudo, compress_type=zipfile.ZIP_DEFLATED)
            if extra:
                zout.writestr(extra, novo, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(epub_path)
    return epub_path


# ---------------------------------------------------------------- EPUB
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

    if vol.capa.strip():
        try:
            dados, ext, _, _ = obter_capa(vol.capa, obra.site.base)
            livro.set_cover(f"cover.{ext}", dados)
        except Exception as e:  # capa é opcional; dá para colocar depois
            log(t("cover_ignored", e=e))

    caps = []
    for n in range(ini, fim + 1):
        if cancelado():
            raise Cancelado()
        titulo, html = baixar_capitulo(obra.site, slug, n, obra.cache_dir)
        c = epub.EpubHtml(title=titulo, file_name=f"cap{n}.xhtml", lang="pt-BR")
        c.content = f"<h1>{titulo}</h1>{html}"
        livro.add_item(c)
        caps.append(c)
        feitos += 1
        progresso(feitos, total)
        log(t("chapter_ok", n=n))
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
            raise ValueError(t("e_range", name=v.nome, n=ini))
        faixas.append((ini, v.cap_final))
        ini = v.cap_final + 1
    total = sum(f - i + 1 for i, f in faixas)
    feitos, saidas = 0, []
    for idx, (i, f) in enumerate(faixas):
        log(t("volume_line", i=idx + 1, name=obra.volumes[idx].nome, a=i, b=f))
        saida, feitos = gerar_epub(obra, idx, i, f, log, progresso, cancelado, feitos, total)
        log(t("saved", path=saida))
        saidas.append(saida)
    return saidas
