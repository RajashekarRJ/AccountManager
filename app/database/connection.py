from contextlib import contextmanager
import sqlite3
from threading import RLock

from app.database.migrations import initialize_schema


class Database:
    def __init__(self, paths):
        self.paths = paths
        self.lock = RLock()

    @contextmanager
    def connect(self, *, write=False):
        with self.lock:
            connection = sqlite3.connect(self.paths.database, timeout=15, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.create_function("casefold", 1, lambda value: (value or "").casefold(), deterministic=True)
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.close()

    def initialize(self):
        self.paths.prepare()
        with self.connect(write=True) as connection:
            initialize_schema(connection)
