#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""Per-cylinder bar groups sized to the configured cylinder count (CYL2,
billmallard/pyEfis#635).

A group in a ganged instrument may carry a ``cylinders:`` block instead of a
hand-written ``instruments:`` list::

    groups:
      - name: CHT
        cylinders:
          dbkey: CHT1{c}
          preferences: [BAR15, BAR16, BAR17, BAR18]
          template: BAR15
          disabled: CYLINDER_{c}
          cap: 6
          summary: {dbkey: CHTMAX1, name: MAX}

The count is the number of keys ``CHT11``, ``CHT12``, ... the FIX database
defines, which fix-gateway sizes from its ``c`` variable. pyEfis keeps no
second copy of the count.

- Cylinder ``n`` uses the ``n``-th ``preferences`` block when there is one,
  exactly as the old ``4_CHT.yaml`` did. Past the list it uses ``template``
  with its own key and name.
- ``disabled`` applies only where the named preference exists, so the
  ``CYLINDER_1``-``CYLINDER_4`` switches keep working.
- Up to ``cap`` cylinders, one bar each. Past it (Bill's ruling, 2026-11-24,
  AER-6409): ``cap`` slots show the hottest cylinders, in cylinder order,
  and one more slot shows the ``summary`` key (CHTMAX1, EGTSPAN1). Every
  cylinder still has its own gauge, so normalize and peak state stay with
  the cylinder when it leaves a slot and comes back.
"""

import copy
import logging

from pyefis.common import non_finite

logger = logging.getLogger(__name__)

# The configurator offers 1 to 28 cylinders per engine.
MAX_CYLINDERS = 28
DEFAULT_CAP = 6
# A cylinder outside the slots displaces a shown one only when it is hotter
# by more than this many key units (degC), so two cylinders within probe
# noise of each other do not trade a slot on every update.
DEFAULT_HYSTERESIS = 5.0


def configured_cylinders(db, key_template, limit=MAX_CYLINDERS):
    """How many consecutive keys ``key_template.format(c=1..)`` the FIX
    database defines. 0 when the first is missing. Never raises."""
    count = 0
    for c in range(1, limit + 1):
        try:
            db.get_item(key_template.format(c=c))
        except KeyError:
            break
        except Exception:
            logger.warning("cylinder count: probing %s failed",
                           key_template.format(c=c), exc_info=True)
            break
        count = c
    return count


def _cylinder_entry(spec, c, preferences):
    pref_list = spec.get("preferences") or []
    if isinstance(pref_list, str):
        pref_list = [pref_list]
    entry = {"options": {}}
    if c <= len(pref_list):
        entry["preferences"] = pref_list[c - 1]
    else:
        # The template's block wins over options in apply_preferences, so the
        # cylinder's own key and name ride in ``cylinder``, merged after it.
        if spec.get("template"):
            entry["preferences"] = spec["template"]
        entry["cylinder"] = {
            "dbkey": spec["dbkey"].format(c=c),
            "name": str(spec.get("name", "{c}")).format(c=c),
        }
    disabled = spec.get("disabled")
    if disabled:
        flag = disabled.format(c=c)
        if flag in (preferences.get("enabled") or {}):
            entry["options"]["disabled"] = flag
    return entry


def expand_group(group, count, preferences):
    """Replace a group's ``cylinders:`` block with its generated
    ``instruments:`` list, in place. Returns the group.

    With ``count`` 0 (the database defines none of the keys) it builds one
    bar per ``preferences`` block, as the hand-written include did. Past
    ``cap`` the group also gets ``slots`` (``cap`` + 1 with a summary) and
    ``hottest`` (the number of cylinder bars) for the layout and the
    selector."""
    spec = group.get("cylinders")
    if not isinstance(spec, dict):
        return group
    if count <= 0:
        pref_list = spec.get("preferences") or []
        count = max(1, 1 if isinstance(pref_list, str) else len(pref_list))
    cap = int(spec.get("cap", DEFAULT_CAP))
    group["instruments"] = [
        _cylinder_entry(spec, c, preferences) for c in range(1, count + 1)]
    if count > cap:
        summary = spec.get("summary")
        group["hottest"] = count
        group["slots"] = cap + (1 if summary else 0)
        group["cap"] = cap
        group["hysteresis"] = float(
            spec.get("hysteresis", DEFAULT_HYSTERESIS))
        if summary:
            entry = {"options": {}}
            if spec.get("template"):
                entry["preferences"] = spec["template"]
            entry["cylinder"] = copy.deepcopy(summary)
            group["instruments"].append(entry)
    del group["cylinders"]
    return group


def expand_ganged(config, count_for, preferences):
    """Expand every ``cylinders:`` group of one ganged instrument config.
    ``count_for(dbkey_template)`` returns the configured count."""
    for group in config.get("groups", []):
        spec = group.get("cylinders")
        if isinstance(spec, dict):
            expand_group(group, count_for(spec["dbkey"]), preferences)
    return config


class HottestCylinders:
    """Shows the ``cap`` hottest of a group's cylinder bars in its slots, in
    cylinder order, and the summary bar in the last slot.

    A cylinder whose key is failed, bad or old ranks above every good one,
    so a lost probe is shown as lost instead of sliding out of view."""

    def __init__(self, gauges, summary=None, cap=DEFAULT_CAP,
                 hysteresis=DEFAULT_HYSTERESIS, db=None):
        if db is None:
            import pyavtools.fix as fix
            db = fix.db
        self.db = db
        self.gauges = list(gauges)
        self.summary = summary
        self.cap = cap
        self.hysteresis = hysteresis
        self.slots = []
        self.shown = []
        self.shown = self._initial()
        # One shared subscription per cylinder key: value and quality.
        from pyefis.instruments.helpers.bugs import BugBinding
        self.bindings = []
        for gauge in self.gauges:
            binding = BugBinding(gauge.dbkey, warn=False)
            binding.changed.connect(self.update)
            self.bindings.append(binding)

    def _item(self, gauge):
        try:
            return self.db.get_item(gauge.dbkey)
        except Exception:
            return None

    def _score(self, index):
        """(anomalous, value): failed, bad or old first, then hottest."""
        item = self._item(self.gauges[index])
        if item is None or getattr(self.gauges[index], "unbound", False):
            return (1, 0.0)
        # NaN or inf is a failed value (NANDISP1): shown, scored as 0.
        nonfinite = non_finite(item.value)
        flagged = bool(item.fail or item.bad or item.old or nonfinite)
        return (1 if flagged else 0,
                0.0 if nonfinite else float(item.value or 0.0))

    def _initial(self):
        order = sorted(range(len(self.gauges)),
                       key=lambda i: self._score(i), reverse=True)
        return sorted(order[:self.cap])

    def select(self):
        """The slot set after one update, applying the hysteresis."""
        shown = list(self.shown)
        while True:
            outside = [i for i in range(len(self.gauges)) if i not in shown]
            if not outside or not shown:
                break
            best = max(outside, key=self._score)
            worst = min(shown, key=self._score)
            b, w = self._score(best), self._score(worst)
            if b[0] > w[0] or (b[0] == w[0]
                                and b[1] > w[1] + self.hysteresis):
                shown[shown.index(worst)] = best
            else:
                break
        return sorted(shown)

    def update(self, *args):
        shown = self.select()
        if shown != self.shown:
            self.shown = shown
            self.place()

    def set_slots(self, slots):
        """Slot geometries (x, y, width, height), left to right."""
        self.slots = list(slots)
        self.place()

    def place(self):
        if not self.slots:
            return
        for index, gauge in enumerate(self.gauges):
            if index in self.shown:
                x, y, w, h = self.slots[self.shown.index(index)]
                gauge.move(x, y)
                gauge.resize(w, h)
                gauge.setVisible(True)
            else:
                gauge.setVisible(False)
        if self.summary is not None and len(self.slots) > len(self.shown):
            x, y, w, h = self.slots[len(self.shown)]
            self.summary.move(x, y)
            self.summary.resize(w, h)
            self.summary.setVisible(True)
