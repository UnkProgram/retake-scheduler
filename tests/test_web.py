"""Тесты отображения страниц."""
from scheduler.api.conflicts import Conflict
from scheduler.core.models import Room, Slot, Teacher
from scheduler.web.render import render_template

ROW = {
    "exam_id": 1, "slot_id": 1, "room_id": 1, "Дата": "2026-12-14", "Начало": "09:00",
    "Конец": "10:00", "Аудитория": "A-101", "Предмет": "БД", "Комиссия": "Иванов",
    "Студенты": "Аня",
}


def schedule_page(rows=(ROW,), conflicts=()):
    return render_template(
        "schedule.html", rows=list(rows), conflicts=list(conflicts),
        slots=[Slot(1, "2026-12-14", "09:00", "10:00")], rooms=[Room(1, "A-101", 20)],
        teachers=[Teacher(1, "Иванов")], filters={"teacher": "", "room": "", "student": ""},
    )


def test_index_shows_statistics():
    html = render_template("index.html", stats={"Слоты": 18})
    assert "Слоты" in html and "18" in html


def test_index_has_import_and_generate_buttons():
    html = render_template("index.html", stats={})
    assert "btn-import" in html and "btn-generate" in html


def test_schedule_shows_rows():
    html = schedule_page()
    assert "БД" in html and "09:00–10:00" in html


def test_schedule_without_rows_shows_hint():
    assert "Расписание пока пусто" in schedule_page(rows=())


def test_conflicts_are_displayed():
    html = schedule_page(conflicts=[Conflict("room_overlap", "Аудитория занята", (1,))])
    assert "Аудитория занята" in html


def test_user_data_is_escaped():
    row = dict(ROW, Предмет="<script>alert(1)</script>")
    html = schedule_page(rows=[row])
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
