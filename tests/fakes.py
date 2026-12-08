"""Small stand-ins for the Resolve objects the scripts call."""


class FakeClip:
    def __init__(self, fail_metadata=False):
        self.metadata = {}
        self.fail_metadata = fail_metadata

    def SetMetadata(self, key, value):
        if self.fail_metadata:
            return False
        self.metadata[key] = value
        return True

    def GetName(self):
        return "clip"


class FakeFolder:
    def __init__(self, name):
        self._name = name
        self.subfolders = []
        self.as_dict = False

    def GetName(self):
        return self._name

    def GetSubFolderList(self):
        if self.as_dict:
            return {folder.GetName(): folder for folder in self.subfolders}
        return list(self.subfolders)


class FakePool:
    def __init__(self):
        self.root = FakeFolder("Master")
        self.current = None
        self.imports = []
        self.fail_import = False

    def GetRootFolder(self):
        return self.root

    def AddSubFolder(self, folder, name):
        created = FakeFolder(name)
        folder.subfolders.append(created)
        return created

    def SetCurrentFolder(self, folder):
        self.current = folder
        return True

    def ImportMedia(self, items):
        self.imports.append((self.current, items))
        if self.fail_import:
            return []
        clips = []
        for _item in items:
            clips.append(FakeClip())
        return clips


class FakeTimeline:
    def __init__(self, name, rate="24", start="01:00:00:00", markers=None, use_setting=True):
        self.name = name
        self.rate = rate
        self.start = start
        self.markers = dict(markers or {})
        self.use_setting = use_setting
        self.added = []

    def GetName(self):
        return self.name

    def GetSetting(self, key):
        if not self.use_setting:
            return ""
        if key == "timelineFrameRate":
            return self.rate
        return ""

    def GetStartTimecode(self):
        return self.start

    def GetMarkers(self):
        return dict(self.markers)

    def AddMarker(self, frame, color, name, note, duration, customData=""):
        if frame in self.markers:
            return False
        self.markers[frame] = {
            "color": color,
            "name": name,
            "note": note,
            "duration": duration,
            "customData": customData,
        }
        self.added.append((frame, color, name, note, duration, customData))
        return True


class FakeProject:
    def __init__(self):
        self.pool = FakePool()
        self.timelines = []
        self.current = None
        self.rate = "24"
        self.presets = ["H.264 Master"]
        self.preset = None
        self.settings = None
        self.jobs = []
        self.started = None
        self.block_timeline = False

    def GetMediaPool(self):
        return self.pool

    def GetCurrentTimeline(self):
        return self.current

    def SetCurrentTimeline(self, timeline):
        if self.block_timeline:
            return False
        self.current = timeline
        return True

    def GetTimelineCount(self):
        return len(self.timelines)

    def GetTimelineByIndex(self, index):
        return self.timelines[index - 1]

    def GetSetting(self, key):
        if key == "timelineFrameRate":
            return self.rate
        return ""

    def GetRenderPresetList(self):
        return list(self.presets)

    def LoadRenderPreset(self, name):
        if name not in self.presets:
            return False
        self.preset = name
        return True

    def SetRenderSettings(self, settings):
        self.settings = dict(settings)
        return True

    def AddRenderJob(self):
        job_id = f"job-{len(self.jobs) + 1}"
        self.jobs.append(
            {
                "id": job_id,
                "timeline": None if self.current is None else self.current.GetName(),
                "preset": self.preset,
                "settings": dict(self.settings or {}),
            }
        )
        return job_id

    def StartRendering(self, job_ids, interactive=False):
        self.started = (list(job_ids), interactive)
        return True


class FakeProjectManager:
    def __init__(self, project):
        self.project = project

    def GetCurrentProject(self):
        return self.project


class FakeResolve:
    def __init__(self, project=None):
        self.project = FakeProject() if project is None else project
        self.manager = FakeProjectManager(self.project)

    def GetProjectManager(self):
        return self.manager
