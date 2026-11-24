"""GET /api/stats/... Tests marked db run against the PostgreSQL test container."""

import pytest
from flask import Flask
from flask.testing import FlaskClient

from achievements_analyser.database.stats_repository import StatsRepository
from tests.web.web_testing import PASSWORD, AddUser, Login


@pytest.mark.parametrize("path", ["/api/stats/overview", "/api/stats/achievements/global-percentage-distribution"])
def test_stats_need_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


@pytest.mark.db
def test_overview_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get("/api/stats/overview")

    assert response.status_code == 200
    assert response.get_json() == {
        "games": {
            "total": 0,
            "with_achievements": 0,
            "without_achievements": 0,
            "by_app_type": {"beta": 0, "demo": 0, "game": 0, "mod": 0, "software": 0},
        },
        "achievements": {"total": 0},
        "accounts": {"total": 0},
    }


@pytest.mark.db
def test_global_percentage_distribution_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get("/api/stats/achievements/global-percentage-distribution")

    assert response.status_code == 200
    assert response.get_json() == {"bin_width": StatsRepository.PERCENT_BIN_WIDTH, "counts": [0] * StatsRepository.percent_bins()}
