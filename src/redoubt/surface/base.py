"""What the other modules here share."""

import psycopg
from psycopg.rows import TupleRow

Connection = psycopg.Connection[TupleRow]


class SurfaceError(Exception):
    """The person asked for something that can't be done. The message is shown to them."""
