"""Exercise historical revision IDs against a real, isolated PostgreSQL schema."""
import os
import subprocess
import sys
import unittest
import uuid
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("MIGRATION_TEST_DATABASE_URL"), "requires a disposable PostgreSQL database")
class MigrationBootstrapTest(unittest.TestCase):
    def test_empty_schema_upgrades_and_restarts_at_head(self):
        import psycopg
        from psycopg import sql

        url = os.environ["MIGRATION_TEST_DATABASE_URL"]
        schema = "migration_test_" + uuid.uuid4().hex
        options = "-csearch_path=" + schema
        env = dict(os.environ, DATABASE_URL=url, PGOPTIONS=options)

        def alembic(*args):
            return subprocess.check_output(
                [sys.executable, "-m", "alembic", *args], cwd=SCRIPTS, env=env, text=True
            ).strip()

        with psycopg.connect(url, autocommit=True, options=options) as connection:
            namespace = sql.Identifier(schema)
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
            try:
                head = alembic("heads").split()[0]
                alembic("upgrade", "head")
                revision, first_write = connection.execute(
                    "SELECT version_num, xmin FROM alembic_version"
                ).fetchone()
                self.assertEqual(revision, head)
                alembic("upgrade", "head")
                self.assertEqual(
                    connection.execute("SELECT version_num, xmin FROM alembic_version").fetchall(),
                    [(head, first_write)],
                )
            finally:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(namespace))
