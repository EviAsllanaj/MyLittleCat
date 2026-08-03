from dajuzhi.physics import DropPhysics, MovementController


def test_walk_step_moves_toward_target_without_overshooting():
    controller = MovementController(min_x=0, max_x=1720)
    assert controller.step(100, 105, 2) == (102, 1, False)
    assert controller.step(104, 105, 2) == (105, 1, True)
    assert controller.step(101, 95, 2) == (99, -1, False)


def test_movement_is_clamped_to_screen_edges():
    controller = MovementController(min_x=0, max_x=1720)
    assert controller.step(0, -50, 5) == (0, -1, True)
    assert controller.step(1720, 1800, 5) == (1720, 1, True)


def test_drop_accelerates_and_lands_after_one_bounce():
    drop = DropPhysics(ground_y=800, gravity=2, bounce_height=10)
    drop.start(790)

    y, landed = drop.step()
    assert (y, landed) == (792, False)
    y, landed = drop.step()
    assert (y, landed) == (796, False)
    y, landed = drop.step()
    assert y == 790
    assert landed is False

    for _ in range(20):
        y, landed = drop.step()
        if landed:
            break

    assert (y, landed) == (800, True)
    assert drop.active is False
