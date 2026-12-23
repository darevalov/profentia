"""Uso: streamlit run app.py"""
import copy, io, json, os, re, shutil, unicodedata, uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from pypdf import PdfReader

from document_builder import HABILIDADES, generar

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BIBLIOTECA = Path(os.environ.get("BIBLIOTECA") or Path(__file__).with_name("biblioteca"))
PRUEBAS = Path(os.environ.get("PRUEBAS") or Path(__file__).with_name("pruebas"))
CARPETA = PRUEBAS / "lenguaje" / "lecturas_complementarias"  # cada prueba en su propia subcarpeta
LIBROS = BIBLIOTECA / "lenguaje" / "lecturas_complementarias"  # cada libro con su banco en su carpeta
NUEVO = "Subir un libro nuevo…"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
NIVELES = [f"{n}° Básicos" for n in range(1, 9)]
ss = st.session_state


@st.cache_data(max_entries=3)
def leer(pdf):
    return [p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages]


def proponer(alternativas, desarrollo):
    """Preguntas de una prueba nueva. Aquí entrará la IA; por ahora van en blanco."""
    respaldo = dict(pagina=None, capitulo="", cita="")
    return dict(
        preguntas=[dict(enunciado="", correcta="", distractores=["", "", ""], habilidad=HABILIDADES[0], **respaldo)
                   for _ in range(alternativas)],
        desarrollo=[dict(contexto="", pregunta="", inicios=["Opino que:", "La enseñanza que me deja es:"],
                         rubrica=["Expresa una opinión clara, la justifica con hechos de la historia y extrae una enseñanza.",
                                  "Expresa una opinión, pero su fundamentación es incompleta.",
                                  "Emite una opinión que no se relaciona con el texto."],
                         esperada="", **respaldo)
                    for _ in range(desarrollo)])


# ---------- archivos ----------

def archivo(nombre, final):
    return CARPETA / nombre / f"{nombre}{final}"


def slug(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub("[^a-z0-9]+", "_", sin_tildes).strip("_")


def archivo_libro(libro, final):
    return LIBROS / slug(libro) / f"{slug(libro)}{final}"


def libros():
    """Títulos de la biblioteca; el título (con tildes) está en el banco de cada libro."""
    return sorted(json.loads(r.read_text())["titulo"] for r in LIBROS.glob("*/*_preguntas.json"))


def banco(libro):
    ruta = archivo_libro(libro, "_preguntas.json")
    return {q["id"]: q for q in json.loads(ruta.read_text())["preguntas"]}


def nombre_nuevo(libro):
    base = nombre = f"{slug(libro)}_{datetime.now():%Y%m%d-%H-%M}"
    n = 1
    while (CARPETA / nombre).exists():
        n += 1
        nombre = f"{base}-{n}"
    return nombre


def escribir_datos(datos):
    ruta = archivo(ss.nombre, ".json")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(dict(libro_pdf=ss.libro, datos=datos), ensure_ascii=False, indent=1))


def guardar_borrador(datos):
    """Guarda cada cambio. Una prueba terminada no se toca: los cambios van a una prueba nueva."""
    ruta = archivo(ss.nombre, ".json")
    guardado = json.loads(ruta.read_text())["datos"] if ruta.exists() else ss.original
    if datos == guardado:
        return
    if archivo(ss.nombre, ".docx").exists():
        ss.nombre = nombre_nuevo(ss.libro)
    escribir_datos(datos)


def guardar_libro():
    """Guarda en la biblioteca el PDF recién subido y lo deja elegido. Nunca reemplaza un libro."""
    subido = ss.subida
    if not subido:
        return
    pdf, titulo = subido.getvalue(), Path(subido.name).stem
    destino = archivo_libro(titulo, ".pdf")
    try:
        if not any(t.strip() for t in leer(pdf)):
            ss.aviso = "El PDF no tiene texto seleccionable, no se guardó."
            return
    except Exception as e:  # pypdf lanza muchos tipos distintos ante un PDF dañado
        ss.aviso = f"No se pudo leer el PDF: {e}"
        return
    if destino.exists() and destino.read_bytes() != pdf:
        ss.aviso = f"Ya hay otro libro llamado «{titulo}». Cambia el nombre del archivo."
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(pdf)
    ruta = archivo_libro(titulo, "_preguntas.json")
    if not ruta.exists():  # nunca reemplaza un banco ya escrito
        ruta.write_text(json.dumps(dict(titulo=titulo, preguntas=[]), ensure_ascii=False, indent=1))
    ss.libro_sel = json.loads(ruta.read_text())["titulo"]


# ---------- navegación ----------

def ir(paso):
    ss.paso = paso


def moverse(paso, destino):
    """Anota la respuesta al pulsar: si no, se pierde la escrita justo antes del clic."""
    ss.nueva[paso] = ss[f"paso-{paso}"]
    ir(destino)


def abrir(nombre, datos):
    ss.nombre, ss.original, ss.sesion = nombre, datos, uuid.uuid4().hex
    ir("revisar")


def empezar():
    ss.nueva = dict(mes=MESES[datetime.now().month - 1], nivel="3° Básicos",
                    objetivo=f"Formular opiniones reflexivas a partir de la lectura del texto “{ss.libro}”.",
                    alternativas=30, desarrollo=2)
    ir("mes")


def crear():
    moverse("desarrollo", "desarrollo")
    n = ss.nueva
    datos = dict(libro=ss.libro, mes=n["mes"], nivel=n["nivel"], curso=n["nivel"].split()[0],
                 objetivo_opinion=n["objetivo"], semilla=uuid.uuid4().hex,  # fija la clave; las copias la heredan
                 **proponer(n["alternativas"], n["desarrollo"]))
    abrir(nombre_nuevo(ss.libro), datos)


# ---------- pantallas ----------

def inicio():
    titulos = libros()
    opciones = [*titulos, NUEVO]
    if "libro_sel" not in ss:
        previo = ss.get("libro")
        ss.libro_sel = previo if previo in titulos else opciones[0]
    elegido = st.selectbox("Libro", opciones, key="libro_sel")
    if elegido == NUEVO:
        st.file_uploader("Libro nuevo (PDF con texto seleccionable)", type="pdf", key="subida", on_change=guardar_libro)
        if aviso := ss.pop("aviso", None):
            st.error(aviso)
        return
    ss.libro = elegido
    st.button("Crear una prueba nueva", type="primary", on_click=empezar)

    st.subheader("Pruebas anteriores de este libro")
    anteriores = []
    for ruta in sorted(CARPETA.glob("*/*.json"), key=lambda r: r.stat().st_mtime, reverse=True):
        guardado = json.loads(ruta.read_text())
        if guardado["libro_pdf"] == ss.libro:
            anteriores.append((ruta.stem, guardado["datos"]))
    if not anteriores:
        st.write("Todavía no hay pruebas de este libro.")
    for nombre, datos in anteriores:
        prueba, pauta = archivo(nombre, ".docx"), archivo(nombre, "_pauta.docx")
        with st.container(border=True):
            st.write(f"**{ss.libro} · {nombre.split('_')[-1]}**" + ("" if prueba.exists() else " · borrador sin terminar"))
            columnas = st.columns(3)
            columnas[0].button("Abrir y editar", key=f"abrir-{nombre}", on_click=abrir, args=(nombre, datos))
            if prueba.exists():
                for columna, ruta, etiqueta in [(columnas[1], prueba, "Prueba"), (columnas[2], pauta, "Pauta")]:
                    columna.download_button(etiqueta, ruta.read_bytes(), ruta.name, DOCX,
                                            key=f"{etiqueta}-{nombre}", on_click="ignore")
            else:  # solo los borradores se pueden eliminar
                with columnas[1].popover("Eliminar"):
                    st.write("El borrador se borra para siempre.")
                    st.button("Sí, eliminar", key=f"eliminar-{nombre}", on_click=shutil.rmtree, args=(CARPETA / nombre,))


PASOS = {
    "mes": ("¿De qué mes es la prueba?", lambda v, k: st.selectbox("Mes", MESES, MESES.index(v), key=k)),
    "nivel": ("¿Para qué nivel?", lambda v, k: st.selectbox("Nivel", NIVELES, NIVELES.index(v), key=k)),
    "objetivo": ("¿Cuál es el objetivo de las preguntas de desarrollo?", lambda v, k: st.text_area("Objetivo", v, key=k)),
    "alternativas": ("¿Cuántas preguntas de alternativas?",
                     lambda v, k: st.number_input("Preguntas de alternativas", 1, 40, v, key=k)),
    "desarrollo": ("¿Cuántas preguntas de desarrollo?",
                   lambda v, k: st.number_input("Preguntas de desarrollo", 1, 4, v, key=k)),
}


def preguntar(paso):
    orden = list(PASOS)
    i = orden.index(paso)
    titulo, widget = PASOS[paso]
    st.caption(f"{ss.libro} · paso {i + 1} de {len(orden)}")
    st.subheader(titulo)
    ss.nueva[paso] = widget(ss.nueva[paso], f"paso-{paso}")
    atras, siguiente = st.columns(2)
    atras.button("Atrás", on_click=moverse, args=(paso, orden[i - 1] if i else "inicio"))
    if i + 1 < len(orden):
        siguiente.button("Siguiente", type="primary", on_click=moverse, args=(paso, orden[i + 1]),
                         disabled=not str(ss.nueva[paso]).strip())
    else:
        siguiente.button("Crear las preguntas", type="primary", on_click=crear)


def campo(objeto, clave, etiqueta, key, widget=st.text_input, **opciones):
    ss.setdefault(key, objeto[clave])
    objeto[clave] = widget(etiqueta, key=key, **opciones)


def lista(objeto, clave, etiqueta, opciones, key):
    campo(objeto, clave, etiqueta, key, st.selectbox, options=opciones)


def usar(key, preguntas):
    """Copia en los campos la pregunta del banco recién elegida."""
    q = preguntas.get(ss[f"{key}-banco"])
    # al soltar una del banco sin reescribirla se vacían los campos: si no, quedaría repetida al elegirla en otro número
    if not q and ss[f"{key}-enunciado"] in {p["enunciado"] for p in preguntas.values()}:
        for campo_ in ["enunciado", "correcta", "capitulo", "cita", "d0", "d1", "d2"]:
            ss[f"{key}-{campo_}"] = ""
        ss[f"{key}-pagina"] = None
    if q:
        for campo_ in ["enunciado", "correcta", "habilidad", "pagina", "capitulo", "cita"]:
            ss[f"{key}-{campo_}"] = q[campo_]
        for i, texto in enumerate(q["distractores"]):
            ss[f"{key}-d{i}"] = texto


def respaldo(p, key):
    st.caption("Respaldo en el libro (opcional, aparece en la pauta)")
    campo(p, "pagina", "Página del PDF", f"{key}-pagina", st.number_input, min_value=1, value=None)
    campo(p, "capitulo", "Capítulo", f"{key}-capitulo")
    campo(p, "cita", "Cita textual del libro", f"{key}-cita", st.text_area)


def editar(datos, original, k):
    """Muestra los campos y guarda en `datos` lo que escriba la profesora."""
    st.subheader("Datos de la prueba")
    campo(datos, "libro", "Título del libro", f"{k}-libro")
    lista(datos, "mes", "Mes", MESES, f"{k}-mes")
    lista(datos, "nivel", "Nivel", NIVELES, f"{k}-nivel")
    datos["curso"] = datos["nivel"].split()[0]
    campo(datos, "objetivo_opinion", "Objetivo de desarrollo", f"{k}-objetivo")

    # los títulos usan el texto original: si cambiaran al escribir, el cuadro se cerraría
    st.subheader("Alternativas")
    preguntas = banco(ss.libro)
    # las ya elegidas en cualquier número de la prueba no se vuelven a ofrecer
    usadas = {ss.get(f"{k}-p{n}-banco", p.get("banco")) for n, p in enumerate(original["preguntas"], 1)}
    for n, (p, antes) in enumerate(zip(datos["preguntas"], original["preguntas"]), 1):
        key = f"{k}-p{n}"
        with st.expander(f"{n}. {antes['enunciado'] or 'Pregunta sin escribir'}"):
            lista(p, "habilidad", "Habilidad", HABILIDADES, f"{key}-habilidad")
            if preguntas:
                actual = ss.get(f"{key}-banco", p.get("banco"))
                actual = ss[f"{key}-banco"] = actual if actual in preguntas else None
                libres = [i for i, q in preguntas.items() if q["habilidad"] == p["habilidad"] and i not in usadas]
                elegida = st.selectbox(
                    "Pregunta del banco", [None, *([actual] if actual else []), *(i for i in libres if i != actual)],
                    key=f"{key}-banco", on_change=usar, args=(key, preguntas),
                    format_func=lambda i: preguntas[i]["enunciado"] if i else "Escribir una propia")
                if elegida or "banco" in p:
                    p["banco"] = elegida
            campo(p, "enunciado", "Pregunta", f"{key}-enunciado")
            campo(p, "correcta", "Respuesta correcta", f"{key}-correcta")
            for i in range(3):
                campo(p["distractores"], i, f"Alternativa incorrecta {i + 1}", f"{key}-d{i}")
            respaldo(p, key)
    st.subheader("Desarrollo")
    for n, (p, antes) in enumerate(zip(datos["desarrollo"], original["desarrollo"]), len(datos["preguntas"]) + 1):
        key = f"{k}-e{n}"
        with st.expander(f"{n}. {antes['pregunta'] or 'Pregunta sin escribir'}"):
            campo(p, "contexto", "Contexto", f"{key}-contexto", st.text_area)
            campo(p, "pregunta", "Pregunta", f"{key}-pregunta", st.text_area)
            for i in range(len(p["inicios"])):
                campo(p["inicios"], i, f"Inicio de respuesta {i + 1}", f"{key}-i{i}")
            for i, nivel in enumerate(["Logrado", "En proceso", "Por mejorar"]):
                campo(p["rubrica"], i, f"Rúbrica: {nivel}", f"{key}-r{i}", st.text_area)
            campo(p, "esperada", "Respuesta esperada (pauta)", f"{key}-esperada", st.text_area)
            respaldo(p, key)


def incompletas(datos):
    """Números de las preguntas a las que les falta algún texto obligatorio."""
    opcionales = {"pagina", "capitulo", "cita", "banco"}
    vacio = lambda v: any(map(vacio, v)) if isinstance(v, list) else not str(v).strip()
    return [n for n, p in enumerate(datos["preguntas"] + datos["desarrollo"], 1)
            if any(vacio(v) for c, v in p.items() if c not in opcionales)]


def revisar_prueba():
    st.button("← Volver al inicio", on_click=ir, args=("inicio",))
    st.info("Los cambios se guardan solos como borrador. Completa las preguntas y pulsa «Guardar prueba».")
    datos = copy.deepcopy(ss.original)
    editar(datos, ss.original, ss.sesion)
    guardar_borrador(datos)

    # una prueba terminada sin cambios no se vuelve a generar: puede ser un documento importado
    if st.button("Guardar prueba", type="primary") and not archivo(ss.nombre, ".docx").exists():
        faltan = incompletas(datos)
        if faltan or not datos["libro"].strip() or not datos["objetivo_opinion"].strip():
            st.error("Falta completar: " + (", ".join(f"pregunta {n}" for n in faltan) or "los datos de la prueba"))
        else:
            try:
                prueba, pauta = generar(datos, leer(archivo_libro(ss.libro, ".pdf").read_bytes()))
            except ValueError as e:
                st.error(f"No se pudo preparar la prueba:\n\n{e}".replace("\n", "  \n"))
            else:
                escribir_datos(datos)
                archivo(ss.nombre, ".docx").write_bytes(prueba)
                archivo(ss.nombre, "_pauta.docx").write_bytes(pauta)

    if archivo(ss.nombre, ".docx").exists():
        st.success(f"Prueba guardada: {ss.nombre}")
        for sufijo, etiqueta in [(".docx", "Descargar prueba"), ("_pauta.docx", "Descargar pauta")]:
            ruta = archivo(ss.nombre, sufijo)
            st.download_button(etiqueta, ruta.read_bytes(), ruta.name, DOCX, on_click="ignore")


st.set_page_config(page_title="Profentia")
st.title("Profentia")
st.caption("Pruebas de lectura complementaria")
paso = ss.get("paso", "inicio")
if paso == "inicio":
    inicio()
elif paso == "revisar":
    revisar_prueba()
else:
    preguntar(paso)
