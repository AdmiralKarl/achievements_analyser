from datetime import UTC, date, datetime

from achievements_analyser.api_dto.account_stats_dto import AccountLabel
from achievements_analyser.api_dto.achievement_list_dto import ListedAchievement, OpenAchievement, SetLabel
from achievements_analyser.api_dto.unlock_feed_dto import FeedAchievement, UnlockGroup

AT = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
LISTED = ListedAchievement(
    app_id=620,
    game_name="Portal 2",
    header_url=None,
    api_name="a0",
    name="Kollege",
    description="",
    hidden=False,
    icon_url="a0.jpg",
    icon_gray_url="a0_gray.jpg",
    global_percent=12.5,
    achievement_set=SetLabel(1, "Peer Review", 621),
)


def test_a_row_is_the_achievement_with_its_own_fields_beside() -> None:
    row = OpenAchievement.of(LISTED, owners=3, have=1)

    assert row.to_json() == LISTED.to_json() | {"owners": 3, "have": 1}


def _group(account: AccountLabel | None) -> UnlockGroup:
    return UnlockGroup(
        app_id=620,
        game_name="Portal 2",
        header_url=None,
        day=date(2026, 12, 7),
        count=1,
        rarest_percent=12.5,
        first_unlocked_at=AT,
        last_unlocked_at=AT,
        achievements=[FeedAchievement.of(LISTED, AT)],
        account=account,
    )


def test_the_achievements_of_a_group_leave_their_game_to_the_group() -> None:
    [achievement] = _group(None).to_json()["achievements"]

    game = {"app_id", "game_name", "header_url"}
    assert achievement == {key: value for key, value in LISTED.to_json().items() if key not in game} | {"unlocked_at": "2026-12-07T10:00:00Z"}


def test_a_group_without_account_leaves_the_field_out() -> None:
    assert "account" not in _group(None).to_json()
    assert _group(AccountLabel(7, "alice", None)).to_json()["account"] == {"account_id": 7, "name": "alice", "avatar_url": None}
    assert _group(None).to_json()["day"] == "2026-12-07"
