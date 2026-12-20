import app.models  # noqa: F401  (importing the models registers their tables in Base)
from app.db.postgres import Base


def test_tables_are_registered():
    assert {"printers", "print_jobs"} <= set(Base.metadata.tables)
