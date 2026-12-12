"""Portable tabular exports. Escape active HTML and spreadsheet cells."""

import csv
import html
import json
import textwrap
from pathlib import Path

FORMATS = ["html", "json", "csv", "pdf", "txt", "xlsx"]


def cell(v):
    s = str(v if v is not None else "")
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def write(rows: list[dict], path: Path) -> Path:
    if not rows:
        raise ValueError("Nothing to export")
    ext = path.suffix[1:].lower()
    keys = list(rows[0])
    if ext not in FORMATS:
        raise ValueError("Choose " + ", ".join(FORMATS))
    with path.open("xb") as f:
        try:
            if ext == "pdf":
                from reportlab.pdfgen.canvas import Canvas

                pdf = Canvas(f)
                y = 800
                for row in rows:
                    for k, v in row.items():
                        for line in textwrap.wrap(f"{k}: {v}", 88):
                            if y < 45:
                                pdf.showPage()
                                y = 800
                            pdf.setFont("Courier", 9)
                            pdf.drawString(42, y, line)
                            y -= 12
                    y -= 12
                pdf.save()
            elif ext == "xlsx":
                from openpyxl import Workbook

                book = Workbook(write_only=True)
                sheet = book.create_sheet("WA-RecoverX")
                sheet.append(keys)
                for row in rows:
                    sheet.append([cell(row[k]) for k in keys])
                book.save(f)
            elif ext == "csv":
                from io import TextIOWrapper

                stream = TextIOWrapper(f, encoding="utf-8-sig", newline="")
                writer = csv.writer(stream)
                writer.writerow(keys)
                for row in rows:
                    writer.writerow([cell(row[k]) for k in keys])
                stream.flush()
                stream.detach()
            elif ext == "html":
                f.write(
                    b"<!doctype html><meta charset=utf-8><title>WA-RecoverX</title><style>body{background:#091423;color:#def;font:15px system-ui;padding:28px}th,h1{color:#54efac}td,th{padding:10px;text-align:left;border-bottom:1px solid #29415b;white-space:pre-wrap;overflow-wrap:anywhere;min-width:9em}</style><h1>WA-RecoverX</h1><table>"
                )

                def line(values, tag):
                    f.write(
                        (
                            "<tr>"
                            + "".join(
                                f"<{tag}>{html.escape(str(v))}</{tag}>" for v in values
                            )
                            + "</tr>"
                        ).encode()
                    )

                line(keys, "th")
                for row in rows:
                    line(row.values(), "td")
                f.write(b"</table>")
            elif ext == "json":
                f.write(json.dumps(rows, ensure_ascii=False, indent=2).encode())
            else:
                for row in rows:
                    f.write(
                        (
                            "\n".join(f"{k}: {v}" for k, v in row.items()) + "\n\n"
                        ).encode()
                    )
        except BaseException:
            f.close()
            path.unlink(missing_ok=True)
            raise
    return path
