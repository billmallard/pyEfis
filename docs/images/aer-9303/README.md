# FONT1: B612 resolves with no font pack (AER-9303)

Captured on the Beelink bench, 2026-12-28, offscreen at 1920x1080, from scratch
clones. Nothing on the live display or the installed checkout was touched.
These images use the bench's own Qt and fonts. They are not photos of its glass.

**The box has no B612 installed.** `fc-list | grep -ic b612` printed `0`, and
no font package carries it. So any B612 in a grab came from pyEfis's package.

| Image | What it is |
|---|---|
| `dev.png` | `origin/dev` at `899b103f`. The B612 and B612 Mono rows fall back to DejaVu Sans. |
| `font1.png` | This branch at `4e5c40bc`. The same rows draw in B612 and B612 Mono. |
| `before_after.png` | The two, dev above the branch, scaled to half size. |

The screen (`fonttest.yaml`) holds one `static_text` instrument three times.
Row 1 names no font, so it draws in the screen builder's default, DejaVu Sans
Condensed. It is unchanged between the two grabs: this item changes no default.
Rows 2 and 3 set `font_family: B612` and `font_family: B612 Mono`. The text is
clipped at the instrument's right edge in both grabs. `static_text` sizes the
font to the row height, so this is not a fault of the fonts.

Tells that show it is B612: the flagged `1`, the open `6`, the flared `I` and
`A`, and the even advances of the Mono row.

## Regenerate

```sh
scp -i <key> fonttest.yaml cap.sh pyefis@<beelink>:bench-scratch/aer9303/kit/
ssh -i <key> pyefis@<beelink> 'cat ~/.bench-session; \
  sh ~/bench-scratch/aer9303/kit/cap.sh dev dev.png; \
  sh ~/bench-scratch/aer9303/kit/cap.sh aer-9303/font1-bundle-b612 font1.png'
scp -i <key> 'pyefis@<beelink>:bench-scratch/aer9303/*.png' .
python3 -c "from PIL import Image; a=Image.open('dev.png'); b=Image.open('font1.png'); \
w,h=a.size; c=Image.new('RGB',(w,h*2+20),(80,80,80)); c.paste(a,(0,0)); \
c.paste(b,(0,h+20)); c.resize((w//2,(h*2+20)//2)).save('before_after.png')"
```

`cap.sh` clones the ref into `~/bench-scratch/aer9303/`, copies the stock
config, sets the screen, the size, `screenFullSize: False` and
`AuralEnabled: false`, runs `pyefis.main` offscreen for 30 s, and grabs the
window with SIGUSR1.
