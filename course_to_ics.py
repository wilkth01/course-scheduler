#!/usr/bin/env python3
"""
Course Schedule to ICS Converter for Widener University
Parses course schedule text and generates an ICS calendar file with
recurring events that respect the academic calendar.
"""

import re
from datetime import datetime, timedelta
from typing import List, Tuple, Optional
import uuid

# Widener Spring 2026 Academic Calendar - Days with no classes
SPRING_2026_EXCLUSIONS = [
    datetime(2026, 1, 19),   # MLK Day
    datetime(2026, 3, 9),    # Spring Break
    datetime(2026, 3, 10),   # Spring Break
    datetime(2026, 3, 11),   # Spring Break
    datetime(2026, 3, 12),   # Spring Break
    datetime(2026, 3, 13),   # Spring Break
    datetime(2026, 4, 3),    # Spring Holiday
    datetime(2026, 4, 17),   # Student Project Day (no undergrad day classes)
]

# Map day abbreviations to weekday numbers (Monday=0) and RRULE codes
DAY_MAP = {
    'M': (0, 'MO'),
    'T': (1, 'TU'),
    'W': (2, 'WE'),
    'Th': (3, 'TH'),
    'F': (4, 'FR'),
    'Sa': (5, 'SA'),
    'Su': (6, 'SU'),
}


def parse_days(day_string: str) -> List[Tuple[int, str]]:
    """Parse day string like 'M/W/F' or 'T/Th' into weekday numbers and codes."""
    days = []
    parts = day_string.split('/')
    for part in parts:
        part = part.strip()
        if part in DAY_MAP:
            days.append(DAY_MAP[part])
    return days


def parse_time(time_str: str) -> Tuple[int, int]:
    """Parse time string like '11:00 AM' into (hour, minute) in 24-hour format."""
    match = re.match(r'(\d{1,2}):(\d{2})\s*(AM|PM)', time_str.strip(), re.IGNORECASE)
    if not match:
        raise ValueError(f"Cannot parse time: {time_str}")

    hour = int(match.group(1))
    minute = int(match.group(2))
    period = match.group(3).upper()

    if period == 'PM' and hour != 12:
        hour += 12
    elif period == 'AM' and hour == 12:
        hour = 0

    return (hour, minute)


def parse_date(date_str: str) -> datetime:
    """Parse date string like '1/12/2026' into datetime."""
    return datetime.strptime(date_str.strip(), '%m/%d/%Y')


def parse_course_block(block: str) -> Optional[dict]:
    """Parse a single course block into structured data."""
    lines = [line.strip() for line in block.strip().split('\n') if line.strip()]

    if len(lines) < 4:
        return None

    # Line 1: Course code and name
    course_line = lines[0]
    if ':' in course_line:
        code, name = course_line.split(':', 1)
        code = code.strip()
        name = name.strip()
    else:
        code = course_line
        name = ""

    # Line 2: Days and times (e.g., "M/W/F 11:00 AM - 11:50 AM")
    time_line = lines[1]
    time_match = re.match(r'([A-Za-z/]+)\s+(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)', time_line)
    if not time_match:
        print(f"Warning: Cannot parse time line: {time_line}")
        return None

    days = parse_days(time_match.group(1))
    start_time = parse_time(time_match.group(2))
    end_time = parse_time(time_match.group(3))

    # Line 3: Date range (e.g., "1/12/2026 - 5/8/2026")
    date_line = lines[2]
    date_match = re.match(r'(\d{1,2}/\d{1,2}/\d{4})\s*-\s*(\d{1,2}/\d{1,2}/\d{4})', date_line)
    if not date_match:
        print(f"Warning: Cannot parse date line: {date_line}")
        return None

    start_date = parse_date(date_match.group(1))
    end_date = parse_date(date_match.group(2))

    # Line 4: Location
    location = lines[3] if len(lines) > 3 else ""

    # Line 5: Type (optional)
    course_type = lines[4] if len(lines) > 4 else "Class"

    return {
        'code': code,
        'name': name,
        'days': days,
        'start_time': start_time,
        'end_time': end_time,
        'start_date': start_date,
        'end_date': end_date,
        'location': location,
        'type': course_type,
    }


def find_first_occurrence(start_date: datetime, weekday: int) -> datetime:
    """Find the first occurrence of a weekday on or after start_date."""
    days_ahead = weekday - start_date.weekday()
    if days_ahead < 0:
        days_ahead += 7
    return start_date + timedelta(days=days_ahead)


def format_datetime(dt: datetime, time_tuple: Tuple[int, int]) -> str:
    """Format datetime for ICS (local time)."""
    return dt.replace(hour=time_tuple[0], minute=time_tuple[1]).strftime('%Y%m%dT%H%M%S')


def format_date_for_exdate(dt: datetime, time_tuple: Tuple[int, int]) -> str:
    """Format datetime for EXDATE."""
    return dt.replace(hour=time_tuple[0], minute=time_tuple[1]).strftime('%Y%m%dT%H%M%S')


def generate_ics_event(course: dict, exclusions: List[datetime]) -> str:
    """Generate ICS VEVENT entries for a course (one per meeting day pattern)."""
    events = []

    for weekday_num, weekday_code in course['days']:
        # Find first class date for this weekday
        first_date = find_first_occurrence(course['start_date'], weekday_num)

        if first_date > course['end_date']:
            continue

        # Build RRULE
        until_date = course['end_date'].strftime('%Y%m%dT235959')
        rrule = f"RRULE:FREQ=WEEKLY;UNTIL={until_date};BYDAY={weekday_code}"

        # Build EXDATE list for this specific weekday
        exdates = []
        for exc_date in exclusions:
            if exc_date.weekday() == weekday_num:
                if course['start_date'] <= exc_date <= course['end_date']:
                    exdates.append(format_date_for_exdate(exc_date, course['start_time']))

        exdate_line = ""
        if exdates:
            exdate_line = f"EXDATE:{','.join(exdates)}\n"

        # Build event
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


def generate_ics(courses: List[dict], exclusions: List[datetime] = None) -> str:
    """Generate complete ICS file content."""
    if exclusions is None:
        exclusions = SPRING_2026_EXCLUSIONS

    events = []
    for course in courses:
        event = generate_ics_event(course, exclusions)
        if event:
            events.append(event)

    ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Widener Course Scheduler//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
X-WR-CALNAME:Course Schedule
{chr(10).join(events)}
END:VCALENDAR"""

    return ics_content


def parse_schedule(text: str) -> List[dict]:
    """Parse full schedule text into list of courses."""
    # Split by blank lines or by detecting course patterns
    # Courses are separated by entries starting with a course code pattern
    blocks = re.split(r'\n(?=[A-Z]{2,4}-\d{3})', text.strip())

    courses = []
    for block in blocks:
        if block.strip():
            course = parse_course_block(block)
            if course:
                courses.append(course)

    return courses


def main():
    print("=" * 60)
    print("Widener University Course Schedule to ICS Converter")
    print("=" * 60)
    print("\nPaste your course schedule below.")
    print("When finished, press Enter twice (blank line) to process.\n")
    print("Example format:")
    print("  PHIL-115-A: INTRO PHIL IDEAS")
    print("  M/W/F 11:00 AM - 11:50 AM")
    print("  1/12/2026 - 5/8/2026")
    print("  Kapelski Learning Center, 222B")
    print("  Lecture")
    print("  -1 / 25 / 0")
    print("\n" + "-" * 60)
    print("Paste schedule here:\n")

    lines = []
    empty_count = 0

    while True:
        try:
            line = input()
            if line.strip() == '':
                empty_count += 1
                if empty_count >= 2:
                    break
                lines.append(line)
            else:
                empty_count = 0
                lines.append(line)
        except EOFError:
            break

    schedule_text = '\n'.join(lines)

    if not schedule_text.strip():
        print("\nNo schedule provided. Exiting.")
        return

    print("\n" + "-" * 60)
    print("Parsing courses...")

    courses = parse_schedule(schedule_text)

    if not courses:
        print("No valid courses found. Please check the format.")
        return

    print(f"\nFound {len(courses)} course(s):")
    for course in courses:
        days_str = '/'.join(code for _, code in course['days'])
        print(f"  - {course['code']}: {course['name']}")
        print(f"    {days_str} {course['start_time'][0]:02d}:{course['start_time'][1]:02d}-{course['end_time'][0]:02d}:{course['end_time'][1]:02d}")

    print("\nExcluded dates (no classes):")
    for exc in SPRING_2026_EXCLUSIONS:
        print(f"  - {exc.strftime('%B %d, %Y (%A)')}")

    # Generate ICS
    ics_content = generate_ics(courses)

    # Save to file
    output_file = "course_schedule.ics"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(ics_content)

    print(f"\n{'=' * 60}")
    print(f"SUCCESS! Calendar file created: {output_file}")
    print(f"{'=' * 60}")
    print("\nTo import into Outlook:")
    print("  1. Double-click the .ics file, OR")
    print("  2. In Outlook: File > Open & Export > Import/Export")
    print("     > Import an iCalendar (.ics) file")
    print("\nNote: Choose 'Import' to add to existing calendar,")
    print("      or 'Open as New' for a separate calendar.")


if __name__ == '__main__':
    main()
