"""Uso: python document_builder.py datos.json libro.pdf  ->  salida/prueba.docx y salida/pauta.docx"""
import copy, io, json, math, random, re, sys
from pathlib import Path

import docx
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt
from docxtpl import DocxTemplate
from pypdf import PdfReader

# habilidades de lectura del currículum chileno; la prueba las presenta en este orden
HABILIDADES = ["Localizar información", "Interpretar", "Relacionar", "Reflexionar"]
LINEA = 12.65  # pt, Arial 11 a interlineado simple
# shortcut: alto estimado por cantidad de caracteres, medir con la fuente real si las hojas quedan mal repartidas
PRIMERA_HOJA, OTRAS_HOJAS, SUBTOTAL = 322, 644, 15


def alto(p):
    lineas = lambda texto: math.ceil(len(texto) / 70)
    return 12 + LINEA * (2 + lineas(p["enunciado"]) + sum(map(lineas, p["alternativas"])))


def agrupar(preguntas):
    """Reparte las preguntas en hojas, para que cada subtotal corresponda a su hoja."""
    grupos, libre = [[]], PRIMERA_HOJA - SUBTOTAL
    for p in preguntas:
        if grupos[-1] and alto(p) > libre:
            grupos.append([])
            libre = OTRAS_HOJAS - SUBTOTAL
        grupos[-1].append(p)
        libre -= alto(p)
    return grupos


def repartir(preguntas, azar):
    """Ubica las correctas en A-D en cantidades parejas y sin tres letras iguales seguidas."""
    letras = [i % 4 for i in range(len(preguntas))]
    azar.shuffle(letras)
    while any(a == b == c for a, b, c in zip(letras, letras[1:], letras[2:])):
        azar.shuffle(letras)
    for p, i in zip(preguntas, letras):
        p["alternativas"] = azar.sample(p["distractores"], 3)
        p["alternativas"].insert(i, p["correcta"])
        p["letra"] = "ABCD"[i]


def revisar(datos, paginas):
    limpiar = lambda s: re.sub(r"\s+", " ", s)
    errores = []
    for n, p in enumerate(datos["preguntas"] + datos["desarrollo"], 1):
        # sin cita no hay nada que comprobar: las preguntas escritas a mano pueden no tenerla
        if p["cita"].strip() and (not 1 <= (p["pagina"] or 0) <= len(paginas)
                                  or limpiar(p["cita"]) not in limpiar(paginas[p["pagina"] - 1])):
            errores.append(f"{n}: la cita no está en la página {p['pagina']}")
        if "correcta" in p and (len(p["distractores"]) != 3 or len({p["correcta"], *p["distractores"]}) != 4):
            errores.append(f"{n}: debe tener 4 alternativas distintas")
    if errores:
        raise ValueError("\n".join(errores))


def tabla(doc, titulos, anchos, filas):
    t = doc.add_table(rows=0, cols=len(titulos), style="Table Grid")
    t.autofit = False
    for i, fila in enumerate([titulos, *filas]):
        r = t.add_row()
        r._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        if i == 0:
            r._tr.trPr.append(OxmlElement("w:tblHeader"))
        for celda, ancho, texto in zip(r.cells, anchos, fila):
            celda.width = Inches(ancho)
            celda.paragraphs[0].add_run(str(texto)).bold = i == 0


def respaldo(p):
    return f"{p['capitulo']}: “{p['cita']}”" if p["cita"].strip() else p["capitulo"]


def pauta(datos, total, destino):
    doc = docx.Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Inches(8.5), Inches(11)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(0.8)
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Arial", Pt(9)
    doc.add_heading(f"Pauta de corrección: {datos['libro']}", 1)
    doc.add_paragraph(f"{datos['nivel']} · {datos['mes']} · {total} puntos. Uso exclusivo del docente. "
                      "Las páginas corresponden al PDF del libro.")
    doc.add_heading("I. Alternativas (1 punto cada una)", 2)
    tabla(doc, ["N°", "Correcta", "Habilidad", "Pág.", "Respaldo en el libro"], [0.4, 2.4, 0.9, 0.5, 2.7],
          [(n, f"{p['letra']}. {p['correcta']}", p["habilidad"], p["pagina"] or "", respaldo(p))
           for n, p in enumerate(datos["preguntas"], 1)])
    doc.add_heading("II. Desarrollo (6 puntos cada una, según la rúbrica de la prueba)", 2)
    tabla(doc, ["N°", "Respuesta esperada", "Pág.", "Respaldo en el libro"], [0.4, 3.3, 0.5, 2.7],
          [(n, p["esperada"], p["pagina"] or "", respaldo(p))
           for n, p in enumerate(datos["desarrollo"], len(datos["preguntas"]) + 1)])
    doc.save(destino)


def generar(datos, paginas):
    """Devuelve (prueba, pauta) como bytes de .docx; ValueError si las preguntas no pasan la revisión."""
    datos = copy.deepcopy(datos)
    revisar(datos, paginas)
    preguntas = datos["preguntas"]
    preguntas.sort(key=lambda p: HABILIDADES.index(p["habilidad"]))  # estable: respeta el orden dentro de cada una
    repartir(preguntas, random.Random(datos.get("semilla", datos["libro"])))  # sin semilla: pruebas anteriores
    total = len(preguntas) + 6 * len(datos["desarrollo"])
    mitad = math.ceil(len(preguntas) / 2)
    filas = [(n, n + mitad if n + mitad <= len(preguntas) else None) for n in range(1, mitad + 1)]
    prueba, correccion = io.BytesIO(), io.BytesIO()
    t = DocxTemplate(Path(__file__).parent / "plantillas/lenguaje/lecturas_complementarias/template.docx")
    t.render({**datos, "grupos": agrupar(preguntas), "filas": filas, "puntaje_total": total}, autoescape=True)
    t.save(prueba)
    pauta(datos, total, correccion)
    return prueba.getvalue(), correccion.getvalue()


def main(ruta_datos, ruta_libro):
    datos = json.loads(Path(ruta_datos).read_text())
    try:
        prueba, correccion = generar(datos, [p.extract_text() for p in PdfReader(ruta_libro).pages])
    except ValueError as e:
        sys.exit(str(e))
    Path("salida").mkdir(exist_ok=True)
    Path("salida/prueba.docx").write_bytes(prueba)
    Path("salida/pauta.docx").write_bytes(correccion)


if __name__ == "__main__":
    main(*sys.argv[1:])
