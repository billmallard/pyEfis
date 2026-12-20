"""Survey probe for fix-gateway, not for merge (copy to tests/plugins/annunciate/): what annunciate does with a NaN, flags clean."""
import math

from tests.plugins.annunciate.test_annunciate_fuel_tanks import plugin  # noqa: F401
import fixgw.database as fixdatabase


def test_a_nan_clears_a_raised_low_alarm_with_clean_flags(plugin):  # noqa: F811
    db, _pl = plugin
    db.write("FUELQ3", 0.5)
    assert db.get_raw_item("FUELQ3").annunciate is True
    fixdatabase.plugin_write("FUELQ3", "nan")    # the netfix @w path
    v = db.read("FUELQ3")
    print("after nan:", v)
    assert math.isnan(v[0])
    assert v[3] is False and v[4] is False      # bad, fail clean
    assert db.get_raw_item("FUELQ3").annunciate is True, "the low alarm was cleared by a NaN"


def test_a_nan_raises_no_low_alarm(plugin):  # noqa: F811
    db, _pl = plugin
    db.write("FUELQ3", 10.0)
    db.write("FUELQ3", "nan")
    assert db.get_raw_item("FUELQ3").annunciate is True, "a NaN tank raised no alarm"
