# Home.cpp parts

`Home.cpp` (the new Home menu screen) is kept here as three plain text parts
(`Home.cpp.1`, `Home.cpp.2`, `Home.cpp.3`) because of the upload size limit for the
repository file API. `Get-Source.ps1` joins them in order into
`Client\Source\Game\Screens\Home.cpp` before `fork\Apply-Fork.py` runs.
The joined text is the only Home source now: the old Home-only patch files (0195, 0391, 0553,
0664, 0783, 0786-0794 and 1075) were folded into the three parts in the UI polish round, so the
joined Home.cpp is about 95 KB (LF line endings). Layout measurements live in
`fork\devcontent\UiLayout.hpp` (copied to `Shared\Game\UiLayout.hpp` by `Get-Source.ps1`).
