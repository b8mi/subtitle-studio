Subtitle Studio
A desktop subtitle editing workstation built with Python and PySide6. Subtitle Studio supports SubRip (`.srt`) and WebVTT (`.vtt`) files, with precise cue editing, a visual timeline, validation tools, and format-aware export.
Features
Import and export SRT and WebVTT subtitle files
Editable cue table for start time, end time, and subtitle text
Timeline visualization with selectable cue blocks
Live subtitle preview for the selected cue
Shift every cue or only selected cues by a signed duration
Split a cue at a chosen timestamp
Merge two adjacent cues
Detect invalid timestamps, overlapping cues, and empty subtitle text
Search, replace one match, or replace all matches
Undo and redo for editing operations
Drag and drop `.srt` and `.vtt` files into the application
Keyboard shortcuts for common editing actions
Requirements
Python 3.10 or newer
PySide6 6.6 or newer
Installation
```bash
git clone https://github.com/your-username/subtitle-studio.git
cd subtitle-studio
python -m venv .venv
```
Activate the virtual environment:
Windows PowerShell
```powershell
.venv\Scripts\Activate.ps1
```
Windows Command Prompt
```bat
.venv\Scripts\activate.bat
```
macOS / Linux
```bash
source .venv/bin/activate
```
Install dependencies and launch:
```bash
pip install -r requirements.txt
python main.py
```
Editing workflow
Open an `.srt` or `.vtt` file, or drag one onto the application.
Double-click a Start, End, or Subtitle Text cell to edit it.
Select a cue to see it in the preview and highlight it on the timeline.
Use the editing toolbar to shift, split, merge, or delete cues.
Run Validate to inspect timestamp and text issues.
Save in the current format or use Export to create an SRT or WebVTT file.
Timestamp input accepts `HH:MM:SS.mmm`, `HH:MM:SS,mmm`, and `MM:SS.mmm`. Shift durations may include a leading `+` or `-`.
Keyboard shortcuts
Action	Shortcut
Open	`Ctrl+O`
Save	`Ctrl+S`
Save As	`Ctrl+Shift+S`
Export	`Ctrl+E`
Undo	`Ctrl+Z`
Redo	`Ctrl+Y`
Find	`Ctrl+F`
Replace	`Ctrl+H`
Split cue	`Ctrl+Shift+M`
Merge selected cues	`Ctrl+M`
Delete selected cues	`Delete`
Select all cues	`Ctrl+A`
Shift all cues	`Ctrl+Shift+L`
Shift selected cues	`Ctrl+Shift+K`
Validate	`F7`
Format notes
SRT export uses sequential cue numbers and comma-separated millisecond timestamps.
WebVTT export writes the `WEBVTT` header and uses period-separated millisecond timestamps.
WebVTT cue identifiers and cue settings are retained when importing and exporting VTT.
Export is blocked when timestamps are invalid or a cue has a non-positive duration. Overlaps and empty cues are reported as warnings and can be exported after confirmation.
Project structure
```text
subtitle-studio/
├── main.py
├── requirements.txt
├── README.md
├── .gitignore
├── subtitle_studio/
│   ├── __init__.py
│   ├── formats.py
│   ├── main_window.py
│   ├── models.py
│   ├── timeline.py
│   └── validation.py
```
