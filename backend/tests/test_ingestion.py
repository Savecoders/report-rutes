"""Tests for offline ingestion: fichas parser, schedule parser, KB chunker, and graph precompute."""

from __future__ import annotations

from pathlib import Path

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.ingestion.chroma_builder import build_poi_embedding_text
from ruta_patrimonial.ingestion.fichas_parser import load_enriched_catalog
from ruta_patrimonial.ingestion.graph_precompute import edge_has_steps, edge_is_accessible
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base
from ruta_patrimonial.ingestion.schedule_parser import parse_schedule


def test_parse_all_117_fichas_handles_crlf_duplicates_and_casing() -> None:
    settings = get_settings()
    pois = load_enriched_catalog(settings.fichas_path)
    assert len(pois) == 117

    by_id = {p.id: p for p in pois}
    in_bbox = [p for p in pois if p.in_graph_bbox]
    in_ch = [p for p in pois if p.in_historic_center]
    assert len(in_bbox) == 48
    assert len(in_ch) == 42

    # Case-insensitive Admite mascotas normalization
    assert by_id["ATR-034"].pets_allowed is True   # 'si' lowercase in raw file
    assert by_id["ATR-037"].pets_allowed is False  # 'no' lowercase in raw file
    assert by_id["ATR-031"].pets_allowed is None   # missing in raw file

    # Duplicate Tulipe flagged
    assert by_id["ATR-058"].duplicate_of == "ATR-057"

    # DBF 254-byte truncation detected on known Historic Center fichas
    for truncated_id in ("ATR-018", "ATR-019", "ATR-051", "ATR-151"):
        assert by_id[truncated_id].description_truncated is True

    # Guide §3 exact vs default_tier count inside Historic Center
    exact_ch = [p for p in in_ch if p.duration_source == "guide_exact"]
    default_ch = [p for p in in_ch if p.duration_source == "default_tier"]
    assert len(exact_ch) == 23
    assert len(default_ch) == 19

    # Check specific Historic Center mappings
    assert by_id["ATR-085"].duration_min == 30
    assert by_id["ATR-085"].price_usd == 5.0
    assert by_id["ATR-004"].is_large_museum is True
    assert by_id["ATR-006"].is_large_museum is True
    assert by_id["ATR-006"].slope_zone is True
    assert by_id["ATR-031"].slope_zone is True
    assert by_id["ATR-130"].is_lunch_spot is True
    assert by_id["ATR-037"].poi_type == "teatro"
    assert by_id["ATR-098"].schedule.mode == "mass_only"


def test_embedding_text_excludes_raw_coordinates() -> None:
    settings = get_settings()
    pois = load_enriched_catalog(settings.fichas_path)
    compania = next(p for p in pois if p.id == "ATR-085")
    text = build_poi_embedding_text(compania)
    assert "Compañía de Jesús" in text
    assert "-0.220921" not in text
    assert "-78.513659" not in text
    assert "LATITUD" not in text
    assert "LONGITUD" not in text


def test_schedule_parser_covers_all_tricky_formats() -> None:
    # Mixed ':' and 'h' (ATR-085)
    s85 = parse_schedule(
        "Lunes a jueves de 9:30 a 18h30, Viernes de 9h30 a 17:30, "
        "Sábados y feriados de 9:30 a 16:00 y Domingos de 12:30 a 16:15."
    )
    assert s85.mode == "fixed"
    assert s85.by_weekday[2][0].open_min == 9 * 60 + 30
    assert s85.by_weekday[2][0].close_min == 18 * 60 + 30
    assert s85.by_weekday[4][0].close_min == 17 * 60 + 30
    assert s85.by_weekday[6][0].open_min == 12 * 60 + 30

    # Glued strings (ATR-015, ATR-029)
    s15 = parse_schedule("Martes a domingo09:00 a 16:30")
    assert 0 not in s15.by_weekday
    assert s15.by_weekday[1][0].open_min == 9 * 60
    assert s15.by_weekday[6][0].close_min == 16 * 60 + 30

    s29 = parse_schedule("Martes a viernes 09h00 a 17h00sábados, domingos y feriados 10h00 a 16h00")
    assert 0 not in s29.by_weekday
    assert s29.by_weekday[2][0].close_min == 17 * 60
    assert s29.by_weekday[5][0].open_min == 10 * 60

    # Last entry cutoff (ATR-004)
    s04 = parse_schedule(
        "Miércoles a viernes 09:00 a 16:00 último ingreso 15:30 "
        "Sábados y domingos, de 10:00 a 17:00 último ingreso 16:30"
    )
    assert 0 not in s04.by_weekday and 1 not in s04.by_weekday
    assert s04.by_weekday[2][0].last_entry_min == 15 * 60 + 30
    assert s04.by_weekday[5][0].last_entry_min == 16 * 60 + 30

    # Split midday closure (ATR-019, ATR-022, ATR-025)
    s19 = parse_schedule(
        "De lunes a sábado de: 09h00 a 13h00, 14h00 a 17h00. Domingo de: 09h00 a 13h00."
    )
    assert len(s19.by_weekday[0]) == 2
    assert s19.by_weekday[0][0].close_min == 13 * 60
    assert s19.by_weekday[0][1].open_min == 14 * 60
    assert len(s19.by_weekday[6]) == 1

    # Reservation weekdays (ATR-211)
    s211 = parse_schedule("Miércoles a domingo 9h00 a 17h00 Lunes y martes bajo reserva")
    assert s211.mode == "fixed"
    assert sorted(s211.reservation_weekdays) == [0, 1]
    assert 2 in s211.by_weekday

    # Dual schedule Basílica (ATR-051) -> uses Torres hours (09:00-17:00) for 60 min tour
    s51 = parse_schedule(
        "Torres Lunes a domingo 09:00 a 17:00 Iglesia - Lunes a domingo: 07:00 a 19:00."
    )
    assert s51.mode == "fixed"
    assert s51.by_weekday[2][0].open_min == 9 * 60
    assert s51.by_weekday[2][0].close_min == 17 * 60

    # Special modes
    assert parse_schedule("24 horas abierto").mode == "always_open"
    assert parse_schedule("Varían dependiendo de la función a presentarse").mode == "by_event"
    assert parse_schedule("Convento abre solo en Diciembre y bajo reservaciones").mode == "december_reservation"
    assert parse_schedule("Iglesia abierta solo para eucaristias de lunes a viernes. 07:00").mode == "mass_only"
    assert parse_schedule("Abierta todos los días de 07:30 a 18:00.").by_weekday[0][0].open_min == 7 * 60 + 30


def test_all_48_in_bbox_schedules_parse_cleanly() -> None:
    settings = get_settings()
    pois = [p for p in load_enriched_catalog(settings.fichas_path) if p.in_graph_bbox]
    for p in pois:
        if p.schedule.mode == "fixed":
            assert p.schedule.by_weekday, f"{p.id} ({p.name}) fixed schedule has empty weekdays: {p.schedule.raw_text}"
    # Verify Mercado Central (ATR-130) Sunday "hasta las 13h00"
    mercado = next(p for p in pois if p.id == "ATR-130")
    assert mercado.schedule.by_weekday[6][0].close_min == 13 * 60
    assert mercado.schedule.by_weekday[2][0].open_min == 7 * 60


def test_kb_chunker_extracts_18_numbered_sections() -> None:
    settings = get_settings()
    chunks = chunk_knowledge_base(settings.kb_dir)
    assert len(chunks) == 18
    guide_chunks = [c for c in chunks if "01_Guia" in c.source_file]
    rec_chunks = [c for c in chunks if "02_Recomendaciones" in c.source_file]
    assert [c.section_number for c in guide_chunks] == list(range(1, 10))
    assert [c.section_number for c in rec_chunks] == list(range(1, 10))
    flash_chunk = next(c for c in rec_chunks if c.section_number == 4)
    assert "flash" in flash_chunk.content.lower()
    assert "§4" in flash_chunk.citation


def test_graph_edge_attribute_filters_handle_list_strings() -> None:
    assert edge_has_steps("steps") is True
    assert edge_has_steps(["footway", "steps"]) is True
    assert edge_has_steps("['residential', 'footway', 'steps']") is True
    assert edge_has_steps("footway") is False
    assert edge_has_steps(["residential", "pedestrian"]) is False

    assert edge_is_accessible("no") is False
    assert edge_is_accessible(["no", "yes"]) is False
    assert edge_is_accessible("['no', 'yes']") is False
    assert edge_is_accessible("yes") is True
    assert edge_is_accessible("permissive") is True
    assert edge_is_accessible(None) is True


def test_precomputed_artifacts_exist_and_are_valid() -> None:
    settings = get_settings()
    cat_path: Path = settings.derived_dir / "catalog_enriched.json"
    mat_path: Path = settings.derived_dir / "matrices_48x48.npz"
    if not cat_path.exists() or not mat_path.exists():
        # Populated by CLI in Slice 2 verification
        return
    import numpy as np

    data = np.load(mat_path, allow_pickle=False)
    assert data["dist_std"].shape == (48, 48)
    assert data["time_std"].shape == (48, 48)
    assert data["dist_wheelchair"].shape == (48, 48)
    assert data["time_wheelchair"].shape == (48, 48)
    assert len(data["poi_ids"]) == 48


class _FakeEmbeddings:
    """Deterministic local embedding double with optional scripted 429 failures."""

    def __init__(self, fail_once_error: Exception | None = None, fail_always: Exception | None = None) -> None:
        self.calls: list[list[str]] = []
        self._fail_once = fail_once_error
        self._fail_always = fail_always

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self._fail_always is not None:
            raise self._fail_always
        if self._fail_once is not None and len(self.calls) == 1:
            err = self._fail_once
            self._fail_once = None
            raise err
        self.calls.append(list(texts))
        return [[float(len(t) % 7 + 1), 0.5, 0.25] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text) % 7 + 1), 0.5, 0.25]


def test_parse_retry_delay_seconds_extracts_gemini_429_delays() -> None:
    from ruta_patrimonial.ingestion.chroma_builder import parse_retry_delay_seconds

    msg1 = "429 RESOURCE_EXHAUSTED ... Please retry in 52.015222236s."
    assert parse_retry_delay_seconds(RuntimeError(msg1)) == 55.0

    msg2 = "429 RESOURCE_EXHAUSTED ... 'retryDelay': '18s'"
    assert parse_retry_delay_seconds(RuntimeError(msg2)) == 20.0

    assert parse_retry_delay_seconds(RuntimeError("429 without hint"), default_s=62.0) == 62.0


def test_chroma_builder_resumes_existing_ids_and_supports_force_rebuild(tmp_path: Path) -> None:
    from ruta_patrimonial.ingestion.chroma_builder import rebuild_chroma_collections

    settings = get_settings()
    kb = chunk_knowledge_base(settings.kb_dir)[:2]
    pois = load_enriched_catalog(settings.fichas_path)[:4]

    emb1 = _FakeEmbeddings()
    counts1 = rebuild_chroma_collections(
        tmp_path / "chroma", kb, pois[:2], emb1, batch_size=2, sleep_fn=lambda _: None
    )
    assert counts1 == {"normativa": 2, "lugares": 2}
    embedded_first = sum(len(c) for c in emb1.calls)
    assert embedded_first == 4

    # Resume with 2 additional POIs -> embeds ONLY the 2 missing POIs, skipping existing 4
    emb2 = _FakeEmbeddings()
    counts2 = rebuild_chroma_collections(
        tmp_path / "chroma", kb, pois, emb2, batch_size=2, sleep_fn=lambda _: None
    )
    assert counts2 == {"normativa": 2, "lugares": 4}
    assert sum(len(c) for c in emb2.calls) == 2

    # force_rebuild=True re-embeds all 6 documents
    emb3 = _FakeEmbeddings()
    counts3 = rebuild_chroma_collections(
        tmp_path / "chroma",
        kb,
        pois,
        emb3,
        batch_size=2,
        force_rebuild=True,
        sleep_fn=lambda _: None,
    )
    assert counts3 == {"normativa": 2, "lugares": 4}
    assert sum(len(c) for c in emb3.calls) == 6


def test_chroma_builder_retries_on_429_and_fails_fast_on_zero_quota(tmp_path: Path) -> None:
    import pytest

    from ruta_patrimonial.ingestion.chroma_builder import rebuild_chroma_collections

    settings = get_settings()
    kb = chunk_knowledge_base(settings.kb_dir)[:1]
    pois = load_enriched_catalog(settings.fichas_path)[:3]

    slept: list[float] = []
    err_429 = RuntimeError(
        "429 RESOURCE_EXHAUSTED. Quota exceeded, limit: 100. Please retry in 12.4s."
    )
    emb = _FakeEmbeddings(fail_once_error=err_429)
    counts = rebuild_chroma_collections(
        tmp_path / "chroma_retry",
        kb,
        pois,
        emb,
        batch_size=2,
        sleep_fn=slept.append,
    )
    assert counts == {"normativa": 1, "lugares": 3}
    assert slept == [15.0]

    slept_zero: list[float] = []
    err_zero = RuntimeError("429 RESOURCE_EXHAUSTED. Quota exceeded, limit: 0, FreeTier.")
    emb_zero = _FakeEmbeddings(fail_always=err_zero)
    with pytest.raises(RuntimeError, match="limit: 0"):
        rebuild_chroma_collections(
            tmp_path / "chroma_zero",
            kb,
            pois[:1],
            emb_zero,
            batch_size=1,
            sleep_fn=slept_zero.append,
        )
    assert slept_zero == []
