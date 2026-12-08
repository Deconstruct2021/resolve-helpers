# resolve-helpers

Small Python scripts for DaVinci Resolve. They import numbered image sequences into the media pool, copy timeline markers to and from CSV, and add render jobs from a CSV.

Version 0.1.0. Python 3.10 or newer. The scripts use the standard library only. pytest is a development extra, not a runtime dependency.

The parts that talk to Resolve are thin. Sequence detection, sidecar reading, CSV, and timecode maths are ordinary Python and have unit tests that do not start Resolve. Those tests use a fake Resolve object where a test has to walk a project.

This was not run inside Resolve. The method names and arguments below follow public copies of Blackmagic's scripting documents. Where a behaviour was not in those documents, or was not tried, the README says so.

## Scripts

`import-sequences` walks a folder, including subfolders, and groups numbered `png`, `exr`, `jpg`, `jpeg`, `tif`, and `tiff` files. Each group of at least two contiguous frames is imported as one media pool clip. The bin is a folder under the media pool root. If the directory contains one sequence, the bin is named after that directory. If it contains more than one, the bin is named after the sequence prefix. A `.txt` sidecar is written to the clip's `Comments` metadata. A `.json` sidecar is written to `Description`, as raw text.

`markers-to-csv export` writes the current timeline's markers to CSV: timecode, frame, colour, name, note, duration. `markers-to-csv import` reads that CSV and adds markers. It does not delete markers that are already there.

`render-from-list` reads a CSV of jobs (timeline name, preset name, output folder, file name) and adds each one to the render queue. It does not start rendering unless `--start` is passed.

`--dry-run` on `import-sequences`, on `markers-to-csv import`, and on `render-from-list` prints what it would do and does not connect to Resolve. `markers-to-csv export` has no dry run, because the markers come from the open timeline.

## Per Blackmagic docs

Blackmagic's [DaVinci Resolve 17 New Features Guide](https://documents.blackmagicdesign.com/SupportNotes/DaVinci_Resolve_17_New_Features_Guide.pdf) says to open Help > Documentation > Developer and the Scripting folder for the readme and examples. That PDF also gives these Deliver-page script folders:

- macOS: `/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Deliver/`
- Windows: `C:\ProgramData\Blackmagic Design\DaVinci Resolve\Fusion\Scripts\Deliver`
- Linux: `/opt/resolve/Fusion/Scripts/Deliver`

The longer script-folder list, the external-scripting preference, and the API calls below are from a public transcription of the scripting documents that ship with Resolve: [Resolve API introduction](https://wheheohu.github.io/bmd_doc/ResolveAPI/intro), [MediaPool](https://wheheohu.github.io/bmd_doc/ResolveAPI/21.0.2/resolve_api/MediaPool), [Timeline](https://wheheohu.github.io/bmd_doc/ResolveAPI/21.0.2/resolve_api/Timeline), and [Project](https://wheheohu.github.io/bmd_doc/ResolveAPI/21.0.3/resolve_api/Project). That site says it is transcribed from the installed docs. It is not Blackmagic's website. Resolve is not installed in the environment where this repository was written, so the original `README` and `DaVinciResolveScript.pyi` were not opened here. Render-setting key names used by this project also appear in the public copy at <https://wiki.dvresolve.com/developer-docs/scripting-api>.

### What needs Resolve Studio

The transcribed introduction says external scripting is configured in DaVinci Resolve Studio, under Preferences > System > General. The choices it lists are None, Local, and Network. For a script started outside Resolve on the same machine, set that preference to Local. The introduction says to be aware of the security implications of running scripts and of allowing scripting access from outside Resolve.

The same introduction describes the Workspace > Scripts menu for DaVinci Resolve, not only for Studio. It says scripts launched inside Resolve already have a `resolve` object, so they do not need `import DaVinciResolveScript`.

These scripts were not run in the free version or in Studio. Third-party writeups from 2026 say that Resolve 21.1 limited Python scripting to Studio. That claim was not checked against Blackmagic's own text here, and it was not checked by running either version. If you are on the free app, try one script. If the `resolve` object is missing and `import DaVinciResolveScript` fails, the transcription's Studio section is the relevant one.

`import-sequences` calls `SetMetadata("Comments", text)` and `SetMetadata("Description", text)`. The MediaPoolItem page documents `SetMetadata(metadataType, metadataValue)` and does not list the legal keys. `Comments` and `Description` are the media pool field names. If a version rejects a key, the call returns false and the script reports that. The clip import is separate from that call.

Nothing in the pages read for this project says that image-sequence import, marker read/write, or render-queue submission is itself a Studio-only feature, apart from the external-scripting preference being described under Studio. That is not the same as a test on the free version.

### Run from Workspace > Scripts

The introduction says Resolve scans the folders below on startup and lists the scripts under Workspace > Scripts. Place a script in `Utility` to list it on every page. Restart Resolve after copying, because the scan is described as happening on startup. That restart was not confirmed by opening the menu.

Copy these into the `Utility` folder:

- `scripts/import-sequences.py`
- `scripts/markers-to-csv.py`
- `scripts/render-from-list.py`
- the `resolve_helpers` directory, next to those scripts

The script adds its own folder, and the parent of that folder, to `sys.path` when `resolve_helpers` is not already importable. Copying the package next to the script is what makes the import work in Resolve's Python. Resolve 21.1's bundled Python is described as not supporting pip.

All-users folders, from the introduction, and matching the Deliver paths in the Blackmagic PDF above:

| System | Folder |
| --- | --- |
| macOS | `/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts` |
| Windows | `%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Fusion\Scripts` |
| Linux | `/opt/resolve/Fusion/Scripts` |

Per-user folders, from the introduction only (they are not in the Resolve 17 PDF):

| System | Folder |
| --- | --- |
| macOS | `/Users/<user>/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts` |
| Windows | `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts` |
| Linux | `$HOME/.local/share/DaVinciResolve/Fusion/Scripts` |

`<user>` is the account name on that computer. The introduction leaves that component blank. The Linux per-user path is copied as written, including `DaVinciResolve` with no space.

The introduction says that on some Linux ISO installs the Developer/Scripting path uses `/home/resolve` instead of `/opt/resolve`. It says that about the Developer/Scripting path, not about the Fusion/Scripts folder. It is not clear from that sentence whether those installs also move the Scripts folder.

The Scripts menu does not grow a prompt for arguments. These scripts therefore also read environment variables, and a small path file next to the script, when the command line does not include a path. Whether the menu passes arguments was not confirmed on a running Resolve. The usual result of launching the script file is that there are no extra arguments.

| Script | Environment variable | Path file, next to the script |
| --- | --- | --- |
| `import-sequences` | `RESOLVE_HELPERS_SEQUENCE_DIR` | `import-sequences.path`, one folder path |
| `markers-to-csv` | `RESOLVE_HELPERS_MARKERS_ACTION` (`export` or `import`) and `RESOLVE_HELPERS_MARKERS_CSV` | `markers-to-csv.path`, action on one line, CSV path on another |
| `render-from-list` | `RESOLVE_HELPERS_RENDER_CSV`. `RESOLVE_HELPERS_RENDER_START` may be `1`, `true`, `yes`, `on`, `0`, `false`, `no`, or `off` | `render-from-list.path`, the CSV path, and optionally a line that is `start` or `nostart` (case is ignored) |

Lines that are empty or start with `#` are ignored. The path file is UTF-8. A BOM is accepted.

Precedence is the command line, then the environment, then the path file. `--start` is the only way to start renders when the CSV path came from the command line. A start request in the environment or the path file is used only when that same source also supplied the CSV path. That is so a leftover variable does not start renders for a one-off command.

### Run from an external Python

Resolve has to be running. For your own Python (3.6 or newer is what the introduction says; this project itself requires 3.10), the introduction tells you to set `RESOLVE_SCRIPT_API`, `RESOLVE_SCRIPT_LIB`, and `PYTHONPATH`, then `import DaVinciResolveScript`.

The HTML transcription of the Windows `PYTHONPATH` line contained spaces inside `%PYTHONPATH%`. Those spaces are not valid variable syntax. The line below omits them. The variable names match the transcription. Whether the original README has those spaces was not checked, because the installed file was not opened.

macOS:

```bash
export RESOLVE_SCRIPT_API="/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting"
export RESOLVE_SCRIPT_LIB="/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Libraries/Fusion/fusionscript.so"
export PYTHONPATH="$PYTHONPATH:$RESOLVE_SCRIPT_API/Modules/"
```

Windows, in `cmd`:

```bat
set RESOLVE_SCRIPT_API=%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting
set RESOLVE_SCRIPT_LIB=C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll
set PYTHONPATH=%PYTHONPATH%;%RESOLVE_SCRIPT_API%\Modules\
```

Linux:

```bash
export RESOLVE_SCRIPT_API="/opt/resolve/Developer/Scripting"
export RESOLVE_SCRIPT_LIB="/opt/resolve/libs/Fusion/fusionscript.so"
export PYTHONPATH="$PYTHONPATH:$RESOLVE_SCRIPT_API/Modules/"
```

The introduction says a standard ISO Linux install may need `/home/resolve` instead of `/opt/resolve` in those Developer/Scripting paths.

It also says Resolve 21.1 and newer ship a Python 3.14 at these paths, and that `import DaVinciResolveScript` works there without the variables above. pip is described as unsupported in that Python. This was not tried.

- macOS: `/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Applications/ResolvePython`
- Windows: `C:\Program Files\Blackmagic Design\DaVinci Resolve\ResolvePython\ResolvePython.exe`
- Linux: `/opt/resolve/bin/ResolvePython`

From a checkout, without installing:

```bash
python scripts/import-sequences.py /path/to/frames
python scripts/markers-to-csv.py export /path/to/markers.csv
python scripts/markers-to-csv.py import /path/to/markers.csv
python scripts/render-from-list.py /path/to/jobs.csv
python scripts/render-from-list.py /path/to/jobs.csv --start
```

After `python -m pip install -e .` the same commands are on `PATH` as `import-sequences`, `markers-to-csv`, and `render-from-list`. The path files are read next to `scripts/*.py`, not next to the installed console scripts. Use arguments or environment variables for the installed commands.

Inside Resolve, the script uses a `resolve` object already defined on the script globals or on builtins, if that object has `GetProjectManager`. The introduction says internal scripts already have `resolve` defined. Which Python namespace holds it was not confirmed, so both are checked. Otherwise the script imports `DaVinciResolveScript` and calls `scriptapp("Resolve")`, which is the example in the introduction.

## import-sequences

```text
import-sequences [--dry-run] FOLDER
```

A frame file is an image whose name ends in a dot extension of `png`, `exr`, `jpg`, `jpeg`, `tif`, or `tiff`, and whose stem ends in digits. The digits are the frame number. `plate_0001.png` has prefix `plate_`, frame 1, width 4. `grade.1001.jpg` has prefix `grade.`. `jpg` and `jpeg` are not treated as the same extension, and neither are `tif` and `tiff`. Extension case is ignored for grouping. If one group mixes `.png` and `.PNG`, that group is skipped and reported, because the import pattern can only name one spelling.

Files are grouped by directory, prefix, extension, and digit width. `shot_01.png` and `shot_0001.png` are different groups. A gap in the frame numbers splits a group. A run of one frame is skipped. The import API takes `StartIndex` and `EndIndex` as one continuous range. The [MediaPool page](https://wheheohu.github.io/bmd_doc/ResolveAPI/21.0.2/resolve_api/MediaPool) says:

> Each clipInfo gets imported as one MediaPoolItem unless 'Show Individual Frames' is turned on. Example: `ImportMedia([{"FilePath": "file_%03d.dpx", "StartIndex": 1, "EndIndex": 100}])` would import clip `file_[001-100].dpx`.

This script sends one dict of that shape per sequence, with an absolute path and `%0Nd` for the width it found. It does not change 'Show Individual Frames'. No method for that setting was in the pages read here. A prefix that contains `%` is skipped, because it would clash with that pattern.

Directories whose names start with `.` are not walked. `os.walk` does not follow directory symlinks. A symlink to a file is included when `Path.is_file` is true.

The bin is created with `AddSubFolder` under the root folder, or reused when `GetSubFolderList` already has a folder of that exact name. The page says `GetSubFolderList` returns a list. If a build returns a dict, the values are used. `SetCurrentFolder` is called before `ImportMedia`. Importing the same sequence again can create another clip. Duplicate handling was not checked in Resolve.

Sidecar lookup, in the sequence's directory:

1. `{prefix}.txt` and `{prefix}.json`, after removing one trailing `_`, `.`, `-`, or space from the prefix. `plate_` matches `plate.txt`.
2. If that file is missing, the prefix with the separator left on, such as `plate_.txt`.
3. If the prefix is empty (`0001.exr`), `{folder name}.txt` and `{folder name}.json`.

An exact name wins. Otherwise one case-insensitive match is used. The comparison uses the names from the directory listing, so the reported file name is the spelling stored on disk. On a case-insensitive volume, asking whether `plate.txt` exists would also succeed for a file stored as `Plate.TXT`. The file must be UTF-8, at most 65536 bytes. That limit is this tool's, not a documented Resolve limit. Newlines are stored as `\n`, and one trailing newline is removed. An empty file is ignored. `.json` is not parsed. A bad sidecar is reported, and the clip is still imported when the import itself succeeds.

## markers-to-csv

```text
markers-to-csv export CSV
markers-to-csv import CSV
markers-to-csv import CSV --dry-run
```

The header is:

```text
timecode,frame,colour,name,note,duration
```

`color` is accepted as an alias of `colour` on read. Header matching ignores case, spaces, and underscores.

`GetMarkers` is documented with this example on the Timeline page: a value of `{96.0: {'color': 'Green', 'duration': 1.0, 'note': '', 'name': 'Marker 1', 'customData': ''}}` indicates one green marker at timeline offset 96. The `frame` column is that offset, converted to an integer. The `timecode` column is the timeline start timecode plus that offset. The frame rate comes from `Timeline.GetSetting("timelineFrameRate")` when that returns a value, otherwise from `Project.GetSetting("timelineFrameRate")`. The project property text says a value such as `29.97 DF` enables drop frame and `29.97` does not. This script follows that. It counts 24 frames per second for 23.976 and 24, 30 for 29.97 and 30, and 60 for 59.94 and 60. Drop-frame timecode skips `;00` and `;01` at the start of each minute except every tenth minute, and skips four frame numbers at 59.94. Hours are not wrapped at 24. The separator is `;` before the frame when drop frame is on, and `:` otherwise.

On import, a filled `frame` column is passed to `AddMarker` as the frame id. The timecode is not used to place that marker. If the timecode does not match the frame, the script prints a warning and still uses the frame. If `frame` is empty, the offset is the timecode minus the timeline start. `customData` is not in the CSV. Import passes an empty string. The Timeline page says `customData` is optional and is not shown in the UI. `AddMarker` returning false is reported for that row. An existing marker at the same frame is one reason that can happen. That case was not tried in Resolve. Colours are passed through unchanged. The example in the docs uses names such as `Green`. This script does not check the colour against a list.

CSV files are written as UTF-8 with a BOM and CRLF line endings. The reader also accepts UTF-8 without a BOM, and LF or CRLF. The parent directory of the output CSV is created if it is missing. Notes may contain commas, quotes, and newlines. Those are quoted by the CSV writer.

## render-from-list

```text
render-from-list [--dry-run] [--start] CSV
```

The header is:

```text
timeline_name,preset_name,output_folder,file_name
```

`filename` is accepted as `file_name`. Paths are passed to Resolve unchanged, so use a path that is valid on the machine running Resolve. The script does not create the output folder. Whether Resolve creates a missing `TargetDir` was not checked.

For each row the script:

1. Finds the timeline by `GetTimelineByIndex` (the index is 1-based) and `GetName`. The name must match exactly. More than one match is an error.
2. Calls `SetCurrentTimeline`.
3. Calls `LoadRenderPreset`. If that returns false, and `GetRenderPresetList` returns strings or dictionaries with `Name`, `name`, or `PresetName`, those names are included in the error. The Project page says the method returns a list of presets and their information. It does not specify the shape. Anything else is left out of the message.
4. Calls `SetRenderSettings` with `TargetDir` and `CustomName` only. Those keys are named on the Project page for quick export, and in the render-settings list in the wiki copy. The preset's other settings, including individual-clip versus single-clip mode, are left as the preset set them. `CustomName` is passed through, extension included if you wrote one.
5. Calls `AddRenderJob`. The Project page says this returns a unique job id string. If the return value is not a non-empty string, the row is an error.

The current timeline and the current render preset are left on the last job that got that far. The script does not try to put the previous timeline back. It is not confirmed here that a queued job keeps the timeline that was current when `AddRenderJob` was called. The pages say `AddRenderJob` adds a job from the current render settings.

`--start` calls `StartRendering(job_ids, False)` after every row has been queued. The Project page says that form starts the jobs indicated by the ids, and that the boolean is interactive mode. `False` is passed so the script does not ask for the interactive UI. This was not tried. If any row failed, `StartRendering` is not called. Jobs that were queued stay in the queue. The script does not call `DeleteAllRenderJobs` and does not start jobs it did not add. If a job id is missing, it also does not call `StartRendering()` with no ids, because that form is documented to start every queued job.

An empty job list is an error. A header-only marker CSV is a successful export of no markers, and a successful import of nothing.

## Examples

See `examples/README.md`. The files there are synthetic.

## Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Quote `".[dev]"` on Windows. The GitHub Actions workflow runs those tests on Ubuntu, Windows, and macOS, on Python 3.10 and 3.12. It sets `permissions: contents: read`.

## Layout

| Path | Role |
| --- | --- |
| `resolve_helpers/sequences.py` | Find image sequences and choose bin names |
| `resolve_helpers/sidecars.py` | Read `.txt` and `.json` sidecars |
| `resolve_helpers/timecode.py` | Frame rates and timecode |
| `resolve_helpers/csvio.py` | Read and write CSV |
| `resolve_helpers/markers.py` | Turn `GetMarkers` data into rows, and the reverse |
| `resolve_helpers/resolve_calls.py` | The Resolve method calls |
| `resolve_helpers/connection.py` | Find the `resolve` object |
| `resolve_helpers/commands.py` | Command line |
| `scripts/` | Files to copy into Resolve's Scripts folder |

## Not verified

- None of these scripts was executed in DaVinci Resolve, free or Studio.
- Whether the free version still provides the `resolve` object or lists `.py` files under Workspace > Scripts.
- Whether `SetMetadata` accepts `Comments` and `Description` on every version.
- Whether marker frame ids are timeline offsets on every version. The Timeline page's example calls 96 an offset, and this script treats the frame column that way. `GetStartFrame` was not used, because the example talks about an offset rather than that frame number.
- Whether `AddRenderJob` stores the timeline and the `TargetDir`/`CustomName` that were current when it was called.
- Whether `StartRendering([job_ids], False)` leaves other queued jobs idle. The page says it starts the indicated jobs.
- Whether Resolve imports a sequence when some files in the `StartIndex`/`EndIndex` range are missing. This script does not ask it to.
- Whether 'Show Individual Frames' is on in a given project.
- The Linux ISO path question above.
- The spaces in the transcribed Windows `PYTHONPATH` line.

## Licence

MIT licence. Copyright (c) 2026 Deconstruct. See `LICENSE`.
