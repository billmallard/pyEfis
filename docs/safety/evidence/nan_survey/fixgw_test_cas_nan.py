"""Survey probe for fix-gateway, not for merge (copy to tests/plugins/cas/): a NaN NAVSRC and the CAS evaluation cycle."""
import fixgw.database as fixdatabase
from tests.plugins.cas.test_cas import make, step, past_test, fresh, nav_valid


def test_a_nan_nav_source_does_not_stop_the_cas_cycle(database):
    p = make(database)
    fresh(database, "HEAD", 90.0)
    nav_valid(database)
    past_test(p, database)
    fixdatabase.plugin_write("NAVSRC", "nan")   # netfix @w, or a state_persist restore
    print("NAVSRC:", database.read("NAVSRC"))
    try:
        step(p)
    except Exception as e:                       # _loop catches this and skips _publish
        raise AssertionError("CAS cycle raised on a NaN NAVSRC: %r" % e)
