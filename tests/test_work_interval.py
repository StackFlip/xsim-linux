"""Exercise instance storage, ordering and failures through the public C ABI."""

import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Parent(ctypes.Structure):
    _fields_ = [("thread", ctypes.c_uint64), ("identifier", ctypes.c_uint64),
                ("flags", ctypes.c_uint32), ("port", ctypes.c_uint32)]


class Snapshot(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in
                ("identifier", "thread", "start", "deadline", "finish", "complexity", "generation")] + \
               [(name, ctypes.c_uint32) for name in ("flags", "port", "fields", "state")]


Backend = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(Snapshot), ctypes.c_void_p)


class WorkIntervalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("a C compiler is required")
        cls.directory = tempfile.TemporaryDirectory()
        directory = Path(cls.directory.name)
        bridge = directory / "errno.c"
        bridge.write_text("#include <errno.h>\nint *__error(void) { return &errno; }\n")
        output = directory / "work_interval.so"
        source = Path(__file__).resolve().parents[1] / "native/work_interval.c"
        subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-fPIC",
                        "-shared", str(source), str(bridge), "-o", str(output)], check=True)
        cls.api = ctypes.CDLL(str(output), use_errno=True)
        for name in ("start", "update", "finish"):
            function = getattr(cls.api, "work_interval_instance_" + name)
            function.argtypes, function.restype = [ctypes.c_void_p], ctypes.c_int
        for name in ("start", "deadline", "finish", "complexity"):
            function = getattr(cls.api, "work_interval_instance_set_" + name)
            function.argtypes, function.restype = [ctypes.c_void_p, ctypes.c_uint64], None
        cls.api.work_interval_instance_alloc.argtypes = [ctypes.POINTER(Parent)]
        cls.api.work_interval_instance_alloc.restype = ctypes.c_void_p
        for name in ("clear", "free"):
            function = getattr(cls.api, "work_interval_instance_" + name)
            function.argtypes, function.restype = [ctypes.c_void_p], None
        cls.api.xsim_work_interval_instance_snapshot.argtypes = [ctypes.c_void_p, ctypes.POINTER(Snapshot)]
        cls.api.xsim_work_interval_instance_snapshot.restype = ctypes.c_int
        cls.api.xsim_work_interval_instance_set_backend.argtypes = [ctypes.c_void_p, Backend, ctypes.c_void_p]
        cls.api.xsim_work_interval_instance_set_backend.restype = ctypes.c_int

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def setUp(self):
        self.parent = Parent(42, 0xABCDEF, 1, 123)
        self.instance = self.api.work_interval_instance_alloc(ctypes.byref(self.parent))
        self.assertIsNotNone(self.instance)

    def tearDown(self):
        self.api.work_interval_instance_free(self.instance)

    def snapshot(self):
        snapshot = Snapshot()
        self.assertEqual(self.api.xsim_work_interval_instance_snapshot(self.instance, ctypes.byref(snapshot)), 0)
        return snapshot

    def set_times(self, start=0, deadline=100, finish=50):
        self.api.work_interval_instance_set_start(self.instance, start)
        self.api.work_interval_instance_set_deadline(self.instance, deadline)
        self.api.work_interval_instance_set_finish(self.instance, finish)

    def test_real_storage_preserves_parent_and_all_64_bit_values(self):
        maximum = (1 << 64) - 1
        self.set_times(maximum - 100, maximum, maximum - 50)
        self.api.work_interval_instance_set_complexity(self.instance, maximum)
        snapshot = self.snapshot()
        self.assertEqual((snapshot.identifier, snapshot.thread, snapshot.flags, snapshot.port),
                         (0xABCDEF, 42, 1, 123))
        self.assertEqual((snapshot.start, snapshot.deadline, snapshot.finish, snapshot.complexity),
                         (maximum - 100, maximum, maximum - 50, maximum))
        self.assertEqual(snapshot.fields, 15)
        self.api.work_interval_instance_clear(self.instance)
        snapshot = self.snapshot()
        self.assertEqual((snapshot.start, snapshot.deadline, snapshot.finish, snapshot.complexity,
                          snapshot.fields, snapshot.state), (0, 0, 0, 0, 0, 0))
        self.assertEqual(snapshot.identifier, 0xABCDEF)

    def test_no_backend_returns_real_unsupported_error_without_state_transition(self):
        self.set_times()
        self.assertEqual(self.api.work_interval_instance_start(self.instance), -1)
        self.assertEqual(ctypes.get_errno(), 45)
        self.assertEqual((self.snapshot().state, self.snapshot().generation), (0, 0))
        self.assertEqual(self.api.work_interval_instance_update(self.instance), -1)
        self.assertEqual(ctypes.get_errno(), 22)

    def test_metadata_validation_precedes_backend_and_zero_start_is_valid(self):
        calls = []

        @Backend
        def backend(operation, snapshot, context):
            calls.append(operation)
            return 0

        self.assertEqual(self.api.xsim_work_interval_instance_set_backend(self.instance, backend, None), 0)
        self.assertEqual(self.api.work_interval_instance_start(self.instance), -1)
        self.assertEqual(ctypes.get_errno(), 22)
        self.set_times(start=100, deadline=99)
        self.assertEqual(self.api.work_interval_instance_start(self.instance), -1)
        self.assertEqual(calls, [])
        self.set_times(start=0, deadline=100)
        self.assertEqual(self.api.work_interval_instance_start(self.instance), 0)
        self.assertEqual(calls, [1])

    def test_backend_failures_do_not_commit_start_update_or_finish(self):
        error = [1]
        requests = []

        @Backend
        def backend(operation, snapshot, context):
            requests.append((operation, snapshot.contents.start, snapshot.contents.deadline,
                             snapshot.contents.finish, snapshot.contents.complexity))
            return error[0]

        self.assertEqual(self.api.xsim_work_interval_instance_set_backend(self.instance, backend, None), 0)
        self.set_times()
        self.api.work_interval_instance_set_complexity(self.instance, 999)
        self.assertEqual(self.api.work_interval_instance_start(self.instance), -1)
        self.assertEqual(ctypes.get_errno(), 1)
        self.assertEqual(self.snapshot().generation, 0)
        error[0] = 0
        self.assertEqual(self.api.work_interval_instance_start(self.instance), 0)
        self.assertEqual((self.snapshot().state, self.snapshot().generation), (1, 1))
        self.assertEqual(self.api.work_interval_instance_start(self.instance), -1)
        self.assertEqual(ctypes.get_errno(), 37)
        error[0] = 45
        self.api.work_interval_instance_set_deadline(self.instance, 200)
        self.assertEqual(self.api.work_interval_instance_update(self.instance), -1)
        self.assertEqual((self.snapshot().state, self.snapshot().generation), (1, 1))
        self.assertEqual(self.api.work_interval_instance_finish(self.instance), -1)
        self.assertEqual((self.snapshot().state, self.snapshot().generation), (1, 1))
        error[0] = 0
        self.assertEqual(self.api.work_interval_instance_update(self.instance), 0)
        self.assertEqual(self.api.work_interval_instance_finish(self.instance), 0)
        self.assertEqual((self.snapshot().state, self.snapshot().generation), (2, 3))
        self.assertEqual(requests[-1], (3, 0, 200, 50, 999))

    def test_reentrant_backend_access_is_rejected_without_deadlock(self):
        observed = []

        @Backend
        def backend(operation, snapshot, context):
            destination = Snapshot()
            observed.append((self.api.xsim_work_interval_instance_snapshot(self.instance, ctypes.byref(destination)),
                             ctypes.get_errno()))
            return 0

        self.assertEqual(self.api.xsim_work_interval_instance_set_backend(self.instance, backend, None), 0)
        self.set_times()
        self.assertEqual(self.api.work_interval_instance_start(self.instance), 0)
        self.assertEqual(observed, [(-1, 16)])
        self.api.work_interval_instance_clear(self.instance)
        self.assertEqual(ctypes.get_errno(), 16)
        self.assertEqual(self.snapshot().state, 1)

    def test_null_inputs_fail_without_allocating_or_claiming_success(self):
        self.assertIsNone(self.api.work_interval_instance_alloc(None))
        self.assertEqual(ctypes.get_errno(), 22)
        self.assertEqual(self.api.work_interval_instance_start(None), -1)
        self.assertEqual(ctypes.get_errno(), 22)
        self.api.work_interval_instance_free(None)


if __name__ == "__main__":
    unittest.main()
