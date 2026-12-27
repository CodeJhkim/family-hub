from datetime import date, datetime, time, timedelta, timezone

from .calendar import SEOUL, WEEKDAYS


def local_fields(event):
    return {
        "title": event.title,
        "start_at": event.start_at.isoformat(),
        "end_at": event.end_at.isoformat(),
        "is_all_day": event.is_all_day,
        "recurrence_rule": event.recurrence_rule,
        "recurrence_until": event.recurrence_until,
    }


def google_fields(fields):
    all_day = fields["is_all_day"]
    result = {"summary": fields["title"], "recurrence": []}
    for name in ("start", "end"):
        stamp = datetime.fromisoformat(fields[f"{name}_at"])
        result[name] = (
            {"date": stamp.date().isoformat(), "dateTime": None, "timeZone": None} if all_day
            else {"date": None, "dateTime": stamp.replace(tzinfo=SEOUL).isoformat(), "timeZone": SEOUL.key}
        )
    if fields["recurrence_rule"]:
        rule = f"RRULE:{fields['recurrence_rule']}"
        if fields["recurrence_until"]:
            until = date.fromisoformat(fields["recurrence_until"])
            if all_day:
                rule += f";UNTIL={until:%Y%m%d}"
            else:
                cutoff = datetime.combine(until, time(23, 59, 59), SEOUL).astimezone(timezone.utc)
                rule += f";UNTIL={cutoff:%Y%m%dT%H%M%SZ}"
        result["recurrence"] = [rule]
    return result


def read_rule(items, start, all_day):
    if not items:
        return None, None
    if len(items) != 1 or not items[0].startswith("RRULE:"):
        raise ValueError("unsupported_recurrence")
    parts = items[0][6:].split(";")
    args = dict(part.split("=", 1) for part in parts)
    if len(args) != len(parts):
        raise ValueError("unsupported_recurrence")
    frequency = args.pop("FREQ", None)
    until = args.pop("UNTIL", None)
    if args.pop("WKST", "MO") not in WEEKDAYS or args.pop("INTERVAL", "1") != "1":
        raise ValueError("unsupported_recurrence")
    rule = f"FREQ={frequency}"
    if frequency == "WEEKLY":
        byday = set(args.pop("BYDAY", WEEKDAYS[start.weekday()]).split(","))
        if not byday or not byday <= set(WEEKDAYS):
            raise ValueError("unsupported_recurrence")
        rule += ";BYDAY=" + ",".join(day for day in WEEKDAYS if day in byday)
    elif frequency == "MONTHLY":
        day = int(args.pop("BYMONTHDAY", str(start.day)))
        if day not in {-1, start.day}:
            raise ValueError("unsupported_recurrence")
        rule += f";BYMONTHDAY={day}"
    elif frequency not in {"DAILY", "YEARLY"}:
        raise ValueError("unsupported_recurrence")
    if args:
        raise ValueError("unsupported_recurrence")
    if until:
        if all_day:
            until = datetime.strptime(until, "%Y%m%d").date().isoformat()
        else:
            cutoff = datetime.strptime(until, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            cutoff = cutoff.astimezone(SEOUL)
            # Local recurrence end dates include the whole end day.
            if cutoff.time() < start.time():
                cutoff -= timedelta(days=1)
            until = cutoff.date().isoformat()
    return rule, until


def read_google(event):
    if event.get("eventType", "default") != "default" or event.get("attendees"):
        raise ValueError("unsupported_google_event")
    start_info, end_info = event["start"], event["end"]
    all_day = bool(start_info.get("date"))
    if all_day:
        start, end = (datetime.combine(date.fromisoformat(info["date"]), time.min) for info in (start_info, end_info))
    else:
        if event.get("recurrence") and start_info.get("timeZone") != SEOUL.key:
            raise ValueError("unsupported_recurrence_timezone")
        aware_times = [datetime.fromisoformat(info["dateTime"]) for info in (start_info, end_info)]
        if any(stamp.tzinfo is None for stamp in aware_times):
            raise ValueError("missing_timezone")
        start, end = (stamp.astimezone(SEOUL).replace(tzinfo=None) for stamp in aware_times)
    title = event.get("summary", "")
    if end <= start or not title.strip() or len(title) > 200:
        raise ValueError("invalid_google_event")
    rule, until = read_rule(event.get("recurrence"), start, all_day)
    if until and date.fromisoformat(until) < start.date():
        raise ValueError("invalid_recurrence_end")
    return {
        "title": title, "start_at": start.isoformat(), "end_at": end.isoformat(),
        "is_all_day": all_day, "recurrence_rule": rule, "recurrence_until": until,
    }
