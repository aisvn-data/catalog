import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts import build_catalog


class ContributionTests(unittest.TestCase):
    def test_contributions_aggregate_daily_counts_and_streaks(self) -> None:
        today = datetime.now(timezone.utc).date()
        days = [{"date": today.isoformat(), "contributionCount": 4}]
        graphql_response = {
            "data": {
                "user": {
                    "contributionsCollection": {
                        "totalCommitContributions": 2,
                        "totalIssueContributions": 1,
                        "totalPullRequestContributions": 1,
                        "totalPullRequestReviewContributions": 0,
                        "totalRepositoryContributions": 0,
                        "restrictedContributionsCount": 0,
                        "contributionCalendar": {
                            "totalContributions": 4,
                            "weeks": [{"contributionDays": days}],
                        },
                    }
                }
            }
        }
        account = {
            "login": "aisvn-data",
            "html_url": "https://github.com/aisvn-data",
            "created_at": f"{today.year}-01-01T00:00:00Z",
        }

        with patch.object(build_catalog, "request_json", return_value=(graphql_response, {})):
            payload = build_catalog.fetch_contributions("aisvn-data", account, "token")

        self.assertEqual(payload["totals"]["total_contributions"], 4)
        self.assertEqual(payload["totals"]["active_days"], 1)
        self.assertEqual(payload["totals"]["longest_streak_days"], 1)
        self.assertEqual(payload["totals"]["current_streak_days"], 1)
        self.assertEqual(payload["years"][0]["months"][0]["total_contributions"], 4)
        self.assertFalse(payload["has_restricted_contributions"])

    def test_streaks_count_consecutive_active_days(self) -> None:
        counts = {"2027-01-01": 1, "2027-01-02": 2, "2027-01-03": 1}
        self.assertEqual(build_catalog.compute_streaks(counts, "2027-01-03"), (3, 3))


if __name__ == "__main__":
    unittest.main()
