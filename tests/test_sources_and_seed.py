from asclepius_rag.config import RAW_DIR
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.ingest.seed import load_curated
from asclepius_rag.ingest.sources import load_sources


def test_manifest_loads_and_ids_match_filenames():
    sources = {s.id: s for s in load_sources()}
    assert {"ifso_recurrent_weight_2024", "cenan_tpca_2023", "mvp_curated_notes"} <= sources.keys()
    assert sources["cenan_tpca_2023"].path.name == "cenan_tpca_2023.pdf"
    assert sources["cenan_tpca_2023"].kind == "food_table"
    assert not sources["asmbs_aace_2019"].is_ingestable  # unavailable


def test_every_available_source_declares_a_parser():
    for s in load_sources():
        if s.status != "unavailable":
            assert s.kind in {"prose", "food_table", "curated_json"}, s.id


def test_curated_seed_has_all_mvp_chunks():
    sections = load_curated(RAW_DIR / "seed" / "mvp_curated_notes.json")
    assert len(sections) == 9
    assert any("60 y 80 g de proteína" in s.text for s in sections)
    assert all("basado en" in s.heading for s in sections)


def test_chunk_metadata_has_no_none_and_embedding_text_has_context():
    c = Chunk(id="x:0", source_id="x", organization="MINSA", title="Guías", kind="guideline",
              language="es", heading="Mensaje 1", text="Come variado.")
    assert None not in c.metadata().values()
    assert "text" not in c.metadata()
    assert c.embedding_text() == "MINSA · Guías · Mensaje 1\nCome variado."
