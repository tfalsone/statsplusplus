# Recent form for pitchers: the real panel

The real panel (production code) on a copy of a league, for a starter (671 batters faced over 28 starts), a reliever and a short
series (60 to 90 batters faced). Made by `src/shoot.py` (see its docstring); `src/serve.py` serves the app on the copy.

- `*-desktop.png`: a 1240 px window; the panel and its open menu.
- `*-forced-374-column.png`: **the panel in a forced 374 px column, a 390 px capture. This is not the page at a phone width.**
  The page itself overflows at a 390 px window (it is about 844 px wide on every route; known issue #141, not changed here),
  so these show how the panel lays out in a phone-width column, not that the real page fits a phone.

States: `default`, `hover`, `window-menu`, `stat-menu` (the six cards), `fip` and `fip-hover` (the short series has the first three).
