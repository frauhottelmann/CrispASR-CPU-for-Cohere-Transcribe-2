"""Schreibt eine Hotword-Liste für CrispASR aus den Namen in Home Assistant.

Läuft einmalig beim Start des Stacks (Compose-Dienst mit service_completed_successfully).
Liest per Websocket-API nur: für Assist freigegebene Entitäten (Namen + Aliase), Bereiche, Etagen.
Es wird nie ein Dienst aufgerufen. Das Token kommt aus einem Docker Secret (HASS_TOKEN_FILE) und muss einem Administrator gehören.

Ergebnis: OUT_FILE = manuelle Hotwords (MANUAL_FILE) + Namen aus Home Assistant, ohne Duplikate,
auf HOTWORDS_MAX gekürzt. Schlägt der Abruf fehl, wird die zuletzt erfolgreiche Liste
(CACHE_FILE) weiterverwendet; der Stack startet in jedem Fall.

Die Auswahl- und Prioritätslogik ist aus wyoming-vulkan-whisper (MIT) übernommen.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Set

import aiohttp

# Domains, deren Namen laut ausgesprochen werden (höchste Priorität unter den Entitäten).
PRIORITY_DOMAINS = {"light", "switch", "fan", "media_player", "climate", "scene", "todo"}

Command = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


def clean(names: Iterable[str]) -> List[str]:
    """Whitespace normalisieren, Kommas entfernen (Trennzeichen bei CrispASR), Duplikate raus."""
    seen: Set[str] = set()
    out: List[str] = []
    for n in names:
        n = " ".join((n or "").replace(",", " ").split())
        if n and n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out


def places(records: List[Dict[str, Any]], key: str, used: Set[Any], in_use: bool) -> List[str]:
    out: List[str] = []
    for r in records:
        if (r.get(key) in used) == in_use:
            out.append(r.get("name") or "")
            out.extend(r.get("aliases") or [])
    return out


async def load_tiers(command: Command) -> List[List[str]]:
    """Gibt Namenslisten nach Priorität zurück (wichtigste zuerst)."""
    msg = await command({"type": "homeassistant/expose_entity/list"})
    exposed = {
        eid
        for eid, info in (msg["result"]["exposed_entities"] or {}).items()
        if info.get("conversation")
    }

    friendly: Dict[str, str] = {}
    for state in (await command({"type": "get_states"}))["result"]:
        if state["entity_id"] in exposed:
            name = " ".join(((state.get("attributes") or {}).get("friendly_name") or "").split())
            if name:
                friendly[state["entity_id"]] = name

    entries: Dict[str, Dict[str, Any]] = {}
    if exposed:
        msg = await command(
            {"type": "config/entity_registry/get_entries", "entity_ids": sorted(exposed)}
        )
        entries = {k: v for k, v in msg["result"].items() if v}

    device_areas: Dict[str, str] = {}
    if any(e.get("device_id") and not e.get("area_id") for e in entries.values()):
        msg = await command({"type": "config/device_registry/list"})
        device_areas = {
            d["id"]: d["area_id"] for d in msg["result"] if d.get("id") and d.get("area_id")
        }

    priority: List[str] = []
    other: List[str] = []
    used_areas: Set[Any] = set()
    for eid in sorted(exposed):
        e = entries.get(eid) or {}
        if e.get("disabled_by") is not None:
            continue
        area = e.get("area_id") or device_areas.get(e.get("device_id") or "")
        if area:
            used_areas.add(area)
        name = friendly.get(eid) or e.get("name") or e.get("original_name") or ""
        # Name und Aliase bleiben zusammen, damit beim Kürzen ganze Entitäten fallen.
        names = ([name] if name else []) + list(e.get("aliases") or [])
        (priority if eid.split(".", 1)[0] in PRIORITY_DOMAINS else other).extend(names)

    areas = list((await command({"type": "config/area_registry/list"}))["result"])
    floors = list((await command({"type": "config/floor_registry/list"}))["result"])
    used_floors = {
        a.get("floor_id") for a in areas if a.get("floor_id") and a.get("area_id") in used_areas
    }
    return [
        places(areas, "area_id", used_areas, True) + places(floors, "floor_id", used_floors, True),
        priority,
        places(areas, "area_id", used_areas, False) + places(floors, "floor_id", used_floors, False),
        other,
    ]


async def fetch_names(base_url: str, token: str, timeout: float = 15.0) -> List[List[str]]:
    ws_url = base_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    ws_url += "/api/websocket"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        async with session.ws_connect(ws_url, max_msg_size=0) as ws:
            msg = await ws.receive_json()
            if msg.get("type") != "auth_required":
                raise RuntimeError(f"auth_required erwartet, bekam {msg}")
            await ws.send_json({"type": "auth", "access_token": token})
            msg = await ws.receive_json()
            if msg.get("type") != "auth_ok":
                raise RuntimeError(f"Authentifizierung fehlgeschlagen: {msg}")

            counter = 0

            async def command(payload: Dict[str, Any]) -> Dict[str, Any]:
                nonlocal counter
                counter += 1
                await ws.send_json({"id": counter, **payload})
                reply = await ws.receive_json()
                if not reply.get("success"):
                    code = (reply.get("error") or {}).get("code")
                    hint = " (Token muss einem Administrator gehören)" if code == "unauthorized" else ""
                    raise RuntimeError(f"{payload['type']} fehlgeschlagen: {reply}{hint}")
                return reply

            return await load_tiers(command)


def read_lines(path: str) -> List[str]:
    try:
        with open(path, encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
    except FileNotFoundError:
        return []


def write_lines(path: str, lines: List[str]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.replace(tmp, path)


def combine(manual: List[str], auto: List[str], limit: int) -> List[str]:
    return clean(list(manual) + list(auto))[:limit]


def read_token() -> str:
    """Token aus Docker Secret (HASS_TOKEN_FILE) lesen; HASS_TOKEN (Umgebungsvariable) nur als Fallback."""
    path = os.environ.get("HASS_TOKEN_FILE", "").strip()
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        except OSError as exc:
            print(f"hotword-sync: WARNUNG Token-Datei {path} nicht lesbar ({exc})", file=sys.stderr)
    return os.environ.get("HASS_TOKEN", "").strip()


def main() -> int:
    url = os.environ.get("HASS_URL", "").strip()
    token = read_token()
    manual_file = os.environ.get("MANUAL_FILE", "/config/hotwords.txt")
    out_file = os.environ.get("OUT_FILE", "/config/hotwords.generated.txt")
    cache_file = os.environ.get("CACHE_FILE", "/config/.hotwords.auto.cache")
    limit = int(os.environ.get("HOTWORDS_MAX", "100"))

    manual = read_lines(manual_file)
    auto: List[str] = []

    if url and token:
        try:
            tiers = asyncio.run(fetch_names(url, token))
            auto = clean(n for tier in tiers for n in tier)
            write_lines(cache_file, auto)
            print(f"hotword-sync: {len(auto)} Namen aus Home Assistant geladen")
        except Exception as exc:  # Stack soll immer starten
            auto = read_lines(cache_file)
            print(f"hotword-sync: WARNUNG Abruf fehlgeschlagen ({exc}); "
                  f"nutze {len(auto)} Namen aus dem Cache", file=sys.stderr)
    else:
        print("hotword-sync: HASS_URL oder Token (Secret hass_token) nicht gesetzt, nutze nur manuelle Hotwords")

    final = combine(manual, auto, limit)
    write_lines(out_file, final)
    print(f"hotword-sync: {len(final)} Hotwords in {out_file} (Limit {limit}, manuell {len(manual)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
