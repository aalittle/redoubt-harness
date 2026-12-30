"""A database with the made-up house in it, as the tests of the sample app use it."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg
from home_maintenance.agent import look_at
from home_maintenance.demo import HOUSE, DemoItem, load_house
from home_maintenance.house import Look, as_read_role
from psycopg.rows import TupleRow

from redoubt.ask import Caller, identify
from redoubt.db.settings import DbSettings
from redoubt.members import find_member

TODAY = date(2026, 11, 2)  # a Monday


def today() -> date:
    return TODAY


@dataclass
class Home:
    """A database with a house in it, and who asks."""

    settings: DbSettings
    conn: psycopg.Connection[TupleRow]
    root: Path

    def load(self, house: list[DemoItem] | None = None) -> None:
        load_house(self.conn, TODAY, HOUSE if house is None else house)

    def caller(self) -> Caller:
        return identify(self.conn, find_member(self.conn, None), "cli")

    def look(self) -> Look:
        return look_at(lambda sql: as_read_role(self.settings, sql), TODAY, self.conn)

    def rows(self, table: str) -> list[TupleRow]:
        return self.conn.execute(f"select * from {table} order by 1".encode()).fetchall()

    def log(self) -> dict[str, list[TupleRow]]:
        """Every table of the app, to see that nothing in it changed."""
        names = ("item", "job", "work", "noticed", "repair", "reminder")
        return {name: self.rows(name) for name in names}
