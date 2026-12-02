"""Described instruments: ``user.*`` types drawn from a description file (INS9).

``evaluate`` (Qt-free) turns a description, options and bus state into a
display list; ``paint`` draws it with QPainter; ``loader`` registers the
config directory's files; ``widget`` holds the instrument and the
``INVALID INSTRUMENT`` placeholder. docs/instrument_description_spec.md.

This package imports nothing at module level, so ``evaluate`` stays Qt-free.
"""
