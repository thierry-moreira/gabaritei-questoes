# -*- coding: utf-8 -*-
"""Valida o PDF e rasteriza páginas/folhas de contato para revisão visual."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

BASE = Path(__file__).resolve().parent
PDF = BASE / "relatorio-auditoria-seguranca.pdf"
OUT = BASE / "verificacao"
REQUIRED = [
    "Resumo executivo",
    "Visão quantitativa",
    "Escopo e metodologia",
    "O que foi verificado e está correto",
    "Tabela de achados",
    "Recomendações priorizadas",
    "Matriz de cobertura de rotas",
    "ISSUES PARA O GITHUB",
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {"pdf": str(PDF), "errors": []}
    errors: list[str] = report["errors"]  # type: ignore[assignment]
    with pymupdf.open(PDF) as doc:
        text = "\n".join(page.get_text() for page in doc)
        report["pages"] = doc.page_count
        report["bytes"] = PDF.stat().st_size
        report["page_details"] = []
        if doc.page_count < 10:
            errors.append(f"Poucas páginas: {doc.page_count}")
        for index, page in enumerate(doc, start=1):
            rect = page.rect
            if abs(rect.width - 595.276) > 1 or abs(rect.height - 841.89) > 1:
                errors.append(f"Página {index} fora de A4: {rect}")
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        x0, y0, x1, y1 = span["bbox"]
                        if x0 < -0.5 or y0 < -0.5 or x1 > rect.width + 0.5 or y1 > rect.height + 0.5:
                            errors.append(f"Texto fora da página {index}: {span['text'][:60]!r}")
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6), alpha=False)
            target = OUT / f"pagina-{index:03d}.png"
            pix.save(target)
            report["page_details"].append({
                "page": index,
                "characters": len(page.get_text()),
                "images": len(page.get_images(full=True)),
                "raster": str(target),
            })
        for heading in REQUIRED:
            if heading not in text:
                errors.append(f"Seção ausente: {heading}")
        for number in range(1, 5):
            if f"--- ISSUE {number} ---" not in text or f"--- FIM ISSUE {number} ---" not in text:
                errors.append(f"Delimitador ausente na issue {number}")
        chart_page = next((p for p in doc if "2. Visão quantitativa" in p.get_text()), None)
        if chart_page is None or len(chart_page.get_images(full=True)) < 2:
            errors.append("Os dois gráficos não foram encontrados na página de visão quantitativa")
        if "15 achados" in text or "1 ACHADO CRÍTICO" in text:
            errors.append("Texto obsoleto do relatório anterior encontrado")
        report["issues"] = len(re.findall(r"^--- ISSUE \d+ ---$", text, re.MULTILINE))
        report["route_rows_present"] = "88 decorators" in text

    images = [Image.open(OUT / f"pagina-{i:03d}.png").convert("RGB")
              for i in range(1, int(report["pages"]) + 1)]
    thumb_w, thumb_h = 420, 594
    for start in range(0, len(images), 6):
        group = images[start:start + 6]
        sheet = Image.new("RGB", (thumb_w * 3, (thumb_h + 30) * 2), "#CBD5E1")
        draw = ImageDraw.Draw(sheet)
        for offset, image in enumerate(group):
            image.thumbnail((thumb_w - 12, thumb_h - 12))
            col, row = offset % 3, offset // 3
            x = col * thumb_w + (thumb_w - image.width) // 2
            y = row * (thumb_h + 30) + 26
            sheet.paste(image, (x, y))
            draw.text((col * thumb_w + 8, row * (thumb_h + 30) + 6),
                      f"Página {start + offset + 1}", fill="#0F172A")
        sheet.save(OUT / f"contato-{start // 6 + 1}.png")
    report["contact_sheets"] = (len(images) + 5) // 6
    (OUT / "validacao.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "page_details"},
                     ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
