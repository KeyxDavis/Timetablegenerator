import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("SECRET_KEY", "test-only-secret-key")

import school_saas_backend


class ApiCacheHeaderTests(unittest.TestCase):
    def test_api_responses_are_not_cacheable(self):
        cursor = Mock()
        cursor.fetchone.return_value = {"ok": 1}
        database = Mock()
        database.execute.return_value = cursor

        with patch.object(school_saas_backend, "get_db", return_value=database):
            response = school_saas_backend.app.test_client().get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
