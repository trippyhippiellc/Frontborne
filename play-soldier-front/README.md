# Play Soldier Front tonight

This kit puts the real **Soldier Front Legacy** game and its original game data on your
Windows PC and starts it. You play solo against bots on **This PC**.

The game and data belong to **TeamVanilla** and **Dragonfly**. This kit only downloads them
to your PC. No game data or `.exe` file is stored in this public repository.

## Before you start

- Windows 10 or 11, 64-bit, with internet access.
- About 2 GB of free disk space (the download is about 1.3 GB).
- Do not put this folder in `C:\Program Files`. Use a normal folder.

## Steps

1. On GitHub, open the repository and choose **Code → Download ZIP** (branch `main`).
2. Extract the ZIP to a normal folder, such as Desktop or Documents.
   Do not run it from inside the ZIP.
3. Open the `play-soldier-front` folder and double-click **`Play Soldier Front.cmd`**.
4. The first run downloads about 1.3 GB and takes a few minutes. Keep the window open.
   The script does this:
   - downloads the Windows game and unpacks it here;
   - downloads the data package and unpacks the `data` folder beside `legacysf.exe`;
   - deletes the temporary download to save space;
   - starts `legacysf.exe`.
5. Later runs see `legacysf.exe` and `data\weapon`, skip the downloads, and start the
   game right away.

If something fails, the window stays open and shows the error. Read the message, then
press Enter to close it.

## In the game

1. Choose **Sign in**, then **create account**. Use a username and a password. No email
   is needed. This makes a free Team Vanilla account.
2. **Make soldier**: pick a code name (2 to 16 letters or digits). Pick **ARTC**; it is
   free.
3. On the server list, choose **This PC (play and host here)**. This is a local server
   with bots. Nothing you play there counts toward rank.
4. Pick a channel. **Training Room** is open to all.
5. Choose **New Room**. Pick the game type, map and number of bots. Then start the match.

## Controls

| Input | Action |
|---|---|
| `W` `A` `S` `D` | Move |
| Mouse | Look |
| Left mouse button | Fire |
| Right mouse button | Scope |
| `R` | Reload |
| `E` | Use |
| `1` `2` `3` | Weapons |
| `4` | Throwables |
| `Space` | Jump |
| `Left Shift` | Crouch |
| `Left Ctrl` | Walk |
| `Tab` | Scores |
| `Esc` | Menu |

## If you want to remove it later

Delete the `play-soldier-front` folder. Everything the kit downloaded is inside that
folder, except the temporary APK, which the script deletes after use.
