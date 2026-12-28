"""Constants for Hörspielbox."""

from typing import Final

DOMAIN: Final = "hoerspielbox"

ALEXA_DOMAIN: Final = "alexa_media"
PLACEHOLDER: Final = "{folge}"

CONF_READERS: Final = "readers"
CONF_DEBOUNCE: Final = "debounce_seconds"
CONF_SERIES: Final = "series"
CONF_EPISODE_CARDS: Final = "episode_cards"
CONF_PLAYLIST_CARDS: Final = "playlist_cards"
CONF_ECHO_CARDS: Final = "echo_cards"

CONF_NAME: Final = "name"
CONF_TEMPLATE: Final = "template"
CONF_SERIES_ID: Final = "series_id"
CONF_EPISODE: Final = "episode"
CONF_EPISODES: Final = "episodes"
CONF_MODE: Final = "mode"
CONF_ECHO_ID: Final = "echo_id"

MODE_ORDER: Final = "order"
MODE_RANDOM: Final = "random"

DEFAULT_DEBOUNCE: Final = 5
MAX_UNKNOWN_CARDS: Final = 50
