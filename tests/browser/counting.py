"""Chromium's count of which parts of the page's code ran. web/coverage.mjs reads it (ADR 0181)."""

import json
import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import Page

FOLDER = "REDOUBT_PAGE_COUNTS"  # set by scripts/check.sh. Without it nothing is counted.
OURS = "/_next/"


class Counter:
    """Counts from the page's start. Loading the page again begins a new count, so what there was is
    written down first."""

    def __init__(self, page: Page) -> None:
        named = os.environ.get(FOLDER)
        self.folder = Path(named) / "browser" if named else None
        if self.folder is None:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        self.chromium = page.context.new_cdp_session(page)
        self.chromium.send("Profiler.enable")
        self.chromium.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": True})

    def write(self) -> None:
        if self.folder is None:
            return
        counted = self.chromium.send("Profiler.takePreciseCoverage")["result"]
        ours = [
            {**one, "url": one["url"][one["url"].index(OURS) + 1 :].split("?")[0]}
            for one in counted
            if OURS in one["url"]
        ]
        if ours:
            (self.folder / f"{uuid4().hex}.json").write_text(json.dumps(ours))
