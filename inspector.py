import io, json, os, tempfile
from pathlib import Path

import docx
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

pdf = Path("biblioteca/Efraín en la Vega.pdf").read_bytes()
os.environ["BIBLIOTECA"] = biblioteca = tempfile.mkdtemp()
os.environ["PRUEBAS"] = pruebas = tempfile.mkdtemp()


def abrir():
    return AppTest.from_file("app.py", default_timeout=60).run()


def pulsar(at, etiqueta):
    next(b for b in at.button if b.label == etiqueta).click().run()
    assert not at.exception, at.exception


def por_etiqueta(widgets, etiqueta):
    return [w for w in widgets if w.label == etiqueta]


def subir(nombre, contenido):
    at = abrir()
    at.selectbox[0].set_value("Subir un libro nuevo…").run()
    at.file_uploader[0].upload(nombre, contenido, "application/pdf")
    return at.run()


def terminadas():
    return sorted(Path(pruebas).rglob("*.docx"))


# biblioteca: un libro dañado o con nombre repetido no entra ni reemplaza
assert subir("Libro.pdf", pdf).selectbox[0].value == "Libro.pdf"
assert "No se pudo leer" in subir("roto.pdf", b"nada").error[0].value
assert "Ya hay otro libro" in subir("Libro.pdf", pdf + b"\n").error[0].value
assert os.listdir(biblioteca) == ["Libro.pdf"]

# prueba nueva: los datos se piden uno a uno
at = abrir()
pulsar(at, "Crear una prueba nueva")
at.selectbox[0].set_value("mayo")
pulsar(at, "Siguiente")
at.selectbox[0].set_value("5° Básicos")
pulsar(at, "Siguiente")
pulsar(at, "Siguiente")  # objetivo
at.number_input[0].set_value(2)
pulsar(at, "Siguiente")
pulsar(at, "Atrás")
assert at.number_input[0].value == 2  # volver no pierde lo ya respondido
pulsar(at, "Siguiente")
at.number_input[0].set_value(1)
pulsar(at, "Crear las preguntas")
assert len(at.expander) == 3 and not list(Path(pruebas).rglob("*.json"))

pulsar(at, "Guardar prueba")
assert "pregunta 1, pregunta 2, pregunta 3" in at.error[0].value and not terminadas()

# escribir guarda un borrador que se puede retomar
por_etiqueta(at.text_input, "Pregunta")[0].set_value("¿Primera?").run()
otra = abrir()
assert "borrador" in otra.markdown[0].value
pulsar(otra, "Abrir y editar")
assert por_etiqueta(otra.text_input, "Pregunta")[0].value == "¿Primera?"

for etiqueta, valores in [("Pregunta", ["¿Primera?", "¿Segunda?"]), ("Respuesta correcta", ["Sí", "No"]),
                          ("Alternativa incorrecta 1", ["a", "a"]), ("Alternativa incorrecta 2", ["b", "b"]),
                          ("Alternativa incorrecta 3", ["c", "c"])]:
    for i, valor in enumerate(valores):
        por_etiqueta(otra.text_input, etiqueta)[i].set_value(valor)
    otra.run()
for etiqueta, valor in [("Contexto", "Contexto."), ("Pregunta", "¿Qué opinas?"), ("Respuesta esperada (pauta)", "Opina.")]:
    por_etiqueta(otra.text_area, etiqueta)[0].set_value(valor)
otra.run()
pulsar(otra, "Guardar prueba")
assert not otra.error, otra.error
prueba = next(r for r in terminadas() if "pauta" not in r.name)
assert prueba.name.startswith("libro_") and len(terminadas()) == 2
assert prueba.parent.name == prueba.stem and len(list(prueba.parent.iterdir())) == 3  # todo en su carpeta
documento = docx.Document(prueba)
assert any("¿Segunda?" in p.text for p in documento.paragraphs)
assert "5° Básicos" in "".join(documento.sections[0].header._element.itertext())  # va en un cuadro de texto

# guardar sin cambios no reescribe una prueba terminada (puede ser un documento importado)
prueba.write_bytes(b"importada")
pulsar(otra, "Guardar prueba")
assert prueba.read_bytes() == b"importada"

# una cita inventada no se acepta, y cambiar una prueba terminada no la modifica
antes = prueba.read_bytes()
por_etiqueta(otra.text_area, "Cita textual del libro")[0].set_value("Frase inventada.").run()
por_etiqueta(otra.number_input, "Página del PDF")[0].set_value(3).run()
pulsar(otra, "Guardar prueba")
assert "cita" in otra.error[0].value and prueba.read_bytes() == antes and len(terminadas()) == 2
por_etiqueta(otra.text_area, "Cita textual del libro")[0].set_value("").run()
pulsar(otra, "Guardar prueba")
assert prueba.read_bytes() == antes and len(terminadas()) == 4
assert len(list(Path(pruebas).rglob("*.json"))) == 2
print("ok app")

# cada prueba nueva tiene su propia semilla; la copia de una prueba terminada la hereda
def semillas():
    return [json.loads(r.read_text())["datos"]["semilla"] for r in Path(pruebas).rglob("*.json")]


assert len(semillas()) == 2 and len(set(semillas())) == 1
nueva = abrir()
pulsar(nueva, "Crear una prueba nueva")
for _ in range(4):
    pulsar(nueva, "Siguiente")
pulsar(nueva, "Crear las preguntas")
por_etiqueta(nueva.text_input, "Pregunta")[0].set_value("¿Otra?").run()
assert len(semillas()) == 3 and len(set(semillas())) == 2

# con los mismos datos, la semilla decide la clave
from document_builder import HABILIDADES, generar

datos = json.loads(Path("examples/efrain_en_la_vega.json").read_text())
paginas = [p.extract_text() for p in PdfReader("biblioteca/Efraín en la Vega.pdf").pages]


def clave(semilla):
    pauta = generar({**datos, "semilla": semilla}, paginas)[1]
    return [fila.cells[1].text for fila in docx.Document(io.BytesIO(pauta)).tables[0].rows]


assert clave("a") == clave("a") != clave("b")
print("ok semilla")

# aunque se escriban en otro orden, la prueba presenta las preguntas por habilidad
mezcladas = {**datos, "preguntas": datos["preguntas"][::-1]}
filas = docx.Document(io.BytesIO(generar(mezcladas, paginas)[1])).tables[0].rows[1:]
orden = [HABILIDADES.index(f.cells[2].text) for f in filas]
assert orden == sorted(orden) and len(set(orden)) > 1
print("ok habilidades")

# solo el borrador ofrece eliminar, y las pruebas terminadas quedan intactas
at = abrir()
assert len([b for b in at.button if b.label == "Sí, eliminar"]) == 1
pulsar(at, "Sí, eliminar")
assert len(semillas()) == 2 and len(terminadas()) == 4
assert not [b for b in at.button if b.label == "Sí, eliminar"]
print("ok eliminar")
