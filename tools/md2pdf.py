#!/usr/bin/env python3
"""
md2pdf — Converte um arquivo Markdown (.md) para PDF usando Playwright.

Usa a lib `markdown` para gerar HTML e Playwright (Edge/Chromium) para
renderizar e imprimir em PDF com qualidade de navegador.

Uso:
    python tools/md2pdf.py <arquivo.md> [--output <arquivo.pdf>]

Dependências (pip):
    markdown
    playwright   (já instalado no workspace)
"""

import argparse
import datetime
import re
import sys
import textwrap
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent

try:
    import markdown
except ImportError:
    print("❌ Biblioteca 'markdown' não encontrada. Instale com:  pip install markdown")
    sys.exit(1)

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("❌ Playwright não encontrado. Instale com:  pip install playwright && playwright install")
    sys.exit(1)


# ── CSS para o PDF ────────────────────────────────────────────────────────────

CSS = textwrap.dedent("""\
    @page {
        size: A4;
        margin: 18mm 15mm 18mm 15mm;
    }
    body {
        font-family: "Segoe UI", Calibri, Arial, sans-serif;
        font-size: 11px;
        line-height: 1.5;
        color: #1a1a1a;
    }
    h1 {
        font-size: 20px;
        border-bottom: 2px solid #0078d4;
        padding-bottom: 6px;
        margin-top: 0;
        color: #0078d4;
    }
    h2 {
        font-size: 16px;
        border-bottom: 1px solid #ddd;
        padding-bottom: 4px;
        margin-top: 24px;
        color: #0078d4;
        page-break-after: avoid;
        break-after: avoid;
        page-break-inside: avoid;
        break-inside: avoid;
        orphans: 5;
        widows: 5;
    }
    h2::before {
        content: "";
        display: block;
        height: 100px;
        margin-bottom: -100px;
    }
    h3 {
        font-size: 13px;
        margin-top: 18px;
        color: #333;
        page-break-after: avoid;
        break-after: avoid;
        page-break-inside: avoid;
        break-inside: avoid;
        orphans: 5;
        widows: 5;
    }
    h3::before {
        content: "";
        display: block;
        height: 100px;
        margin-bottom: -100px;
    }
    h4 {
        font-size: 12px;
        margin-top: 14px;
        color: #555;
        page-break-after: avoid;
        break-after: avoid;
        page-break-inside: avoid;
        break-inside: avoid;
        orphans: 5;
        widows: 5;
    }
    h4::before {
        content: "";
        display: block;
        height: 100px;
        margin-bottom: -100px;
    }
    p {
        orphans: 3;
        widows: 3;
    }
    table {
        border-collapse: collapse;
        width: 100%;
        margin: 10px 0;
        font-size: 10px;
        page-break-inside: avoid;
    }
    th, td {
        border: 1px solid #ccc;
        padding: 5px 8px;
        text-align: left;
        vertical-align: top;
    }
    th {
        background-color: #0078d4;
        color: white;
        font-weight: 600;
    }
    tr:nth-child(even) {
        background-color: #f5f5f5;
    }
    blockquote {
        border-left: 4px solid #0078d4;
        margin: 10px 0;
        padding: 8px 14px;
        background: #f0f6ff;
        color: #333;
        page-break-inside: avoid;
    }
    code {
        background: #f0f0f0;
        padding: 1px 4px;
        border-radius: 3px;
        font-size: 10px;
    }
    pre {
        background: #f5f5f5;
        padding: 10px;
        border-radius: 4px;
        overflow-x: auto;
        font-size: 10px;
    }
    hr {
        border: none;
        border-top: 1px solid #ddd;
        margin: 16px 0;
    }
    a {
        color: #0078d4;
        text-decoration: none;
    }
    ul, ol {
        padding-left: 22px;
    }
    li {
        margin-bottom: 3px;
    }
    strong {
        color: #111;
    }
    img {
        max-width: 100%;
        height: auto;
        display: block;
        margin: 8px auto;
    }
    .footnote {
        font-size: 9px;
        color: #555;
        border-top: 1px solid #ddd;
        margin-top: 24px;
        padding-top: 8px;
    }
    .footnote ol {
        padding-left: 18px;
        margin: 4px 0;
    }
    .footnote li {
        margin-bottom: 4px;
        line-height: 1.4;
    }
    sup {
        font-size: 8px;
        vertical-align: super;
        color: #0078d4;
    }
    sup a {
        color: #0078d4;
        text-decoration: none;
    }
    .cover-page {
        min-height: 230mm;
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: flex-start;
        padding: 60px 40px;
        page-break-after: always;
        break-after: always;
    }
    .cover-logo { margin-bottom: 16px; }
    .cover-brand {
        font-size: 22px;
        font-weight: 600;
        color: #0078d4;
        margin: 0 0 12px 0;
    }
    .cover-divider {
        border: none;
        border-top: 2px solid #0078d4;
        width: 60px;
        margin: 0 0 32px 0;
    }
    .cover-title {
        font-size: 28px;
        color: #0078d4;
        font-weight: 700;
        margin: 0 0 8px 0;
        line-height: 1.2;
        page-break-after: avoid;
        break-after: avoid;
    }
    .cover-author {
        margin-top: 40px;
        font-size: 12px;
        color: #333;
    }
""")


_MONTH_PT = {
    "January": "janeiro", "February": "fevereiro", "March": "março",
    "April": "abril", "May": "maio", "June": "junho",
    "July": "julho", "August": "agosto", "September": "setembro",
    "October": "outubro", "November": "novembro", "December": "dezembro",
}


def load_user_profile() -> dict:
    """Lê datastore/user.md e retorna dict com 'name' e 'email'."""
    profile_path = WORKSPACE_ROOT / "datastore" / "user.md"
    if not profile_path.exists():
        return {}
    result = {}
    for line in profile_path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(name|email)\s*:\s*(.+)$", line.strip())
        if m:
            result[m.group(1)] = m.group(2).strip()
    return result


def make_cover_html(title: str, subtitle: str, author: str, email: str, date_str: str) -> str:
    """Gera bloco HTML da capa do documento."""
    ms_logo = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 21 21" width="72" height="72">'
        '<rect x="0" y="0" width="10" height="10" fill="#f25022"/>'
        '<rect x="11" y="0" width="10" height="10" fill="#7fba00"/>'
        '<rect x="0" y="11" width="10" height="10" fill="#00a4ef"/>'
        '<rect x="11" y="11" width="10" height="10" fill="#ffb900"/>'
        '</svg>'
    )
    subtitle_html = f"<p style='font-size:14px;color:#555;margin:6px 0 0 0'>{subtitle}</p>" if subtitle else ""
    email_html = f"<p style='margin:2px 0;color:#0078d4'>{email}</p>" if email else ""
    return (
        '<div class="cover-page">'
        f'<div class="cover-logo">{ms_logo}</div>'
        '<p class="cover-brand">Microsoft</p>'
        '<hr class="cover-divider">'
        f'<h1 class="cover-title">{title}</h1>'
        f'{subtitle_html}'
        '<div class="cover-author">'
        f'<p style="margin:0;font-weight:bold">{author}</p>'
        f'{email_html}'
        f'<p style="margin:6px 0 0 0;color:#777">{date_str}</p>'
        '</div>'
        '</div>'
    )


def make_header_template(title: str) -> str:
    """Gera HTML do cabeçalho flutuante para Playwright."""
    ms_logo = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 21 21" '
        'width="12" height="12" style="margin-right:5px;vertical-align:middle">'
        '<rect x="0" y="0" width="10" height="10" fill="#f25022"/>'
        '<rect x="11" y="0" width="10" height="10" fill="#7fba00"/>'
        '<rect x="0" y="11" width="10" height="10" fill="#00a4ef"/>'
        '<rect x="11" y="11" width="10" height="10" fill="#ffb900"/>'
        '</svg>'
    )
    return (
        '<div style="width:100%;box-sizing:border-box;padding:0 15mm 3px 15mm;'
        'font-family:Arial,sans-serif;font-size:8px;color:#333;'
        'border-bottom:1.5px solid #0078d4;">'
        f'<span style="float:left">{ms_logo}'
        f'<b style="color:#0078d4">Microsoft</b> &mdash; {title}</span>'
        '<span style="float:right;color:#666;font-style:italic">Confidencial &mdash; uso interno</span>'
        '<div style="clear:both"></div>'
        '</div>'
    )


def make_footer_template() -> str:
    """Gera HTML do rodapé flutuante para Playwright."""
    return (
        '<div style="width:100%;box-sizing:border-box;padding:3px 15mm 0 15mm;'
        'font-family:Arial,sans-serif;font-size:8px;color:#666;'
        'border-top:1px solid #ddd;">'
        '<span style="float:left;font-style:italic">Confidencial &mdash; uso interno Microsoft</span>'
        '<span style="float:right"><span class="pageNumber"></span> / <span class="totalPages"></span></span>'
        '<div style="clear:both"></div>'
        '</div>'
    )


def md_to_html(md_path: Path) -> str:
    """Lê o arquivo .md e retorna HTML completo com CSS embutido."""
    md_text = md_path.read_text(encoding="utf-8")

    extensions = [
        "tables",
        "fenced_code",
        "attr_list",
        "md_in_html",
        "sane_lists",
        "smarty",
        "footnotes",
    ]

    body_html = markdown.markdown(md_text, extensions=extensions)

    html = textwrap.dedent(f"""\
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
        <meta charset="UTF-8">
        <style>{CSS}</style>
    </head>
    <body>
    {body_html}
    </body>
    </html>
    """)
    return html


def html_to_pdf(
    html: str,
    pdf_path: Path,
    md_path: Path,
    header_template: str = "",
    footer_template: str = "",
    display_header_footer: bool = False,
) -> None:
    """Renderiza HTML com Playwright (Chromium) e gera PDF.

    Salva o HTML em arquivo temporário ao lado do .md para que caminhos
    relativos de imagens (ex. ``../charts/*.png``) sejam resolvidos
    corretamente pelo Chromium via protocolo ``file://``.
    """
    tmp_html = md_path.resolve().parent / f".~tmp_{md_path.stem}.html"
    top_margin = "25mm" if display_header_footer else "18mm"
    bot_margin = "22mm" if display_header_footer else "18mm"
    try:
        tmp_html.write_text(html, encoding="utf-8")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(tmp_html.as_uri(), wait_until="networkidle")
            page.pdf(
                path=str(pdf_path),
                format="A4",
                margin={"top": top_margin, "right": "15mm", "bottom": bot_margin, "left": "15mm"},
                display_header_footer=display_header_footer,
                header_template=header_template if display_header_footer else "<span></span>",
                footer_template=footer_template if display_header_footer else "<span></span>",
                print_background=True,
            )
            browser.close()
    finally:
        if tmp_html.exists():
            tmp_html.unlink()


def main():
    parser = argparse.ArgumentParser(
        description="Converte Markdown (.md) para PDF usando Playwright."
    )
    parser.add_argument("input", help="Caminho do arquivo .md")
    user = load_user_profile()

    parser.add_argument(
        "--output", "-o",
        help="Caminho do PDF de saída (padrão: mesmo nome com .pdf)",
        default=None,
    )
    parser.add_argument(
        "--title",
        help="Título do documento (ativa cabeçalho/rodapé flutuante)",
        default=None,
    )
    parser.add_argument(
        "--subtitle",
        help="Subtítulo (exibido na capa, opcional)",
        default=None,
    )
    parser.add_argument(
        "--author",
        help="Nome do autor (padrão: datastore/user.md)",
        default=user.get("name", ""),
    )
    parser.add_argument(
        "--email",
        help="Email do autor (padrão: datastore/user.md)",
        default=user.get("email", ""),
    )
    parser.add_argument(
        "--cover",
        action="store_true",
        help="Inserir capa (requer --title)",
    )
    args = parser.parse_args()

    md_path = Path(args.input)
    if not md_path.exists():
        print(f"❌ Arquivo não encontrado: {md_path}")
        sys.exit(1)
    if not md_path.suffix.lower() == ".md":
        print(f"⚠️  Arquivo não parece ser Markdown: {md_path}")

    if args.output:
        pdf_path = Path(args.output)
    else:
        pdf_path = md_path.with_suffix(".pdf")

    print(f"📄 Input:  {md_path}")
    print(f"📑 Output: {pdf_path}")
    print(f"⏳ Convertendo...")

    html = md_to_html(md_path)

    use_header = bool(args.title)
    header_tmpl = make_header_template(args.title) if use_header else ""
    footer_tmpl = make_footer_template() if use_header else ""

    if args.cover and args.title:
        date_str = datetime.date.today().strftime("%d de %B de %Y")
        for en, pt in _MONTH_PT.items():
            date_str = date_str.replace(en, pt)
        cover_html = make_cover_html(
            args.title, args.subtitle or "",
            args.author, args.email, date_str,
        )
        html = html.replace("<body>", f"<body>\n{cover_html}", 1)

    html_to_pdf(html, pdf_path, md_path,
                header_template=header_tmpl,
                footer_template=footer_tmpl,
                display_header_footer=use_header)

    size_kb = pdf_path.stat().st_size / 1024
    print(f"✅ PDF gerado: {pdf_path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
