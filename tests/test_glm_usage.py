import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import glm_usage  # noqa: E402


class FormatReportTest(unittest.TestCase):
    def test_limits(self):
        out = glm_usage.format_report({
            "code": 200, "success": True,
            "data": {"level": "pro", "limits": [
                {"type": "TOKENS_LIMIT", "unit": 3, "number": 5,
                 "percentage": 0, "nextResetTime": 1793000000000},
                {"type": "CREDIT_LIMIT", "unit": 6, "number": 1,
                 "usage": 10000, "currentValue": 9420, "percentage": 94},
            ]},
        })
        self.assertIn("plan: pro", out)
        self.assertIn("5-hour tokens", out)
        self.assertIn("94% used", out)
        self.assertIn("1-week credits", out)
        self.assertIn("(9420/10000)", out)

    def test_error(self):
        out = glm_usage.format_report(
            {"code": 401, "msg": "token expired or incorrect", "success": False})
        self.assertTrue(out.startswith("error: code=401"))

    def test_missing_key(self):
        old = os.environ.pop("ZAI_API_KEY", None)
        saved = glm_usage.DEFAULT_KEY_FILE
        glm_usage.DEFAULT_KEY_FILE = "/nonexistent/zai-key"
        try:
            self.assertEqual(glm_usage.main([]), 2)
        finally:
            glm_usage.DEFAULT_KEY_FILE = saved
            if old is not None:
                os.environ["ZAI_API_KEY"] = old


if __name__ == "__main__":
    unittest.main()
