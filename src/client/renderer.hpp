// Frontborne — small OpenGL 3.3 renderer: colored boxes for the world, quads and a
// 5x7 bitmap font for the HUD. No textures, no model loaders, low-spec friendly.
#pragma once

#include "common/math.hpp"
#include "gl33.hpp"

#include <cstdint>
#include <string>
#include <vector>

namespace fb {

using fbgl::GLbitfield;
using fbgl::GLchar;
using fbgl::GLenum;
using fbgl::GLfloat;
using fbgl::GLint;
using fbgl::GLintptr;
using fbgl::GLsizei;
using fbgl::GLsizeiptr;
using fbgl::GLuint;
using fbgl::GLboolean;

struct Mat4 {
    float m[16];  // column-major
};

Mat4 mat4_identity();
Mat4 mat4_mul(const Mat4& a, const Mat4& b);
Mat4 mat4_perspective(float fov_y_rad, float aspect, float zn, float zf);
Mat4 mat4_view(const Vec3& eye, float yaw_deg, float pitch_deg);
Mat4 mat4_ortho_pixels(float w, float h);

struct Vertex {
    float x, y, z;
    float nx, ny, nz;
    float r, g, b;
};

class Renderer {
public:
    Renderer() = default;
    ~Renderer() { shutdown(); }
    Renderer(const Renderer&) = delete;
    Renderer& operator=(const Renderer&) = delete;

    bool init(std::string* err);
    void shutdown();

    void begin_frame(int fb_w, int fb_h, const Vec3& eye, float yaw, float pitch, float fov_y_deg, uint32_t sky_color);
    void draw_box(const Vec3& center, const Vec3& half, uint32_t color);
    void draw_box_rgb(const Vec3& center, const Vec3& half, const Vec3& color);
    // Box with arbitrary unit axes (used for weapons and the view model).
    void draw_oriented_box(const Vec3& center, const Vec3& ax, const Vec3& ay, const Vec3& az, const Vec3& half,
                           uint32_t color);
    void flush_world();

    // HUD pass: pixel coordinates, origin top-left.
    void hud_quad(float x, float y, float w, float h, const Vec3& color);
    void hud_text(float x, float y, float px, const std::string& text, const Vec3& color);
    float text_width(float px, const std::string& text) const { return float(text.size()) * 6.0f * px; }
    void flush_hud();

    const std::string& gl_summary() const { return gl_summary_; }

private:
    void upload_and_draw(const std::vector<Vertex>& verts, const Mat4& mvp, const Vec3& light);

    GLuint prog_ = 0, vao_ = 0, vbo_ = 0;
    GLint u_mvp_ = -1, u_light_ = -1;
    int fb_w_ = 1, fb_h_ = 1;
    Mat4 world_mvp_{};
    std::vector<Vertex> world_;
    std::vector<Vertex> hud_;
    std::string gl_summary_;
};

}  // namespace fb
