"""Shared filtering and supersampling for the game and graphical checks."""

import pyray as rl

SCENE_SCALE = 2
FONT_SIZE = 96


def create_scene_target(width: int, height: int):
    # Window MSAA does not multisample LoadRenderTexture's framebuffer.
    target = rl.load_render_texture(width * SCENE_SCALE, height * SCENE_SCALE)
    rl.set_texture_filter(target.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    return target


def render_scene(target, renderer):
    rl.begin_texture_mode(target)
    rl.begin_mode_2d(rl.Camera2D(rl.Vector2(0, 0), rl.Vector2(0, 0), 0, SCENE_SCALE))
    try:
        renderer.render()
    finally:
        rl.end_mode_2d()
        rl.end_texture_mode()
