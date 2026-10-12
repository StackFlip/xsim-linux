import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.inventory_host_providers import inventory


def image(*, dependencies=(), imports=(), exports=(), aliases=()):
    return {"rpaths": [], "dependencies": list(dependencies), "binding_imports": list(imports),
            "exports": list(exports), "symbol_reexports": list(aliases)}


class HostProviderInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.runtime = self.root / "runtime"
        self.host = self.root / "host"
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text('{"artifacts": {}}')
        self.output = self.root / "evidence" / "inventory.json"

    def files(self, definitions):
        for name in definitions:
            path = self.runtime / name.lstrip("/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)

        def inspect(path, *_):
            logical = "/" + str(path.relative_to(self.runtime))
            return copy.deepcopy(definitions[logical])
        return inspect

    def test_executable_path_stays_bound_to_first_entry(self):
        definitions = {
            "/app/main": image(),
            "/other/library": image(dependencies=[
                {"ordinal": 1, "path": "@executable_path/helper", "kind": "load"}]),
            "/app/helper": image(),
        }
        entries = ["/app/main", "/other/library"]
        with patch("tools.inventory_host_providers.inspect", side_effect=self.files(definitions)):
            report = inventory(self.runtime, self.host, self.manifest, self.output, entries, True)
        self.assertEqual(entries, ["/app/main", "/other/library"])
        self.assertIn("/app/helper", report["images"])
        self.assertFalse(report["summary"]["unresolved_provider_images"])

    def test_uninspected_reexport_is_unresolved_rather_than_missing(self):
        foundation = "/Frameworks/Foundation"
        definitions = {
            "/app": image(dependencies=[{"ordinal": 1, "path": foundation, "kind": "load"}],
                          imports=[{"symbol": "_URLSession", "ordinal": 1, "weak": False,
                                    "provider": foundation}]),
            foundation: image(dependencies=[{"ordinal": 1, "path": "/Frameworks/Network", "kind": "load"}],
                              aliases=[{"symbol": "_URLSession", "import_symbol": "_URLSession", "ordinal": 1}]),
        }
        with patch("tools.inventory_host_providers.inspect", side_effect=self.files(definitions)):
            report = inventory(self.runtime, self.host, self.manifest, self.output, ["/app", foundation])
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["summary"]["out_of_scope_imports"], 1)
        self.assertIn("reexport", report["out_of_scope_imports"][0]["resolution_reason"])

    def test_provider_snapshot_survives_live_rebuild(self):
        original = self.root / "kernel.dylib"
        original.write_bytes(b"before rebuild")
        digest = hashlib.sha256(original.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps({"artifacts": {"libsystem_kernel.dylib": {
            "path": str(original), "sha256": digest}}}))
        system = self.runtime / "usr/lib/libSystem.B.dylib"
        system.parent.mkdir(parents=True)
        system.write_bytes(b"system")

        def inspect(path, *_):
            if path == system:
                original.write_bytes(b"after rebuild")
                self.manifest.write_text('{"artifacts": {}, "new_build": true}')
                return image(dependencies=[{"ordinal": 1, "path": "/usr/lib/system/libsystem_kernel.dylib",
                                            "kind": "load"}])
            self.assertEqual(path.read_bytes(), b"before rebuild")
            return {**image(), "sha256": digest}

        with patch("tools.inventory_host_providers.inspect", side_effect=inspect):
            report = inventory(self.runtime, self.host, self.manifest, self.output)
        self.assertFalse(report["live_manifest_still_matches_snapshot"])
        self.assertEqual(report["adapter_manifest"]["artifacts"]["libsystem_kernel.dylib"]["sha256"], digest)


if __name__ == "__main__":
    unittest.main()
