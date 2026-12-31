"""Redoubt: a local, privacy-first agent harness.

This package must never import from `examples/`. See docs/architecture.md.
"""

# The second number is INTERFACE in apps.py, so an app's package can say which harness it
# works with: `redoubt-harness>=0.8,<0.9`. A test compares the two. See docs/adr/0145.
__version__ = "0.8.0"
