#!/usr/bin/env python3
"""
Widener University Course Schedule to ICS Converter - GUI Version
A user-friendly tool to convert course schedules into Outlook calendar events.
Automatically fetches academic calendar for any semester.
"""

import re
import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime, timedelta
from typing import List, Tuple, Optional, Dict
import uuid
import os
import urllib.request
import urllib.error
import ssl
import threading
from html.parser import HTMLParser

# ============================================================================
# CONFIGURATION
# ============================================================================

CALENDAR_URL = "https://www.widener.edu/academics/academic-calendar"
CACHE_FILE = os.path.join(os.path.dirname(__file__), "calendar_cache.json")
CACHE_EXPIRY_DAYS = 7

# Fallback calendar data if web fetch fails
FALLBACK_CALENDARS = {
    "Fall 2025": {
        "start": "2025-08-25",
        "end": "2025-12-05",
        "exclusions": [
            ("2025-09-01", "Labor Day"),
            ("2025-10-27", "Fall Break"),
            ("2025-10-28", "Fall Break"),
            ("2025-11-27", "Thanksgiving"),
            ("2025-11-28", "Thanksgiving"),
        ]
    },
    "Spring 2026": {
        "start": "2026-01-12",
        "end": "2026-05-08",
        "exclusions": [
            ("2026-01-19", "MLK Day"),
            ("2026-03-09", "Spring Break"),
            ("2026-03-10", "Spring Break"),
            ("2026-03-11", "Spring Break"),
            ("2026-03-12", "Spring Break"),
            ("2026-03-13", "Spring Break"),
            ("2026-04-03", "Spring Holiday"),
            ("2026-04-17", "Student Project Day"),
        ]
    },
    "Summer 2026": {
        "start": "2026-05-18",
        "end": "2026-08-21",
        "exclusions": [
            ("2026-05-25", "Memorial Day"),
            ("2026-06-19", "Juneteenth"),
            ("2026-07-04", "Independence Day"),
        ]
    },
}

# ============================================================================
# COLOR SCHEME
# ============================================================================

COLORS = {
    'bg_dark': '#1a1a2e',
    'bg_medium': '#16213e',
    'bg_light': '#0f3460',
    'accent': '#e94560',
    'accent_hover': '#ff6b6b',
    'text': '#ffffff',
    'text_dim': '#a0a0a0',
    'success': '#4ecca3',
    'warning': '#ffc107',
    'info': '#17a2b8',
    'input_bg': '#0d1b2a',
    'border': '#30475e',
}

# ============================================================================
# ACADEMIC CALENDAR FETCHING & PARSING
# ============================================================================

class CalendarHTMLParser(HTMLParser):
    """Parse Widener academic calendar HTML to extract dates."""

    def __init__(self):
        super().__init__()
        self.data = []
        self.current_text = ""

    def handle_data(self, data):
        self.current_text += data

    def handle_endtag(self, tag):
        if tag in ('p', 'div', 'li', 'td', 'h2', 'h3', 'h4'):
            if self.current_text.strip():
                self.data.append(self.current_text.strip())
            self.current_text = ""


def fetch_academic_calendar() -> Optional[str]:
    """Fetch the academic calendar webpage."""
    try:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(
            CALENDAR_URL,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )

        with urllib.request.urlopen(req, timeout=10, context=context) as response:
            return response.read().decode('utf-8')
    except Exception as e:
        print(f"Failed to fetch calendar: {e}")
        return None


def parse_date_from_text(text: str, year: int) -> Optional[datetime]:
    """Try to parse a date from various text formats."""
    months = {
        'january': 1, 'february': 2, 'march': 3, 'april': 4,
        'may': 5, 'june': 6, 'july': 7, 'august': 8,
        'september': 9, 'october': 10, 'november': 11, 'december': 12,
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6,
        'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
    }

    text_lower = text.lower()

    # Pattern: "January 19" or "Jan 19"
    for month_name, month_num in months.items():
        pattern = rf'{month_name}\s+(\d{{1,2}})'
        match = re.search(pattern, text_lower)
        if match:
            day = int(match.group(1))
            try:
                return datetime(year, month_num, day)
            except ValueError:
                continue

    return None


def parse_calendar_html(html: str) -> Dict[str, dict]:
    """Parse the academic calendar HTML to extract semester info."""
    calendars = {}

    parser = CalendarHTMLParser()
    parser.feed(html)
    text_blocks = parser.data

    full_text = "\n".join(text_blocks)

    # Detect academic year from content
    year_match = re.search(r'20(\d{2})-20(\d{2})', full_text)
    if year_match:
        start_year = 2000 + int(year_match.group(1))
        end_year = 2000 + int(year_match.group(2))
    else:
        # Default to current academic year
        now = datetime.now()
        if now.month >= 8:
            start_year = now.year
            end_year = now.year + 1
        else:
            start_year = now.year - 1
            end_year = now.year

    # Keywords that indicate no classes
    no_class_keywords = [
        'no classes', 'holiday', 'break', 'reading day',
        'no undergraduate', 'classes suspended', 'recess'
    ]

    # Process each semester
    semesters = [
        (f"Fall {start_year}", start_year, 8, 12),
        (f"Spring {end_year}", end_year, 1, 5),
        (f"Summer {end_year}", end_year, 5, 8),
    ]

    for sem_name, year, start_month, end_month in semesters:
        exclusions = []

        for block in text_blocks:
            block_lower = block.lower()

            # Check if this block mentions no classes
            has_no_class = any(kw in block_lower for kw in no_class_keywords)

            if has_no_class:
                # Try to extract date
                date = parse_date_from_text(block, year)
                if date and start_month <= date.month <= end_month:
                    # Extract reason (clean up the text)
                    reason = block.split(',')[0] if ',' in block else block
                    reason = reason[:50]  # Truncate long reasons
                    exclusions.append((date.strftime("%Y-%m-%d"), reason))

                # Check for date ranges like "March 9-13"
                range_match = re.search(r'(\w+)\s+(\d{1,2})\s*[-–]\s*(\d{1,2})', block)
                if range_match:
                    month_text = range_match.group(1).lower()
                    start_day = int(range_match.group(2))
                    end_day = int(range_match.group(3))

                    months = {'january': 1, 'february': 2, 'march': 3, 'april': 4,
                             'may': 5, 'june': 6, 'july': 7, 'august': 8,
                             'september': 9, 'october': 10, 'november': 11, 'december': 12}

                    if month_text in months:
                        month = months[month_text]
                        if start_month <= month <= end_month:
                            reason = block.split(',')[0] if ',' in block else "Break"
                            for day in range(start_day, end_day + 1):
                                try:
                                    date = datetime(year, month, day)
                                    exclusions.append((date.strftime("%Y-%m-%d"), reason[:30]))
                                except ValueError:
                                    continue

        # Remove duplicates while preserving order
        seen = set()
        unique_exclusions = []
        for exc in exclusions:
            if exc[0] not in seen:
                seen.add(exc[0])
                unique_exclusions.append(exc)

        calendars[sem_name] = {
            "exclusions": sorted(unique_exclusions, key=lambda x: x[0])
        }

    return calendars


def load_cached_calendar() -> Optional[Dict]:
    """Load calendar from cache if valid."""
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, 'r') as f:
                cache = json.load(f)

            # Check cache age
            cached_time = datetime.fromisoformat(cache.get('timestamp', '2000-01-01'))
            if datetime.now() - cached_time < timedelta(days=CACHE_EXPIRY_DAYS):
                return cache.get('calendars')
    except Exception as e:
        print(f"Cache load error: {e}")
    return None


def save_calendar_cache(calendars: Dict):
    """Save calendar to cache."""
    try:
        cache = {
            'timestamp': datetime.now().isoformat(),
            'calendars': calendars
        }
        with open(CACHE_FILE, 'w') as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        print(f"Cache save error: {e}")


def get_academic_calendar(force_refresh: bool = False) -> Tuple[Dict, str]:
    """
    Get academic calendar data.
    Returns (calendar_dict, source) where source is 'web', 'cache', or 'fallback'.
    """
    # Try cache first (unless force refresh)
    if not force_refresh:
        cached = load_cached_calendar()
        if cached:
            return cached, 'cache'

    # Try fetching from web
    html = fetch_academic_calendar()
    if html:
        calendars = parse_calendar_html(html)
        if calendars:
            # Merge with fallback to ensure we have all data
            for sem, data in FALLBACK_CALENDARS.items():
                if sem not in calendars:
                    calendars[sem] = data
                elif not calendars[sem].get('exclusions'):
                    calendars[sem]['exclusions'] = data.get('exclusions', [])

            save_calendar_cache(calendars)
            return calendars, 'web'

    # Fall back to hardcoded data
    return FALLBACK_CALENDARS, 'fallback'


def detect_semester(start_date: datetime) -> str:
    """Detect semester name from a course start date."""
    month = start_date.month
    year = start_date.year

    if month >= 8 and month <= 12:
        return f"Fall {year}"
    elif month >= 1 and month <= 5:
        return f"Spring {year}"
    else:
        return f"Summer {year}"


def get_exclusions_for_semester(semester: str, calendars: Dict) -> List[Tuple[datetime, str]]:
    """Get exclusion dates for a specific semester."""
    if semester not in calendars:
        return []

    exclusions = []
    for date_str, reason in calendars[semester].get('exclusions', []):
        try:
            date = datetime.strptime(date_str, "%Y-%m-%d")
            exclusions.append((date, reason))
        except ValueError:
            continue

    return exclusions


# ============================================================================
# COURSE PARSING
# ============================================================================

DAY_MAP = {
    'M': (0, 'MO'), 'T': (1, 'TU'), 'W': (2, 'WE'),
    'Th': (3, 'TH'), 'F': (4, 'FR'), 'Sa': (5, 'SA'), 'Su': (6, 'SU'),
}


def parse_days(day_string: str) -> List[Tuple[int, str]]:
    days = []
    parts = day_string.split('/')
    for part in parts:
        part = part.strip()
        if part in DAY_MAP:
            days.append(DAY_MAP[part])
    return days


def parse_time(time_str: str) -> Tuple[int, int]:
    match = re.match(r'(\d{1,2}):(\d{2})\s*(AM|PM)', time_str.strip(), re.IGNORECASE)
    if not match:
        raise ValueError(f"Cannot parse time: {time_str}")
    hour, minute = int(match.group(1)), int(match.group(2))
    period = match.group(3).upper()
    if period == 'PM' and hour != 12:
        hour += 12
    elif period == 'AM' and hour == 12:
        hour = 0
    return (hour, minute)


def parse_date(date_str: str) -> datetime:
    return datetime.strptime(date_str.strip(), '%m/%d/%Y')


def parse_course_block(block: str) -> Optional[dict]:
    lines = [line.strip() for line in block.strip().split('\n') if line.strip()]
    if len(lines) < 4:
        return None

    course_line = lines[0]
    if ':' in course_line:
        code, name = course_line.split(':', 1)
        code, name = code.strip(), name.strip()
    else:
        code, name = course_line, ""

    time_line = lines[1]
    time_match = re.match(r'([A-Za-z/]+)\s+(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)', time_line)
    if not time_match:
        return None

    days = parse_days(time_match.group(1))
    start_time = parse_time(time_match.group(2))
    end_time = parse_time(time_match.group(3))

    date_line = lines[2]
    date_match = re.match(r'(\d{1,2}/\d{1,2}/\d{4})\s*-\s*(\d{1,2}/\d{1,2}/\d{4})', date_line)
    if not date_match:
        return None

    start_date = parse_date(date_match.group(1))
    end_date = parse_date(date_match.group(2))
    location = lines[3] if len(lines) > 3 else ""
    course_type = lines[4] if len(lines) > 4 else "Class"

    return {
        'code': code, 'name': name, 'days': days,
        'start_time': start_time, 'end_time': end_time,
        'start_date': start_date, 'end_date': end_date,
        'location': location, 'type': course_type,
    }


def parse_schedule(text: str) -> List[dict]:
    blocks = re.split(r'\n(?=[A-Z]{2,4}-\d{3})', text.strip())
    courses = []
    for block in blocks:
        if block.strip():
            course = parse_course_block(block)
            if course:
                courses.append(course)
    return courses


# ============================================================================
# ICS GENERATION
# ============================================================================

def find_first_occurrence(start_date: datetime, weekday: int) -> datetime:
    days_ahead = weekday - start_date.weekday()
    if days_ahead < 0:
        days_ahead += 7
    return start_date + timedelta(days=days_ahead)


def format_datetime(dt: datetime, time_tuple: Tuple[int, int]) -> str:
    return dt.replace(hour=time_tuple[0], minute=time_tuple[1]).strftime('%Y%m%dT%H%M%S')


def generate_ics_event(course: dict, exclusions: List[Tuple[datetime, str]]) -> str:
    events = []
    exc_dates = [exc[0] for exc in exclusions]

    for weekday_num, weekday_code in course['days']:
        first_date = find_first_occurrence(course['start_date'], weekday_num)
        if first_date > course['end_date']:
            continue

        until_date = course['end_date'].strftime('%Y%m%dT235959')
        rrule = f"RRULE:FREQ=WEEKLY;UNTIL={until_date};BYDAY={weekday_code}"

        exdates = []
        for exc_date in exc_dates:
            if exc_date.weekday() == weekday_num:
                if course['start_date'] <= exc_date <= course['end_date']:
                    exdates.append(format_datetime(exc_date, course['start_time']))

        exdate_line = f"EXDATE:{','.join(exdates)}\n" if exdates else ""
        uid = str(uuid.uuid4())
        dtstart = format_datetime(first_date, course['start_time'])
        dtend = format_datetime(first_date, course['end_time'])
        summary = f"{course['code']}: {course['name']}" if course['name'] else course['code']

        event = f"""BEGIN:VEVENT
UID:{uid}
DTSTART:{dtstart}
DTEND:{dtend}
{rrule}
{exdate_line}SUMMARY:{summary}
LOCATION:{course['location']}
DESCRIPTION:{course['type']}
STATUS:CONFIRMED
END:VEVENT"""
        events.append(event)

    return '\n'.join(events)


def generate_ics(courses: List[dict], exclusions: List[Tuple[datetime, str]]) -> str:
    events = [generate_ics_event(course, exclusions) for course in courses]
    return f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Widener Course Scheduler//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
X-WR-CALNAME:Course Schedule
{chr(10).join(events)}
END:VCALENDAR"""


# ============================================================================
# GUI APPLICATION
# ============================================================================

class CourseSchedulerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Widener Course Scheduler")
        self.root.geometry("950x750")
        self.root.configure(bg=COLORS['bg_dark'])
        self.root.minsize(850, 650)

        # Data storage
        self.parsed_courses = []
        self.calendars = {}
        self.calendar_source = 'none'
        self.detected_semester = None
        self.exclusions = []

        # Configure styles
        self.setup_styles()

        # Build UI
        self.create_widgets()

        # Load calendar in background
        self.load_calendar_async()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

        style.configure('Dark.TFrame', background=COLORS['bg_dark'])
        style.configure('Medium.TFrame', background=COLORS['bg_medium'])
        style.configure('Card.TFrame', background=COLORS['bg_light'])

        style.configure('Title.TLabel',
                       background=COLORS['bg_dark'],
                       foreground=COLORS['text'],
                       font=('Segoe UI', 24, 'bold'))
        style.configure('Subtitle.TLabel',
                       background=COLORS['bg_dark'],
                       foreground=COLORS['text_dim'],
                       font=('Segoe UI', 11))
        style.configure('Header.TLabel',
                       background=COLORS['bg_dark'],
                       foreground=COLORS['text'],
                       font=('Segoe UI', 12, 'bold'))
        style.configure('Body.TLabel',
                       background=COLORS['bg_dark'],
                       foreground=COLORS['text'],
                       font=('Segoe UI', 10))
        style.configure('Semester.TLabel',
                       background=COLORS['bg_dark'],
                       foreground=COLORS['info'],
                       font=('Segoe UI', 11, 'bold'))

    def create_widgets(self):
        main_frame = ttk.Frame(self.root, style='Dark.TFrame')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=20)

        self.create_header(main_frame)
        self.create_semester_bar(main_frame)

        content_frame = ttk.Frame(main_frame, style='Dark.TFrame')
        content_frame.pack(fill=tk.BOTH, expand=True, pady=(15, 0))
        content_frame.columnconfigure(0, weight=1)
        content_frame.columnconfigure(1, weight=1)
        content_frame.rowconfigure(0, weight=1)

        self.create_input_panel(content_frame)
        self.create_preview_panel(content_frame)
        self.create_buttons(main_frame)
        self.create_status_bar(main_frame)

    def create_header(self, parent):
        header_frame = ttk.Frame(parent, style='Dark.TFrame')
        header_frame.pack(fill=tk.X)

        title = ttk.Label(header_frame, text="Course Scheduler", style='Title.TLabel')
        title.pack(anchor=tk.W)

        subtitle = ttk.Label(header_frame,
                            text="Convert your Widener course schedule to Outlook calendar events",
                            style='Subtitle.TLabel')
        subtitle.pack(anchor=tk.W, pady=(5, 0))

    def create_semester_bar(self, parent):
        """Create the semester detection and calendar status bar."""
        semester_frame = tk.Frame(parent, bg=COLORS['bg_medium'], padx=15, pady=10)
        semester_frame.pack(fill=tk.X, pady=(15, 0))

        # Left side - detected semester
        left_frame = tk.Frame(semester_frame, bg=COLORS['bg_medium'])
        left_frame.pack(side=tk.LEFT)

        tk.Label(left_frame,
                text="Detected Semester:",
                font=('Segoe UI', 10),
                bg=COLORS['bg_medium'],
                fg=COLORS['text_dim']).pack(side=tk.LEFT)

        self.semester_label = tk.Label(left_frame,
                                       text="--",
                                       font=('Segoe UI', 11, 'bold'),
                                       bg=COLORS['bg_medium'],
                                       fg=COLORS['info'])
        self.semester_label.pack(side=tk.LEFT, padx=(8, 0))

        # Right side - calendar source status
        right_frame = tk.Frame(semester_frame, bg=COLORS['bg_medium'])
        right_frame.pack(side=tk.RIGHT)

        self.calendar_status = tk.Label(right_frame,
                                        text="Loading calendar...",
                                        font=('Segoe UI', 9),
                                        bg=COLORS['bg_medium'],
                                        fg=COLORS['text_dim'])
        self.calendar_status.pack(side=tk.LEFT)

        # Refresh button
        self.refresh_btn = tk.Button(right_frame,
                                     text="Refresh",
                                     font=('Segoe UI', 9),
                                     bg=COLORS['bg_light'],
                                     fg=COLORS['text'],
                                     activebackground=COLORS['border'],
                                     activeforeground=COLORS['text'],
                                     relief=tk.FLAT,
                                     padx=10,
                                     pady=2,
                                     cursor='hand2',
                                     command=lambda: self.load_calendar_async(force=True))
        self.refresh_btn.pack(side=tk.LEFT, padx=(10, 0))

    def create_input_panel(self, parent):
        input_frame = ttk.Frame(parent, style='Dark.TFrame')
        input_frame.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        input_frame.rowconfigure(1, weight=1)
        input_frame.columnconfigure(0, weight=1)

        input_label = ttk.Label(input_frame,
                               text="Paste Your Course Schedule",
                               style='Header.TLabel')
        input_label.grid(row=0, column=0, sticky='w', pady=(0, 10))

        text_frame = tk.Frame(input_frame, bg=COLORS['border'], bd=1)
        text_frame.grid(row=1, column=0, sticky='nsew')
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

        self.input_text = tk.Text(text_frame,
                                  wrap=tk.WORD,
                                  font=('Consolas', 10),
                                  bg=COLORS['input_bg'],
                                  fg=COLORS['text'],
                                  insertbackground=COLORS['text'],
                                  selectbackground=COLORS['accent'],
                                  relief=tk.FLAT,
                                  padx=10,
                                  pady=10)
        self.input_text.grid(row=0, column=0, sticky='nsew')

        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.input_text.yview)
        scrollbar.grid(row=0, column=1, sticky='ns')
        self.input_text.configure(yscrollcommand=scrollbar.set)

        placeholder = """PHIL-115-A: INTRO PHIL IDEAS
M/W/F 11:00 AM - 11:50 AM
1/12/2026 - 5/8/2026
Kapelski Learning Center, 222B
Lecture
-1 / 25 / 0

PHIL-116-A: INTRO PHIL IDEAS (H)
M/W/F 10:00 AM - 10:50 AM
1/12/2026 - 5/8/2026
Kapelski Learning Center, 222B
Lecture
0 / 18 / 0"""
        self.input_text.insert('1.0', placeholder)
        self.input_text.bind('<FocusIn>', self.on_input_focus)

    def create_preview_panel(self, parent):
        preview_frame = ttk.Frame(parent, style='Dark.TFrame')
        preview_frame.grid(row=0, column=1, sticky='nsew', padx=(10, 0))
        preview_frame.rowconfigure(1, weight=1)
        preview_frame.columnconfigure(0, weight=1)

        preview_label = ttk.Label(preview_frame,
                                 text="Parsed Courses Preview",
                                 style='Header.TLabel')
        preview_label.grid(row=0, column=0, sticky='w', pady=(0, 10))

        preview_container = tk.Frame(preview_frame, bg=COLORS['border'], bd=1)
        preview_container.grid(row=1, column=0, sticky='nsew')
        preview_container.rowconfigure(0, weight=1)
        preview_container.columnconfigure(0, weight=1)

        self.preview_canvas = tk.Canvas(preview_container,
                                        bg=COLORS['bg_medium'],
                                        highlightthickness=0)
        self.preview_canvas.grid(row=0, column=0, sticky='nsew')

        preview_scrollbar = ttk.Scrollbar(preview_container,
                                          orient=tk.VERTICAL,
                                          command=self.preview_canvas.yview)
        preview_scrollbar.grid(row=0, column=1, sticky='ns')
        self.preview_canvas.configure(yscrollcommand=preview_scrollbar.set)

        self.preview_inner = tk.Frame(self.preview_canvas, bg=COLORS['bg_medium'])
        self.preview_canvas.create_window((0, 0), window=self.preview_inner, anchor='nw')

        self.preview_inner.bind('<Configure>',
                                lambda e: self.preview_canvas.configure(
                                    scrollregion=self.preview_canvas.bbox('all')))

        self.show_preview_message("Click 'Parse Courses' to preview your schedule")

    def create_buttons(self, parent):
        button_frame = ttk.Frame(parent, style='Dark.TFrame')
        button_frame.pack(fill=tk.X, pady=(20, 0))

        self.parse_btn = tk.Button(button_frame,
                                   text="Parse Courses",
                                   font=('Segoe UI', 11),
                                   bg=COLORS['bg_light'],
                                   fg=COLORS['text'],
                                   activebackground=COLORS['border'],
                                   activeforeground=COLORS['text'],
                                   relief=tk.FLAT,
                                   padx=20,
                                   pady=10,
                                   cursor='hand2',
                                   command=self.parse_courses)
        self.parse_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.generate_btn = tk.Button(button_frame,
                                      text="Generate Calendar File",
                                      font=('Segoe UI', 11, 'bold'),
                                      bg=COLORS['accent'],
                                      fg=COLORS['text'],
                                      activebackground=COLORS['accent_hover'],
                                      activeforeground=COLORS['text'],
                                      relief=tk.FLAT,
                                      padx=20,
                                      pady=10,
                                      cursor='hand2',
                                      command=self.generate_ics_file)
        self.generate_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.clear_btn = tk.Button(button_frame,
                                   text="Clear",
                                   font=('Segoe UI', 11),
                                   bg=COLORS['bg_light'],
                                   fg=COLORS['text'],
                                   activebackground=COLORS['border'],
                                   activeforeground=COLORS['text'],
                                   relief=tk.FLAT,
                                   padx=20,
                                   pady=10,
                                   cursor='hand2',
                                   command=self.clear_all)
        self.clear_btn.pack(side=tk.LEFT)

        info_btn = tk.Button(button_frame,
                            text="View Excluded Dates",
                            font=('Segoe UI', 10),
                            bg=COLORS['bg_medium'],
                            fg=COLORS['text_dim'],
                            activebackground=COLORS['bg_light'],
                            activeforeground=COLORS['text'],
                            relief=tk.FLAT,
                            padx=15,
                            pady=8,
                            cursor='hand2',
                            command=self.show_excluded_dates)
        info_btn.pack(side=tk.RIGHT)

    def create_status_bar(self, parent):
        status_frame = ttk.Frame(parent, style='Dark.TFrame')
        status_frame.pack(fill=tk.X, pady=(15, 0))

        self.status_label = ttk.Label(status_frame,
                                      text="Ready",
                                      style='Body.TLabel')
        self.status_label.pack(side=tk.LEFT)

    def load_calendar_async(self, force=False):
        """Load academic calendar in background thread."""
        self.calendar_status.configure(text="Fetching calendar...", fg=COLORS['warning'])
        self.refresh_btn.configure(state=tk.DISABLED)

        def fetch():
            calendars, source = get_academic_calendar(force_refresh=force)
            self.root.after(0, lambda: self.on_calendar_loaded(calendars, source))

        thread = threading.Thread(target=fetch, daemon=True)
        thread.start()

    def on_calendar_loaded(self, calendars, source):
        """Handle calendar load completion."""
        self.calendars = calendars
        self.calendar_source = source
        self.refresh_btn.configure(state=tk.NORMAL)

        source_text = {
            'web': "Calendar loaded from web",
            'cache': "Calendar loaded from cache",
            'fallback': "Using built-in calendar"
        }.get(source, "Calendar ready")

        source_color = {
            'web': COLORS['success'],
            'cache': COLORS['info'],
            'fallback': COLORS['warning']
        }.get(source, COLORS['text_dim'])

        self.calendar_status.configure(text=source_text, fg=source_color)

        # Update exclusions if we have courses
        if self.detected_semester:
            self.exclusions = get_exclusions_for_semester(self.detected_semester, self.calendars)

    def on_input_focus(self, event):
        content = self.input_text.get('1.0', tk.END).strip()
        if content.startswith('PHIL-115-A'):
            self.input_text.delete('1.0', tk.END)

    def show_preview_message(self, message):
        for widget in self.preview_inner.winfo_children():
            widget.destroy()

        msg_label = tk.Label(self.preview_inner,
                            text=message,
                            font=('Segoe UI', 11),
                            bg=COLORS['bg_medium'],
                            fg=COLORS['text_dim'],
                            wraplength=300)
        msg_label.pack(pady=50, padx=20)

    def parse_courses(self):
        text = self.input_text.get('1.0', tk.END)
        self.parsed_courses = parse_schedule(text)

        if not self.parsed_courses:
            self.show_preview_message("No valid courses found.\n\nPlease check the format.")
            self.status_label.configure(text="No courses found", foreground=COLORS['warning'])
            self.semester_label.configure(text="--")
            self.detected_semester = None
            return

        # Detect semester from first course
        first_course = self.parsed_courses[0]
        self.detected_semester = detect_semester(first_course['start_date'])
        self.semester_label.configure(text=self.detected_semester)

        # Get exclusions for detected semester
        self.exclusions = get_exclusions_for_semester(self.detected_semester, self.calendars)

        # Clear preview
        for widget in self.preview_inner.winfo_children():
            widget.destroy()

        # Show semester info card
        self.create_semester_card()

        # Show each course
        for i, course in enumerate(self.parsed_courses):
            self.create_course_card(course, i)

        self.status_label.configure(
            text=f"Found {len(self.parsed_courses)} course(s) for {self.detected_semester}",
            foreground=COLORS['success'])

    def create_semester_card(self):
        """Create a card showing semester info and exclusions count."""
        card = tk.Frame(self.preview_inner,
                       bg=COLORS['bg_light'],
                       padx=15,
                       pady=10)
        card.pack(fill=tk.X, padx=10, pady=(10, 5))

        header = tk.Frame(card, bg=COLORS['bg_light'])
        header.pack(fill=tk.X)

        tk.Label(header,
                text=self.detected_semester,
                font=('Segoe UI', 12, 'bold'),
                bg=COLORS['bg_light'],
                fg=COLORS['info']).pack(side=tk.LEFT)

        tk.Label(header,
                text=f"{len(self.exclusions)} excluded dates",
                font=('Segoe UI', 10),
                bg=COLORS['bg_light'],
                fg=COLORS['text_dim']).pack(side=tk.RIGHT)

    def create_course_card(self, course, index):
        card = tk.Frame(self.preview_inner,
                       bg=COLORS['bg_light'],
                       padx=15,
                       pady=12)
        card.pack(fill=tk.X, padx=10, pady=5)

        title = f"{course['code']}"
        if course['name']:
            title += f": {course['name']}"

        title_label = tk.Label(card,
                              text=title,
                              font=('Segoe UI', 11, 'bold'),
                              bg=COLORS['bg_light'],
                              fg=COLORS['text'],
                              anchor='w')
        title_label.pack(fill=tk.X)

        days_str = '/'.join(code for _, code in course['days'])
        time_str = f"{course['start_time'][0]:02d}:{course['start_time'][1]:02d} - {course['end_time'][0]:02d}:{course['end_time'][1]:02d}"

        schedule_label = tk.Label(card,
                                 text=f"{days_str}  {time_str}",
                                 font=('Segoe UI', 10),
                                 bg=COLORS['bg_light'],
                                 fg=COLORS['accent'],
                                 anchor='w')
        schedule_label.pack(fill=tk.X, pady=(5, 0))

        if course['location']:
            loc_label = tk.Label(card,
                                text=f"{course['location']}",
                                font=('Segoe UI', 9),
                                bg=COLORS['bg_light'],
                                fg=COLORS['text_dim'],
                                anchor='w')
            loc_label.pack(fill=tk.X, pady=(3, 0))

        date_range = f"{course['start_date'].strftime('%b %d')} - {course['end_date'].strftime('%b %d, %Y')}"
        date_label = tk.Label(card,
                             text=date_range,
                             font=('Segoe UI', 9),
                             bg=COLORS['bg_light'],
                             fg=COLORS['text_dim'],
                             anchor='w')
        date_label.pack(fill=tk.X, pady=(3, 0))

    def generate_ics_file(self):
        if not self.parsed_courses:
            self.parse_courses()

        if not self.parsed_courses:
            messagebox.showwarning("No Courses",
                                  "No valid courses to export. Please paste your schedule and try again.")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".ics",
            filetypes=[("iCalendar files", "*.ics"), ("All files", "*.*")],
            initialfile="course_schedule.ics",
            title="Save Calendar File"
        )

        if not file_path:
            return

        ics_content = generate_ics(self.parsed_courses, self.exclusions)

        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(ics_content)

            self.status_label.configure(
                text=f"Saved to {os.path.basename(file_path)}",
                foreground=COLORS['success'])

            result = messagebox.askyesno(
                "Success!",
                f"Calendar file saved!\n\n"
                f"Semester: {self.detected_semester}\n"
                f"Courses: {len(self.parsed_courses)}\n"
                f"Excluded dates: {len(self.exclusions)}\n\n"
                f"Would you like to open the file now?")

            if result:
                os.startfile(file_path)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to save file:\n{str(e)}")

    def clear_all(self):
        self.input_text.delete('1.0', tk.END)
        self.parsed_courses = []
        self.detected_semester = None
        self.exclusions = []
        self.semester_label.configure(text="--")
        self.show_preview_message("Click 'Parse Courses' to preview your schedule")
        self.status_label.configure(text="Cleared", foreground=COLORS['text_dim'])

    def show_excluded_dates(self):
        if not self.detected_semester:
            messagebox.showinfo("Excluded Dates",
                               "Parse your courses first to see excluded dates for that semester.")
            return

        if not self.exclusions:
            messagebox.showinfo(f"Excluded Dates - {self.detected_semester}",
                               "No excluded dates found for this semester.")
            return

        dates_text = f"Excluded dates for {self.detected_semester}:\n"
        dates_text += f"(Source: {self.calendar_source})\n\n"

        for date, reason in self.exclusions:
            dates_text += f"  {date.strftime('%B %d, %Y')} ({date.strftime('%a')})\n"
            dates_text += f"     {reason}\n\n"

        messagebox.showinfo(f"Excluded Dates - {self.detected_semester}", dates_text)


def main():
    root = tk.Tk()

    try:
        root.iconbitmap(default='')
    except:
        pass

    app = CourseSchedulerApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
