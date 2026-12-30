"""Export the public country totals for the SXol counter, without visit logs."""

import json
import re
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path


class Countries(HTMLParser):
    """Read count cells next to Flag Counter's regional chart links."""

    def __init__(self) -> None:
        """Initialize one public statistics page."""
        super().__init__()
        self.cells: list[str] = []
        self.counts: dict[str, int] = {}
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Collect one row at a time, ignoring non-region links."""
        if tag == "tr":
            self.cells.clear()
        elif tag == "td":
            self.cells.append("")
        elif tag == "a":
            match = re.fullmatch(r"/detail30/([a-zA-Z]{2})/SXol/?", dict(attrs).get("href") or "")
            if match:
                code = match[1].upper()
                count = int(self.cells[-2].strip().replace(",", ""))
                if count <= 0 or code in self.counts:
                    raise ValueError("Invalid region count: " + code)
                self.counts[code] = count

    def handle_data(self, data: str) -> None:
        """Accumulate the text used for pagination and visitor totals."""
        self.text.append(data)
        if self.cells:
            self.cells[-1] += data


def read_totals() -> dict[str, int]:
    """Fetch each public results page and reject incomplete responses."""
    counts: dict[str, int] = {}
    for number in range(1, 9):
        suffix = "" if number == 1 else str(number)
        url = "https://s05.flagcounter.com/countries/SXol/" + suffix
        html = subprocess.check_output(
            ["curl", "-fsS", "--max-time", "12", url],
        )
        page = Countries()
        page.feed(html.decode("utf-8", errors="replace"))
        page.close()
        heading = re.search(r"Countries\s+(\d+)\s*-\s*(\d+)\s+of\s+(\d+)", "".join(page.text))
        if not heading or not page.counts:
            raise ValueError("No complete country table at " + url)
        first, last, total = map(int, heading.groups())
        if first != len(counts) + 1 or counts.keys() & page.counts.keys():
            raise ValueError("Unexpected country pagination")
        counts.update(page.counts)
        if len(counts) != last:
            raise ValueError("Missing country rows")
        if last == total:
            return counts
    raise ValueError("Too many country pages")


def export() -> None:
    """Write a new aggregate snapshot in the working directory only on change."""
    locations = json.loads(Path(__file__).with_name("regions.json").read_text(encoding="utf-8"))
    counts = read_totals()
    regions = [
        {"code": code, "visits": count, **locations.get(code, {"name": code})}
        for code, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    ]
    output = Path("visitors.json")
    if output.exists():
        previous = json.loads(output.read_text(encoding="utf-8"))["regions"]
        if previous == regions:
            return
        if any(counts.get(item["code"], 0) < item["visits"] for item in previous):
            raise ValueError("Region totals decreased; keeping last known counts")
    snapshot = {
        "counter": "SXol",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "regions": regions,
    }
    output.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    export()
