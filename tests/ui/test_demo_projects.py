import io
import zipfile
from typing import Dict

import pytest

from evidently.legacy.ui.demo_projects import bikes

HOUR_CSV = (
    "dteday,hr,cnt,temp,atemp,hum,windspeed,weekday,season,holiday,workingday\n"
    "2012-01-01,0,10,0.5,0.5,0.5,0.1,6,1,0,1\n"
    "2012-01-01,1,20,0.6,0.6,0.6,0.2,6,1,0,1\n"
    "2012-01-29,0,30,0.5,0.5,0.5,0.1,0,1,0,1\n"
    "2012-01-29,1,40,0.6,0.6,0.6,0.2,0,1,0,1\n"
)


class MockResponse:
    def __init__(self, content: bytes, headers: Dict[str, str], status_code: int = 200):
        self.content = content
        self.headers = headers
        self.status_code = status_code
        self.text = ""


def _make_dataset_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arc:
        arc.writestr("hour.csv", HOUR_CSV)
    return buffer.getvalue()


def _mock_download(monkeypatch, response: MockResponse):
    monkeypatch.setattr(bikes.requests, "get", lambda *args, **kwargs: response)


def test_create_data_without_content_type(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # make sure no local dataset zip is used
    _mock_download(monkeypatch, MockResponse(_make_dataset_zip(), headers={}))

    current, reference, column_mapping = bikes.create_data()

    assert not reference.empty
    assert not current.empty
    assert column_mapping.target == "cnt"


def test_create_data_with_wrong_content_type(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _mock_download(monkeypatch, MockResponse(_make_dataset_zip(), headers={"content-type": "text/html"}))

    with pytest.raises(ValueError, match="Invalid bike sharing dataset content type"):
        bikes.create_data()


def test_create_data_without_content_type_and_not_a_zip(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _mock_download(monkeypatch, MockResponse(b"this is not a zip file", headers={}))

    with pytest.raises(zipfile.BadZipFile):
        bikes.create_data()
