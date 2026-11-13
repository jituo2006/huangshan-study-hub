"""Current Open-Meteo data with bounded network work and dated cache."""
import asyncio
from http.client import HTTPException
from datetime import datetime, timezone
import json
import math
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from .anki import AnkiError


class Weather:
    def __init__(self, config):
        self.config, self.last, self.until = config, None, 0
        self.lock = asyncio.Lock()

    def _read(self):
        c = self.config
        query = urlencode(dict(latitude=c.latitude, longitude=c.longitude, timezone=c.timezone,
                               current="temperature_2m,weather_code",
                               daily="temperature_2m_max,temperature_2m_min", forecast_days=1))
        with urlopen("https://api.open-meteo.com/v1/forecast?" + query, timeout=5) as reply:
            raw = reply.read(65537)
        if len(raw) > 65536: raise ValueError("response too large")
        data = json.loads(raw)
        current, daily = data["current"], data.get("daily", {})
        def number(v):
            return f"{v:.0f}" if type(v) in (float, int) and math.isfinite(v) else "--"
        code = current.get("weather_code")
        if code == 0: condition = "Clear"
        elif code in (1, 2, 3): condition = "Cloudy"
        elif code in (45, 48): condition = "Fog"
        elif code in (51, 53, 55, 56, 57): condition = "Drizzle"
        elif code in (61, 63, 65, 66, 67, 80, 81, 82): condition = "Rain"
        elif code in (71, 73, 75, 77, 85, 86): condition = "Snow"
        elif code in (95, 96, 99): condition = "Thunderstorm"
        else: condition = "Conditions unavailable"
        icon = (0 if code == 0 else 1 if code in (1,2,3) else 2 if condition in ("Rain","Drizzle")
                else 3 if condition == "Snow" else 4 if condition == "Thunderstorm" else 5)
        observed = current.get("time")
        if not isinstance(observed, str) or len(observed) > 32: raise ValueError("invalid time")
        fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
        def first(key):
            values = daily.get(key)
            return values[0] if isinstance(values, list) and values else None
        temperature = number(current.get("temperature_2m"))
        high_low = f"H {number(first('temperature_2m_max'))}°  /  L {number(first('temperature_2m_min'))}°"
        text = f"{c.city[:20]}\n{condition}  {temperature} C\n{high_low}\nUpdated {observed[11:16]} · Open-Meteo"
        return dict(text=text, source="Open-Meteo", observed_at=observed, fetched_at=fetched,
                    timezone=c.timezone, cached=False, offline=False, city=c.city[:20], temperature=temperature,
                    condition=condition, high_low=high_low, updated=observed[5:16].replace("T", " "), icon=icon)

    async def get(self, refresh=False):
        async with self.lock:
            if not refresh and self.last and time.monotonic() < self.until:
                return {**self.last, "cached": True, "text": "Cached\n" + self.last["text"]}
            try:
                self.last = await asyncio.to_thread(self._read)
                self.until = time.monotonic() + 300
                return self.last
            except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
                if self.last:
                    return {**self.last, "cached": True, "offline": True, "text": "Offline / cached\n" + self.last["text"]}
                raise AnkiError("SERVICE_UNAVAILABLE", "Weather unavailable. Check Mac network.") from None
