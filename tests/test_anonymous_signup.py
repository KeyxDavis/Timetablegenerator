import base64
import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "test-only-secret-key")

import school_saas_backend as backend


class AnonymousSignupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path_patch = patch.object(
            backend, "DB_PATH", os.path.join(folder.name, "test.db")
        )
        path_patch.start()
        self.addCleanup(path_patch.stop)
        backend.init_db()
        self.client = backend.app.test_client()

    def test_signup_does_not_need_scrypt(self):
        # Cloudflare Python Workers do not provide hashlib.scrypt.
        with patch.object(
            hashlib, "scrypt", side_effect=AttributeError("scrypt"), create=True
        ):
            response = self.client.post("/api/auth/anonymous")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["authenticated"])

    def test_logo_must_fit_in_a_d1_row(self):
        self.client.post("/api/auth/anonymous")
        for size, expected in ((1_400_000, 200), (1_400_001, 400)):
            image = b"\x89PNG\r\n\x1a\n".ljust(size, b"0")
            logo = "data:image/png;base64," + base64.b64encode(image).decode()
            response = self.client.put(
                "/api/schools/me",
                json={"school_name": "Test School", "logo_data": logo},
            )
            self.assertEqual(response.status_code, expected)
            if expected == 200:
                self.assertLess(len(logo), 1_990_000)


if __name__ == "__main__":
    unittest.main()
