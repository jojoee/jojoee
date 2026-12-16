import json
import sys
from datetime import UTC, datetime

import pytest
import requests

from module import commit


def search_response(items: list, has_next: bool = False, incomplete: bool = False, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.url = commit.COMMIT_SEARCH_URL
    response._content = json.dumps({"items": items, "incomplete_results": incomplete}).encode()
    if has_next:
        response.headers["Link"] = f'<{response.url}?page=2>; rel="next"'
    return response


class TestRunner:
    @pytest.mark.parametrize("available_pages, expected_pages", [(2, 2), (6, 5)])
    def test_search_paginates_and_deduplicates(self, monkeypatch, available_pages, expected_pages):
        pages = []
        shared = {"sha": "shared", "commit": {"committer": {"date": "2025-12-16T12:30:00Z"}}}

        def get(url, *, params, **kwargs):
            assert url == commit.COMMIT_SEARCH_URL
            assert kwargs["auth"] == ("octocat", "fake-token")
            assert params["q"] == "author:octocat committer-date:2025-12-16T00:00:00Z..2026-12-15T23:59:59Z"
            assert (params["sort"], params["order"], params["per_page"]) == ("committer-date", "desc", 100)
            page = params["page"]
            pages.append(page)
            unique = {"sha": f"page-{page}", "commit": {"committer": {"date": "2025-12-16T01:30:00Z"}}}
            return search_response([shared, unique], has_next=page < available_pages)

        monkeypatch.setattr(requests, "get", get)
        dates = commit.search_commit_dates("octocat", "fake-token", datetime(2026, 12, 16, tzinfo=UTC))

        assert pages == list(range(1, expected_pages + 1))
        assert commit.local_dates_to_clock_count(dates) == [expected_pages, 0, 1, 0]

    @pytest.mark.parametrize("status, incomplete", [(200, True), (401, False)])
    def test_failed_search_exits_without_report(self, monkeypatch, capsys, status, incomplete):
        monkeypatch.setattr(sys, "argv", ["event.py"])
        monkeypatch.setenv("GH_USER", "octocat")
        monkeypatch.setenv("GH_TOKEN", "fake-token")
        monkeypatch.setattr(requests, "get", lambda *args, **kwargs: search_response([], incomplete=incomplete, status=status))

        with pytest.raises(SystemExit) as error:
            commit.show_commit_text()

        assert error.value.code == 1
        assert capsys.readouterr().out == ""

    def test_empty_search_exits_without_report(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["event.py"])
        monkeypatch.setenv("GH_USER", "octocat")
        monkeypatch.setenv("GH_TOKEN", "fake-token")
        monkeypatch.setattr(requests, "get", lambda *args, **kwargs: search_response([]))

        commit.show_commit_text()

        assert capsys.readouterr().out == ""
