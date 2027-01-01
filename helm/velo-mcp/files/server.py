"""Lokale Simulation. Ein Prozess, gemeinsamer Belegungsstand im RAM."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
import re
from secrets import token_hex
from zoneinfo import ZoneInfo
from mcp.server.fastmcp import FastMCP
from starlette.responses import PlainTextResponse

mcp = FastMCP("Veloreservation", host="0.0.0.0", port=8000,
              stateless_http=True, json_response=True)
URI = "ui://velo/wagenplan.html"
ZONE = ZoneInfo("Europe/Zurich")
CARS = {3: [2, 4], 7: [1, 3, 4, 6]}
booked = set()


@mcp.custom_route("/healthz", methods=["GET"])
async def health(request):
    return PlainTextResponse("ok")


@mcp.resource(URI, mime_type="text/html;profile=mcp-app")
def wagenplan() -> str:
    return Path(__file__).with_name("wagenplan.html").read_text(encoding="utf-8")


def train(day: date, hour: int, minute: int):
    local = datetime.combine(day, time(hour, minute))
    departure = local.replace(tzinfo=ZONE)
    if datetime.fromtimestamp(departure.timestamp(), ZONE).replace(tzinfo=None) != local:
        return None  # Die Stunde der Umstellung auf Sommerzeit entfällt.
    trip = local.isoformat(timespec="minutes")
    cars = []
    for number, occupied in CARS.items():
        taken = [s for s in range(1, 7) if s in occupied or (trip, number, s) in booked]
        cars.append({"car": number, "taken": taken})
    return {"trip": trip, "type": "ICE" if minute == 5 else "EC",
            "destination": "Lugano" if minute == 5 else "Milano Centrale",
            "cars": cars}


@mcp.tool(meta={"ui": {"resourceUri": URI}})
async def veloplaetze(datum: str = "", ab: str = "") -> dict[str, object]:
    """Zeige die nächsten vier simulierten Veloverbindungen Zürich HB – Lugano mit Wagenplan.
    ICE stündlich um :05, EC um :33 via Lugano nach Mailand. Datum YYYY-MM-DD oder "morgen",
    ab HH:MM in Europe/Zurich. Ohne Datum heute, ohne Uhrzeit jetzt bzw. 08:00
    an einem anderen Tag. Die Wahl und die Demo-Reservation erfolgen in der App."""
    now = datetime.now(ZONE)
    if datum.strip().lower() == "morgen":
        day = now.date() + timedelta(days=1)
    else:
        day = date.fromisoformat(datum) if datum else now.date()
    if ab and not re.fullmatch(r"[0-2][0-9]:[0-5][0-9]", ab):
        raise ValueError("Bitte die Uhrzeit als HH:MM angeben.")
    start = time.fromisoformat(ab) if ab else (now.time() if day == now.date() else time(8))
    first = datetime.combine(day, start)
    hour = first.replace(minute=0, second=0, microsecond=0)
    trips = []
    for offset in range(5):
        h = hour + timedelta(hours=offset)
        for minute in (5, 33):
            if h.replace(minute=minute) >= first:
                item = train(h.date(), h.hour, minute)
                if item:
                    trips.append(item)
            if len(trips) == 4:
                return {"simulation": True, "route": "Zürich HB – Lugano", "trips": trips}
    raise ValueError("Kein gültiges Zeitfenster.")


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
async def reservieren(trip: str, wagen: int, platz: int) -> dict[str, object]:
    """Simuliere eine Veloreservation Zürich HB – Lugano im gewählten Zug. Keine Kosten."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-2][0-9]:(05|33)", trip):
        raise ValueError("Ungültige Abfahrt.")
    dt = datetime.fromisoformat(trip)
    current = train(dt.date(), dt.hour, dt.minute)
    if not current or wagen not in CARS or platz not in range(1, 7):
        raise ValueError("Ungültiger Zug, Wagen oder Platz.")
    # Kein await zwischen Prüfung und Eintrag. Ein Event-Loop, ein Pod, ein Worker.
    key = (trip, wagen, platz)
    if platz in CARS[wagen] or key in booked:
        return {"ok": False, "train": current, "simulation": True}
    booked.add(key)
    return {"ok": True, "reference": "DEMO-" + token_hex(4).upper(),
            "train": train(dt.date(), dt.hour, dt.minute), "simulation": True}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
