import tempfile
import unittest
from pathlib import Path

from projects import ProjectStore
import server


class ProjectStoreTest(unittest.TestCase):
    def test_save_reopen_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(directory)
            project = store.create("A book")
            project["scenes"] = [{"id": "s1", "title": "First", "visual": "Hello", "narration": "", "image": ""}]
            store.save(project)
            self.assertEqual(ProjectStore(directory).load(project["id"]), project)
            with self.assertRaises(ValueError):
                store.load("../outside")
            Path(store.path(project["id"])).write_text("{", encoding="utf-8")
            self.assertIn("error", store.list()[0])

    def test_export_needs_current_audio_but_preview_can_be_silent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "projects")
            project = store.create("A book")
            project["scenes"] = [{"id": "s1", "title": "First", "visual": "Hello", "narration": "Words", "image": ""}]
            store.save(project)
            previous = server.STORE
            server.STORE = store
            try:
                with self.assertRaisesRegex(ValueError, "缺少旁白音频"):
                    server.build(project, Path(directory) / "export")
                server.build(project, Path(directory) / "preview", allow_missing_audio=True)
                self.assertTrue((Path(directory) / "preview/ch01/index.html").is_file())
                self.assertTrue((Path(directory) / "preview/lib/engine.js").is_file())
                assets = store.path(project["id"]).parent / "assets"
                assets.mkdir()
                (assets / "s1.mp3").write_bytes(b"audio")
                (assets / "s1.json").write_text('{"text":"Old","timing":{"dur":1,"marks":{},"cues":[]}}')
                with self.assertRaisesRegex(ValueError, "旁白已修改"):
                    server.build(project, Path(directory) / "export2")
            finally:
                server.STORE = previous

    def test_rejects_unsafe_scene_and_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(directory)
            project = store.create("A book")
            project["scenes"] = [{"id": "../outside", "title": "First", "visual": "", "narration": "", "image": ""}]
            with self.assertRaisesRegex(ValueError, "scene ID"):
                store.save(project)
            project["scenes"][0]["id"] = "s1"
            project["scenes"][0]["image"] = "../outside.png"
            with self.assertRaisesRegex(ValueError, "image reference"):
                store.save(project)
            project["scenes"][0]["image"] = ""
            project["scenes"][0]["motion"] = "spin"
            with self.assertRaisesRegex(ValueError, "scene motion"):
                store.save(project)


if __name__ == "__main__":
    unittest.main()
