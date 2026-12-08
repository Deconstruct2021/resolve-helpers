from pathlib import Path

from resolve_helpers.csvio import MarkerRow, RenderJob
from resolve_helpers.errors import ResolveHelpersError
from resolve_helpers.resolve_calls import (
    current_project,
    export_markers,
    import_image_sequences,
    import_markers,
    queue_render_jobs,
)
from resolve_helpers.sequences import discover
from resolve_helpers.sidecars import find_sidecar
from tests.fakes import FakeResolve

import pytest


def _frames(folder: Path, prefix="plate_", count=3):
    folder.mkdir(parents=True, exist_ok=True)
    for frame in range(1, count + 1):
        (folder / f"{prefix}{frame:04d}.png").write_bytes(b"x")


def test_import_creates_a_bin_and_reuses_it(tmp_path):
    folder = tmp_path / "plate"
    _frames(folder)
    (folder / "plate.txt").write_text("A note\n", encoding="utf-8")
    (folder / "plate.json").write_text('{"shot": "plate"}\n', encoding="utf-8")
    scan = discover(folder)
    sidecars = {sequence: find_sidecar(sequence) for sequence in scan.sequences}
    resolve = FakeResolve()
    reports = import_image_sequences(resolve.project, scan.sequences, sidecars)
    assert reports[0].error is None
    assert reports[0].bin_name == "plate"
    pool = resolve.project.pool
    assert len(pool.root.subfolders) == 1
    current, payload = pool.imports[0]
    assert current.GetName() == "plate"
    info = payload[0]
    assert info["StartIndex"] == 1
    assert info["EndIndex"] == 3
    assert info["FilePath"].endswith("plate_%04d.png")
    reports = import_image_sequences(resolve.project, scan.sequences, sidecars)
    assert reports[0].error is None
    assert len(pool.root.subfolders) == 1
    assert pool.imports[-1][1][0]["FilePath"].endswith("plate_%04d.png")
    assert pool.imports[0][0].GetName() == "plate"


def test_import_metadata_values(tmp_path):
    folder = tmp_path / "plate"
    _frames(folder)
    (folder / "plate.txt").write_text("A note\n", encoding="utf-8")
    (folder / "plate.json").write_text('{"shot": "plate"}', encoding="utf-8")
    scan = discover(folder)
    sidecars = {sequence: find_sidecar(sequence) for sequence in scan.sequences}
    resolve = FakeResolve()
    import_image_sequences(resolve.project, scan.sequences, sidecars)
    # FakePool.ImportMedia builds clips and returns them. They are not kept
    # except by the test if we wrap the method. Call SetMetadata through a
    # second look at the last returned clips by patching ImportMedia.
    clips = []
    original = resolve.project.pool.ImportMedia

    def remember(items):
        created = original(items)
        clips.extend(created)
        return created

    resolve.project.pool.ImportMedia = remember
    resolve.project.pool.root.subfolders.clear()
    import_image_sequences(resolve.project, scan.sequences, sidecars)
    assert clips[0].metadata["Comments"] == "A note"
    assert clips[0].metadata["Description"] == '{"shot": "plate"}'


def test_two_sequences_get_two_bins_and_metadata_failure_is_reported(tmp_path):
    folder = tmp_path / "wedges"
    _frames(folder, "wedge_")
    _frames(folder, "other_")
    scan = discover(folder)
    assert len(scan.sequences) == 2
    resolve = FakeResolve()
    clips = []

    def remember(items):
        from tests.fakes import FakeClip

        clip = FakeClip(fail_metadata=True)
        clips.append(clip)
        resolve.project.pool.imports.append((resolve.project.pool.current, items))
        return [clip]

    resolve.project.pool.ImportMedia = remember
    sidecars = {sequence: find_sidecar(sequence) for sequence in scan.sequences}
    # Give one sequence a sidecar so SetMetadata is called.
    sequence = scan.sequences[0]
    (sequence.directory / f"{sequence.stripped_prefix}.txt").write_text("note\n", encoding="utf-8")
    sidecars = {item: find_sidecar(item) for item in scan.sequences}
    reports = import_image_sequences(resolve.project, scan.sequences, sidecars)
    names = sorted(report.bin_name for report in reports)
    assert names == ["other", "wedge"]
    failed = [report for report in reports if report.error]
    assert len(failed) == 1
    assert "Comments" in failed[0].error


def test_dict_subfolder_list_is_reused(tmp_path):
    folder = tmp_path / "plate"
    _frames(folder)
    scan = discover(folder)
    resolve = FakeResolve()
    from tests.fakes import FakeFolder

    existing = FakeFolder("plate")
    resolve.project.pool.root.subfolders.append(existing)
    resolve.project.pool.root.as_dict = True
    reports = import_image_sequences(
        resolve.project, scan.sequences, {scan.sequences[0]: find_sidecar(scan.sequences[0])}
    )
    assert reports[0].error is None
    assert resolve.project.pool.current is existing
    assert len(resolve.project.pool.root.subfolders) == 1


def test_marker_export_and_import_roundtrip_on_the_fake():
    resolve = FakeResolve()
    timeline = resolve.project.current = __import__(
        "tests.fakes", fromlist=["FakeTimeline"]
    ).FakeTimeline(
        "Timeline 1",
        rate="24",
        start="01:00:00:00",
        markers={
            96.0: {"color": "Green", "duration": 1.0, "note": "hello", "name": "Mark", "customData": "x"}
        },
    )
    resolve.project.current = timeline
    exported = export_markers(resolve.project)
    assert exported.frame_rate == "24"
    assert exported.rows[0].frame == 96
    assert exported.rows[0].timecode == "01:00:04:00"
    assert exported.rows[0].colour == "Green"

    resolve.project.rate = "30"
    timeline.rate = "25"
    timeline.use_setting = True
    timeline.markers = {25: {"color": "Red", "duration": 1, "note": "", "name": "A"}}
    exported = export_markers(resolve.project)
    assert exported.rows[0].timecode == "01:00:01:00"

    timeline.use_setting = False
    resolve.project.rate = "24"
    timeline.markers = {24: {"color": "Red", "duration": 1, "note": "", "name": "A"}}
    exported = export_markers(resolve.project)
    assert exported.frame_rate == "24"
    assert exported.rows[0].timecode == "01:00:01:00"

    empty = __import__("tests.fakes", fromlist=["FakeTimeline"]).FakeTimeline("Empty")
    resolve.project.current = empty
    results = import_markers(
        resolve.project,
        [MarkerRow("01:00:04:00", 96, "Green", "Mark", "hello", 1)],
    )
    assert results[0].added is True
    assert empty.added[0] == (96, "Green", "Mark", "hello", 1, "")
    again = import_markers(
        resolve.project,
        [MarkerRow("01:00:04:00", 96, "Green", "Mark", "hello", 1)],
    )
    assert again[0].added is False
    assert again[0].error == "AddMarker returned false."


def test_render_queue_does_not_start_unless_asked():
    resolve = FakeResolve()
    from tests.fakes import FakeTimeline

    resolve.project.timelines = [
        FakeTimeline("Timeline 1"),
        FakeTimeline("Second Timeline"),
    ]
    jobs = [
        RenderJob("Timeline 1", "H.264 Master", r"C:\out\one", "timeline-1"),
        RenderJob("Second Timeline", "H.264 Master", "/out/two", "second"),
    ]
    reports = queue_render_jobs(resolve.project, jobs, start=False)
    assert resolve.project.started is None
    assert [report.job_id for report in reports] == ["job-1", "job-2"]
    assert reports[0].started is False
    assert resolve.project.jobs[0]["settings"] == {
        "TargetDir": r"C:\out\one",
        "CustomName": "timeline-1",
    }
    assert resolve.project.jobs[1]["settings"]["TargetDir"] == "/out/two"
    assert resolve.project.jobs[0]["timeline"] == "Timeline 1"
    assert resolve.project.jobs[1]["timeline"] == "Second Timeline"

    resolve.project.started = None
    resolve.project.jobs.clear()
    reports = queue_render_jobs(resolve.project, jobs, start=True)
    assert resolve.project.started == (["job-1", "job-2"], False)
    assert all(report.started for report in reports)


def test_render_errors_do_not_start_and_unknown_preset_lists_names():
    resolve = FakeResolve()
    from tests.fakes import FakeTimeline

    resolve.project.timelines = [FakeTimeline("Timeline 1"), FakeTimeline("Timeline 1")]
    jobs = [
        RenderJob("Missing", "H.264 Master", "output", "missing"),
        RenderJob("Timeline 1", "No Such Preset", "output", "bad-preset"),
    ]
    reports = queue_render_jobs(resolve.project, jobs, start=True)
    assert resolve.project.started is None
    assert "No timeline named 'Missing'" in reports[0].error
    assert "More than one timeline is named 'Timeline 1'" in reports[1].error

    resolve.project.timelines = [FakeTimeline("Timeline 1")]
    reports = queue_render_jobs(
        resolve.project,
        [RenderJob("Timeline 1", "No Such Preset", "output", "bad-preset")],
        start=False,
    )
    assert "No Such Preset" in reports[0].error
    assert "H.264 Master" in reports[0].error


def test_current_project_errors():
    resolve = FakeResolve()
    assert current_project(resolve) is resolve.project
    resolve.manager.project = None
    with pytest.raises(ResolveHelpersError, match="No project"):
        current_project(resolve)
    resolve.GetProjectManager = lambda: None
    with pytest.raises(ResolveHelpersError, match="project manager"):
        current_project(resolve)
