# tests/test_metadata_and_csv.py
from pathlib import Path
import csv

from stockflow.metadata.parse_name import split_subject_and_suffix, subject_from_path
from stockflow.metadata.generate import generate_texts
from stockflow.metadata.csv.pond5 import write_csv as pond5_csv_write, Pond5Row
from stockflow.metadata.csv.shutterstock import write_csv as sstk_csv_write, ShutterstockRow
from stockflow.qc.probe import probe_video
from stockflow.qc.specs import load_specs
from stockflow.qc.validate import validate_against_specs


def test_filename_parsing_and_texts(tmp_path, cfg_test):
    p = tmp_path / "BlackBear_family_river_20240812_001.mp4"
    p.write_bytes(b"")  # we only test parsing here
    lead, suf = split_subject_and_suffix(p.stem)
    assert lead == "BlackBear_family_river"
    assert suf.startswith("_2024")

    subject = subject_from_path(p)
    assert "Blackbear Family River" in subject  # Title-cased

    # generate texts needs a real probe (width/height/fps), so make a tiny clip
    from tests.media_helpers import make_test_clip_mp4
    clip = tmp_path / "Otter_stream_0001.mp4"
    make_test_clip_mp4(clip)
    probe = probe_video(clip, cfg_test.encode.ffprobe)

    texts = generate_texts(probe)
    assert texts.title
    assert texts.description
    assert any("wildlife" == k for k in texts.keywords)


def test_csv_writers(tmp_path):
    pond5_path = tmp_path / "pond5.csv"
    sstk_path = tmp_path / "shutterstock.csv"

    pond5_rows = [Pond5Row(
        OriginalFilename="Otter_stream_0001.mp4",
        Title="Otter Stream",
        Description="Nature camera footage of otter stream.",
        Keywords="otter,stream,wildlife"
    )]
    pond5_csv_write(pond5_rows, pond5_path)

    with pond5_path.open() as f:
        r = list(csv.reader(f))
    assert r[0] == ["OriginalFilename", "Title", "Description", "Keywords"]
    assert r[1][0] == "Otter_stream_0001.mp4"

    sstk_rows = [ShutterstockRow(
        Filename="Otter_stream_0001.mp4",
        Description="Otter at stream.",
        Keywords="otter,stream,wildlife",
        Categories="Animals",
        Editorial="",
        Mature="",
    )]
    sstk_csv_write(sstk_rows, sstk_path)
    with sstk_path.open() as f:
        r = list(csv.reader(f))
    assert r[0] == ["Filename", "Description", "Keywords", "Categories", "Editorial", "Mature"]
    assert r[1][0] == "Otter_stream_0001.mp4"


def test_pond5_rejects_avi(tmp_path, cfg_test):
    # Create a tiny AVI (Pond5 rejects avi per specs)
    from stockflow.utils import run, which
    avi = tmp_path / "sample.avi"
    run([which("ffmpeg"), "-v", "error", "-y",
         "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
         "-t", "6",
         "-c:v", "mpeg4", "-vtag", "xvid", str(avi)])

    from stockflow.qc.probe import probe_video
    p = probe_video(avi, cfg_test.encode.ffprobe)
    from stockflow.qc.specs import load_specs
    from stockflow.qc.validate import validate_against_specs
    specs = load_specs()
    rep = validate_against_specs(p, specs, sites=["pond5"])
    assert not rep.ok_for("pond5")
    assert any("explicitly rejected" in msg or "not in allowed" in msg for msg in rep.by_site["pond5"].reasons)
