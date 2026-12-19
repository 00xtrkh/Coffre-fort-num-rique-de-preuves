#!/usr/bin/env python3
"""Actualise les champs via une instance LibreOffice UNO locale.

À lancer avec /usr/bin/python3 (module python3-uno), après ouverture d'une
instance soffice acceptant les connexions sur 127.0.0.1:2002.
Le PDF de contrôle reste par défaut hors du dépôt, dans /tmp/opencode.
"""
import argparse
from pathlib import Path
import uno
from com.sun.star.beans import PropertyValue


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pdf", type=Path, default=Path(
        "/tmp/opencode/Rapport_Coffre-fort_numerique_de_preuves_v1.0.0_controle.pdf"))
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Utiliser un fichier de sortie distinct, puis vérifier le rendu.")
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    try:
        ctx = resolver.resolve(
            "uno:socket,host=127.0.0.1,port=2002;urp;StarOffice.ComponentContext")
    except Exception as exc:
        raise SystemExit("LibreOffice UNO indisponible sur le port 2002.") from exc
    desktop = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", ctx)
    doc = desktop.loadComponentFromURL(
        uno.systemPathToFileUrl(str(args.source.resolve())), "_blank", 0,
        (prop("Hidden", True),))
    if doc is None:
        raise SystemExit("Impossible d’ouvrir le document source.")
    try:
        indexes = doc.getDocumentIndexes()
        if indexes.getCount() != 3:
            raise ValueError("Trois index attendus : matières, figures et tableaux.")
        # Plusieurs passes prennent en compte les décalages dus aux index.
        for _ in range(3):
            doc.getTextFields().refresh()
            for i in range(indexes.getCount()):
                indexes.getByIndex(i).update()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.pdf.parent.mkdir(parents=True, exist_ok=True)
        doc.storeToURL(uno.systemPathToFileUrl(str(args.output.resolve())),
                       (prop("FilterName", "MS Word 2007 XML"),))
        doc.storeToURL(uno.systemPathToFileUrl(str(args.pdf.resolve())),
                       (prop("FilterName", "writer_pdf_Export"),))
    finally:
        doc.close(True)
    print(args.output)
    print(args.pdf)


if __name__ == "__main__":
    main()
