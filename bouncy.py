from math import ceil, sqrt

import pyray as rl

from mathematics.vector import Vector2

BALL_RADIUS = 10.0
BOUNCE_DAMPING = 0.8


def bounce(position, velocity, rect, radius=BALL_RADIUS):
    """Resolve a circle's contact with one axis-aligned rectangle."""
    left, top = rect.x, rect.y
    right, bottom = left + rect.width, top + rect.height
    nearest = Vector2(max(left, min(position.x, right)), max(top, min(position.y, bottom)))
    offset = position - nearest
    distance_squared = offset.dot(offset)
    if distance_squared > radius * radius:
        return position, velocity
    if distance_squared > 0:
        distance = sqrt(distance_squared)
        normal = offset / distance
        overlap = radius - distance
    else:
        # A center inside the rectangle has no offset. Use its nearest face.
        face_distance, normal = min(
            (
                (position.x - left, Vector2(-1, 0)),
                (right - position.x, Vector2(1, 0)),
                (position.y - top, Vector2(0, -1)),
                (bottom - position.y, Vector2(0, 1)),
            ),
            key=lambda face: face[0],
        )
        overlap = radius + face_distance

    position = position + overlap * normal
    inward_speed = velocity.dot(normal)
    if inward_speed < 0:
        velocity = velocity - 2 * inward_speed * normal
    return position, velocity * BOUNCE_DAMPING


def step_ball(position, velocity, gravity, rectangles, dt):
    # Keep each move shorter than the radius, even during a slow frame.
    travel = (velocity.mag() + gravity.mag() * dt) * dt
    steps = max(1, ceil(travel / (BALL_RADIUS / 2)))
    step = dt / steps
    for _ in range(steps):
        velocity = velocity + gravity * step
        position = position + velocity * step
        for rect in rectangles:
            position, velocity = bounce(position, velocity, rect)
    return position, velocity


def main():
    rl.init_window(1000, 400, "Bouncy")
    rl.set_target_fps(60)
    position = Vector2(BALL_RADIUS, BALL_RADIUS)
    velocity = Vector2(80, 0)
    gravity = Vector2(0, 60)
    rectangles = [
        rl.Rectangle(100, 100, 300, 100),
        rl.Rectangle(10, 380, 980, 10),
    ]
    try:
        while not rl.window_should_close():
            position, velocity = step_ball(position, velocity, gravity, rectangles, rl.get_frame_time())
            rl.begin_drawing()
            rl.clear_background(rl.BLACK)
            for rect in rectangles:
                rl.draw_rectangle_rec(rect, rl.GRAY)
            rl.draw_circle_v(position.raylib_ref, BALL_RADIUS, rl.RAYWHITE)
            rl.end_drawing()
    finally:
        rl.close_window()


if __name__ == "__main__":
    main()
