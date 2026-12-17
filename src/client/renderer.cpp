#include "renderer.hpp"

#include <cmath>
#include <cstring>

namespace fb {

// ---------------------------------------------------------------------------
// Matrices (column-major)
// ---------------------------------------------------------------------------

Mat4 mat4_identity() {
    Mat4 r{};
    r.m[0] = r.m[5] = r.m[10] = r.m[15] = 1.0f;
    return r;
}

Mat4 mat4_mul(const Mat4& a, const Mat4& b) {
    Mat4 c{};
    for (int col = 0; col < 4; ++col) {
        for (int row = 0; row < 4; ++row) {
            float s = 0.0f;
            for (int k = 0; k < 4; ++k) s += a.m[k * 4 + row] * b.m[col * 4 + k];
            c.m[col * 4 + row] = s;
        }
    }
    return c;
}

Mat4 mat4_perspective(float fovy, float aspect, float zn, float zf) {
    Mat4 p{};
    const float f = 1.0f / std::tan(fovy * 0.5f);
    p.m[0] = f / aspect;
    p.m[5] = f;
    p.m[10] = (zf + zn) / (zn - zf);
    p.m[11] = -1.0f;
    p.m[14] = (2.0f * zf * zn) / (zn - zf);
    return p;
}

Mat4 mat4_view(const Vec3& eye, float yaw_deg, float pitch_deg) {
    const Vec3 f = forward_from_angles(yaw_deg, pitch_deg);
    const Vec3 r = right_from_yaw(yaw_deg);
    const Vec3 u = cross(f, r);
    Mat4 v = mat4_identity();
    v.m[0] = r.x;  v.m[4] = r.y;  v.m[8] = r.z;   v.m[12] = -dot(r, eye);
    v.m[1] = u.x;  v.m[5] = u.y;  v.m[9] = u.z;   v.m[13] = -dot(u, eye);
    v.m[2] = -f.x; v.m[6] = -f.y; v.m[10] = -f.z; v.m[14] = dot(f, eye);
    return v;
}

Mat4 mat4_ortho_pixels(float w, float h) {
    Mat4 o = mat4_identity();
    o.m[0] = 2.0f / w;
    o.m[5] = -2.0f / h;
    o.m[10] = 0.0f;
    o.m[12] = -1.0f;
    o.m[13] = 1.0f;
    o.m[14] = 0.0f;
    return o;
}

// ---------------------------------------------------------------------------
// Renderer
// ---------------------------------------------------------------------------

namespace {

const char* kVertexShader = R"(#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec3 aColor;
uniform mat4 uMVP;
out vec3 vNormal;
out vec3 vColor;
void main() {
    gl_Position = uMVP * vec4(aPos, 1.0);
    vNormal = aNormal;
    vColor = aColor;
}
)";

const char* kFragmentShader = R"(#version 330 core
in vec3 vNormal;
in vec3 vColor;
out vec4 FragColor;
uniform vec3 uLightDir;
void main() {
    float ndl = max(dot(normalize(vNormal), normalize(uLightDir)), 0.0);
    vec3 c = vColor * (0.45 + 0.55 * ndl);
    FragColor = vec4(c, 1.0);
}
)";

GLuint compile(GLenum type, const char* src, std::string* err) {
    GLuint s = fbgl::api.CreateShader(type);
    fbgl::api.ShaderSource(s, 1, &src, nullptr);
    fbgl::api.CompileShader(s);
    GLint ok = 0;
    fbgl::api.GetShaderiv(s, fbgl::GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[1024] = {0};
        fbgl::api.GetShaderInfoLog(s, sizeof(log), nullptr, log);
        if (err) *err = std::string("shader compile failed: ") + log;
        fbgl::api.DeleteShader(s);
        return 0;
    }
    return s;
}

Vec3 rgb(uint32_t c) {
    return Vec3(float((c >> 16) & 0xFF) / 255.0f, float((c >> 8) & 0xFF) / 255.0f, float(c & 0xFF) / 255.0f);
}

// 5x7 bitmap glyphs, 7 rows of 5 characters.
const char* glyph(char c) {
    switch (c) {
        case '0': return "01110100011001110101110011000101110";
        case '1': return "00100011000010000100001000010001110";
        case '2': return "01110100010000100010001000100011111";
        case '3': return "11110000010000101110000010000111110";
        case '4': return "00010001100101010010111110001000010";
        case '5': return "11111100001111000001000011000101110";
        case '6': return "00110010001000011110100011000101110";
        case '7': return "11111000010001000100010000100001000";
        case '8': return "01110100011000101110100011000101110";
        case '9': return "01110100011000101111000010001001100";
        case 'A': return "01110100011000111111100011000110001";
        case 'B': return "11110100011000111110100011000111110";
        case 'C': return "01110100011000010000100001000101110";
        case 'D': return "11100100101000110001100011001011100";
        case 'E': return "11111100001000011110100001000011111";
        case 'F': return "11111100001000011110100001000010000";
        case 'G': return "01110100011000010111100011000101111";
        case 'H': return "10001100011000111111100011000110001";
        case 'I': return "01110001000010000100001000010001110";
        case 'J': return "00111000100001000010000101001001100";
        case 'K': return "10001100101010011000101001001010001";
        case 'L': return "10000100001000010000100001000011111";
        case 'M': return "10001110111010110101100011000110001";
        case 'N': return "10001110011010110011100011000110001";
        case 'O': return "01110100011000110001100011000101110";
        case 'P': return "11110100011000111110100001000010000";
        case 'Q': return "01110100011000110001101011001001101";
        case 'R': return "11110100011000111110101001001010001";
        case 'S': return "01111100001000001110000010000111110";
        case 'T': return "11111001000010000100001000010000100";
        case 'U': return "10001100011000110001100011000101110";
        case 'V': return "10001100011000110001100010101000100";
        case 'W': return "10001100011000110101101011101110001";
        case 'X': return "10001100010101000100010101000110001";
        case 'Y': return "10001100010101000100001000010000100";
        case 'Z': return "11111000010001000100010001000011111";
        case '.': return "00000000000000000000000000110001100";
        case ':': return "00000001100011000000001100011000000";
        case '-': return "00000000000000011111000000000000000";
        case '/': return "00001000100001000100010001000010000";
        case '!': return "00100001000010000100001000000000100";
        case '>': return "10000010000010000010000100001000010";
        case '<': return "00001000100010000100001000100010000";
        case '%': return "11001110100001000100010001011100110";
        case '+': return "00000001000010011111001000010000000";
        case '(': return "00010001000100001000010000010000010";
        case ')': return "01000001000001000010000100010001000";
        case '?': return "01110100010000100010001000000000100";
        case '=': return "00000000001111100000111110000000000";
        default: return nullptr;
    }
}

}  // namespace

bool Renderer::init(std::string* err) {
    GLuint vs = compile(fbgl::GL_VERTEX_SHADER, kVertexShader, err);
    if (!vs) return false;
    GLuint fs = compile(fbgl::GL_FRAGMENT_SHADER, kFragmentShader, err);
    if (!fs) {
        fbgl::api.DeleteShader(vs);
        return false;
    }
    prog_ = fbgl::api.CreateProgram();
    fbgl::api.AttachShader(prog_, vs);
    fbgl::api.AttachShader(prog_, fs);
    fbgl::api.LinkProgram(prog_);
    fbgl::api.DeleteShader(vs);
    fbgl::api.DeleteShader(fs);
    GLint ok = 0;
    fbgl::api.GetProgramiv(prog_, fbgl::GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[1024] = {0};
        fbgl::api.GetProgramInfoLog(prog_, sizeof(log), nullptr, log);
        if (err) *err = std::string("program link failed: ") + log;
        return false;
    }
    u_mvp_ = fbgl::api.GetUniformLocation(prog_, "uMVP");
    u_light_ = fbgl::api.GetUniformLocation(prog_, "uLightDir");

    fbgl::api.GenVertexArrays(1, &vao_);
    fbgl::api.GenBuffers(1, &vbo_);
    fbgl::api.BindVertexArray(vao_);
    fbgl::api.BindBuffer(fbgl::GL_ARRAY_BUFFER, vbo_);
    fbgl::api.EnableVertexAttribArray(0);
    fbgl::api.VertexAttribPointer(0, 3, fbgl::GL_FLOAT, fbgl::GL_FALSE, sizeof(Vertex), reinterpret_cast<void*>(0));
    fbgl::api.EnableVertexAttribArray(1);
    fbgl::api.VertexAttribPointer(1, 3, fbgl::GL_FLOAT, fbgl::GL_FALSE, sizeof(Vertex), reinterpret_cast<void*>(12));
    fbgl::api.EnableVertexAttribArray(2);
    fbgl::api.VertexAttribPointer(2, 3, fbgl::GL_FLOAT, fbgl::GL_FALSE, sizeof(Vertex), reinterpret_cast<void*>(24));
    fbgl::api.BindVertexArray(0);

    const char* vendor = reinterpret_cast<const char*>(fbgl::api.GetString(fbgl::GL_VENDOR));
    const char* renderer = reinterpret_cast<const char*>(fbgl::api.GetString(fbgl::GL_RENDERER));
    const char* version = reinterpret_cast<const char*>(fbgl::api.GetString(fbgl::GL_VERSION));
    gl_summary_ = std::string(vendor ? vendor : "?") + " | " + (renderer ? renderer : "?") + " | " +
                  (version ? version : "?");
    return true;
}

void Renderer::shutdown() {
    if (vbo_) fbgl::api.DeleteBuffers(1, &vbo_);
    if (vao_) fbgl::api.DeleteVertexArrays(1, &vao_);
    if (prog_) fbgl::api.DeleteProgram(prog_);
    vbo_ = vao_ = prog_ = 0;
}

void Renderer::begin_frame(int fb_w, int fb_h, const Vec3& eye, float yaw, float pitch, float fov_y_deg, uint32_t sky_color) {
    fb_w_ = fb_w > 0 ? fb_w : 1;
    fb_h_ = fb_h > 0 ? fb_h : 1;
    fbgl::api.Viewport(0, 0, fb_w_, fb_h_);
    const Vec3 sky = rgb(sky_color);
    fbgl::api.ClearColor(sky.x, sky.y, sky.z, 1.0f);
    fbgl::api.Clear(fbgl::GL_COLOR_BUFFER_BIT | fbgl::GL_DEPTH_BUFFER_BIT);
    fbgl::api.Enable(fbgl::GL_DEPTH_TEST);
    fbgl::api.DepthFunc(fbgl::GL_LEQUAL);
    fbgl::api.Disable(fbgl::GL_CULL_FACE);

    const float aspect = float(fb_w_) / float(fb_h_);
    const Mat4 proj = mat4_perspective(fov_y_deg * kDegToRad, aspect, 0.05f, 200.0f);
    const Mat4 view = mat4_view(eye, yaw, pitch);
    world_mvp_ = mat4_mul(proj, view);
    world_.clear();
    hud_.clear();
}

void Renderer::draw_box_rgb(const Vec3& center, const Vec3& half, const Vec3& color) {
    const Vec3 c0 = center - half;
    const Vec3 c1 = center + half;
    auto quad = [&](const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d, const Vec3& n) {
        const Vec3* v[6] = {&a, &b, &c, &a, &c, &d};
        for (const Vec3* p : v) {
            world_.push_back(Vertex{p->x, p->y, p->z, n.x, n.y, n.z, color.x, color.y, color.z});
        }
    };
    // +Y top
    quad({c0.x, c1.y, c0.z}, {c1.x, c1.y, c0.z}, {c1.x, c1.y, c1.z}, {c0.x, c1.y, c1.z}, {0, 1, 0});
    // -Y bottom
    quad({c0.x, c0.y, c0.z}, {c1.x, c0.y, c0.z}, {c1.x, c0.y, c1.z}, {c0.x, c0.y, c1.z}, {0, -1, 0});
    // +X
    quad({c1.x, c0.y, c0.z}, {c1.x, c1.y, c0.z}, {c1.x, c1.y, c1.z}, {c1.x, c0.y, c1.z}, {1, 0, 0});
    // -X
    quad({c0.x, c0.y, c0.z}, {c0.x, c1.y, c0.z}, {c0.x, c1.y, c1.z}, {c0.x, c0.y, c1.z}, {-1, 0, 0});
    // +Z
    quad({c0.x, c0.y, c1.z}, {c1.x, c0.y, c1.z}, {c1.x, c1.y, c1.z}, {c0.x, c1.y, c1.z}, {0, 0, 1});
    // -Z
    quad({c0.x, c0.y, c0.z}, {c1.x, c0.y, c0.z}, {c1.x, c1.y, c0.z}, {c0.x, c1.y, c0.z}, {0, 0, -1});
}

void Renderer::draw_box(const Vec3& center, const Vec3& half, uint32_t color) {
    draw_box_rgb(center, half, rgb(color));
}

void Renderer::draw_oriented_box(const Vec3& center, const Vec3& ax, const Vec3& ay, const Vec3& az, const Vec3& half,
                                 uint32_t color) {
    const Vec3 c = rgb(color);
    auto P = [&](float sx, float sy, float sz) {
        return center + ax * (sx * half.x) + ay * (sy * half.y) + az * (sz * half.z);
    };
    auto face = [&](const Vec3& a, const Vec3& b, const Vec3& cc, const Vec3& d, const Vec3& n) {
        const Vec3* v[6] = {&a, &b, &cc, &a, &cc, &d};
        for (const Vec3* p : v) {
            world_.push_back(Vertex{p->x, p->y, p->z, n.x, n.y, n.z, c.x, c.y, c.z});
        }
    };
    face(P(1, -1, -1), P(1, 1, -1), P(1, 1, 1), P(1, -1, 1), ax);
    face(P(-1, -1, -1), P(-1, 1, -1), P(-1, 1, 1), P(-1, -1, 1), -ax);
    face(P(-1, 1, -1), P(1, 1, -1), P(1, 1, 1), P(-1, 1, 1), ay);
    face(P(-1, -1, -1), P(1, -1, -1), P(1, -1, 1), P(-1, -1, 1), -ay);
    face(P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1), az);
    face(P(-1, -1, -1), P(1, -1, -1), P(1, 1, -1), P(-1, 1, -1), -az);
}

void Renderer::upload_and_draw(const std::vector<Vertex>& verts, const Mat4& mvp, const Vec3& light) {
    if (verts.empty()) return;
    fbgl::api.UseProgram(prog_);
    fbgl::api.UniformMatrix4fv(u_mvp_, 1, fbgl::GL_FALSE, mvp.m);
    fbgl::api.Uniform3f(u_light_, light.x, light.y, light.z);
    fbgl::api.BindVertexArray(vao_);
    fbgl::api.BindBuffer(fbgl::GL_ARRAY_BUFFER, vbo_);
    fbgl::api.BufferData(fbgl::GL_ARRAY_BUFFER, GLsizeiptr(verts.size() * sizeof(Vertex)), verts.data(),
                         fbgl::GL_DYNAMIC_DRAW);
    fbgl::api.DrawArrays(fbgl::GL_TRIANGLES, 0, GLsizei(verts.size()));
}

void Renderer::flush_world() {
    if (world_.empty()) return;
    upload_and_draw(world_, world_mvp_, Vec3{-0.45f, 0.80f, 0.40f});
    world_.clear();
}

void Renderer::hud_quad(float x, float y, float w, float h, const Vec3& color) {
    const float x1 = x + w, y1 = y + h;
    auto v = [&](float px, float py) { hud_.push_back(Vertex{px, py, 0.0f, 0.0f, 0.0f, 1.0f, color.x, color.y, color.z}); };
    v(x, y); v(x1, y); v(x1, y1);
    v(x, y); v(x1, y1); v(x, y1);
}

void Renderer::hud_text(float x, float y, float px, const std::string& text, const Vec3& color) {
    float cx = x;
    for (char ch : text) {
        char up = ch;
        if (up >= 'a' && up <= 'z') up = char(up - 'a' + 'A');
        const char* g = glyph(up);
        if (g) {
            for (int row = 0; row < 7; ++row) {
                for (int col = 0; col < 5; ++col) {
                    if (g[row * 5 + col] == '1') hud_quad(cx + float(col) * px, y + float(row) * px, px, px, color);
                }
            }
        }
        cx += 6.0f * px;
    }
}

void Renderer::flush_hud() {
    if (hud_.empty()) return;
    fbgl::api.Disable(fbgl::GL_DEPTH_TEST);
    upload_and_draw(hud_, mat4_ortho_pixels(float(fb_w_), float(fb_h_)), Vec3{0.0f, 0.0f, 1.0f});
    hud_.clear();
}

}  // namespace fb
