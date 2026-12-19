#!/usr/bin/env python3
"""Contrôles structurels DOCX et texte PDF du rapport final."""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import zipfile
from docx import Document
from lxml import etree

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def check(docx, pdf=None):
    doc = Document(docx)
    with zipfile.ZipFile(docx) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        instructions = root.xpath("//w:instrText/text()", namespaces=NS)
        text = " ".join(root.xpath("//w:t/text()", namespaces=NS))
        assert len(doc.tables) == 10, "Dix tableaux attendus, abréviations incluses"
        assert len(doc.inline_shapes) == 22, "Logo et vingt et une figures attendus"
        assert sum(bool(re.search(r"\bSEQ Figure\b", s)) for s in instructions) == 21
        assert sum(bool(re.search(r"\bSEQ Tableau\b", s)) for s in instructions) == 9
        tocs = [s for s in instructions if re.search(r"\bTOC\b", s)]
        assert len(tocs) == 3, f"Trois listes automatiques attendues, trouvées : {len(tocs)}"
        names = root.xpath("//w:bookmarkStart/@w:name", namespaces=NS)
        assert len(names) == len(set(names)), "Signets dupliqués"
        for s in instructions:
            ref = re.search(r"(?<!PAGE)\bREF\s+([^\s\\]+)", s)
            if ref:
                assert ref[1] in names, "Renvoi sans cible : "+ref[1]
        formats = root.xpath("//w:sectPr/w:pgNumType/@w:fmt", namespaces=NS)
        assert "lowerRoman" in formats, "Pagination romaine absente"
        for banned in (r"\[À", r"\[Texte", r"\[Liste", r"\[\[", r"D-108",
                       r"G-09", r"\b270\b", r"ICCN-\[", r"Nissrin",
                       r"Modèle pédagogique", r"Reference source not found", r"Error!"):
            assert not re.search(banned, text, re.I), banned
        for value in ("Tarik Khoumri", "Aya Ouzarf", "Ayoub El Hardi",
                      "Nisrine Achir", "Pr. Abdellah OUAGUID", "20/12/2026", "1.0.0"):
            assert value in text, "Mention absente : "+value
        # Les titres du corps ne doivent pas avoir été ajoutés deux fois.
        headings = [p.text for p in doc.paragraphs if p.style.name.lower().startswith("heading")]
        duplicates = [t for t, n in Counter(headings).items() if n > 1]
        assert not duplicates, duplicates
    if pdf:
        info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
        pages = int(re.search(r"Pages:\s+(\d+)", info)[1])
        assert 40 <= pages <= 60, f"{pages} pages : hors cible"
        raw = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
        figure_list = raw.split("Liste des figures", 1)[1].split("Liste des tableaux", 1)[0]
        table_list = raw.split("Liste des tableaux", 1)[1].split("Liste des abréviations", 1)[0]
        assert len(re.findall(r"Figure\s+\d+\s*[–—-]", figure_list)) == 21
        assert len(re.findall(r"Tableau\s+\d+\s*[–—-]", table_list)) == 9
        assert "/dossiers" in raw and "Nginx" in raw and "intercept" in raw
        print(f"PDF : {pages} pages; listes 21 figures / 9 tableaux renseignées.")
    print("DOCX : structure, champs, signets, renvois et mentions finales vérifiés.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    check(args.docx, args.pdf)
