from resolve_helpers.csvio import (
    MarkerRow,
    RenderJob,
    format_markers_csv,
    format_render_csv,
    parse_markers_csv,
    parse_render_csv,
    read_markers_csv,
    write_markers_csv,
)

import pytest


def test_marker_roundtrip_keeps_commas_quotes_and_newlines(tmp_path):
    rows = [
        MarkerRow("01:00:00:00", 0, "Blue", "Start", "Opening frame", 1),
        MarkerRow("01:00:10:00", 240, "Green", 'Take "2"', "line one, still one field\nline two", 24),
    ]
    path = tmp_path / "nested" / "markers.csv"
    write_markers_csv(path, rows)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    assert b"\nline two" in raw or b"\r\nline two" in raw
    assert read_markers_csv(path) == rows


def test_reader_accepts_lf_crlf_bom_and_color_spelling():
    lf = "timecode,frame,colour,name,note,duration\n01:00:00:00,0,Red,A,B,1\n"
    crlf = "Timecode,Frame,Color,Name,Note,Duration\r\n01:00:00:00,96.0,Green,Marker,Note,1\r\n"
    bom = "\ufefftimecode,frame,colour,name,note,duration\n01:00:00:00,,Blue,Only tc,,2\n"
    assert parse_markers_csv(lf)[0].colour == "Red"
    assert parse_markers_csv(crlf)[0].frame == 96
    assert parse_markers_csv(bom)[0].timecode == "01:00:00:00"
    assert parse_markers_csv(bom)[0].frame is None
    assert parse_markers_csv(bom)[0].name == "Only tc"
    assert parse_markers_csv(bom)[0].duration == 2


def test_marker_errors():
    header = "timecode,frame,colour,name,note,duration\n"
    with pytest.raises(ValueError, match="frame or a timecode"):
        parse_markers_csv(header + ",,,,note,1\n")
    with pytest.raises(ValueError, match="colour"):
        parse_markers_csv(header + "01:00:00:00,1,,Name,Note,1\n")
    with pytest.raises(ValueError, match="whole number"):
        parse_markers_csv(header + "01:00:00:00,1.5,Red,Name,Note,1\n")
    with pytest.raises(ValueError, match="missing"):
        parse_markers_csv("timecode,frame,name\n")
    with pytest.raises(ValueError, match="repeats"):
        parse_markers_csv("colour,color,frame,timecode,name,note,duration\n")


def test_blank_marker_lines_are_skipped():
    text = "timecode,frame,colour,name,note,duration\n\n01:00:00:00,0,Red,A,B,1\n,, ,,,\n"
    assert len(parse_markers_csv(text)) == 1


def test_render_csv_preserves_windows_paths_and_header_spelling():
    text = (
        "Timeline Name,Preset Name,Output Folder,File Name\n"
        "Timeline 1,H.264 Master,C:\\out\\reels,timeline-1\n"
        "\n"
    )
    jobs = parse_render_csv(text)
    assert jobs == [
        RenderJob("Timeline 1", "H.264 Master", r"C:\out\reels", "timeline-1")
    ]
    crlf = format_render_csv(jobs)
    assert "\r\n" in crlf
    assert parse_render_csv(crlf) == jobs


def test_render_csv_filename_alias_and_errors():
    text = "timeline_name,preset_name,output_folder,filename\nCut,Preset,output,cut\n"
    assert parse_render_csv(text)[0].file_name == "cut"
    with pytest.raises(ValueError, match="file name is empty"):
        parse_render_csv(
            "timeline_name,preset_name,output_folder,file_name\nCut,Preset,output,\n"
        )
    with pytest.raises(ValueError, match="no header"):
        parse_render_csv("")


def test_extra_render_column_is_ignored():
    text = (
        "timeline_name,preset_name,output_folder,file_name,note\n"
        "Cut,Preset,output,cut,ignore me\n"
    )
    assert parse_render_csv(text)[0].timeline_name == "Cut"
