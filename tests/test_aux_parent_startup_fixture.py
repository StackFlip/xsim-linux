import plistlib
import unittest

from tools.aux_parent_startup_fixture import wrapped_job


class StartupFixtureTest(unittest.TestCase):
    def test_retains_job_environment_context_and_exact_original_argv(self):
        job = {"Label": "org.xsim.fixture", "MachServices": {"org.xsim.fixture": True},
               "ProgramArguments": ["/original/trampoline", "/original/parent", "/authored/config"],
               "EnvironmentVariables": {"DYLD_INSERT_LIBRARIES": "/frozen/adapter"}, "RunAtLoad": True}
        output = plistlib.loads(wrapped_job(plistlib.dumps(job), "/fixture/wrapper", "/fixture/ready", "/fixture/gate"))
        self.assertEqual(output.pop("ProgramArguments"), ["/fixture/wrapper", "/fixture/ready", "/fixture/gate", *job.pop("ProgramArguments")])
        self.assertEqual(output, job)

    def test_refuses_ambiguous_program_or_nonabsolute_original(self):
        for job in [{"Program": "/other", "ProgramArguments": ["/original"]},
                    {"ProgramArguments": ["relative"]}, {"ProgramArguments": []}]:
            with self.subTest(job=job), self.assertRaises(ValueError):
                wrapped_job(plistlib.dumps(job), "/fixture/wrapper", "/fixture/ready", "/fixture/gate")
