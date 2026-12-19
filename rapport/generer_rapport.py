#!/usr/bin/env python3
"""Remplit directement le modèle PFM v2.0.0, sans modifier son original.

python generer_rapport.py --template /chemin/modele.docx --output rapport.docx
Les index, SEQ, REF et PAGE doivent ensuite être actualisés par Word ou UNO.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image
from chapitres import (
    c00_liminaires as c00, c01_cadrage as c01, c02_etude as c02,
    c03_conception as c03, c04_realisation as c04, c05_evaluation as c05,
    c06_fin as c06,
)

HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = Path.home()/"Downloads/Modele_Rapport_PFM_Biometrie_ICCN_v2.0.0.docx"
DEFAULT_OUTPUT = HERE/"Rapport_Coffre-fort_numerique_de_preuves.docx"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TOKEN = re.compile(r"\[\[(fig|tab):([a-z0-9_]+)\]\]")


def element(tag, **attrs):
    el = OxmlElement("w:"+tag)
    for key, value in attrs.items():
        el.set(qn("w:"+key), str(value))
    return el


def field(p, instruction, cached):
    p.add_run()._r.append(element("fldChar", fldCharType="begin"))
    text = element("instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = " "+instruction+" "
    p.add_run()._r.append(text)
    p.add_run()._r.append(element("fldChar", fldCharType="separate"))
    p.add_run(str(cached))
    p.add_run()._r.append(element("fldChar", fldCharType="end"))


def cover_text(node, text, doc):
    p = Paragraph(node, doc._body)
    rpr = deepcopy(p.runs[0]._r.rPr) if p.runs and p.runs[0]._r.rPr is not None else None
    p.clear()
    r = p.add_run(text)
    if rpr is not None:
        r._r.insert(0, rpr)
    r.font.name = "Times New Roman"


class Report:
    def __init__(self, template):
        self.doc = Document(template)
        self.body = self.doc.element.body
        self.original = list(self.body)
        if len(self.original) != 251:
            raise ValueError("Le modèle ne correspond pas à la structure v2.0.0 attendue (251 éléments).")
        self.tables = list(self.doc.tables)
        self.table_captions = dict(zip(range(1, 10), (self.original[i] for i in
                                  [115, 121, 164, 170, 205, 212, 218, 221, 240])))
        self.figure_caption = self.original[154]
        self.bookmark_id = 1000
        self.figures = {}
        self.table_numbers = {}
        self.counts = {"Figure": 0, "Tableau": 0}

    def paragraph(self, anchor, style="Normal"):
        p = self.doc.add_paragraph(style=style)
        anchor.addprevious(p._p)
        return p

    def rich_text(self, p, text):
        pos = 0
        for match in TOKEN.finditer(text):
            p.add_run(text[pos:match.start()])
            kind, label = match.groups()
            is_fig = kind == "fig"
            mapping = self.figures if is_fig else self.table_numbers
            p.add_run("figure " if is_fig else "tableau ")
            field(p, f"REF {'fig' if is_fig else 'tab'}_{label} \\h", mapping[label])
            pos = match.end()
        p.add_run(text[pos:])

    def caption(self, node, kind, title, label):
        p = Paragraph(node, self.doc._body)
        p.clear()
        p.style = self.doc.styles["Caption"]
        fmt = p.paragraph_format
        fmt.first_line_indent = Cm(0)
        fmt.line_spacing = 1
        fmt.space_before = Pt(4)
        fmt.space_after = Pt(8)
        fmt.keep_with_next = kind == "Tableau"
        fmt.keep_together = True
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.counts[kind] += 1
        number = self.counts[kind]
        p.add_run(kind+" ")
        self.bookmark_id += 1
        name = ("fig_" if kind == "Figure" else "tab_")+label
        p._p.append(element("bookmarkStart", id=self.bookmark_id, name=name))
        field(p, f"SEQ {kind} \\* ARABIC", number)
        p._p.append(element("bookmarkEnd", id=self.bookmark_id))
        p.add_run(" – "+title)
        return p

    def fill_table(self, table, headers, rows):
        if len(table.columns) != len(headers):
            raise ValueError(f"Colonnes du modèle incompatibles : {headers}")
        first = deepcopy(table.rows[0]._tr)
        sample = deepcopy(table.rows[1]._tr)
        for row in list(table._tbl.findall(qn("w:tr"))):
            table._tbl.remove(row)
        table._tbl.append(first)
        for _ in rows:
            table._tbl.append(deepcopy(sample))
        table.autofit = False
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, (row, values) in enumerate(zip(table.rows, [headers]+rows)):
            if len(values) != len(headers):
                raise ValueError("Ligne de tableau incomplète")
            props = row._tr.get_or_add_trPr()
            for child in list(props):
                if child.tag in (qn("w:tblHeader"), qn("w:cantSplit")):
                    props.remove(child)
            props.append(element("cantSplit"))
            if i == 0:
                props.append(element("tblHeader"))
            for cell, value in zip(row.cells, values):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                tcpr = cell._tc.get_or_add_tcPr()
                for shd in list(tcpr.findall(qn("w:shd"))):
                    tcpr.remove(shd)
                tcpr.append(element("shd", fill="17334C" if i == 0 else ("F1F4F6" if i % 2 == 0 else "FFFFFF")))
                cell.text = str(value)
                for p in cell.paragraphs:
                    p.style = self.doc.styles["Compact"]
                    f = p.paragraph_format
                    f.first_line_indent = Cm(0)
                    f.line_spacing = 1.05
                    f.space_before = Pt(3)
                    f.space_after = Pt(3)
                    f.keep_with_next = False
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for run in p.runs:
                        run.font.name = "Times New Roman"
                        run.font.size = Pt(9.5)
                        run.bold = i == 0
                        run.font.color.rgb = RGBColor.from_string("FFFFFF" if i == 0 else "222222")

    def blocks(self, blocks, anchor):
        for block in blocks:
            typ = block["type"]
            if typ in ("p", "h3", "bullet", "number", "code"):
                p = self.paragraph(anchor)
                f = p.paragraph_format
                f.widow_control = True
                if typ == "p":
                    self.rich_text(p, block["text"])
                    if block.get("reference"):
                        f.keep_together = True
                        f.first_line_indent = Cm(0)
                        f.space_after = Pt(0)
                elif typ == "code":
                    f.first_line_indent = Cm(0)
                    f.line_spacing = 1
                    f.space_before = Pt(5)
                    f.space_after = Pt(8)
                    f.keep_together = True
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    r = p.add_run(block["text"])
                    r.font.name = "Courier New"
                    r.font.size = Pt(9)
                else:
                    f.first_line_indent = Cm(0)
                    if typ == "h3":
                        f.keep_with_next = True
                        f.space_before = Pt(9)
                        p.add_run(block["text"]).bold = True
                    else:
                        f.left_indent = Cm(.5)
                        self.rich_text(p, "• "+block["text"])
            elif typ == "fig":
                file = HERE/"figures"/block["file"]
                if not file.exists():
                    raise FileNotFoundError(file)
                with Image.open(file) as im:
                    width, height = im.size
                cm = min(block.get("width", 15), block.get("max_height", 11)*width/height)
                p = self.paragraph(anchor)
                f = p.paragraph_format
                f.first_line_indent = Cm(0)
                f.line_spacing = 1
                f.space_before = Pt(6)
                f.space_after = Pt(0)
                f.keep_with_next = True
                f.keep_together = True
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                shape = p.add_run().add_picture(str(file), width=Cm(cm))
                shape._inline.docPr.set("descr", block["caption"])
                if block["label"] == "architecture":
                    node = self.figure_caption
                    anchor.addprevious(node)
                else:
                    node = self.paragraph(anchor, "Caption")._p
                self.caption(node, "Figure", block["caption"], block["label"])
            elif typ == "table":
                index = block["template"]
                node = self.table_captions[index]
                anchor.addprevious(node)
                self.caption(node, "Tableau", block["caption"], block["label"])
                table = self.tables[index]
                self.fill_table(table, block["headers"], block["rows"])
                anchor.addprevious(table._tbl)
                # Paragraphe de séparation minimal après le tableau.
                p = self.paragraph(anchor, "Compact")
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1
                p.add_run().font.size = Pt(2)
            else:
                raise ValueError(typ)

    def replace_section(self, start, end, blocks):
        a, b = self.original[start], self.original[end]
        node = a.getnext()
        while node is not b:
            following = node.getnext()
            self.body.remove(node)
            node = following
        self.blocks(blocks, b)

    def format(self):
        styles = self.doc.styles
        normal = styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(12)
        rpr = normal.element.get_or_add_rPr()
        lang = rpr.find(qn("w:lang"))
        if lang is None:
            lang = element("lang")
            rpr.append(lang)
        lang.set(qn("w:val"), "fr-FR")
        f = normal.paragraph_format
        f.line_spacing = 1.5
        f.first_line_indent = Cm(1.25)
        f.space_after = Pt(6)
        f.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for name in ("Heading 1", "Heading 2", "Prelim", "Caption", "Compact", "toc 1", "toc 2"):
            styles[name].font.name = "Times New Roman"
            fonts = styles[name].element.find("./"+qn("w:rPr")+"/"+qn("w:rFonts"))
            if fonts is not None:
                for key in list(fonts.attrib):
                    if key.endswith("Theme"):
                        del fonts.attrib[key]
        for name in ("toc 1", "toc 2"):
            f = styles[name].paragraph_format
            f.line_spacing = 1.05
            f.first_line_indent = Cm(0)
            f.space_after = Pt(5)
            styles[name].font.size = Pt(11)
        defaults = self.doc.styles.element.find(qn("w:docDefaults"))
        if defaults is not None:
            rpr = defaults.find(".//"+qn("w:rPr"))
            if rpr is not None:
                fonts = rpr.find(qn("w:rFonts"))
                if fonts is not None:
                    for key in list(fonts.attrib):
                        del fonts.attrib[key]
                    fonts.set(qn("w:ascii"), "Times New Roman")
                    fonts.set(qn("w:hAnsi"), "Times New Roman")
        for part in self.doc.part.related_parts.values():
            if part.partname.startswith("/word/header"):
                for node in part.element.iter(qn("w:p")):
                    p = Paragraph(node, self.doc._body)
                    if "ICCN-" in p.text:
                        cover_text(node, p.text.replace("ICCN-[XX]", "ICCN-09"), self.doc)
        # Supprimer les indications de pagination de rendu ancien.
        for node in list(self.doc.element.iter(qn("w:lastRenderedPageBreak"))):
            node.getparent().remove(node)
        settings = self.doc.settings.element
        old = settings.find(qn("w:updateFields"))
        if old is not None:
            settings.remove(old)
        settings.append(element("updateFields", val="true"))
        cp = self.doc.core_properties
        cp.title = c00.COVER_TITLE
        cp.author = "Tarik Khoumri; Aya Ouzarf; Ayoub El Hardi; Nisrine Achir"
        cp.subject = "Rapport PFM — ICCN-09 — Référentiel v2.0.0"
        cp.version = "1.0.0"
        cp.last_modified_by = "Groupe ICCN-09"
        cp.created = datetime(2026, 12, 19, tzinfo=timezone.utc)
        cp.modified = cp.created
        cp.comments = "Prototype académique non certifié. Aucune autorisation CNDP revendiquée."

    def build(self, output):
        plan = [
            (99, 102, c00.INTRO_GENERALE),
            (103, 106, c01.I_1), (106, 109, c01.I_2), (109, 112, c01.I_3),
            (112, 118, c01.I_4), (118, 124, c01.I_5), (124, 127, c01.I_6),
            (128, 131, c02.II_1), (131, 134, c02.II_2), (134, 137, c02.II_3),
            (137, 140, c02.II_4), (140, 143, c02.II_5), (143, 146, c02.II_6),
            (147, 150, c03.III_1), (150, 155, c03.III_2), (155, 158, c03.III_3),
            (158, 161, c03.III_4), (161, 167, c03.III_5), (167, 173, c03.III_6),
            (173, 176, c03.III_7),
            (177, 180, c04.IV_1), (180, 183, c04.IV_2), (183, 186, c04.IV_3),
            (186, 189, c04.IV_4), (189, 192, c04.IV_5), (192, 195, c04.IV_6),
            (196, 199, c05.V_1), (199, 202, c05.V_2), (202, 209, c05.V_3),
            (209, 215, c05.V_4), (215, 224, c05.V_5), (224, 227, c05.V_6),
            (227, 230, c05.V_7), (230, 233, c06.CONCLUSION_GENERALE),
            (233, 237, [{"type":"p", "text":"Les sources sont numérotées selon leur première citation. "
                        "Sauf indication contraire, les ressources en ligne ont été consultées le 19 décembre 2026."}]
                       + [{"type":"p", "text":r, "reference":True} for r in c06.BIBLIOGRAPHIE]),
            (239, 243, c06.ANNEXE_A), (243, 246, c06.ANNEXE_B),
            (246, 250, c06.ANNEXE_C),
        ]
        # Nombres en cache pour les renvois avant les légendes cibles.
        nfig = ntab = 0
        for _, _, blocks in plan:
            for b in blocks:
                if b["type"] == "fig":
                    nfig += 1
                    self.figures[b["label"]] = nfig
                elif b["type"] == "table":
                    ntab += 1
                    self.table_numbers[b["label"]] = ntab
        assert nfig == 21 and ntab == 9
        for start, end, blocks in plan:
            self.replace_section(start, end, blocks)
        # Préliminaires : conserver les titres et les champs du modèle.
        for idx, text in [(10,c00.COVER_TITLE), (13,c00.COVER_GROUP), (14,c00.COVER_MEMBERS),
                          (15,c00.COVER_SUPERVISOR), (16,c00.COVER_DATE_VERSION)]:
            cover_text(self.original[idx], text, self.doc)
        for start, end, blocks in [(21,24,c00.REMERCIEMENTS), (28,32,c00.RESUME_FR),
                                  (33,37,c00.ABSTRACT_FR)]:
            self.replace_section(start, end, blocks)
        # Mots-clés ajoutés en style courant, sans inventer de nouveau titre.
        self.blocks([{"type":"p", "text":c00.MOTS_CLES}], self.original[32])
        self.blocks([{"type":"p", "text":c00.MOTS_CLES}], self.original[37])
        self.fill_table(self.tables[0], ["Sigle", "Signification"], c00.ABREVIATIONS)
        for index, cached in ((88, "Liste des figures"), (92, "Liste des tableaux")):
            for text in self.original[index].iter(qn("w:t")):
                text.text = cached
        for idx in (17, 25, 26, 27, 238):
            node = self.original[idx]
            if node.getparent() is self.body:
                self.body.remove(node)
        for node in list(self.body):
            if node.tag == qn("w:p"):
                st = node.find("./"+qn("w:pPr")+"/"+qn("w:pStyle"))
                if st is not None and st.get(qn("w:val")) == "Instruction":
                    self.body.remove(node)
        self.format()
        # Échec explicite plutôt qu'un livrable contenant des indications de modèle.
        visible = "\n".join(t.text or "" for t in self.doc.element.iter(qn("w:t")))
        for pattern in (r"\[À", r"\[Texte", r"\[Liste", r"\[\[", r"D-108", r"G-09",
                        r"\b270\b", r"ICCN-\[", r"Nissrin", r"Modèle pédagogique"):
            if re.search(pattern, visible, re.I):
                raise ValueError("Texte non final détecté : "+pattern)
        if len(self.doc.tables) != 10 or len(self.doc.inline_shapes) != 22:
            raise ValueError("Nombre inattendu de tableaux ou d’images")
        output.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(output)
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.template.resolve() == args.output.resolve():
        parser.error("Le modèle original ne doit pas être écrasé.")
    print(Report(args.template).build(args.output))


if __name__ == "__main__":
    main()
