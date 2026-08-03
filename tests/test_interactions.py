from dajuzhi.interactions import DragTracker, PettingTracker, cursor_distance


def test_drag_starts_only_after_cursor_moves_more_than_five_pixels():
    tracker = DragTracker(threshold=5)
    tracker.press((10, 10))
    assert tracker.move((13, 14)) is False
    assert tracker.move((16, 10)) is True


def test_slow_hover_for_one_second_is_classified_as_petting():
    tracker = PettingTracker(required_duration=1.0, max_speed=50.0)
    tracker.enter(0.0, (10, 10))
    assert tracker.move(0.5, (20, 10)) is False
    assert tracker.move(1.0, (30, 10)) is True


def test_fast_hover_does_not_trigger_and_leave_resets_progress():
    tracker = PettingTracker(required_duration=1.0, max_speed=50.0)
    tracker.enter(0.0, (0, 0))
    assert tracker.move(0.5, (100, 0)) is False
    tracker.leave()
    tracker.enter(2.0, (0, 0))
    assert tracker.move(2.5, (5, 0)) is False


def test_cursor_distance_uses_euclidean_geometry():
    assert cursor_distance((0, 0), (90, 120)) == 150
    assert 150 <= cursor_distance((0, 0), (180, 240)) <= 300
    assert cursor_distance((0, 0), (301, 0)) > 300
