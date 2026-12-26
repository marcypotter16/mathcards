#version 330
in vec2 fragTexCoord;
uniform sampler2D texture0;
out vec4 finalColor;

void main() {
    vec2 stepUV = vec2(6.5) / vec2(textureSize(texture0, 0));
    vec4 sum = vec4(0.0);
    float total = 0.0;
    for (int x = -2; x <= 2; ++x) {
        for (int y = -2; y <= 2; ++y) {
            float w = exp(-0.4 * float(x*x + y*y));
            sum += w * texture(texture0, fragTexCoord + vec2(x,y) * stepUV);
            total += w;
        }
    }
    finalColor = sum / total;
}
