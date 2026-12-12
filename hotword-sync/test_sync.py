import asyncio, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import sync

STATES = [
    {"entity_id": "light.floor_lamp", "attributes": {"friendly_name": "Floor Lamp"}},
    {"entity_id": "sensor.temp", "attributes": {"friendly_name": "Office Temperature"}},
    {"entity_id": "light.hidden", "attributes": {"friendly_name": "Hidden"}},
    {"entity_id": "light.aus", "attributes": {"friendly_name": "Off"}},
]
REPLIES = {
    "homeassistant/expose_entity/list": {"result": {"exposed_entities": {
        "light.floor_lamp": {"conversation": True}, "sensor.temp": {"conversation": True},
        "light.aus": {"conversation": True}, "light.hidden": {"conversation": False}}}},
    "get_states": {"result": STATES},
    "config/entity_registry/get_entries": {"result": {
        "light.floor_lamp": {"aliases": ["Reading Light"], "device_id": "d1"},
        "sensor.temp": {"area_id": "buero"},
        "light.aus": {"disabled_by": "user"}}},
    "config/device_registry/list": {"result": [{"id": "d1", "area_id": "wz"}]},
    "config/area_registry/list": {"result": [
        {"area_id": "wz", "name": "Living Room", "floor_id": "eg", "aliases": []},
        {"area_id": "buero", "name": "Office", "floor_id": "og", "aliases": []},
        {"area_id": "keller", "name": "Basement", "floor_id": None, "aliases": []}]},
    "config/floor_registry/list": {"result": [
        {"floor_id": "eg", "name": "Ground Floor"}, {"floor_id": "og", "name": "First Floor"},
        {"floor_id": "leer", "name": "Attic"}]},
}

async def cmd(p):
    return REPLIES[p["type"]]

tiers = asyncio.run(sync.load_tiers(cmd))
assert tiers[0] == ["Living Room", "Office", "Ground Floor", "First Floor"], tiers[0]
assert tiers[1] == ["Floor Lamp", "Reading Light"], tiers[1]       # name + alias together; disabled / non-exposed entities are missing
assert tiers[2] == ["Basement", "Attic"], tiers[2]
assert tiers[3] == ["Office Temperature"], tiers[3]
names = sync.clean(n for t in tiers for n in t)
assert sync.combine(["Blinds", "floor lamp"], names, 4) == ["Blinds", "floor lamp", "Living Room", "Office"]
assert sync.clean(["A, B", "a b"]) == ["A B"]

d = tempfile.mkdtemp()
env = dict(MANUAL_FILE=f"{d}/m", OUT_FILE=f"{d}/o", CACHE_FILE=f"{d}/c", HASS_URL="http://127.0.0.1:1", HASS_TOKEN="x")
open(f"{d}/m", "w").write("# comment\nBlinds\n")
open(f"{d}/c", "w").write("Cache Name\n")
os.environ.update(env)
assert sync.main() == 0                                      # HA unreachable -> cache, no error
assert sync.read_lines(f"{d}/o") == ["Blinds", "Cache Name"]
tf = f"{d}/tok"
open(tf, "w").write("  secret\n")
os.environ.pop("HASS_TOKEN", None)
os.environ["HASS_TOKEN_FILE"] = tf
assert sync.read_token() == "secret"                         # secret file, whitespace stripped
os.environ["HASS_TOKEN_FILE"] = f"{d}/missing"
os.environ["HASS_TOKEN"] = "fallback"
assert sync.read_token() == "fallback"                       # file missing -> env fallback
open(tf, "w").write("")
os.environ["HASS_TOKEN_FILE"] = tf; os.environ.pop("HASS_TOKEN")
assert sync.read_token() == ""                               # empty secret = sync off
print("ok")
