
import pytest
from app.database import db
from app.database.retrieval import get_teacher_schedule_across_timetables
from app.scheduling.engine import (
    find_teacher_schedule,
    find_teacher_at_time,
    find_class_schedule,
    find_room_at_time,
    detect_conflicts,
    find_free_slots,
    find_room_free_slots,
    find_section_free_slots,
    find_common_free_slots,
)


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    """Use a fresh temporary database for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_timetable.db")
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    db.initialize_database()
    return tmp_path / "test_timetable.db"


def add_entry(
    teacher="Dr Rao",
    subject="DBMS",
    class_name="CSE-A",
    day="Monday",
    start="09:00",
    end="10:00",
    room="Room 301",
    semester=None,
    section=None,
    review_status="verified",
    teachers=None,
    entry_type="class",
    subgroup=None,
    parallel_group=None,
    course_abbrev=None,
    timetable_id=None,
):
    entry = {
        "teacher_name": teacher,
        "teachers": teachers,
        "subject": subject,
        "class_name": class_name,
        "day": day,
        "start_time": start,
        "end_time": end,
        "room": room,
        "semester": semester,
        "section": section,
        "review_status": review_status,
        "entry_type": entry_type,
        "subgroup": subgroup,
        "parallel_group": parallel_group,
        "course_abbrev": course_abbrev,
        "timetable_id": timetable_id,
    }
    return db.insert_entry(entry)


def test_teacher_schedule_is_ordered_and_case_insensitive(test_database):
    add_entry(start="11:00", end="12:00", subject="Networks")
    add_entry(start="09:00", end="10:00", subject="DBMS")
    add_entry(day="Tuesday", start="13:00", end="14:00")

    result = find_teacher_schedule("  dr rao ", "monday")

    assert [entry["subject"] for entry in result] == ["DBMS", "Networks"]


def test_teacher_at_time_uses_start_inclusive_end_exclusive(test_database):
    add_entry(start="09:00", end="10:00")

    assert len(find_teacher_at_time("Dr Rao", "Monday", "09:00")) == 1
    assert len(find_teacher_at_time("Dr Rao", "Monday", "09:59")) == 1
    assert find_teacher_at_time("Dr Rao", "Monday", "10:00") == []


def test_class_and_room_lookup(test_database):
    add_entry(teacher="Dr Rao", class_name="CSE-A", room="Room 301")
    add_entry(
        teacher="Dr Sen",
        subject="Networks",
        class_name="CSE-B",
        start="10:00",
        end="11:00",
        room="Room 302",
    )

    assert len(find_class_schedule("cse-a", "monday")) == 1
    assert len(find_room_at_time("room 301", "Monday", "09:30")) == 1
    assert find_room_at_time("Room 301", "Monday", "10:00") == []


def test_detects_teacher_conflict(test_database):
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        room="Room 301",
        start="09:00",
        end="10:00",
    )
    add_entry(
        teacher="Dr Rao",
        subject="Networks",
        class_name="CSE-B",
        room="Room 302",
        start="09:30",
        end="10:30",
    )

    conflicts = detect_conflicts("Monday")

    assert len(conflicts) == 1
    assert "teacher" in conflicts[0]["conflict_types"]


def test_teacher_schedule_matches_associations_and_deduplicates(test_database):
    add_entry(
        teachers=[
            {"teacher_name": "Dr Sen", "initials": "DS"},
            {"teacher_name": "Dr Sen", "initials": "DS"},
        ],
    )

    assert len(find_teacher_schedule("Dr Sen", "Monday")) == 1
    assert len(find_teacher_schedule("DS", "Monday")) == 1
    assert len(find_teacher_schedule("Dr Rao", "Monday")) == 1
    assert len(
        get_teacher_schedule_across_timetables("Dr Sen", day="Monday")
    ) == 1


def test_parallel_subgroups_do_not_conflict(test_database):
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        subgroup="S1",
        parallel_group="lab-block",
        room="Room 301",
    )
    add_entry(
        teacher="Dr Sen",
        class_name="CSE-A",
        subgroup="S2",
        parallel_group="lab-block",
        room="Room 302",
    )

    assert detect_conflicts("Monday") == []


def test_different_subgroups_do_not_conflict_by_class_alone(test_database):
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        subgroup="S1",
        room="Room 301",
    )
    add_entry(
        teacher="Dr Sen",
        class_name="CSE-A",
        subgroup="S2",
        room="Room 302",
    )

    assert detect_conflicts("Monday") == []


def test_different_parallel_groups_still_conflict(test_database):
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        subgroup="S1",
        parallel_group="lab-block-1",
        room="Room 301",
    )
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        subgroup="S2",
        parallel_group="lab-block-2",
        room="Room 302",
    )

    conflicts = detect_conflicts("Monday")
    assert len(conflicts) == 1
    assert "teacher" in conflicts[0]["conflict_types"]


def test_identical_events_in_different_timetables_are_not_conflicts(
    test_database,
):
    add_entry(
        timetable_id="semester5_a",
        course_abbrev="OOAD",
        subject="Object Oriented Analysis",
        subgroup="S1",
    )
    add_entry(
        timetable_id="semester5_b",
        course_abbrev="OOAD",
        subject="Object Oriented Analysis",
        subgroup="S1",
    )

    assert detect_conflicts("Monday") == []


def test_null_activity_resources_are_safe_in_conflict_detection(test_database):
    add_entry(
        teacher=None,
        class_name="Industry event",
        room=None,
        entry_type="activity",
    )
    add_entry(
        teacher="Dr Rao",
        class_name="CSE-A",
        room="Room 301",
    )

    assert detect_conflicts("Monday") == []


def test_back_to_back_classes_are_not_a_conflict(test_database):
    add_entry(start="09:00", end="10:00", room="Room 301")
    add_entry(
        teacher="Dr Sen",
        class_name="CSE-B",
        room="Room 302",
        start="10:00",
        end="11:00",
    )

    assert detect_conflicts("Monday") == []


def test_free_slots_respect_working_hours(test_database):
    add_entry(start="10:00", end="11:00")
    add_entry(start="13:00", end="14:00")

    slots = find_free_slots(
        teacher_name="Dr Rao",
        day="Monday",
        min_duration_minutes=60,
        working_start="09:00",
        working_end="15:00",
    )

    assert slots == [
        {
            "start_time": "09:00",
            "end_time": "10:00",
            "duration_minutes": 60,
        },
        {
            "start_time": "11:00",
            "end_time": "13:00",
            "duration_minutes": 120,
        },
        {
            "start_time": "14:00",
            "end_time": "15:00",
            "duration_minutes": 60,
        },
    ]


def test_free_slots_reject_invalid_duration(test_database):
    with pytest.raises(ValueError, match="Minimum duration must be positive"):
        find_free_slots("Dr Rao", "Monday", min_duration_minutes=0)


def test_free_slots_respect_configured_breaks(test_database):
    add_entry(start="09:00", end="09:55")

    slots = find_free_slots(
        teacher_name="Dr Rao",
        day="Monday",
        min_duration_minutes=60,
        working_start="09:00",
        working_end="13:00",
        breaks=[
            ("10:50", "11:05"),
            ("12:55", "13:45"),
        ],
    )

    assert slots == [
        {
            "start_time": "11:05",
            "end_time": "12:55",
            "duration_minutes": 110,
        }
    ]

def test_room_free_slots(test_database):
    add_entry(start="10:00", end="11:00", room="Room 301")
    add_entry(start="13:00", end="14:00", room="Room 301")

    slots = find_room_free_slots(
        "Room 301",
        "Monday",
        working_start="09:00",
        working_end="15:00",
    )

    assert slots == [
        {"start_time": "09:00", "end_time": "10:00", "duration_minutes": 60},
        {"start_time": "11:00", "end_time": "13:00", "duration_minutes": 120},
        {"start_time": "14:00", "end_time": "15:00", "duration_minutes": 60},
    ]


def test_section_free_slots(test_database):
    add_entry(class_name="CSE-A", start="10:00", end="11:00")

    slots = find_section_free_slots(
        "CSE-A",
        "Monday",
        working_start="09:00",
        working_end="12:00",
    )

    assert slots == [
        {"start_time": "09:00", "end_time": "10:00", "duration_minutes": 60},
        {"start_time": "11:00", "end_time": "12:00", "duration_minutes": 60},
    ]


def test_common_free_slots_for_teachers(test_database):
    add_entry(teacher="Dr Rao", start="09:00", end="10:00")
    add_entry(teacher="Dr Sen", start="10:00", end="11:00")

    slots = find_common_free_slots(
        ["Dr Rao", "Dr Sen"],
        "teacher",
        "Monday",
        working_start="09:00",
        working_end="13:00",
    )

    assert slots == [
        {"start_time": "11:00", "end_time": "13:00", "duration_minutes": 120}
    ]


def test_common_free_slots_count_every_spelling_of_a_teacher(test_database):
    add_entry(teacher="MAMTHA A", start="09:00", end="10:00")
    add_entry(teacher="MAMATHA A", start="10:00", end="11:00")
    add_entry(teacher="Dr Sen", start="11:00", end="12:00")

    slots = find_common_free_slots(
        [["MAMTHA A", "MAMATHA A"], "Dr Sen"],
        "teacher",
        "Monday",
        working_start="09:00",
        working_end="13:00",
    )

    assert slots == [
        {"start_time": "12:00", "end_time": "13:00", "duration_minutes": 60},
    ]


def test_common_free_slots_ignore_lateral_entry_sessions(test_database):
    add_entry(
        class_name="CSE-A", start="09:00", end="10:00", entry_type="lateral_entry"
    )
    add_entry(class_name="CSE-B", start="11:00", end="12:00")

    slots = find_common_free_slots(
        ["CSE-A", "CSE-B"],
        "section",
        "Monday",
        working_start="09:00",
        working_end="13:00",
    )

    assert slots == [
        {"start_time": "09:00", "end_time": "11:00", "duration_minutes": 120},
        {"start_time": "12:00", "end_time": "13:00", "duration_minutes": 60},
    ]


def test_common_free_slots_for_sections(test_database):
    add_entry(class_name="CSE-A", start="09:00", end="10:00")
    add_entry(class_name="CSE-B", start="10:00", end="11:00")

    slots = find_common_free_slots(
        ["CSE-A", "CSE-B"],
        "section",
        "Monday",
        working_start="09:00",
        working_end="13:00",
    )

    assert slots == [
        {"start_time": "11:00", "end_time": "13:00", "duration_minutes": 120}
    ]


def test_common_free_slots_respect_semester(test_database):
    add_entry(
        teacher="Dr Rao",
        start="09:00",
        end="10:00",
        semester=3,
    )
    add_entry(
        teacher="Dr Sen",
        start="10:00",
        end="11:00",
        semester=3,
    )

    # These Semester 5 entries must not affect the result.
    add_entry(
        teacher="Dr Rao",
        start="11:00",
        end="12:00",
        semester=5,
    )
    add_entry(
        teacher="Dr Sen",
        start="11:00",
        end="12:00",
        semester=5,
    )

    slots = find_common_free_slots(
        ["Dr Rao", "Dr Sen"],
        "teacher",
        "Monday",
        semester=3,
        working_start="09:00",
        working_end="13:00",
    )

    assert slots == [
        {"start_time": "11:00", "end_time": "13:00", "duration_minutes": 120}
    ]


def test_unverified_records_excluded_by_default(test_database):
    add_entry(
        teacher="Dr Rao",
        start="09:00",
        end="10:00",
        review_status="needs_review",
    )

    slots = find_free_slots(
        "Dr Rao",
        "Monday",
        working_start="09:00",
        working_end="11:00",
    )

    assert slots == [
        {"start_time": "09:00", "end_time": "11:00", "duration_minutes": 120}
    ]


def test_elective_options_and_lateral_entry_are_not_class_clashes(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "clash.db")
    db.initialize_database()
    for subject, entry_type, teacher, room in (
        ("NOSQL", "elective", "A", "LHC 301"),
        ("PE", "elective", "B", "CSE LAB 3"),
        ("AM31", "lateral_entry", None, "AB 701"),
    ):
        db.insert_entry({
            "subject": subject, "teacher_name": teacher, "class_name": "5B",
            "day": "Thursday", "start_time": "13:45", "end_time": "14:40",
            "room": room, "entry_type": entry_type, "review_status": "verified",
            "timetable_id": "t5b",
        })
    from app.scheduling.engine import detect_conflicts
    assert detect_conflicts(day="Thursday") == []


def test_lateral_entry_shared_by_sections_is_not_a_room_clash(test_database):
    for section in ("3A", "3B", "3C"):
        add_entry(
            teacher=None, subject="AM31 (Lateral Entry)", class_name=section,
            day="Friday", start="13:45", end="16:30", room="AB 701 & AB702",
            entry_type="lateral_entry", timetable_id=f"tt_{section}",
        )

    assert detect_conflicts() == []


def test_open_elective_labelled_elective_has_no_teacher_or_room_clash(test_database):
    add_entry(
        teacher="BRUNDA G", subject="INSTITUTIONAL OPEN ELECTIVE",
        class_name="7A", room="CSE LAB3", entry_type="elective",
        timetable_id="tt_7a",
    )
    add_entry(
        teacher="BRUNDA G", subject="INSTITUTIONAL OPEN ELECTIVE",
        class_name="7B", room="LHC 513", entry_type="elective",
        timetable_id="tt_7b",
    )
    add_entry(
        teacher="Dr Mallegowda M", subject="Full Stack Lab", class_name="5B",
        room="CSE LAB 3", entry_type="lab", timetable_id="tt_5b",
    )

    assert detect_conflicts() == []


def test_placeholder_teacher_is_not_one_person(test_database):
    for section, room in (("3A", "LHC 301"), ("3B", "LHC 303")):
        add_entry(
            teacher="INDUSTRY EXPERT", subject="Skill Lab-II", class_name=section,
            day="Saturday", room=room, entry_type="lab", timetable_id=f"tt_{section}",
        )

    assert detect_conflicts() == []


def test_shared_lab_teacher_is_still_a_clash(test_database):
    add_entry(
        teacher="Dr Devaraju B M", subject="DCN Lab", class_name="5C",
        room="CSE LAB2", entry_type="lab", timetable_id="tt_5c",
        teachers=[{"teacher_name": "Dr Devaraju B M", "initials": "DBM"},
                  {"teacher_name": "Rajesh J", "initials": "RJ"}],
    )
    add_entry(
        teacher="Dr Sangeetha J", subject="Gen AI Lab", class_name="7C",
        room="CSE LAB 4", entry_type="lab", timetable_id="tt_7c",
        teachers=[{"teacher_name": "Dr Sangeetha J", "initials": "SJ"},
                  {"teacher_name": "Rajesh J", "initials": "RJ"}],
    )

    conflicts = detect_conflicts()
    assert len(conflicts) == 1
    assert conflicts[0]["conflict_types"] == ["teacher"]
