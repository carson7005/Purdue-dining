# purdue-dining

A GitHub Action pulls Purdue's dining menus twice a day and writes a short summary of my usual stations, so a Siri shortcut can read it.

- `lunch-today.txt`, `dinner-today.txt`, `lunch-tomorrow.txt`, `dinner-tomorrow.txt`
- `today.txt` is lunch before 2 PM and dinner after
- `menu.json` has the same four meals with each hall's open/closed status and hours, for the iOS widget
- `history.json` tracks when each dish was last served, so dishes not seen in 14 days show up on a "New:" line

To change which stations it reports, edit `HALLS` in `menu.py`. To run it on demand, use Actions → Update menu → Run workflow.

## Siri shortcut

1. **Get Contents of URL** with one of:
   - `https://raw.githubusercontent.com/carson7005/Purdue-dining/main/lunch-today.txt`
   - `https://raw.githubusercontent.com/carson7005/Purdue-dining/main/dinner-today.txt`
   - `https://raw.githubusercontent.com/carson7005/Purdue-dining/main/lunch-tomorrow.txt`
   - `https://raw.githubusercontent.com/carson7005/Purdue-dining/main/dinner-tomorrow.txt`
2. **Speak Text** (or **Show Result**) with the contents

Halls that list a meal as Closed (common on weekends) show as `closed or no menu`; if Lunch is closed but Late Lunch is served, Late Lunch is used.

Data comes from `api.hfs.purdue.edu/menus/v2`.
