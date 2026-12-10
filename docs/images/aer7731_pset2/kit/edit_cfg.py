"""AER-7731: point a scratch copy of the live pyEfis config at the private
gateway on 3497."""
import re, sys
p = f"{sys.argv[1]}/main/default.yaml"
s = open(p).read()
s2 = re.sub(r"FixPort: *3490", "FixPort: 3497", s)
assert s2 != s, "FixPort 3490 not found"
open(p, "w").write(s2)
print("edited", p)
