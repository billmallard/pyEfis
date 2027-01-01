# Bundled fonts

B612 and B612 Mono, the house data face (FONT1). `pyefis/bundled_fonts.py`
registers every `.ttf` here at start-up, so `font_family: B612` and
`font_family: B612 Mono` resolve on a device with no B612 installed.

- **Source:** https://github.com/polarsys/b612, commit
  `48ac6ba67ecab8123e8e36d6aa05367db0c7b638` (2019-03-18), `fonts/ttf/`,
  copied unmodified.
- **Licence:** SIL Open Font License 1.1, text in `OFL.txt` beside the fonts
  (copied unmodified from the same commit). The OFL lets the fonts be bundled
  and redistributed with any software, including this GPL program, provided
  each copy carries the copyright notice and the licence. It names no
  Reserved Font Name. The fonts are not sold by themselves.
- **Name:** "B612" is a trademark of the Eclipse Foundation
  (`TRADEMARKS.md` in the source repository). The files are unmodified, so
  the name is used only to refer to them.

To update, replace the files from a newer upstream commit, keep `OFL.txt` in
step, and update the commit and the hashes below.

| File | SHA-256 |
|---|---|
| `B612-Bold.ttf` | `91749541ac7b2c328b58832b7e2c4df809d7e2ba38d62a3a5aa3f8e38b271814` |
| `B612-BoldItalic.ttf` | `5911fe0ae69264fb74b2956fc66c616580cd392b47f29335fa68ce5db47a4d2f` |
| `B612-Italic.ttf` | `57fd8a0d3c8baf066f21c0a3034af277887a0b17b8c18cbbcc1c642640dd149f` |
| `B612-Regular.ttf` | `139dce659100a83bf95b48474696e448bee95631ef84fd3d0437ced2bf33cf73` |
| `B612Mono-Bold.ttf` | `b467b1d19fdabed42be51d87e38c86645ceeff2f828f294775188d00d1fd68ca` |
| `B612Mono-BoldItalic.ttf` | `91a6a8535fc61354a2c59a64ea205a4f6957c2e09ac4ff91a1fc61d346c004e1` |
| `B612Mono-Italic.ttf` | `d58fa807e69d18159a40d5790d25772239df20167b50a0f840e9feb253002c9c` |
| `B612Mono-Regular.ttf` | `b98cb96cc8a6206dae08c063d60902df7e6d40f86139ebdb97256704253c9c69` |
