"""BRF11 (pyEfis#792): the moving map draws the provider airport packs the
SVS draws.

The SVS merged the NASR pack with the packs under ``airport_provider_dir``
(for example Canada); the map's airports and caution-terrain layers read
``nasr_db_path`` alone, so a Canadian field drew in the SVS and not on the
map. Both now open their airports through ``open_airport_packs``.
"""
import sqlite3

from pyefis.instruments.ai.airport_db import make_airport_db
from pyefis.instruments.ai.svs import SVSRenderer
from pyefis.instruments.map.layers.airports import AirportsLayer
from pyefis.instruments.map.layers.terrain import TerrainLayer
from pyefis.screens import screenbuilder_factory
from tests.instruments.test_map_airports_true_size import SCHEMA

LAT0, LON0 = 49.0, -123.0
_DEG_PER_FT = 1.0 / (6076.12 * 60.0)


class _MapOwner:
    perf = None
    terrain_mode = "relief"

    def __init__(self, **opts):
        for k, v in opts.items():
            setattr(self, k, v)

    def update(self):
        pass


def _pack(path, airports):
    """*airports*: (icao, lat, lon) -- one 5000 ft asphalt runway each."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    half = 2500 * _DEG_PER_FT
    for i, (icao, lat, lon) in enumerate(airports):
        site = "%s-%d" % (icao, i)
        con.execute("INSERT INTO airports VALUES (?,?,?,?,?,?,?,?,?)",
                    (site, icao, icao, lat, lon, 100, 0, "", ""))
        con.execute("INSERT INTO runways VALUES (?,?,?,?,?,?)",
                    (site, "18/36", 5000, 100, "ASPH", "MED"))
        for end_id, elat in (("36", lat - half), ("18", lat + half)):
            con.execute(
                "INSERT INTO runway_ends VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (site, "18/36", end_id, 0, elat, lon, 100, None, None, 0,
                 None, "", "", "", "", "", None, None))
    con.commit()
    con.close()
    return path


def _packs(tmp_path):
    """A US NASR pack south of the border and a Canada provider pack
    north of it, laid out as the makerplane-data updater installs them."""
    nasr = _pack(tmp_path / "navdata" / "current" / "airports.sqlite",
                 [("KBLI", LAT0 - 0.2, LON0)])
    providers = tmp_path / "airports"
    _pack(providers / "airports-ca" / "current" / "airports.sqlite",
          [("CYXX", LAT0 + 0.2, LON0)])
    return str(nasr), str(providers)


def _map_icaos(lay, range_nm=40.0):
    return {a["wp"].id for a in lay._collect((None, LAT0, LON0, range_nm))}


def test_the_map_draws_a_provider_pack_airport(tmp_path):
    nasr, providers = _packs(tmp_path)
    lay = AirportsLayer()
    lay.configure(_MapOwner(nasr_db_path=nasr,
                            airport_provider_dir=providers))
    assert _map_icaos(lay) == {"KBLI", "CYXX"}


def test_the_map_draws_the_airports_the_svs_draws(tmp_path):
    nasr, providers = _packs(tmp_path)
    svs_db = make_airport_db({"nasr_db_path": nasr,
                              "airport_provider_dir": providers})
    svs = {a.icao for a in svs_db.airports_in_range(LAT0, LON0, 88.0)}
    lay = AirportsLayer()
    lay.configure(_MapOwner(nasr_db_path=nasr,
                            airport_provider_dir=providers))
    assert svs == {"KBLI", "CYXX"}
    assert _map_icaos(lay) == svs


def test_a_provider_pack_alone_draws_on_the_map(tmp_path):
    _, providers = _packs(tmp_path)
    lay = AirportsLayer()
    lay.configure(_MapOwner(nasr_db_path="", airport_provider_dir=providers))
    assert _map_icaos(lay) == {"CYXX"}


def test_no_airport_paths_leaves_the_layer_without_a_db(tmp_path):
    lay = AirportsLayer()
    lay.configure(_MapOwner(nasr_db_path="", airport_provider_dir=""))
    assert lay._db_all is None


def test_caution_terrain_gates_on_provider_airports_too(tmp_path):
    nasr, providers = _packs(tmp_path)
    ter = TerrainLayer()
    ter.configure(_MapOwner(nasr_db_path=nasr, airport_provider_dir=providers,
                            terrain_mode="caution"))
    near_cyxx = {a.icao for a in
                 ter._apt_db.airports_in_range(LAT0 + 0.2, LON0, 2.0)}
    assert near_cyxx == {"CYXX"}


def test_svs_and_map_share_each_provider_packs_connection(tmp_path):
    nasr, providers = _packs(tmp_path)
    svs = SVSRenderer({"enabled": True, "nasr_db_path": nasr,
                       "airport_provider_dir": providers})
    lay = AirportsLayer()
    lay.configure(_MapOwner(nasr_db_path=nasr,
                            airport_provider_dir=providers))
    svs_cons = {id(d._con) for d in svs.airport_db._dbs}
    map_cons = {id(d._con) for d in lay._db_all._dbs}
    assert len(svs_cons) == 2 and svs_cons == map_cons


# --- one option name per pack ----------------------------------------------

def _props(widget_type):
    return {p.name for p in
            screenbuilder_factory.REGISTRY[widget_type].properties}


def test_the_svs_airport_paths_have_editor_props():
    assert {"svs_nasr_db_path", "svs_airport_provider_dir"} <= _props(
        "virtual_vfr")


def test_every_pack_the_svs_and_map_share_has_one_option_name():
    """A pack the SVS and the moving map both read is named the same way by
    both: the SVS option is the map option with ``svs_`` in front."""
    svs = {n[len("svs_"):] for n in _props("virtual_vfr")
           if n.startswith("svs_") and n.endswith(("_path", "_dir"))}
    # The obstacle pack draws only in the SVS.
    shared = svs - {"dof_db_path"}
    assert {"tile_path", "nasr_db_path", "airport_provider_dir",
            "water_db_path", "highway_db_path"} <= shared
    assert shared <= _props("moving_map")
