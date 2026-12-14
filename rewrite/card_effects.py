"""The original hover glow/tilt shader, adapted to CardVisual and logical input."""

from dataclasses import dataclass
from pathlib import Path

import pyray as rl


@dataclass
class HoverEffect:
    yaw: float = 0.0
    pitch: float = 0.0
    glow: float = 0.0
    inset: float = 0.0


class CardEffects:
    def __init__(self):
        source = Path(__file__).with_name("shaders")
        self.shader = rl.load_shader(str(source / "glow.vs"), str(source / "glow.fs"))
        names = ("glowColor", "glowWidth", "textureSize", "y_rot", "x_rot",
                 "fov", "inset", "cardCenter", "cardSize")
        self.locations = {name: rl.get_shader_location(self.shader, name) for name in names}
        if any(location < 0 for location in self.locations.values()):
            rl.unload_shader(self.shader)
            raise RuntimeError("Card shader did not compile with the expected uniforms")
        self.states: dict[int, HoverEffect] = {}

    def _uniform(self, name, values, kind):
        # pyray requires real CFFI pointers for shader uniforms.
        pointer = rl.ffi.new("float *", values[0]) if len(values) == 1 else rl.ffi.new(f"float[{len(values)}]", values)
        rl.set_shader_value(self.shader, self.locations[name], pointer, kind)

    def draw(self, card, *, hovered, pointer, dt):
        state = self.states.get(card.card_id)
        if state is None and not hovered:
            card.draw()
            return
        if state is None:
            state = self.states[card.card_id] = HoverEffect()
        pose = card.pose
        yaw = pitch = 0.0
        if hovered and pointer is not None:
            nx = max(-1, min(1, (pointer[0] - pose.x) * 2 / (card.WIDTH * pose.scale)))
            ny = max(-1, min(1, (pointer[1] - pose.y) * 2 / (card.HEIGHT * pose.scale)))
            yaw, pitch = -nx * 10, ny * 10
        blend = min(1.0, max(0, dt) * 12)
        state.yaw += (yaw - state.yaw) * blend
        state.pitch += (pitch - state.pitch) * blend
        state.glow += ((0.6 if hovered else 0) - state.glow) * blend
        state.inset += ((0.04 if hovered else 0) - state.inset) * blend
        if not hovered and max(abs(state.yaw), abs(state.pitch), state.glow, state.inset) < 0.005:
            self.states.pop(card.card_id)
            card.draw()
            return

        scalar = rl.ShaderUniformDataType.SHADER_UNIFORM_FLOAT
        vec2 = rl.ShaderUniformDataType.SHADER_UNIFORM_VEC2
        vec4 = rl.ShaderUniformDataType.SHADER_UNIFORM_VEC4
        rgb = card.signature[4]
        texture = card.face.texture
        self._uniform("glowColor", [channel / 255 for channel in rgb] + [state.glow], vec4)
        self._uniform("glowWidth", [5.0 * card.TEXTURE_SCALE], scalar)
        self._uniform("textureSize", [texture.width, texture.height], vec2)
        self._uniform("y_rot", [state.yaw], scalar)
        self._uniform("x_rot", [state.pitch], scalar)
        self._uniform("fov", [20.0], scalar)
        self._uniform("inset", [state.inset], scalar)
        self._uniform("cardCenter", [pose.x, pose.y], vec2)
        self._uniform("cardSize", [card.texture_width * pose.scale, card.texture_height * pose.scale], vec2)
        card.draw_shadow()
        rl.begin_shader_mode(self.shader)
        card.draw_face()
        rl.end_shader_mode()

    def retain(self, card_ids):
        self.states = {cid: state for cid, state in self.states.items() if cid in card_ids}

    def unload(self):
        rl.unload_shader(self.shader)
