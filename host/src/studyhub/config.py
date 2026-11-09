"""Read non-secret configuration without creating files or contacting services."""

from dataclasses import dataclass
from pathlib import Path
import math
import re
import tomllib
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigError(ValueError):
    """A configuration entry is missing or invalid."""


@dataclass(frozen=True)
class Config:
    transport: str
    device_name: str
    serial_port: str
    baudrate: int
    anki_deck: str
    anki_endpoint: str
    todoist_project: str
    todoist_token_env: str
    city: str
    latitude: float
    longitude: float
    timezone: str
    data_dir: Path
    anki_key_env: str = ""
    device_id: str = ""
    vocab_endpoint: str = ""
    vocab_token_env: str = "STUDYHUB_VOCAB_TOKEN"


def _text(table: dict, key: str, *, allow_empty: bool = False) -> str:
    value = table.get(key)
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ConfigError(f"Invalid string setting: {key}")
    return value


def _coordinate(table: dict, key: str, lower: float, upper: float) -> float:
    value = table.get(key)
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not lower <= value <= upper
    ):
        raise ConfigError(f"Invalid coordinate: {key}")
    return float(value)


def load_config(path: Path) -> Config:
    try:
        with path.open("rb") as stream:
            raw = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        # Do not echo malformed file contents, which could contain a pasted token.
        raise ConfigError(f"Cannot read or parse config ({type(exc).__name__})") from None

    sections = {}
    for name in ("transport", "anki", "todoist", "weather", "storage"):
        section = raw.get(name)
        if not isinstance(section, dict):
            raise ConfigError(f"Missing configuration section: {name}")
        sections[name] = section

    transport = sections["transport"]
    mode = _text(transport, "mode")
    if mode not in {"ble", "uart"}:
        raise ConfigError("transport.mode must be ble or uart")
    port = _text(transport, "serial_port", allow_empty=True)
    if mode == "uart" and not port.strip():
        raise ConfigError("serial_port is required for uart mode")
    baudrate = transport.get("baudrate")
    if isinstance(baudrate, bool) or not isinstance(baudrate, int) or baudrate <= 0:
        raise ConfigError("baudrate must be a positive integer")
    device_id = transport.get("device_id", "")
    if not isinstance(device_id, str) or (device_id and not re.fullmatch(
        r"(?:[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}|(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})", device_id
    )):
        raise ConfigError("transport.device_id must be a BLE UUID, MAC address, or empty")

    anki = sections["anki"]
    endpoint = _text(anki, "endpoint")
    try:
        parsed = urlparse(endpoint)
        port_number = parsed.port
    except ValueError:
        raise ConfigError("Invalid Anki endpoint URL") from None
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (port_number is not None and port_number == 0)
    ):
        raise ConfigError("Anki endpoint must be a local HTTP endpoint without credentials")
    key_env = anki.get("key_env", "")
    if not isinstance(key_env, str) or (key_env and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_env)):
        raise ConfigError("anki.key_env must be an environment variable name or empty")

    vocabulary = raw.get("vocabulary", {})
    if not isinstance(vocabulary, dict):
        raise ConfigError("Invalid configuration section: vocabulary")
    vocab_endpoint = vocabulary.get("endpoint", "")
    if not isinstance(vocab_endpoint, str):
        raise ConfigError("Invalid vocabulary endpoint")
    if vocab_endpoint:
        try:
            url = urlparse(vocab_endpoint)
            valid_endpoint = (
                url.scheme == "https" and bool(url.hostname) and url.port != 0
                and url.username is None and url.password is None
                and not url.query and not url.fragment and not url.params
                and url.path == "/v1/vocabulary"
                and not any(char.isspace() or ord(char) < 32 for char in vocab_endpoint)
            )
        except ValueError:
            valid_endpoint = False
        if not valid_endpoint:
            raise ConfigError("vocabulary.endpoint must be an HTTPS URL ending in /v1/vocabulary")
    vocab_token_env = vocabulary.get("token_env", "STUDYHUB_VOCAB_TOKEN")
    if not isinstance(vocab_token_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", vocab_token_env):
        raise ConfigError("vocabulary.token_env must be an environment variable name")
    todoist = sections["todoist"]
    token_env = _text(todoist, "token_env")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env):
        raise ConfigError("token_env must be an environment variable name")
    weather = sections["weather"]
    timezone = _text(weather, "timezone")
    try:
        ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError):
        raise ConfigError("Unknown or unavailable timezone") from None

    data_dir = Path(_text(sections["storage"], "data_dir")).expanduser()
    if not data_dir.is_absolute():
        data_dir = path.resolve().parent / data_dir

    return Config(
        transport=mode,
        device_name=_text(transport, "device_name"),
        serial_port=port,
        baudrate=baudrate,
        anki_deck=_text(anki, "deck"),
        anki_endpoint=endpoint,
        todoist_project=_text(todoist, "project_id", allow_empty=True),
        todoist_token_env=token_env,
        city=_text(weather, "city"),
        latitude=_coordinate(weather, "latitude", -90, 90),
        longitude=_coordinate(weather, "longitude", -180, 180),
        timezone=timezone,
        data_dir=data_dir.resolve(),
        device_id=device_id,
        anki_key_env=key_env,
        vocab_endpoint=vocab_endpoint,
        vocab_token_env=vocab_token_env,
    )
