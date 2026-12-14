"""The search for achievements of all games (T13), for the web layer (CONVENTIONS.md §4: reading without logic).

What matches:
- A name, in the requested language or in English, if it contains the text as typed, or if every word of the text
  matches: the name contains the word, or one of its words is the same but for typing errors (SearchWord.errors). Short
  words only match at the beginning of a word, "ace" should not find every "place".
- A description (as shown: in the requested language, else English), only if it contains the text as typed.
- Upper and lower case do not matter. Archived achievements are never found; hidden descriptions are.

Best hits first: the whole name, its beginning, inside the name, every word in the name, then descriptions, and last the
names that are only similar, with the fewest errors first. Similar names come after the descriptions because there are
many of them and most mean something else ("blumen" is similar to "bluten"). At equal quality the more common
achievement, then app id and api name, so pages do not overlap.

PostgreSQL's fuzzystrmatch counts the errors (migration 0012). It counts two swapped letters, the most common typing
error, as two. So the swapped forms of a word are compared as they are and count as one.
pg_trgm was tried and found far more wrong words (PLAN.md T13). There is no index: the search reads all names.
"""

import re
from dataclasses import dataclass
from typing import Any, Final, Optional, Self

from sqlalchemy import ColumnElement, Integer, Select, and_, case, func, literal, or_, select, true, tuple_, union_all
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from achievements_analyser.api_dto.achievement_search_dto import (
    AchievementHit,
    AchievementSearchPage,
    AchievementSearchQuery,
    FoundIn,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.game_models import Achievement, AchievementTranslation
from achievements_analyser.database.queries.account_visibility import public_accounts
from achievements_analyser.database.queries.listed_achievements import (
    listed_achievement,
    listed_achievement_columns,
    who_counts,
)
from achievements_analyser.database.queries.translated_names import achievement_description, achievement_name

# Quality of a hit, smaller is better
_WHOLE_NAME: Final = 0
_BEGINNING: Final = 1
_INSIDE: Final = 2
_WORDS: Final = 3  # plus _PER_ERROR for each error, so every name with errors comes after the descriptions
_DESCRIPTION: Final = 4
_PER_ERROR: Final = 2

# The order decides between equally good hits in both names: the name shown comes first
_PLACES: Final = (FoundIn.NAME, FoundIn.NAME_ENGLISH, FoundIn.DESCRIPTION)

# levenshtein_less_equal() fails for longer texts
_MAX_WORD_LENGTH: Final = 255


@dataclass(slots=True, frozen=True)
class SearchWord:
    """One word of the search text, in lower case."""

    text: str
    errors: int  # so many typing errors are forgiven
    swapped: tuple[str, ...]  # the word with two neighbouring letters swapped, each a single error

    @classmethod
    def of(cls, text: str) -> Self:
        if len(text) < 4:
            return cls(text, 0, ())
        swapped = {text[:i] + text[i + 1] + text[i] + text[i + 2 :] for i in range(len(text) - 1)} - {text}
        return cls(text, 1 if len(text) < 6 else 2, tuple(sorted(swapped)))


def search_words(text: str) -> list[SearchWord]:
    """The different words of a text: letters and digits, as _spaced_words() splits the names."""
    return [SearchWord.of(word) for word in dict.fromkeys(re.findall(r"[^\W_]+", text.lower()))]


class AchievementSearchRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def search(self, language: Language, query: AchievementSearchQuery) -> AchievementSearchPage:
        """One page of the hits. Each says how many of our public accounts started the game and how many have it."""
        found = [self._names(language, query)]
        if query.in_descriptions:
            found.append(self._descriptions(language, query))
        every = union_all(*found).subquery("every")
        # Of an achievement found in several texts the best one
        hits = (
            select(every)
            .ext(distinct_on(every.c.app_id, every.c.api_name))
            .order_by(every.c.app_id, every.c.api_name, every.c.quality, every.c.place)
            .cte("hits")
        )
        order = (hits.c.quality, hits.c.global_percent.desc(), hits.c.app_id, hits.c.api_name)
        page = select(hits).order_by(*order).limit(query.page_size).offset((query.page - 1) * query.page_size).subquery("page")
        counts = select(func.count().label("total"), func.count(hits.c.app_id.distinct()).label("games")).select_from(hits).subquery("counts")
        # In one statement the search runs only once. The outer join keeps the counts on a page without hits.
        rows = self._session.execute(
            select(counts.c.total, counts.c.games, page.c.app_id, page.c.api_name, page.c.place)
            .select_from(counts)
            .outerjoin(page, true())
            .order_by(page.c.quality, page.c.global_percent.desc(), page.c.app_id, page.c.api_name)
        ).all()
        return AchievementSearchPage(
            items=self._items(language, query, {(row.app_id, row.api_name): _PLACES[row.place] for row in rows if row.app_id is not None}),
            total=rows[0].total,
            games=rows[0].games,
            page=query.page,
            page_size=query.page_size,
        )

    def _items(self, language: Language, query: AchievementSearchQuery, places: dict[tuple[int, str], FoundIn]) -> list[AchievementHit]:
        """The rows of a page, in the order of `places`."""
        if not places:
            return []
        app_id, api_name = Achievement.app_id.expression, Achievement.api_name.expression
        rows = self._session.execute(
            listed_achievement_columns(app_id, api_name, language)
            .add_columns(achievement_name(app_id, api_name, Language.ENGLISH).label("name_english"))
            .where(tuple_(Achievement.app_id, Achievement.api_name).in_(list(places)))
        ).all()
        by_key = {(row.app_id, row.api_name): row for row in rows}
        counts = who_counts(self._session, list(places), public_accounts(query.members))
        return [
            AchievementHit.of(
                listed_achievement(row),
                name_english=row.name_english,
                # Without a name in the requested language the English one is shown
                found_in=FoundIn.NAME if place is FoundIn.NAME_ENGLISH and row.name == row.name_english else place,
                owners=owners,
                have=have,
            )
            for key, place in places.items()
            # An achievement deleted since the first statement is left out
            if (row := by_key.get(key)) is not None
            for owners, have in [counts.get(key, (0, 0))]
        ]

    @classmethod
    def _names(cls, language: Language, query: AchievementSearchQuery) -> Select[*tuple[Any, ...]]:
        """The names that match, in both languages."""
        text = query.text.lower()
        translation = aliased(AchievementTranslation)
        name = func.lower(translation.display_name)
        words = search_words(text)
        errors = [cls._errors(word, name) for word in words]
        # Without a word (the text is "!!!") only the text as a whole can match
        every_word = and_(*(count <= word.errors for word, count in zip(words, errors, strict=True))) if words else None
        contained = func.strpos(name, text) > 0
        quality = case(
            (name == text, _WHOLE_NAME),
            (func.starts_with(name, text), _BEGINNING),
            (contained, _INSIDE),
            else_=_WORDS + _PER_ERROR * sum(errors, literal(0, Integer)),
        )
        return (
            cls._searched(query)
            .add_columns(
                quality.label("quality"),
                case((translation.language == language, _PLACES.index(FoundIn.NAME)), else_=_PLACES.index(FoundIn.NAME_ENGLISH)).label("place"),
            )
            .join(translation, and_(translation.app_id == Achievement.app_id, translation.api_name == Achievement.api_name))
            .where(
                translation.language.in_({language, Language.ENGLISH}),
                contained if every_word is None else or_(contained, every_word),
            )
        )

    @classmethod
    def _descriptions(cls, language: Language, query: AchievementSearchQuery) -> Select[*tuple[Any, ...]]:
        """The descriptions that contain the text."""
        description = achievement_description(Achievement.app_id.expression, Achievement.api_name.expression, language)
        return (
            cls._searched(query)
            .add_columns(literal(_DESCRIPTION, Integer).label("quality"), literal(_PLACES.index(FoundIn.DESCRIPTION), Integer).label("place"))
            .where(func.strpos(func.lower(description), query.text.lower()) > 0)
        )

    @staticmethod
    def _searched(query: AchievementSearchQuery) -> Select[*tuple[Any, ...]]:
        """The achievements that can be found at all."""
        searched = select(Achievement.app_id, Achievement.api_name, Achievement.global_percent).where(Achievement.archived.is_(False))
        return searched if query.app_id is None else searched.where(Achievement.app_id == query.app_id)

    @staticmethod
    def _errors(word: SearchWord, name: ColumnElement[str]) -> ColumnElement[int]:
        """How many typing errors lie between the word and the most similar one in the name (in lower case). More than
        word.errors if none is similar enough; the exact number does not matter then."""
        none = word.errors + 1
        if word.errors == 0:
            return case((func.strpos(_spaced_words(name), f" {word.text}") > 0, 0), else_=none)
        other = func.unnest(func.string_to_array(_spaced_words(name), " ")).column_valued("other")
        distance = func.levenshtein_less_equal(word.text, func.left(other, _MAX_WORD_LENGTH), word.errors)
        closest: ColumnElement[Optional[int]] = select(func.min(case((other.in_(word.swapped), 1), else_=distance))).scalar_subquery()
        return case((func.strpos(name, word.text) > 0, 0), else_=func.coalesce(closest, none))


def _spaced_words(name: ColumnElement[str]) -> ColumnElement[str]:
    """The words of a name with one space before each."""
    return func.concat(" ", func.regexp_replace(name, "[^[:alnum:]]+", " ", "g"))
