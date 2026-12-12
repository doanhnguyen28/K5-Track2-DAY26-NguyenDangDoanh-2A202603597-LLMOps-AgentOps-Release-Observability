"""B1 — test tự viết cho StickyRouter (canary giữ nguyên bundle theo session)."""

from lab.canary import StickyRouter


def _sessions(n=400):
    return [f"TICKET-{i:04d}" for i in range(n)]


def test_ramp_up_never_moves_open_sessions():
    """Tăng 5% -> 25% -> 50%: session đã mở giữ nguyên cohort ở mọi lượt sau.

    Nếu assign() bốc thăm lại theo tỉ lệ hiện tại, các session 'stable' có bucket trong [5, 50)
    sẽ nhảy sang 'canary' khi tăng tỉ lệ -> test này fail.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in _sessions()}
    assert "canary" in first.values() and "stable" in first.values()
    for pct in (25, 50, 100):
        r.set_percent(pct)
        for s, cohort in first.items():
            assert r.assign(s) == cohort, f"{s} đổi cohort khi tăng lên {pct}%"


def test_ramp_down_also_sticky():
    """Giảm tỉ lệ về 0 cũng không được kéo session canary đang mở về stable giữa chừng."""
    r = StickyRouter()
    r.set_percent(50)
    canary = [s for s in _sessions() if r.assign(s) == "canary"]
    assert canary
    r.set_percent(0)
    assert all(r.assign(s) == "canary" for s in canary)


def test_new_sessions_follow_current_percent():
    """Session mới dùng tỉ lệ hiện tại: tỉ lệ canary xấp xỉ percent (hash ổn định, không phải bốc thăm)."""
    r = StickyRouter()
    r.set_percent(25)
    got = [r.assign(s) for s in _sessions(2000)]
    share = got.count("canary") / len(got)
    assert 0.20 < share < 0.30
    # Cùng session_id ở router khác (cùng salt) -> cùng cohort: quyết định là hàm của session_id.
    r2 = StickyRouter()
    r2.set_percent(25)
    assert all(r2.assign(s) == c for s, c in zip(_sessions(2000), got))


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(25)
    opened = {s: r.assign(s) for s in _sessions(200)}
    expected_drain = sorted(s for s, c in opened.items() if c == "canary")
    drained = r.abort()
    assert drained == expected_drain                     # đúng danh sách, sắp xếp tăng dần
    assert r.aborted and r.canary_percent == 0
    # Session canary đang mở vẫn giữ cohort cũ cho tới khi đóng (drain có kiểm soát).
    assert all(r.assign(s) == "canary" for s in drained)
    # Session mới sau abort luôn stable, kể cả khi bucket thấp và có ai đó set lại percent.
    r.set_percent(100)
    assert all(r.assign(f"NEW-{i}") == "stable" for i in range(200))


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("T-1") == "canary"
    r.end_session("T-1")
    r.set_percent(0)
    assert r.assign("T-1") == "stable"   # ticket mới cùng id được gán lại từ đầu
