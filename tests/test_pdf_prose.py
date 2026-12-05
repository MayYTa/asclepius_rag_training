from asclepius_rag.ingest.pdf_prose import (
    Line,
    ProseConfig,
    build_sections,
    join_lines,
    remove_noise,
)


def L(text, page=1, block=1, size=10.0, bold=False):
    return Line(page, block, text, size, bold)


def test_join_lines_dehyphenates():
    assert join_lines(["la ali-", "mentación es", "clave"]) == "la alimentación es clave"
    assert join_lines(["post-", "Operatorio"]) == "post- Operatorio"  # capital: real hyphen


def test_running_headers_and_page_numbers_removed():
    lines = []
    for page in range(1, 11):
        lines += [L("INSTITUTO NACIONAL DE SALUD", page), L(str(page), page),
                  L(f"Contenido único de la página {page}.", page)]
    kept = remove_noise(lines, ProseConfig())
    assert [ln.text for ln in kept] == [f"Contenido único de la página {p}." for p in range(1, 11)]


def test_pattern_headings_survive_repetition_filter():
    lines = []
    for page in range(1, 11):
        lines += [L(f"Mensaje {page}", page), L(f"Texto del mensaje {page}.", page)]
    cfg = ProseConfig(heading_patterns=[r"^Mensaje \d+$"])
    kept = remove_noise(lines, cfg)
    assert sum(ln.text.startswith("Mensaje") for ln in kept) == 10


def test_small_and_decorative_fonts_dropped():
    lines = [L("cuerpo", size=10), L("tabla", size=7), L("cita decorativa", size=20)]
    kept = remove_noise(lines, ProseConfig(min_font_size=9, drop_font_sizes=[20.0]))
    assert [ln.text for ln in kept] == ["cuerpo"]


def test_sections_by_font_heading_and_wrapped_heading():
    lines = [
        L("Introduction", size=12, bold=True, block=1),
        L("Body one.", block=2),
        L("The Importance of Preoperative", size=12, bold=True, block=3),
        L("Nutritional Counseling", size=12, bold=True, block=3),
        L("Body two", block=4),
        L("continues here.", block=4),
    ]
    sections = build_sections(lines, ProseConfig(heading_min_size=11))
    assert [(s.heading, s.text) for s in sections] == [
        ("Introduction", "Body one."),
        ("The Importance of Preoperative Nutritional Counseling", "Body two continues here."),
    ]


def test_parent_heading_prefix_skip_and_stop():
    lines = [
        L("Pregunta 1. ¿Cirugía con IMC ≥ 40?", block=1),
        L("Introducción", block=2),
        L("Texto introductorio.", block=3),
        L("Bibliografía por desenlace:", block=4),
        L("Autor 2015 (ignorado).", block=5),
        L("Recomendaciones y justificación", block=6),
        L("Se recomienda cirugía.", block=7),
        L("Referencias", block=8),
        L("Nada de esto.", block=9),
    ]
    cfg = ProseConfig(
        font_headings=False,
        heading_patterns=[r"^Pregunta \d", "^Introducción$", "^Bibliografía", "^Recomendaciones",
                          "^Referencias"],
        parent_patterns=[r"^Pregunta \d"],
        skip_patterns=["^Bibliografía"],
        stop_patterns=["^Referencias"],
    )
    sections = build_sections(lines, cfg)
    assert [(s.heading, s.text) for s in sections] == [
        ("Pregunta 1. ¿Cirugía con IMC ≥ 40? › Introducción", "Texto introductorio."),
        ("Pregunta 1. ¿Cirugía con IMC ≥ 40? › Recomendaciones y justificación",
         "Se recomienda cirugía."),
    ]


def test_paragraphs_continue_across_blocks_mid_sentence():
    lines = [L("Título", size=14, block=1), L("una frase que", block=2),
             L("sigue aquí.", block=3), L("Nuevo párrafo.", block=4)]
    [section] = build_sections(lines, ProseConfig(heading_min_size=12))
    assert section.text == "una frase que sigue aquí.\n\nNuevo párrafo."
