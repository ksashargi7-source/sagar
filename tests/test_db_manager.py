try:
    from ui.db_manager import _fetch_db_metrics
except ImportError:
    from db_manager import _fetch_db_metrics


def test_fetch_db_metrics_returns_valid_data():
    metrics = _fetch_db_metrics()
    assert "error" not in metrics
    assert metrics["chunk_count"] > 0
    assert metrics["document_count"] > 0
    assert "pgvector_version" in metrics
    assert "db_size" in metrics
