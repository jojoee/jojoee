import logging
import math
import os
import sys
from datetime import UTC, datetime, timedelta
from typing import Dict, List

import pytz
import requests
from dateutil.relativedelta import relativedelta

COMMIT_SEARCH_URL = "https://api.github.com/search/commits"
COMMITS_PER_PAGE = 100
MAX_COMMIT_PAGES = 5
LOCAL_TIMEZONE = pytz.timezone("Asia/Bangkok")


# helper
def percent_to_progressbar(percent: float):
    """

    :param percent: percent percentage 53.36
    :return:
    """
    bar_length = 20
    percent = percent

    n_items = math.floor(percent / 100 * bar_length)
    n_spaces = bar_length - n_items

    return "[%s%s]" % (n_items * "*", n_spaces * "-")


def local_dates_to_clock_count(dates: List[datetime]) -> List[int]:
    """

    :param dates: commit timestamps in the local timezone
    :return: array of count following by [morning, day, evening, night]
    """
    evening = 0
    day = 0
    morning = 0
    night = 0

    for date in dates:
        hr_and_min = float(date.strftime('%H.%M'))  # only hr and min

        if 6 < hr_and_min <= 12:
            morning = morning + 1
        elif 12 < hr_and_min <= 18:
            day = day + 1
        elif hr_and_min > 18 or hr_and_min == 0:
            evening = evening + 1
        elif 0 < hr_and_min <= 6:
            night = night + 1
        else:
            logging.info("local_dates_to_clock_count: error")
            sys.exit("local_dates_to_clock_count: error")

    return [morning, day, evening, night]


def show_commit_text() -> None:
    is_dryrun = False
    is_debug = False
    for arg in sys.argv[1:]:
        if arg.startswith("--dryrun"):
            is_dryrun = True
        elif arg.startswith("--debug"):
            is_debug = True
        else:
            sys.exit("you are passing invalid argument")

    logging.basicConfig(level=logging.DEBUG if is_debug else logging.INFO)
    if is_dryrun:
        n_commits, clock_percent_d = proceed_dryrun()
    else:
        n_commits, clock_percent_d = proceed()
    if not n_commits:
        return

    print("""Hi :smiley: :wave:   , in the latest %s commits from the past 12 months :bug:, am I morning person ?
| | | | |%%|
| --- | --- | --- | --- | --- |
| :sunny: | Morning | (06.00-12.00] | %s | %.2f |
| :satisfied: | Daytime | (12.00-18.00] | %s | %.2f |
| :moon: | Evening | (18.00-00.00] | %s | %.2f |
| :sleeping: | Night | (00.00-06.00] | %s | %.2f |
""" % (
        n_commits,
        percent_to_progressbar(clock_percent_d['morning']), clock_percent_d['morning'],
        percent_to_progressbar(clock_percent_d['day']), clock_percent_d['day'],
        percent_to_progressbar(clock_percent_d['evening']), clock_percent_d['evening'],
        percent_to_progressbar(clock_percent_d['night']), clock_percent_d['night'],
    ))


def search_commit_dates(user: str, token: str, end: datetime) -> List[datetime]:
    """
    :param user: GitHub account whose authored commits are counted
    :param token: GitHub API credential
    :param end: exclusive end of the search window, in UTC at second precision
    :return: unique committer timestamps in the local timezone
    """
    start = end - relativedelta(years=1)
    last_second = end - timedelta(seconds=1)
    date_range = f"{start:%Y-%m-%dT%H:%M:%SZ}..{last_second:%Y-%m-%dT%H:%M:%SZ}"
    params = {
        "q": f"author:{user} committer-date:{date_range}",
        "sort": "committer-date",
        "order": "desc",
        "per_page": COMMITS_PER_PAGE,
    }
    dates_by_sha: Dict[str, datetime] = {}
    for page in range(1, MAX_COMMIT_PAGES + 1):
        response = requests.get(
            COMMIT_SEARCH_URL,
            auth=(user, token),
            params={**params, "page": page},
            headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"},
            timeout=10.0,
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError("GitHub returned an invalid commit search response")
        if result.get("incomplete_results") is not False:
            raise ValueError("GitHub returned incomplete commit search results")
        items = result.get("items")
        has_next_page = "next" in response.links
        if not isinstance(items, list) or len(items) > COMMITS_PER_PAGE or (has_next_page and not items):
            raise ValueError("GitHub returned an invalid commit search page")

        for item in items:
            sha = item.get("sha") if isinstance(item, dict) else None
            commit = item.get("commit") if isinstance(item, dict) else None
            committer = commit.get("committer") if isinstance(commit, dict) else None
            date = committer.get("date") if isinstance(committer, dict) else None
            if not isinstance(sha, str) or not sha or not isinstance(date, str):
                raise ValueError("GitHub returned a commit without a SHA or committer date")
            try:
                timestamp = datetime.fromisoformat(date)
            except ValueError:
                raise ValueError("GitHub returned an invalid committer date") from None
            if timestamp.tzinfo is None or not start <= timestamp < end:
                raise ValueError("GitHub returned a committer date outside the search window")
            dates_by_sha.setdefault(sha, timestamp.astimezone(LOCAL_TIMEZONE))

        if not has_next_page:
            break

    return list(dates_by_sha.values())


def proceed() -> tuple[int, Dict[str, float]]:
    user = os.environ.get("GH_USER")
    token = os.environ.get("GH_TOKEN")
    if not user or not token:
        logging.error("GH_USER and GH_TOKEN are required for live README generation")
        sys.exit(1)

    try:
        local_dates = search_commit_dates(user, token, datetime.now(UTC).replace(microsecond=0))
    except (requests.RequestException, ValueError) as error:
        logging.error("GitHub commit search failed: %s", error)
        sys.exit(1)

    n_commits = len(local_dates)
    logging.info("Found %s commits in the past 12 months", n_commits)
    if not n_commits:
        return 0, {}

    # count the clock
    clock_counts = local_dates_to_clock_count(local_dates)
    clock_count_d = {
        "morning": clock_counts[0],
        "day": clock_counts[1],
        "evening": clock_counts[2],
        "night": clock_counts[3],
    }
    logging.info("clock_count_d %s", clock_count_d)

    return n_commits, {
        "morning": round(clock_count_d["morning"] / n_commits, 2) * 100,
        "day": round(clock_count_d["day"] / n_commits, 2) * 100,
        "evening": round(clock_count_d["evening"] / n_commits, 2) * 100,
        "night": round(clock_count_d["night"] / n_commits, 2) * 100,
    }


def proceed_dryrun() -> tuple[int, Dict[str, float]]:
    n_commits = 142
    n_morning_commits = 25
    n_day_commits = 30
    n_evening_commits = 20
    n_night_commits = n_commits - n_morning_commits - n_day_commits - n_evening_commits
    return n_commits, {
        "morning": n_morning_commits,
        "day": n_day_commits,
        "evening": n_evening_commits,
        "night": n_night_commits
    }
