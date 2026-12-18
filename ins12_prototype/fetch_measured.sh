#!/bin/sh
# Fetch the three CC BY-SA faces that were measured, not shipped (AER-8331).
# Under the art-provenance rule in docs/instrument_art_spec.md their files
# never enter the repo: they land in measured/ (gitignored) for the converter
# and timing scripts, and only numbers from them go into the spec.
set -e
cd "$(dirname "$0")"; mkdir -p measured
while read -r name sum; do
  curl -sfL -A 'pyEfis-INS12-evidence/1.0' -o "measured/$name" \
    "https://commons.wikimedia.org/wiki/Special:FilePath/$name"
  echo "$sum  measured/$name" | sha256sum -c -
done <<LIST
Airspeed_indicator.svg 4f08f28e624223e9fc366dc6b633f6f90887716a9c419c02f7e1424c140a63a1
Airspeed_Indicator_mk.svg d3f9978f8ec54932c98e52dba731f011a142f2b1c8b0288ac8cb18cd650cfa67
Altimeter_marekcel.svg 46a9e20d0198a06a869ee4dbc14f7ae7c6b2672da33900cd35fed7a376b53591
LIST
