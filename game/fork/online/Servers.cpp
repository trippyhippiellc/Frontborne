// Frontborne Servers screen (Round 12, Round 14): the online multiplayer front door in the Home
// look (dark gunmetal, slate panels, one signal-orange accent). One click hosts a match on this
// PC (FrontborneServer.exe on the match port, registered with the Frontborne service), one click
// joins from the list, by join code, or by IP and port.
//
// The screen's source is kept in three parts beside this file (Servers.part1.inc ...
// Servers.part3.inc) so each part stays small; Get-Source.ps1 copies all of them into
// Client\Source\Game\Screens beside Servers.cpp, and the three includes below make one file.
#include "Servers.part1.inc"
#include "Servers.part2.inc"
#include "Servers.part3.inc"
