from asclepius_rag.ingest.cenan_table import FoodRecord, _columns, _visual_lines, merge_samples


def W(x0, y, text, width=20):
    """Fake PyMuPDF word tuple: (x0, y0, x1, y1, text, block, line, word)."""
    return (x0, y - 4, x0 + width, y + 4, text, 0, 0, 0)


def test_columns_use_tag_positions_and_second_energy_is_kj():
    words = [W(300, 50, "<ENERC>"), W(350, 50, "<ENERC>"), W(400, 50, "<PROCNT>"),
             W(900, 50, "fólico")]
    cols = [name for _, name in _columns(words)]
    assert cols == ["energy_kcal", "energy_kj", "protein_g", "folic_acid_ug"]


def test_visual_lines_group_by_y():
    words = [W(10, 100, "A"), W(40, 101, "56"), W(10, 120, "A"), W(40, 119.5, "57")]
    lines = _visual_lines(words)
    assert [[w[4] for w in ln.words] for ln in lines] == [["A", "56"], ["A", "57"]]


def _rec(name, code, protein, group="Alimentos preparados"):
    return FoodRecord(code, name, group, 110, {"protein_g": protein, "energy_kcal": 90.0})


def test_samples_of_same_dish_are_averaged_and_take_the_code():
    recs = [_rec("Cebiche de pescado", None, 7.0), _rec("Cebiche de pescado", "SE 25", 8.0),
            _rec("Cebiche de pescado", None, 9.0), _rec("Cebiche mixto", None, 8.4)]
    merged = merge_samples(recs)
    assert [(m.name, m.code, m.n_samples) for m in merged] == [
        ("Cebiche de pescado", "SE 25", 3), ("Cebiche mixto", None, 1)]
    assert merged[0].nutrients["protein_g"] == 8.0


def test_distinct_codes_with_same_name_stay_separate():
    recs = [_rec("Leche", "G 1", 3.0, "Leche"), _rec("Leche", "G 2", 3.4, "Leche")]
    assert len(merge_samples(recs)) == 2


def test_to_text_spanish_and_units():
    rec = FoodRecord("E 29", "Pescado bonito fresco", "Pescados y mariscos", 60,
                     {"energy_kcal": 115.0, "protein_g": 23.5, "iron_mg": 1.234})
    text = rec.to_text()
    assert text.startswith("Pescado bonito fresco (código E 29; grupo: Pescados y mariscos)")
    assert "energía 115 kcal; proteínas 23.5 g; hierro 1.23 mg" in text
    assert "por 100 g de parte comestible" in text
