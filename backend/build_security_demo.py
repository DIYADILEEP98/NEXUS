"""Export an offline demonstration from synthetic counts and the backend rules."""

import json
from dataclasses import asdict
from pathlib import Path

from app.services.security_indicators import Counts, evaluate

ROOT = Path(__file__).resolve().parents[1]
cases = []
for name, counts in [
    ("Normal activity", Counts(42, 2, 1, 0)),
    ("Sign-in spike", Counts(8, 12, 2, 0)),
    ("Service disruption", Counts(7, 11, 8, 4)),
    ("No events", Counts(0, 0, 0, 0)),
]:
    cases.append(
        {
            "name": name,
            "counts": asdict(counts),
            "signals": [asdict(s) for s in evaluate(counts)],
        }
    )
template = (ROOT / "docs/security_demo.template.html").read_text(encoding="utf-8")
output = ROOT / "docs/NEXUS_Security_Demo.html"
output.write_text(template.replace("__DATA__", json.dumps(cases)), encoding="utf-8")
print(output)
