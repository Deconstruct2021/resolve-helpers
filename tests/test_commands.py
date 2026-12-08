import subprocess
import sys
from pathlib import Path

import pytest

from resolve_helpers.arguments import UsageError, import_folder, marker_target, render_target
from resolve_helpers.commands import import_sequences_main, markers_main, render_main
from resolve_helpers.connection import connect_resolve
from resolve_helpers.csvio import read_markers_csv, write_markers_csv
from resolve_helpers.errors import ResolveHelpersError
from tests.fakes import FakeResolve, FakeTimeline

ROOT = Path(__file__).resolve().parents[1]


def _plate(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for frame in (1, 2, 3):
        (folder / f"plate_{frame:04d}.png").write_bytes(b"x")
    (folder / "plate.txt").write_text("Note\n", encoding="utf-8")


def test_argument_precedence():
    assert import_folder("from-arg", {"RESOLVE_HELPERS_SEQUENCE_DIR": "from-env"}, "from-file") == "from-arg"
    assert import_folder(None, {"RESOLVE_HELPERS_SEQUENCE_DIR": "from-env"}, "from-file\n") == "from-env"
    assert import_folder(None, {}, "# comment\nfrom-file\n") == "from-file"
    with pytest.raises(UsageError):
        import_folder(None, {}, None)

    assert marker_target("export", "markers.csv", {}, "import\nother.csv") == ("export", "markers.csv")
    assert marker_target(None, None, {"RESOLVE_HELPERS_MARKERS_ACTION": "IMPORT"}, "export\nfile.csv") == (
        "import",
        "file.csv",
    )
    action, path = marker_target(None, None, {}, "export\nC:\\marks\\markers.csv\n")
    assert action == "export"
    assert path == r"C:\marks\markers.csv"

    assert render_target("jobs.csv", False, {"RESOLVE_HELPERS_RENDER_START": "yes"}, "other.csv\nstart") == (
        "jobs.csv",
        False,
    )
    assert render_target("jobs.csv", True, {}, None) == ("jobs.csv", True)
    assert render_target(None, False, {"RESOLVE_HELPERS_RENDER_CSV": "env.csv", "RESOLVE_HELPERS_RENDER_START": "1"}, "file.csv\nstart") == (
        "env.csv",
        True,
    )
    assert render_target(None, False, {}, "D:\\renders\\jobs.csv\nstart\n") == (r"D:\renders\jobs.csv", True)
    with pytest.raises(UsageError):
        render_target(None, False, {"RESOLVE_HELPERS_RENDER_CSV": "env.csv", "RESOLVE_HELPERS_RENDER_START": "maybe"}, None)


def test_dry_run_does_not_connect(tmp_path, capsys):
    _plate(tmp_path / "plate")

    def factory():
        raise AssertionError("dry run connected")

    code = import_sequences_main([str(tmp_path), "--dry-run"], resolve_factory=factory)
    assert code == 0
    captured = capsys.readouterr()
    assert "dry-run: bin plate:" in captured.out
    assert "plate_%04d.png" in captured.out
    assert "comments=plate.txt" in captured.out


def test_import_command_uses_the_fake_and_a_path_file(tmp_path, capsys):
    folder = tmp_path / "plate"
    _plate(folder)
    resolve = FakeResolve()
    script_dir = tmp_path / "scripts"
    script_dir.mkdir()
    (script_dir / "import-sequences.path").write_text(f"# folder\n{folder}\n", encoding="utf-8")
    code = import_sequences_main(
        [],
        script_dir=script_dir,
        resolve_factory=lambda: resolve,
    )
    assert code == 0
    assert "imported: bin plate:" in capsys.readouterr().out
    assert resolve.project.pool.imports[0][1][0]["EndIndex"] == 3


def test_marker_command_roundtrip(tmp_path, capsys):
    resolve = FakeResolve()
    timeline = FakeTimeline(
        "Timeline 1",
        markers={0: {"color": "Blue", "duration": 1, "note": "Open", "name": "Start"}},
    )
    resolve.project.current = timeline
    path = tmp_path / "markers.csv"
    code = markers_main(["export", str(path)], resolve_factory=lambda: resolve)
    assert code == 0
    rows = read_markers_csv(path)
    assert rows[0].frame == 0
    assert rows[0].timecode == "01:00:00:00"
    assert rows[0].colour == "Blue"

    other = FakeResolve()
    other.project.current = FakeTimeline("Timeline 1")
    code = markers_main(["import", str(path), "--dry-run"])
    assert code == 0
    assert "1 marker row" in capsys.readouterr().out
    code = markers_main(["import", str(path)], resolve_factory=lambda: other)
    assert code == 0
    assert other.project.current.added[0][0] == 0
    assert other.project.current.added[0][1] == "Blue"


def test_render_command_start_flag(tmp_path, capsys):
    path = tmp_path / "jobs.csv"
    path.write_text(
        "timeline_name,preset_name,output_folder,file_name\n"
        "Timeline 1,H.264 Master,output,timeline-1\n",
        encoding="utf-8",
    )
    code = render_main([str(path), "--dry-run", "--start"])
    captured = capsys.readouterr()
    assert code == 0
    assert "dry-run: Timeline 1" in captured.out
    assert "does not queue" in captured.out

    resolve = FakeResolve()
    resolve.project.timelines = [FakeTimeline("Timeline 1")]
    code = render_main([str(path)], resolve_factory=lambda: resolve)
    assert code == 0
    assert resolve.project.started is None
    assert resolve.project.jobs[0]["settings"]["CustomName"] == "timeline-1"
    code = render_main(
        [str(path), "--start"],
        environ={"RESOLVE_HELPERS_RENDER_START": "yes"},
        resolve_factory=lambda: resolve,
    )
    assert code == 0
    assert resolve.project.started[1] is False
    assert "Started 1 job." in capsys.readouterr().out


def test_scripts_help_and_example_dry_run():
    script = ROOT / "scripts" / "import-sequences.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "folder" in completed.stdout.lower()
    completed = subprocess.run(
        [sys.executable, str(script), "--dry-run", str(ROOT / "examples" / "sequences")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "bin plate" in completed.stdout
    assert "bin grade" in completed.stdout
    assert "bin wedge" in completed.stdout
    assert "bin other" in completed.stdout

    markers = ROOT / "scripts" / "markers-to-csv.py"
    completed = subprocess.run(
        [sys.executable, str(markers), "import", str(ROOT / "examples" / "markers.csv"), "--dry-run"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "Green" in completed.stdout

    render = ROOT / "scripts" / "render-from-list.py"
    completed = subprocess.run(
        [sys.executable, str(render), str(ROOT / "examples" / "render-jobs.csv"), "--dry-run"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "Timeline 1" in completed.stdout
    assert "H.264 Master" in completed.stdout


def test_connect_uses_an_injected_object_or_scriptapp():
    resolve = FakeResolve()
    assert connect_resolve(resolve) is resolve
    with pytest.raises(ResolveHelpersError, match="DaVinciResolveScript"):
        connect_resolve(None)

    class Module:
        def __init__(self, app):
            self.app = app
            self.seen = None

        def scriptapp(self, name):
            self.seen = name
            return self.app

    module = Module(resolve)
    assert connect_resolve(None, module) is resolve
    assert module.seen == "Resolve"
    with pytest.raises(ResolveHelpersError):
        connect_resolve(None, Module(None))

    class Broken:
        def scriptapp(self, name):
            raise RuntimeError("down")

    with pytest.raises(ResolveHelpersError, match="failed"):
        connect_resolve(None, Broken())


def test_write_markers_parent_directory(tmp_path):
    path = tmp_path / "out" / "markers.csv"
    write_markers_csv(path, [])
    assert path.is_file()
    assert read_markers_csv(path) == []
