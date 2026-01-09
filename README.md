# Widener Course Scheduler

A tool to convert Widener University course schedules into Outlook calendar events (.ics files) with automatic academic calendar integration.

## Features

- **Paste & Parse**: Copy your course schedule directly from Widener's registration system
- **Auto-detect Semester**: Automatically identifies Fall, Spring, or Summer semester
- **Live Calendar Fetch**: Pulls holidays and breaks from Widener's academic calendar
- **Smart Exclusions**: Automatically skips classes on holidays, breaks, and reading days
- **ICS Export**: Generates standard .ics files compatible with Outlook, Google Calendar, and more

## Installation

1. Ensure Python 3.x is installed
2. Clone this repository or download the files
3. No additional dependencies required (uses only standard library)

## Usage

### GUI Version (Recommended)

Double-click `run.bat` or run:

```bash
python course_scheduler_gui.py
```

1. Paste your course schedule in the left panel
2. Click "Parse Courses" to preview
3. Click "Generate Calendar File" to create the .ics file
4. Double-click the .ics file to import into Outlook

### Command Line Version

```bash
python course_to_ics.py
```

Follow the prompts to paste your schedule.

## Input Format

The tool expects course data in Widener's standard format:

```
PHIL-115-A: INTRO PHIL IDEAS
M/W/F 11:00 AM - 11:50 AM
1/12/2026 - 5/8/2026
Kapelski Learning Center, 222B
Lecture
-1 / 25 / 0
```

## Academic Calendar

The tool automatically fetches the academic calendar from [widener.edu](https://www.widener.edu/academics/academic-calendar) and excludes:

- University holidays (MLK Day, Thanksgiving, etc.)
- Semester breaks (Spring Break, Fall Break)
- Reading days
- Student Project Day

Calendar data is cached locally for 7 days. Click "Refresh" to fetch the latest calendar.

## Screenshots

The GUI features a dark theme with:
- Left panel for pasting course schedule
- Right panel for previewing parsed courses
- Semester detection and calendar status display
- One-click ICS file generation

## License

MIT License
