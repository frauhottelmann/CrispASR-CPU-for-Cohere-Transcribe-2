import asyncio, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import sync

STATES = [
    {"entity_id": "light.stehlampe", "attributes": {"friendly_name": "Stehlampe"}},
    {"entity_id": "sensor.temp", "attributes": {"friendly_name": "Temperatur Büro"}},
    {"entity_id": "light.versteckt", "attributes": {"friendly_name": "Versteckt"}},
    {"entity_id": "light.aus", "attributes": {"friendly_name": "Aus"}},
]
REPLIES = {
    "homeassistant/expose_entity/list": {"result": {"exposed_entities": {
        "light.stehlampe": {"conversation": True}, "sensor.temp": {"conversation": True},
        "light.aus": {"conversation": True}, "light.versteckt": {"conversation": False}}}},
    "get_states": {"result": STATES},
    "config/entity_registry/get_entries": {"result": {
        "light.stehlampe": {"aliases": ["Leselicht"], "device_id": "d1"},
        "sensor.temp": {"area_id": "buero"},
        "light.aus": {"disabled_by": "user"}}},
    "config/device_registry/list": {"result": [{"id": "d1", "area_id": "wz"}]},
    "config/area_registry/list": {"result": [
        {"area_id": "wz", "name": "Wohnzimmer", "floor_id": "eg", "aliases": []},
        {"area_id": "buero", "name": "Büro", "floor_id": "og", "aliases": []},
        {"area_id": "keller", "name": "Keller", "floor_id": None, "aliases": []}]},
    "config/floor_registry/list": {"result": [
        {"floor_id": "eg", "name": "Erdgeschoss"}, {"floor_id": "og", "name": "Obergeschoss"},
        {"floor_id": "leer", "name": "Dachboden"}]},
}

async def cmd(p):
    return REPLIES[p["type"]]

tiers = asyncio.run(sync.load_tiers(cmd))
assert tiers[0] == ["Wohnzimmer", "Büro", "Erdgeschoss", "Obergeschoss"], tiers[0]
assert tiers[1] == ["Stehlampe", "Leselicht"], tiers[1]       # Name + Alias zusammen, deaktivierte/nicht freigegebene fehlen
assert tiers[2] == ["Keller", "Dachboden"], tiers[2]
assert tiers[3] == ["Temperatur Büro"], tiers[3]
names = sync.clean(n for t in tiers for n in t)
assert sync.combine(["Rollladen", "stehlampe"], names, 4) == ["Rollladen", "stehlampe", "Wohnzimmer", "Büro"]
assert sync.clean(["A, B", "a b"]) == ["A B"]

d = tempfile.mkdtemp()
env = dict(MANUAL_FILE=f"{d}/m", OUT_FILE=f"{d}/o", CACHE_FILE=f"{d}/c", HASS_URL="http://127.0.0.1:1", HASS_TOKEN="x")
open(f"{d}/m", "w").write("# Kommentar\nRollladen\n")
open(f"{d}/c", "w").write("Cache Name\n")
os.environ.update(env)
assert sync.main() == 0                                      # HA nicht erreichbar -> Cache, kein Fehler
assert sync.read_lines(f"{d}/o") == ["Rollladen", "Cache Name"]
tf = f"{d}/tok"
open(tf, "w").write("  geheim\n")
os.environ.pop("HASS_TOKEN", None)
os.environ["HASS_TOKEN_FILE"] = tf
assert sync.read_token() == "geheim"                         # Secret-Datei, Whitespace entfernt
os.environ["HASS_TOKEN_FILE"] = f"{d}/fehlt"
os.environ["HASS_TOKEN"] = "fallback"
assert sync.read_token() == "fallback"                       # Datei fehlt -> Env-Fallback
open(tf, "w").write("")
os.environ["HASS_TOKEN_FILE"] = tf; os.environ.pop("HASS_TOKEN")
assert sync.read_token() == ""                               # leeres Secret = Sync aus
print("ok")
