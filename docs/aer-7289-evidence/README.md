# WXNET2 evidence: the weather screens name their source

## `beelink/`: the glass

X11 grabs (`ffmpeg -f x11grab`) of the Beelink kiosk (`pyefis@10.110.10.241`, 1920x1080), with
everything live:

- pyEfis on this branch, staged with `bench-deploy.sh --ref aer-7289/wxnet2-source-label
  --owner AVIONICS --issue AER-7289`.
- The bench's own fix-gateway on `dev` at `5d8d180`, which contains WXNET1 (`887bde0`,
  fix-gateway #388). Its `WX_ONLINE` was turned on for the run.
- The map tab of the live `screens/managed.yaml` given `layer_nexrad`, `nexrad_control` and
  `layer_flight_category` for the run. A `WX` tab (`weather_page`, typed station KSBA) was
  added for the page frames.

Before the grabs the gateway answered `@xweather;KSBA`, `@xstations` and `@xnexrad` with
`"source":"internet"`, `fisb` null and `internet.fetching` true.

| File | Shows | pyEfis |
|---|---|---|
| `map_internet_1920x1080.png`, `map_internet_panel.png` | The map: `METAR (NET)` on the category key, `RADAR (NET) 041555Z` and the caveat on the radar legend. The demo source's position is old (`NO POS`) | `3057edc4` |
| `wx_page_internet_1920x1080.png`, `wx_page_internet_panel.png` | The weather page for KSBA: `KSBA  NET WX` in the header, `NET WX` in the footer, the live 1553Z METAR | `263c481c` |
| `wx_page_overlap_before_fix_1920x1080.png` | The same page at `3057edc4`, before the header fit. The station is drawn over `as of`. `dev` does the same at this panel size, about 660 x 1040 | `3057edc4` |

`bench_glass.sh` holds the exact steps, under the bench lock. `setup` backs up both configs,
turns `WX_ONLINE` on and adds the layers. `wxtab` adds the WX tab. `map <name>` grabs.
`restore` puts both configs back, checks them with `cmp` and restarts fixgw. After that,
`bench-deploy.sh --restore` returned pyEfis to `dev` (`6961fa40`) and restarted it at
16:03:06Z. The configs were restored first, so the bench now runs exactly what it ran
before.

## `sandbox/`: renders for each source

These are the real `MovingMap` and `WeatherPage` widgets, painted offscreen at 800x480. The
answers are the tg30 goldens in `tests/instruments/weather/data`, which come from
fix-gateway's own decoder, stores and replies. `source` and the reception fields are set as
a WXNET1 gateway sends them:

| Name | Reply |
|---|---|
| `absent` | as the golden: no `source` (a gateway from before WXNET1) |
| `fisb` | `"source":"fisb"` |
| `internet` | `"source":"internet"`, `fisb` null, `internet.fetching` true |
| `internet_failing` | the same with `internet.fetching` false, `last_fetch` 09:00:17Z |

`legends_fisb_internet_failing_2x.png` shows the bottom right of `map_fisb`, `map_internet`
and `map_internet_failing`, top to bottom, scaled up 2x with nearest-neighbour sampling.

Regenerate from the repo root. The airport pack is any NASR `airports.sqlite`; these frames
used one whose sha256 starts `4d92db795da05d88`:

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7289-evidence/render_evidence.py \
    out 800x480 --nasr <airports.sqlite>
# against a running gateway, nothing substituted:
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7289-evidence/render_evidence.py \
    out 800x480 --nasr <airports.sqlite> --live 127.0.0.1:3490 --station KMEM
```
