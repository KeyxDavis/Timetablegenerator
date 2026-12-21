import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SECRET_KEY", "test-only-secret-key")

import school_saas_backend


class CloudflareWorkerTests(unittest.TestCase):
    def test_runtime_settings_read_worker_environment(self):
        worker_environment = SimpleNamespace(SECRET_KEY="worker-secret")

        with school_saas_backend.app.test_request_context(
            "/",
            environ_overrides={"workers.env": worker_environment},
        ):
            self.assertEqual(
                school_saas_backend.get_runtime_setting("SECRET_KEY"),
                "worker-secret",
            )

    def test_d1_binding_connects_and_returns_python_rows(self):
        d1_result = {
            "results": [{"id": 7, "name": "Demo"}],
            "meta": {"last_row_id": 7},
        }
        statement = Mock()
        statement.bind.return_value = statement
        statement.all.return_value = d1_result
        d1 = Mock()
        d1.prepare.return_value = statement
        worker_environment = SimpleNamespace(DB=d1)
        ffi = types.ModuleType("pyodide.ffi")
        ffi.run_sync = lambda promise: promise
        pyodide = types.ModuleType("pyodide")
        pyodide.ffi = ffi

        with (
            patch.dict(
                sys.modules,
                {
                    "pyodide": pyodide,
                    "pyodide.ffi": ffi,
                },
            ),
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            school_saas_backend.app.test_request_context(
                "/",
                environ_overrides={"workers.env": worker_environment},
            ),
        ):
            connection = school_saas_backend.connect_database()
            cursor = connection.execute(
                "SELECT id, name FROM schools WHERE id = ?",
                (7,),
            )

        self.assertIsInstance(connection, school_saas_backend.D1Connection)
        self.assertEqual(cursor.fetchone(), {"id": 7, "name": "Demo"})
        self.assertEqual(cursor.lastrowid, 7)
        d1.prepare.assert_called_once_with("SELECT id, name FROM schools WHERE id = ?")
        statement.bind.assert_called_once_with(7)

    def test_d1_executemany_uses_transactional_batch(self):
        result = {"results": [], "meta": {"last_row_id": 12}}
        statement = Mock()
        statement.bind.return_value = statement
        d1 = Mock()
        d1.prepare.return_value = statement
        d1.batch.return_value = [result]
        ffi = types.ModuleType("pyodide.ffi")
        ffi.run_sync = lambda promise: promise
        pyodide = types.ModuleType("pyodide")
        pyodide.ffi = ffi

        with patch.dict(
            sys.modules,
            {
                "pyodide": pyodide,
                "pyodide.ffi": ffi,
            },
        ):
            cursor = school_saas_backend.D1Connection(d1).executemany(
                "INSERT INTO plans (code) VALUES (?)",
                [("starter",), ("premium",)],
            )

        self.assertEqual(cursor.lastrowid, 12)
        self.assertEqual(d1.prepare.call_count, 2)
        d1.batch.assert_called_once_with([statement, statement])

    def test_worker_api_initializes_d1_once(self):
        cursor = Mock()
        cursor.fetchone.return_value = {"ok": 1}
        database = Mock()
        database.execute.return_value = cursor
        worker_environment = SimpleNamespace(
            SECRET_KEY="worker-secret",
            DB=object(),
        )

        with (
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            patch.object(school_saas_backend, "_worker_database_initialized", False),
            patch.object(school_saas_backend, "init_db") as initialize_database,
            patch.object(school_saas_backend, "get_db", return_value=database),
        ):
            client = school_saas_backend.app.test_client()
            first_response = client.get(
                "/api/health",
                environ_overrides={"workers.env": worker_environment},
            )
            second_response = client.get(
                "/api/health",
                environ_overrides={"workers.env": worker_environment},
            )

        self.assertEqual(first_response.json["database"], "Cloudflare D1")
        self.assertEqual(second_response.status_code, 200)
        initialize_database.assert_called_once_with()

    def test_worker_requires_d1_instead_of_local_sqlite(self):
        worker_environment = SimpleNamespace()

        with (
            patch.dict(os.environ, {"DATABASE_URL": ""}),
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            school_saas_backend.app.test_request_context(
                "/",
                environ_overrides={"workers.env": worker_environment},
            ),
            self.assertRaisesRegex(
                RuntimeError,
                "Bind a Cloudflare D1 database as DB",
            ),
        ):
            school_saas_backend.connect_database()

    def test_worker_rejects_missing_d1_schema(self):
        database = Mock()
        database.execute.return_value.fetchone.return_value = None
        worker_environment = SimpleNamespace(DB=object())

        with (
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            patch.object(
                school_saas_backend,
                "connect_database",
                return_value=database,
            ),
            school_saas_backend.app.test_request_context(
                "/api/health",
                environ_overrides={"workers.env": worker_environment},
            ),
            self.assertRaisesRegex(RuntimeError, "Cloudflare D1 schema is missing"),
        ):
            school_saas_backend.init_db()

        database.close.assert_called_once_with()

    def test_worker_session_signing_uses_bound_secret(self):
        worker_environment = SimpleNamespace(SECRET_KEY="worker-secret")

        with (
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            school_saas_backend.app.test_request_context(
                "/",
                environ_overrides={"workers.env": worker_environment},
            ),
        ):
            serializer = school_saas_backend.app.session_interface.get_signing_serializer(
                school_saas_backend.app
            )

        self.assertIsNotNone(serializer)
        self.assertEqual(school_saas_backend.app.secret_key, "worker-secret")

    def test_worker_serves_frontend_from_static_asset_binding(self):
        asset_response = SimpleNamespace(
            status=200,
            headers={"Content-Type": "text/html"},
            bytes=Mock(return_value=b"<html>worker frontend</html>"),
        )
        assets = SimpleNamespace(fetch=Mock(return_value=asset_response))
        worker_environment = SimpleNamespace(
            ASSETS=assets,
            SECRET_KEY="worker-secret",
        )
        ffi = types.ModuleType("pyodide.ffi")
        ffi.run_sync = lambda value: value
        pyodide = types.ModuleType("pyodide")
        pyodide.ffi = ffi

        with (
            patch.dict(
                sys.modules,
                {"pyodide": pyodide, "pyodide.ffi": ffi},
            ),
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
        ):
            response = school_saas_backend.app.test_client().get(
                "/",
                environ_overrides={"workers.env": worker_environment},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"<html>worker frontend</html>")
        assets.fetch.assert_called_once_with("https://assets.local/index.html")
        asset_response.bytes.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
