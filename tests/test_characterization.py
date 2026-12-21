from pathlib import Path

import pytest

from flatradar.cli import main
from flatradar.services.pipeline import Pipeline, PipelineStats
from flatradar.sources.json_file import JsonSource

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


def test_pipeline_output_is_stable() -> None:
    stats = PipelineStats()
    listings = list(Pipeline([JsonSource(DATA)]).stream(stats))
    assert (stats.read, stats.invalid, stats.duplicates) == (14, 2, 3)
    assert len(listings) == 9
    first, second, *_ = listings
    assert (first.title, first.district, first.price, first.city) == (
        "2-кімнатна центр",
        "Приморський",
        45000,
        "Одеса",
    )
    assert second.title == "студія біля моря"
    assert second.price is None


def test_cli_prints_statistics(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(DATA)])
    out = capsys.readouterr().out
    assert "Залишилось:         9" in out
    assert "з json: 9" in out


def test_cli_reports_unsupported_file_type() -> None:
    with pytest.raises(SystemExit, match="unsupported file type: .xml"):
        main(["data/vacancies.xml"])
