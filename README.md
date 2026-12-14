# NovelBook

Baixa light novels do [Central Novel](https://centralnovel.com) e gera um EPUB por volume, com capa, autor, série e sumário. Não precisa de Calibre.

## Usar
Baixe o `NovelBook.exe` na aba **Releases** e execute. Preencha a obra, os volumes (nome, capítulo final, capa opcional) e a pasta de destino.

> O nome da obra deve bater com o endereço do site (`centralnovel.com/series/<nome-da-obra>/`).

## Rodar pelo código
```
pip install -r requirements.txt
python run.py
```

## Gerar o EXE (automático)
O GitHub Actions (`.github/workflows/build.yml`) compila o EXE no Windows:
- **Release:** `git tag v1.0.1 && git push --tags` → publica `NovelBook.exe` em Releases.
- **Teste:** aba Actions → *Build EXE* → *Run workflow* → baixe o artefato.

Localmente: `pip install -r requirements-dev.txt` e `pyinstaller --onefile --noconsole --name NovelBook --collect-all customtkinter run.py`.
