"""AchievementSearchRepository. Tests marked db run against a real PostgreSQL test container (see conftest.py)."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.achievement_search_dto import AchievementSearchPage, AchievementSearchQuery
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import FoundIn, Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement
from achievements_analyser.database.repositories.achievement_search_repository import (
    AchievementSearchRepository,
    search_words,
)
from tests.factories import make_achievement, make_game, make_set

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)


def _achievement(
    api_name: str,
    english: str,
    german: Optional[str] = None,
    *,
    percent: float = 50.0,
    descriptions: tuple[str, str] = ("", ""),
    hidden: bool = False,
    archived: bool = False,
) -> Achievement:
    """descriptions: English and German. Without a German name there is no German text at all."""
    texts = {Language.ENGLISH: AchievementText(english, descriptions[0])}
    if german is not None:
        texts[Language.GERMAN] = AchievementText(german, descriptions[1])
    return make_achievement(api_name, global_percent=percent, texts=texts, hidden=hidden, archived=archived)


def _add_game(session: Session, app_id: int, *achievements: Achievement) -> None:
    session.add(make_game(app_id, sets=[make_set(achievements=achievements)]))
    session.flush()


def _add_names(session: Session, *names: str) -> None:
    """A game 1 with achievements of these English names, which are also their api names."""
    _add_game(session, 1, *(_achievement(name, name) for name in names))


def _search(
    session: Session,
    text: str,
    *,
    language: Language = Language.GERMAN,
    in_descriptions: bool = False,
    app_id: Optional[int] = None,
    members: Optional[Collection[int]] = None,
    page: int = 1,
    page_size: int = 50,
) -> AchievementSearchPage:
    query = AchievementSearchQuery(
        text=text, in_descriptions=in_descriptions, app_id=app_id, members=members, page=page, page_size=page_size
    )
    return AchievementSearchRepository(session).search(language, query)


def _found(page: AchievementSearchPage) -> list[str]:
    return [item.api_name for item in page.items]


# --- The words of the text ---


def test_search_words_forgive_more_errors_in_longer_words():
    words = search_words("Das Gold, der Drache! das")

    assert [(word.text, word.errors) for word in words] == [("das", 0), ("gold", 1), ("der", 0), ("drache", 2)]
    assert words[0].swapped == ()
    assert words[1].swapped == ("glod", "godl", "ogld")


def test_search_words_swapping_equal_letters_changes_nothing():
    [word] = search_words("otto")

    assert word.swapped == ("otot", "toto")


def test_search_words_of_signs_only():
    assert search_words("!!! _ ???") == []


# --- What is found ---


@pytest.mark.db
@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("portal", "Portal Master"),
        ("PORTAL MAS", "Portal Master"),
        ("master portal", "Portal Master"),
        ("protal", "Portal Master"),
        ("portla mastr", "Portal Master"),
        ("wrold", "World"),
        ("wold", "World"),
        ("drache", "Feuerdrache"),
        ("größte", "Der Größte"),
        ("100%", "100% done"),
        ("!!!", "Wow!!!"),
        ("a_b", "a_b"),
    ],
)
def test_search_finds(session: Session, text: str, name: str):
    _add_names(session, name, "Something else")

    assert _found(_search(session, text)) == [name]


@pytest.mark.db
@pytest.mark.parametrize(
    ("text", "name"),
    [
        # Short words only at the beginning of a word, unless the text is in the name as typed
        ("master ace", "Place Master"),
        ("cta", "Cat"),
        # One error in four or five letters, two from six on
        ("wxxld", "World"),
        ("pxxtxl", "Portal"),
        # Every word has to match
        ("portal banana", "Portal Master"),
        # No wildcards
        ("a_b", "axb"),
        ("%%%", "Anything"),
    ],
)
def test_search_does_not_find(session: Session, text: str, name: str):
    _add_names(session, name)

    page = _search(session, text)

    assert (page.items, page.total, page.games) == ([], 0, 0)


@pytest.mark.db
def test_search_with_a_very_long_word_in_a_name(session: Session):
    _add_names(session, "x" * 300, "Portal")

    assert _found(_search(session, "protal")) == ["Portal"]


@pytest.mark.db
def test_search_leaves_out_archived_achievements(session: Session):
    _add_game(session, 1, _achievement("new", "Portal"), _achievement("old", "Portal", descriptions=("Portal", ""), archived=True))

    assert _found(_search(session, "portal", in_descriptions=True)) == ["new"]


@pytest.mark.db
def test_search_in_the_names_of_both_languages(session: Session):
    _add_game(
        session,
        1,
        _achievement("both", "Dragon", "Drache"),
        _achievement("same", "Portal", "Portal"),
        _achievement("untranslated", "Kingdom"),
    )

    def found_in(text: str, language: Language = Language.GERMAN) -> list[tuple[str, FoundIn]]:
        return [(item.api_name, item.found_in) for item in _search(session, text, language=language).items]

    assert found_in("drache") == [("both", FoundIn.NAME)]
    assert found_in("dragon") == [("both", FoundIn.NAME_ENGLISH)]
    assert found_in("portal") == [("same", FoundIn.NAME)]
    # The English name is the one shown
    assert found_in("kingdom") == [("untranslated", FoundIn.NAME)]
    assert found_in("dragon", Language.ENGLISH) == [("both", FoundIn.NAME)]
    assert found_in("drache", Language.ENGLISH) == []
    [item] = _search(session, "dragon").items
    assert (item.name, item.name_english) == ("Drache", "Dragon")


@pytest.mark.db
def test_search_in_descriptions_as_typed(session: Session):
    _add_game(
        session,
        1,
        _achievement("german", "One", "Eins", descriptions=("Collect coins", "Sammle Münzen")),
        _achievement("hidden", "Two", "Zwei", descriptions=("", "Münzen verlieren"), hidden=True),
        _achievement("english", "Three", descriptions=("Münzen", "")),
    )

    page = _search(session, "münzen", in_descriptions=True)

    assert sorted(_found(page)) == ["english", "german", "hidden"]
    assert {item.found_in for item in page.items} == {FoundIn.DESCRIPTION}
    assert _search(session, "münzen").items == []
    # No typing errors, and only the description that is shown
    assert _search(session, "mzünen", in_descriptions=True).items == []
    assert _search(session, "coins", in_descriptions=True).items == []


# --- Order, pages and filters ---


@pytest.mark.db
def test_search_best_hits_first(session: Session):
    _add_game(
        session,
        1,
        _achievement("description", "Other", percent=99.0, descriptions=("the golden dragon", "")),
        _achievement("two_errors", "Goldn Dragn", percent=98.0),
        _achievement("one_error", "Golden Dragn", percent=97.0),
        _achievement("words", "Dragon, golden", percent=96.0),
        _achievement("inside", "My Golden Dragon", percent=95.0),
        _achievement("beginning", "Golden Dragon II", percent=94.0),
        _achievement("whole", "Golden Dragon", percent=1.0),
    )

    page = _search(session, "golden dragon", in_descriptions=True)

    assert _found(page) == ["whole", "beginning", "inside", "words", "description", "one_error", "two_errors"]


@pytest.mark.db
def test_search_prefers_the_description_to_a_similar_name(session: Session):
    _add_game(session, 1, _achievement("both", "Keine Zeit zum Bluten", descriptions=("Pflücke Blumen", "")))

    assert [item.found_in for item in _search(session, "blumen", in_descriptions=True).items] == [FoundIn.DESCRIPTION]
    assert [item.found_in for item in _search(session, "blumen").items] == [FoundIn.NAME]


@pytest.mark.db
def test_search_counts_an_achievement_once_with_its_best_hit(session: Session):
    _add_game(
        session,
        1,
        _achievement("english", "Portal", "Das Portal", descriptions=("", "Portal")),
        _achievement("german", "The Portal", "Portal", percent=40.0),
    )

    page = _search(session, "portal", in_descriptions=True)

    assert [(item.api_name, item.found_in) for item in page.items] == [
        ("english", FoundIn.NAME_ENGLISH),
        ("german", FoundIn.NAME),
    ]
    assert page.total == 2


@pytest.mark.db
def test_search_more_common_first_and_pages(session: Session):
    _add_game(session, 2, _achievement("b", "Portal", percent=10.0), _achievement("a", "Portal", percent=10.0))
    _add_game(session, 1, _achievement("rare", "Portal", percent=1.0), _achievement("common", "Portal", percent=60.0))

    first, second, beyond = (_search(session, "portal", page=page, page_size=3) for page in (1, 2, 3))

    assert _found(first) == ["common", "a", "b"]
    assert _found(second) == ["rare"]
    assert (second.total, second.games, second.page, second.page_size) == (4, 2, 2, 3)
    assert (beyond.items, beyond.total, beyond.games) == ([], 4, 2)


@pytest.mark.db
def test_search_in_one_game(session: Session):
    _add_game(session, 1, _achievement("one", "Portal"))
    _add_game(session, 2, _achievement("two", "Portal"), _achievement("text", "Other", descriptions=("Portal", "")))

    page = _search(session, "portal", app_id=2, in_descriptions=True)

    assert _found(page) == ["two", "text"]
    assert (page.total, page.games) == (2, 1)


# --- Who has it ---


@pytest.mark.db
def test_search_counts_public_accounts_that_started_the_game(session: Session):
    _add_game(session, 1, _achievement("portal", "Portal"), _achievement("other", "Other"))
    _add_game(session, 2, _achievement("nobody", "Portal", percent=1.0))
    ids: dict[str, int] = {}
    for name, public, fetched, unlocked in [
        ("has", True, True, "portal"),
        ("lacks", True, True, "other"),
        ("not started", True, True, None),
        ("private", False, True, "portal"),
        ("never fetched", True, False, "portal"),
    ]:
        account = PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=public, game_details_public=public)
        session.add(account)
        session.flush()
        ids[name] = account.id
        session.add(
            OwnedGame(
                account_id=account.id,
                app_id=1,
                playtime_minutes=1,
                achievements_playtime=1 if fetched else None,
                achievements_fetched_at=FETCHED_AT if fetched else None,
            )
        )
        session.flush()
        if unlocked is not None:
            session.add(UnlockedAchievement(account_id=account.id, app_id=1, api_name=unlocked))
    session.flush()

    def counts(members: Optional[Collection[int]] = None) -> list[tuple[str, int, int]]:
        return [(item.api_name, item.owners, item.have) for item in _search(session, "portal", members=members).items]

    assert counts() == [("portal", 2, 1), ("nobody", 0, 0)]
    # A group does not change the hits
    assert counts([ids["lacks"], ids["private"]]) == [("portal", 1, 0), ("nobody", 0, 0)]
    assert counts([]) == [("portal", 0, 0), ("nobody", 0, 0)]
