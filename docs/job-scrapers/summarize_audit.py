"""Build a job summary from the two receipts generated on this runner."""
import json
import os
from pathlib import Path


def summary(health, queues):
    modules = {row["id"]:row for row in health["modules"]}
    lines = ["### Jobs pipeline audit", "",
             "| Feed | Slot and health warnings | Unverified sources | Repeated empty | Pending | Missing IDs (24h) |",
             "|---|---:|---:|---:|---:|---:|"]
    for feed in ("robotics", "tech", "sports_teams", "sportsbook"):
        module = modules[feed]
        queue = queues[feed]
        source = queue.get("source_window", {})
        def count(key):
            return len(source[key]) if key in source else "unknown"
        lines.append(f"| {feed} | {len(module['warnings'])} | {count('failed')} | {count('repeated_empty')} | "
                     f"{queue.get('pending', 'unknown')} | {queue.get('unacknowledged_24h', 'unknown')} |")
    lines += ["", "| Feed | Active | Blank descriptions | Unconfirmed over 24h |", "|---|---:|---:|---:|"]
    for feed in ("robotics", "tech", "sports_teams", "sportsbook"):
        counts = queues[feed].get("coverage", {})
        values = [str(counts.get(k,"unknown")) for k in ("active","blank","unconfirmed_24h")]
        lines.append("| " + feed + " | " + " | ".join(values) + " |")
    lines += ["", "Blank means null or empty. Unconfirmed includes missing observation times. Counts overlap.",
              "See the jobs-verification artifact for exact slots, age warnings and provider exceptions.",
              "Repeated empty employer boards require review. A failed source can retain active listings."]
    lines.extend(["", "#### Closed after 14 days unseen, last 24 hours", ""])
    for feed in ("robotics", "tech"):
        counts = queues[feed].get("retention", {})
        lines.append(f"- {feed} | {counts.get('closed_unseen_24h', 'unknown')} closed by age")
    lines.append("Age-based closure can lower active blank counts during a source failure. Verify fills separately.")
    return "\n".join(lines)


if __name__ == "__main__":
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        try:
            print(summary(json.loads(Path("jobs-verification.json").read_text()),
                          json.loads(Path("jobs-queue-health.json").read_text())), file=out)
        except (OSError, KeyError, TypeError, ValueError):
            print("Incomplete audit evidence. Review both step logs before relying on coverage.", file=out)
            raise
