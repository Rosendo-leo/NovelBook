# NovelBook

**English** · [Português](#português)

Downloads light novels from a website and builds one EPUB per volume, with cover, author, series and table of contents. No Calibre needed. The app is available in English and Portuguese (switch in the top-right corner).

## Features
- Built-in support for [Central Novel](https://centralnovel.com).
- **Other sites:** pick *Other site*, paste the URL of any chapter and click **Detect**. NovelBook works out the URL pattern (the chapter number becomes `{n}`) and finds the chapter text automatically.
- **Covers:** accepts one or several URLs (or local files); the first that works is used. Each URL is validated as a real image (with browser-like headers and a Referer), and page links fall back to the page's preview image. Use **Test** to check a cover before generating.
- **Fix covers later:** *Set cover on an existing EPUB…* adds or replaces the cover of an EPUB you already generated.
- Retry, per-chapter cache (resume after a failure), progress bar and cancel button.

## Use
Download `NovelBook.exe` from **Releases** and run it. Fill in the work, the volumes (name, last chapter, optional cover) and the destination folder.

> For Central Novel the work name must match the site address (`centralnovel.com/series/<work-name>/`).

## Run from source
```
pip install -r requirements.txt
python run.py
```

## Build the EXE (automatic)
GitHub Actions (`.github/workflows/build.yml`) builds the EXE on Windows:
- **Release:** `git tag v1.0.1 && git push --tags` → publishes `NovelBook.exe` under Releases.
- **Test:** Actions tab → *Build EXE* → *Run workflow* → download the artifact.

Locally: `pip install -r requirements-dev.txt` then `pyinstaller --onefile --noconsole --name NovelBook --collect-all customtkinter run.py`.

---

# Português

[English](#novelbook) · **Português**

Baixa light novels de um site e gera um EPUB por volume, com capa, autor, série e sumário. Não precisa de Calibre. O app tem inglês e português (troque no canto superior direito).

## Recursos
- Suporte embutido ao [Central Novel](https://centralnovel.com).
- **Outros sites:** escolha *Outro site*, cole a URL de qualquer capítulo e clique em **Detectar**. O NovelBook descobre o padrão da URL (o número do capítulo vira `{n}`) e encontra o texto do capítulo sozinho.
- **Capas:** aceita uma ou várias URLs (ou arquivos locais); usa a primeira que funcionar. Cada URL é validada como imagem de verdade (com cabeçalhos de navegador e Referer), e links de página usam a imagem de pré-visualização da página. Use **Testar** para conferir a capa antes de gerar.
- **Capa depois:** *Colocar capa em um EPUB existente…* adiciona ou troca a capa de um EPUB já gerado.
- Retry, cache por capítulo (retoma após uma falha), barra de progresso e botão Cancelar.

## Usar
Baixe o `NovelBook.exe` em **Releases** e execute. Preencha a obra, os volumes (nome, capítulo final, capa opcional) e a pasta de destino.

> No Central Novel, o nome da obra deve bater com o endereço do site (`centralnovel.com/series/<nome-da-obra>/`).

## Rodar pelo código
```
pip install -r requirements.txt
python run.py
```

## Gerar o EXE (automático)
O GitHub Actions (`.github/workflows/build.yml`) compila o EXE no Windows:
- **Release:** `git tag v1.0.1 && git push --tags` → publica o `NovelBook.exe` em Releases.
- **Teste:** aba Actions → *Build EXE* → *Run workflow* → baixe o artefato.

Localmente: `pip install -r requirements-dev.txt` e `pyinstaller --onefile --noconsole --name NovelBook --collect-all customtkinter run.py`.
