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

"""Runtime control bindings -- derive a widget setting from a FIX key's value.

The read side of the control-bindings layer (makerplane-data
docs/control_bindings.md). A control (button / knob) writes a FIX key; a widget
mixes in :class:`LiveBindingMixin` and lists its :class:`LiveBind` descriptors, so
each ``<prop>_key`` option, when set, subscribes to that key and drives the
setting -- converting the key value per the binding's semantics.

Shared here (not re-implemented per widget) so the ~43 widgets that will gain
bindable settings do not each re-do the subscribe / convert / repaint / startup
dance. The startup-ordering policy lives in one place too (see ``_seed``).
"""

import contextlib
import logging
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

import pyavtools.fix as fix

logger = logging.getLogger(__name__)


@dataclass
class LiveBind:
    """One runtime binding on a widget.

    ``attr``        the widget attribute the setting lives on (e.g. ``range_nm``).
    ``semantics``   bool | index_ladder | enum | scalar (see instrument_spec).
    ``key_option``  the option that names the FIX key (e.g. ``range_key``).
    ``ladder_option`` (index_ladder) the comma-list option the index steps through.
    ``enum``        (enum) the ordered options the index selects.
    ``apply``       optional ``fn(widget, value)`` that applies the converted value
                    instead of ``setattr`` -- used when a setter has side effects
                    (e.g. a map layer toggle rebuilds the live layer object).
    ``key_suffix``  appended to the key the option names, so one option binds a
                    family of keys (the map's ``layer_keys: MAP`` + ``ROADS``).
    ``initial``     the key's database initial, when the binding knows it. A key
                    holding anything else at bind time was written before the
                    widget bound (restored by the persister, or set by another
                    head) and wins over the config default (see ``_seed``).
    """

    attr: str
    semantics: str
    key_option: str
    ladder_option: str = ""
    enum: Sequence = field(default_factory=tuple)
    apply: Optional[Callable] = None
    key_suffix: str = ""
    initial: object = None


class LiveBindingMixin:
    """Mix into a QWidget to give its settings live FIX-key bindings.

    Call :meth:`init_live_bindings` once, AFTER the screenbuilder has applied the
    widget's options (e.g. from the first ``paintEvent``, alongside other lazy
    setup), passing the widget's :class:`LiveBind` list.
    """

    def init_live_bindings(self, binds, node_id=0):
        if getattr(self, "_live_binds_ready", False):
            return
        self._live_binds_ready = True
        self._live_binds = []
        for b in binds:
            key = getattr(self, b.key_option, None)
            if not key:
                continue                       # unbound -> stays a static option
            key = (str(key) + b.key_suffix).replace("{id}", str(node_id))
            try:
                item = fix.db.get_item(key)
            except Exception:                  # noqa: BLE001 -- construct-never-raises
                logger.warning("live binding: FIX key %r unavailable", key)
                continue
            # Seed the key from the config default BEFORE connecting our slot, so
            # seeding does not fire our OWN applier. That matters for a setter
            # binding (a map layer): applying mid-init would call set_layer and,
            # on the device, re-enter the terrain system and abort. Seeding first
            # still puts the value on the bus for other listeners; the widget is
            # already at its config default, so there is nothing to re-apply.
            self._seed(b, item)
            slot = self._live_slot(b, item)
            for typ in (float, int, bool):
                try:
                    item.valueChanged[typ].connect(slot)
                except Exception:              # overload may not exist; harmless
                    pass
            self._live_binds.append((b, item, slot))

    def _live_bind_and_item(self, attr):
        """The (LiveBind, FIX item) pair bound to widget attribute *attr*, or
        (None, None) if that attribute is unbound or bindings have not been
        initialised yet. Lets a setting's own setter write BACK to its bound
        key (e.g. the map's range_nm publishing its range in NM to
        range_key after a pinch/wheel/zoom-rail change, MAPNM1) without
        re-deriving the binding per caller (#202)."""
        for b, item, _slot in getattr(self, "_live_binds", []):
            if b.attr == attr:
                return b, item
        return None, None

    # --- internals ---------------------------------------------------------
    def _live_slot(self, b, item):
        def slot(*_ignored):
            self._apply_bind(b, item.value)
        return slot

    def _apply_bind(self, b, raw):
        if b.attr in getattr(self, "_live_writeback_suspended", ()):
            # This valueChanged is an echo of our own _live_writeback() call
            # below, publishing state we already applied -- not an inbound
            # command. Re-entering here would clobber a continuous setting
            # (e.g. the map's range_nm mid-pinch, AER-1216) with the bound
            # key's coarser (ladder/enum) resolution on every step where the
            # nearest index flips.
            return
        value = self._convert(b, raw)
        if value is None:
            return
        # CRITICAL: FIX valueChanged callbacks arrive on a NON-GUI thread. Touch
        # only plain Python attributes here -- do NOT call Qt (update(), a layer
        # toggle, ...) directly, or Qt aborts (SIGABRT) on the cross-thread
        # access. The widget repaints from its own GUI-thread loop; the map's
        # frame timer already polls the bound attrs (range_nm/orientation) and
        # repaints on change, exactly like its LAT/LONG handlers. A setter
        # `apply` must itself be GUI-thread-safe (none are wired yet).
        if b.apply is not None:
            b.apply(self, value)
        else:
            setattr(self, b.attr, value)

    def _bind_options(self, b):
        if b.semantics == "enum":
            return list(b.enum)
        raw = getattr(self, b.ladder_option, "") or ""     # index_ladder
        out = []
        for tok in str(raw).split(","):
            tok = tok.strip()
            if not tok:
                continue
            try:
                out.append(float(tok))
            except ValueError:
                pass
        return out

    def _convert(self, b, raw):
        """FIX key value -> the setting's value, per semantics. None = ignore."""
        try:
            if b.semantics == "bool":
                return bool(raw)
            if b.semantics == "scalar":
                return float(raw)
            options = self._bind_options(b)     # index_ladder | enum
            if not options:
                return None
            idx = int(round(float(raw)))
            idx = max(0, min(len(options) - 1, idx))
            return options[idx]
        except (TypeError, ValueError):
            return None

    def _current_index(self, b):
        """The key value that represents the widget's CURRENT setting -- used to
        seed the key from the config default at startup."""
        cur = getattr(self, b.attr, None)
        if b.semantics == "bool":
            # A bool, not 1/0: a pyavtools bool item raises on an int.
            return bool(cur)
        if b.semantics == "scalar":
            try:
                return float(cur)
            except (TypeError, ValueError):
                return None
        options = self._bind_options(b)
        if not options:
            return None
        if b.semantics == "enum":
            try:
                return options.index(cur)
            except ValueError:
                return 0
        try:                                    # index_ladder: nearest step
            return min(range(len(options)),
                       key=lambda i: abs(options[i] - float(cur)))
        except (TypeError, ValueError):
            return 0

    def _live_writeback(self, attr, item, idx):
        """Publish *idx* to the FIX key bound to *attr* (e.g. the map's
        range_nm publishing its range in NM to range_key after a pinch/
        wheel/zoom-rail change, #202) without re-entering *attr*'s own
        setter via the resulting valueChanged (AER-1216): this write is an
        outbound publish of state the setter already applied, not an
        inbound command that should be applied again."""
        with self._live_writeback_echo(attr):
            item.value = idx
            item.output_value()

    @contextlib.contextmanager
    def _live_writeback_echo(self, attr):
        """The guard _live_writeback() puts round its write, for a caller
        that writes the item itself: the valueChanged of the write does not
        re-enter *attr*'s setter, and a failed write is dropped.  A caller
        whose key the writer scan cannot name (a key built at run time)
        writes inside it, so its `# writes:` comment sits on the write."""
        suspended = getattr(self, "_live_writeback_suspended", None)
        if suspended is None:
            suspended = set()
            self._live_writeback_suspended = suspended
        suspended.add(attr)
        try:
            yield
        except Exception:                       # noqa: BLE001
            pass
        finally:
            suspended.discard(attr)

    def _seed(self, b, item):
        """Startup policy (control_bindings.md section 11 decision 3): the config
        default seeds the key when the key has no persisted value; otherwise the
        key wins and the widget adopts it.

        A binding that declares its key's ``initial`` can tell the two apart: a
        key still at its initial has not been written, so the config default
        seeds it, so annunciators and other readers see the right state at
        once. A key holding anything else was written before this widget bound
        (the persister restores 2 s after the gateway starts, which may be
        before or after the first paint; another head may have set it), and the
        widget adopts it instead (register 7.8 DL1). Known wrong case: a
        persisted value equal to the initial, on a screen whose default
        differs, is overwritten by the screen default. A binding with no
        ``initial`` keeps the Phase 1 rule: the config default always seeds."""
        if b.initial is not None:
            try:
                raw = item.value
            except Exception:                   # noqa: BLE001
                raw = None
            if raw is not None and self._convert(b, raw) != self._convert(
                    b, b.initial):
                self._apply_bind(b, raw)
                return
        idx = self._current_index(b)
        if idx is None:
            return
        try:
            item.value = idx
            item.output_value()
        except Exception:                       # noqa: BLE001
            logger.debug("live binding: could not seed %s", b.key_option)
