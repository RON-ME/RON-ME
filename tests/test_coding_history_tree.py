import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from generate_coding_tree import render_svg, summarize_days


def commit(sha, project, message, timestamp):
    return {
        "sha": sha,
        "repository": {"name": project},
        "commit": {
            "committer": {"date": timestamp},
            "message": message,
        },
    }


class CodingHistoryTreeTests(unittest.TestCase):
    def test_summarize_days_groups_projects_and_changes_by_commit_date(self):
        commits = [
            commit("one", "BootDev", "Add parser", "2026-01-02T10:00:00Z"),
            commit("two", "RON-ME", "Fix <unsafe> text", "2026-01-02T11:00:00Z"),
            commit("three", "BootDev", "Add tests", "2026-01-03T11:00:00Z"),
        ]

        days = summarize_days(commits)

        self.assertEqual(len(days), 2)
        self.assertEqual(
            {entry["project"] for entry in days[date(2026, 1, 2)]},
            {"BootDev", "RON-ME"},
        )
        self.assertEqual(len(days[date(2026, 1, 2)]), 2)

    def test_render_svg_includes_daily_change_details_and_summary(self):
        commits = [
            commit("one", "BootDev", "Add parser", "2026-01-02T10:00:00Z"),
            commit("two", "RON-ME", "Fix <unsafe> text", "2026-01-02T11:00:00Z"),
        ]

        svg = render_svg(commits, 365, date(2026, 1, 2))

        self.assertIn("1 active days  ·  2 commits  ·  2 projects", svg)
        self.assertIn("BootDev: Add parser", svg)
        self.assertIn("RON-ME: Fix &lt;unsafe&gt; text", svg)


if __name__ == "__main__":
    unittest.main()
