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

    def test_hyperdrive_binding_connects_to_postgres(self):
        hyperdrive = SimpleNamespace(
            host="db.example.test",
            port="5432",
            user="db-user",
            password="db-password",
            database="school",
        )
        worker_environment = SimpleNamespace(HYPERDRIVE=hyperdrive)
        connection = Mock()
        psycopg = Mock()
        psycopg.connect.return_value = connection
        rows = types.ModuleType("psycopg.rows")
        rows.dict_row = object()

        with (
            patch.dict(os.environ, {"DATABASE_URL": ""}),
            patch.dict(
                sys.modules,
                {"psycopg": psycopg, "psycopg.rows": rows},
            ),
            patch.object(school_saas_backend, "CLOUDFLARE_WORKERS", True),
            school_saas_backend.app.test_request_context(
                "/",
                environ_overrides={"workers.env": worker_environment},
            ),
        ):
            result = school_saas_backend.connect_database()

        self.assertIsInstance(result, school_saas_backend.PostgresConnection)
        psycopg.connect.assert_called_once_with(
            host="db.example.test",
            port=5432,
            user="db-user",
            password="db-password",
            dbname="school",
            sslmode="disable",
            prepare_threshold=None,
            row_factory=rows.dict_row,
        )
        connection.execute.assert_called_once_with(
            "SET search_path TO timetable, public"
        )

    def test_worker_api_initializes_postgres_once(self):
        cursor = Mock()
        cursor.fetchone.return_value = {"ok": 1}
        database = Mock()
        database.execute.return_value = cursor
        worker_environment = SimpleNamespace(
            SECRET_KEY="worker-secret",
            HYPERDRIVE=object(),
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

        self.assertEqual(first_response.json["database"], "Supabase PostgreSQL")
        self.assertEqual(second_response.status_code, 200)
        initialize_database.assert_called_once_with()

    def test_worker_requires_hyperdrive_instead_of_local_sqlite(self):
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
                "Bind a Supabase PostgreSQL database as HYPERDRIVE",
            ),
        ):
            school_saas_backend.connect_database()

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
