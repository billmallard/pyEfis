import glob, os, statistics, time, yaml
here = os.path.dirname(os.path.abspath(__file__))
for f in sorted(glob.glob(os.path.join(here, "out/*.art.yaml"))):
    text = open(f, "rb").read()
    ts = []
    for i in range(3):
        t0 = time.perf_counter()
        list(yaml.parse(text, Loader=yaml.SafeLoader))
        list(yaml.compose_all(text, Loader=yaml.SafeLoader))
        yaml.safe_load(text)
        ts.append(time.perf_counter() - t0)
    print(f"{os.path.basename(f):32s} bytes={len(text):7d} parse_ms={statistics.median(ts)*1000:7.0f}")
