"""The upload page asks for these column names, so the loader must keep them."""
from app.services.bulk_processor import BulkProcessor


def _load(tmp_path, text):
    path = tmp_path / "reviews.csv"
    path.write_text(text, encoding="utf-8")
    processor = BulkProcessor.__new__(BulkProcessor)  # no database needed
    processor.schema_warnings = []
    processor.version = "v1"
    processor.correlation_id = None
    return processor._load_csv(str(path))


def test_columns_named_on_the_upload_page(tmp_path):
    df = _load(
        tmp_path,
        "review_text,rating,date,app_version,device_type\n"
        "Crashes on startup,1,2024-01-14,2.4.1,Pixel 8\n",
    )
    row = df.iloc[0]
    assert row["content"] == "Crashes on startup"
    assert row["score"] == 1
    assert row["at"] == "2024-01-14"
    assert row["appVersion"] == "2.4.1"
    assert row["device"] == "Pixel 8"


def test_existing_play_store_date_column_wins(tmp_path):
    df = _load(tmp_path, "content,score,at,date\nSlow,2,2024-02-01,ignored\n")
    assert list(df.columns).count("at") == 1
    assert df.iloc[0]["at"] == "2024-02-01"
