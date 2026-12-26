"""Shared filtering and supersampling for the game and graphical checks."""

import pyray as rl

from mathcards.card_manager import canvas_viewport

SCENE_SCALE = 2
FONT_SIZE = 96


def create_scene_target(width: int, height: int):
    # Window MSAA does not multisample LoadRenderTexture's framebuffer.
    target = rl.load_render_texture(width * SCENE_SCALE, height * SCENE_SCALE)
    rl.set_texture_filter(target.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    return target


def render_scene(target, renderer, *, foreground=None):
    rl.begin_texture_mode(target)
    rl.begin_mode_2d(rl.Camera2D(rl.Vector2(0, 0), rl.Vector2(0, 0), 0, SCENE_SCALE))
    try:
        renderer.render()
        if foreground is not None:
            foreground()
    finally:
        rl.end_mode_2d()
        rl.end_texture_mode()


def present_overlay(target, blur, window_size, canvas_size, draw, *, fullscreen_background=False):
    x, y, scale = canvas_viewport(window_size, canvas_size)
    width, height = canvas_size
    background = (rl.Rectangle(0, 0, *window_size) if fullscreen_background else
                  rl.Rectangle(x, y, width * scale, height * scale))
    rl.begin_drawing()
    rl.clear_background(rl.Color(12, 18, 24, 255))
    rl.begin_shader_mode(blur)
    rl.draw_texture_pro(
        target.texture, rl.Rectangle(0, 0, target.texture.width, -target.texture.height),
        background, rl.Vector2(0, 0), 0, rl.WHITE,
    )
    rl.end_shader_mode()
    rl.begin_mode_2d(rl.Camera2D(rl.Vector2(x, y), rl.Vector2(0, 0), 0, scale))
    rl.draw_rectangle(0, 0, width, height, rl.Color(8, 14, 20, 115))
    draw()
    rl.end_mode_2d()
    rl.end_drawing()
