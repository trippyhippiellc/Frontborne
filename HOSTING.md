# How to play Frontborne with friends (free, no paid servers)

Frontborne lets one player's PC be the match host. There is no paid server to rent. You can play
on the same Wi-Fi, or over the internet with one router setting and a short join code.

## The 30-second version

1. The host opens the game, goes to **SERVERS**, picks the match settings, and clicks **HOST MATCH**.
2. The host sees a **JOIN CODE** (5 letters or digits) on the hosting panel and in the room.
3. Friends open **SERVERS**, click **JOIN WITH CODE**, type the code, and press **Join**.
4. The game finds the host, connects, and enters the room. When everyone is in, the host starts.

Same Wi-Fi? You can also click the host's match in the server list, or join by IP. The match is
found automatically on the local network.

## Step by step

### 1. Host a match (one PC)

1. Start **Frontborne.exe** and sign in (the free Frontborne service on port 8787 is enough).
2. Open **SERVERS**.
3. On the right side, choose:
   - **GAME TYPE**: the mode (Team Deathmatch, Free For All, and the other modes).
   - **MAP**: any map that suits the mode.
   - **TEAM SIZE** (team modes, 2 v 2 up to 8 v 8) or **MAX PLAYERS** (free-for-all, 2 to 16).
   - **BOT FILL**: how many empty slots bots fill (0 to players - 1).
   - **TARGET SCORE** / **TIME (MIN)**: the win target and the clock, where the mode allows it.
   - **VISIBILITY**: **PUBLIC (LISTED)** shows the match to everyone on the server list.
     **FRIENDS ONLY CODE** hides it from the list; friends still join with the code.
   - **RANKED**: on means Team Deathmatch rules (first person, no bots, no late join, no
     observers), with your chosen team size and score. The match report is marked ranked.
   - **MATCH NAME**: the name friends see.
4. Click **HOST MATCH**. The game starts **FrontborneServer.exe** on **UDP 27240** and asks the
   service for a join code.

You can change most room settings later in the room screen before the match starts.

### 2. Friends join

**Same Wi-Fi (easiest):**

- Open **SERVERS**. The host's match appears in the list by itself within a few seconds (LAN
  discovery, UDP 27241), with ping, players, map, mode, state (WAITING / PLAYING / FULL) and its
  join code in the row.
- Click the match and click **JOIN**, or click **JOIN WITH CODE** and type the code.

**Different networks (internet):**

- Click **JOIN WITH CODE** on **SERVERS**, type the host's 5-character code, and press **Join**.
- That is all the friend has to do. The host does the router step below once.

### 3. Play over the internet (host's router and firewall, one time)

The host's PC must accept two UDP ports from the internet:

| Port | Protocol | What it is |
|------|----------|------------|
| 27240 | UDP | match traffic (game) |
| 27241 | UDP | LAN discovery (also lets friends on the same Wi-Fi find the host) |

**Windows Firewall (host PC):**

- Easiest: in the game's hosting panel, click **ALLOW IN WINDOWS FIREWALL**. If Windows asks
  for permission, click **Allow**.
- Or in an Administrator PowerShell:

  ```powershell
  New-NetFirewallRule -DisplayName "Frontborne Server" -Direction Inbound -Protocol UDP -LocalPort 27240,27241 -Action Allow
  ```

**Router port forward (host router):**

1. On the host PC, open a Command Prompt and run `ipconfig`. Find the IPv4 address of the
   adapter in use, for example `192.168.1.50`.
2. Open the router's admin page in a browser (usually `http://192.168.0.1` or `http://192.168.1.1`;
   the label on the router shows the login).
3. Find **Port Forwarding** (sometimes called Virtual Server or NAT Forwarding).
4. Add one rule:
   - Name: `Frontborne`
   - Protocol: **UDP**
   - External / WAN ports: `27240-27241` (if the page takes one port per row, add two rules)
   - Internal / LAN IP: the host PC's IPv4 address from step 1 (give the PC a static/reserved
     IP in the router so it does not change)
   - Internal / LAN ports: `27240-27241`
5. Save and apply.

**Important notes for the host:**

- Give the PC a fixed local IP (DHCP reservation) or the forward rule stops working after a
  reboot.
- Some internet providers put you behind carrier-grade NAT (CGNAT): the router's WAN address is
  private (10.x, 100.64.x, 172.16-31.x, 192.168.x). Port forwarding cannot work then. Use a
  free mesh VPN (for example Tailscale or ZeroTier) on the host and friends, or play on the same
  Wi-Fi.
- The join code finds the host through the Frontborne service. It does not open the ports for
  you; the host's router and firewall still must allow UDP 27240/27241.

### 4. If your connection drops

- If you drop during a match or a room, the game shows **RECONNECTING** and tries the same server
  again for about 45 seconds.
- The server keeps your seat, side and squad (and your match stats if the match is running).
  When you get back, you return to the same room or the same match where you were.
- Click **REJOIN NOW** to retry at once, or **LEAVE TO HOME** to stop.
- If the match is gone (host stopped, room closed), the game returns to **Home** with a short
  message.

### 5. Join messages you may see

- **FULL**: the server has no free slots. You can enter the lobby and wait for a seat.
- **In progress**: the match has started. Joining mid-game needs the room's **Free Join** setting
  (the host can turn it on in the room screen before starting).
- **Code not found / expired**: join codes last 12 hours and stop working when the host stops
  hosting. Ask the host for the code shown in the hosting panel or room.
- **Ranked**: ranked rooms start with a fixed rule set and do not allow late join.

### 6. Same Wi-Fi without the service

If the service cannot be reached, servers on the same Wi-Fi still show up through LAN discovery
(UDP 27241) and can be joined by clicking the row. **JOIN BY IP / PORT** also works: type the
host's local IP (from `ipconfig`) and port `27240`.
