"""The JSON of one achievement in a list (T6), shared by the endpoints in web/player_accounts.py,
web/stats.py and web/achievements.py."""

from achievements_analyser.achievement_list_dto import ListedAchievement


def listed_achievement_json(achievement: ListedAchievement) -> dict[str, object]:
    """achievement_set is null for the default set; a set with dlc_app_id is a DLC, any other a category of the game."""
    achievement_set = achievement.achievement_set
    return {
        "app_id": achievement.app_id,
        "game_name": achievement.game_name,
        "header_url": achievement.header_url,
        "api_name": achievement.api_name,
        "name": achievement.name,
        "description": achievement.description,
        "hidden": achievement.hidden,
        "icon_url": achievement.icon_url,
        "icon_gray_url": achievement.icon_gray_url,
        "global_percent": achievement.global_percent,
        "achievement_set": None
        if achievement_set is None
        else {"set_id": achievement_set.set_id, "name": achievement_set.name, "dlc_app_id": achievement_set.dlc_app_id},
    }
