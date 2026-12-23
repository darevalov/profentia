import random
from collections import Counter

import docx
from docx.oxml.ns import qn

from document_builder import OTRAS_HOJAS, PRIMERA_HOJA, SUBTOTAL, agrupar, alto, repartir

ps = [dict(enunciado="e" * (40 + n * 5), correcta="ok", distractores=["x", "y", "z"]) for n in range(30)]
repartir(ps, random.Random(1))
assert all(p["alternativas"]["ABCD".index(p["letra"])] == "ok" for p in ps)
assert sorted(Counter(p["letra"] for p in ps).values()) == [7, 7, 8, 8]
gs = agrupar(ps)
assert [p for g in gs for p in g] == ps
assert all(sum(map(alto, g)) + SUBTOTAL <= (OTRAS_HOJAS if i else PRIMERA_HOJA) for i, g in enumerate(gs))

# la plantilla debe conservar hoja carta y las reglas que impiden cortar una pregunta
d = docx.Document("plantillas/lenguaje/lecturas_complementarias/template.docx")
assert (round(d.sections[0].page_width.inches, 2), round(d.sections[0].page_height.inches, 2)) == (8.5, 11)
for p in d.paragraphs:
    if "q.enunciado" in p.text or "{{ a }}" in p.text:
        assert p.paragraph_format.keep_with_next and p.paragraph_format.keep_together, p.text
# un encabezado con ajuste cuadrado empuja a la derecha la primera pregunta de cada hoja
for h in (d.sections[0].header, d.sections[0].first_page_header):
    assert not list(h._element.iter(qn("wp:wrapSquare")))
print("ok")
