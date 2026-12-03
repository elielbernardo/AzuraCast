# Gospel Hits — Native AzuraCast AutoDJ setup

This setup uses only AzuraCast's native playlist groups, playlist schedules and AutoDJ scheduler.
It does not edit Liquidsoap files, create playlists, delete playlists, or touch station 1.

## Scope

- Station: `2` (Gospel Hits)
- General rotation: playlist `85`
- Existing institutional group: `147`
- Existing group members are validated in this exact order: `169, 168, 172, 170, 168, 170, 168, 149`
- Group interval: every six tracks (`once_per_x_songs`, `play_per_songs=6`)
- Group member order: sequential
- The group and rotation are scheduled only in the confirmed general-rotation windows.
- Special-program playlists, Top Hits (`608`), and Super Sequência (`74`) are not edited.

## General-rotation windows

Days use ISO-8601 numbering (Monday=1, Sunday=7).

| Days | General rotation |
| --- | --- |
| Monday–Friday | 00:00–12:00 and 18:00–21:00 |
| Saturday | 00:00–10:00 and 11:00–12:00 |
| Sunday | 00:00–12:00 and 13:00–24:00 |

The reserved gaps are left for the existing special-program schedule, including Super Sequência daily 12:00–13:00 and Top Hits Saturday 10:00–11:00. This first phase does not configure the special programs.

## Run

Set `AZURACAST_URL` and `AZURACAST_API_KEY` in the shell where the script will run. The API key must have permission to manage station 2 playlists.

Dry-run (default):

```bash
python3 util/scripts/configure_gospelhits_native_autodj.py
```

Apply after reviewing the dry-run output:

```bash
python3 util/scripts/configure_gospelhits_native_autodj.py --apply
```

A timestamped JSON backup of playlists 85 and 147 is written before changes. The script refuses to run if the station IDs, playlist sources, enabled state, or existing group-member sequence do not match the expected configuration. It verifies the resulting schedule and group settings through the API.

The playlist update endpoint replaces `schedule_items` for each target playlist. The backup contains the previous values for recovery.
