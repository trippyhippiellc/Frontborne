# Home menu layout mockups (UI polish)

These are flat layout sketches, not engine renders. The real look is checked on the owner's PC.
Each image shows the 1600x900 stage at 1280x720 (scale 0.8) with the old layout on the left and
the new layout on the right. `make_mockups.py` draws them with Python and Pillow.

| Image | Worst problem shown |
|---|---|
| `loadout_before_after.png` | 58 px cell pitch, 44 px buttons with clipped `CUSTOMIZE` / `CLEAR KIT` labels, 10-12 px card text, cramped owned list. |
| `customize_before_after.png` | 10-12 px text, 140x56 camo cards with no room for names, 4th camo column 32 px past the panel edge, no dim layer behind the picker. |
| `quickplay_before_after.png` | 12 px labels, blocks 10-20 px apart, mixed 54/58/72 px controls, summary card misaligned with the controls. |

## What changed

- One set of measurements in `Shared/Game/UiLayout.hpp` (source: `game/fork/devcontent/UiLayout.hpp`)
  drives every Home screen: 32 unit panel padding, 20 unit block gaps, 12 unit row gaps,
  54 unit control height, 122 unit minimum chip width, 212 unit BACK width, equal 177 unit footer
  buttons for all eight items (EXIT included), and one type scale (13/15/16/24/40 and up; card
  notes 12, nothing below).
- Every panel leaves 32 units of padding: content starts at y+128 below a divider at y+108, and
  bottom buttons sit at y+568..622, so lists, boards and rows no longer run into BACK or PREV/NEXT.
- Titles are larger (panel titles 36 -> 40, big numbers 30 -> 32, sub-panel headings 22 -> 24),
  body and caption text is 13-15 instead of 10-12, and long names are clipped inside their cards.
- Selected tabs, chips and footer buttons get a brighter fill, a 1.8 unit orange border and a
  4-5 unit orange edge, so the active item is obvious.
- The landing cards keep the icon clear of the title (the small cards moved the icon right), and
  the landing grid uses one 20 unit gap.
- Attach and Customize open over a dim scrim inside the account panel.
- Customize is a 4x2 camo grid inside the panel with readable cards; the operator look grid,
  soldier preview, weapon preview and info column line up on the same top edge.
- The Home-only patch files (0195, 0391, 0553, 0664, 0783, 0786-0794, 1075) were folded into
  `game/fork/home/Home.cpp.1..3`, so Home is once again only the three parts. `Get-Source.ps1`
  now also copies `Cosmetics.hpp` and `UiLayout.hpp` into `Shared/Game`.

## Checked here

- `fork/ui_layout_selftest.cpp` (g++ -std=c++17, -IShared): 4086 checks, 0 failures at 1280x720
  and 1600x900: no two controls overlap, every control stays inside its panel, and the minimum
  font and button sizes hold.
- Fresh-tree apply of the fork with the joined Home prints `Fork applied (298 files written)`.
- `g++ -std=c++23 -fsyntax-only` on the joined `Home.cpp` inside the applied tree passes.
- Not checked here: the running game (no MSVC, no renderer, no Direct3D 11 in this environment).
