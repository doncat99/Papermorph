"""Local project storage for the Papermorph studio."""

import json
import os
import re
import tempfile
import uuid
from pathlib import Path


ID = re.compile(r"^[0-9a-f]{32}$")
SCENE_ID = re.compile(r"^[a-z][a-z0-9]{0,31}$")
ASSET = re.compile(r"^[0-9a-f]{24}\.(?:png|jpg|jpeg|webp)$")


class ProjectStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, project_id):
        if not isinstance(project_id, str) or not ID.fullmatch(project_id):
            raise ValueError("Invalid project ID")
        return self.root / project_id / "project.json"

    def create(self, title):
        if not isinstance(title, str) or not title.strip():
            raise ValueError("A project title is required")
        project = {"version": 1, "id": uuid.uuid4().hex, "title": title.strip(), "scenes": []}
        self.save(project)
        return project

    def load(self, project_id):
        project = json.loads(self.path(project_id).read_text(encoding="utf-8"))
        self.validate(project, project_id)
        return project

    def save(self, project):
        if not isinstance(project, dict):
            raise ValueError("Project must be an object")
        project_id = project.get("id")
        self.validate(project, project_id)
        target = self.path(project_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(project, ensure_ascii=False, indent=2) + "\n"
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as file:
                name = file.name
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, target)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    def list(self):
        projects = []
        for path in self.root.glob("*/project.json"):
            try:
                project = self.load(path.parent.name)
                projects.append({"id": project["id"], "title": project["title"]})
            except (OSError, ValueError, TypeError):
                projects.append({"id": path.parent.name, "error": "Project cannot be read"})
        return projects

    @staticmethod
    def validate(project, project_id):
        if not isinstance(project, dict) or project.get("version") != 1:
            raise ValueError("Unsupported project format")
        if not isinstance(project_id, str) or not ID.fullmatch(project_id) or project.get("id") != project_id:
            raise ValueError("Invalid project ID")
        if not isinstance(project.get("title"), str) or not project["title"].strip():
            raise ValueError("A project title is required")
        if not isinstance(project.get("scenes"), list):
            raise ValueError("Scenes must be a list")
        if len(project["title"]) > 160 or len(project["scenes"]) > 100:
            raise ValueError("Project is too large")
        seen = set()
        for scene in project["scenes"]:
            if not isinstance(scene, dict) or not SCENE_ID.fullmatch(str(scene.get("id", ""))):
                raise ValueError("Invalid scene ID")
            if scene["id"] in seen:
                raise ValueError("Duplicate scene ID")
            seen.add(scene["id"])
            for key, limit in (("title", 160), ("visual", 1000), ("narration", 5000)):
                if not isinstance(scene.get(key), str) or len(scene[key]) > limit:
                    raise ValueError("Invalid scene " + key)
            image = scene.get("image", "")
            if not isinstance(image, str) or (image and not ASSET.fullmatch(image)):
                raise ValueError("Invalid image reference")
            if scene.get("motion", "still") not in ("still", "fade", "push"):
                raise ValueError("Invalid scene motion")
