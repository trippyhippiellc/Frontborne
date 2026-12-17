#include "gl33.hpp"

#include <SDL3/SDL_video.h>

namespace fbgl {

Api api;

namespace {
template <typename T>
bool load(T& fn, const char* name, std::string* err) {
    fn = reinterpret_cast<T>(SDL_GL_GetProcAddress(name));
    if (!fn) {
        if (err) *err = std::string("missing OpenGL function: ") + name;
        return false;
    }
    return true;
}
}  // namespace

bool load_api(std::string* err) {
    Api& a = api;
    bool ok = true;
    ok = ok && load(a.Viewport, "glViewport", err);
    ok = ok && load(a.ClearColor, "glClearColor", err);
    ok = ok && load(a.Clear, "glClear", err);
    ok = ok && load(a.Enable, "glEnable", err);
    ok = ok && load(a.Disable, "glDisable", err);
    ok = ok && load(a.DepthFunc, "glDepthFunc", err);
    ok = ok && load(a.DepthMask, "glDepthMask", err);
    ok = ok && load(a.CullFace, "glCullFace", err);
    ok = ok && load(a.BlendFunc, "glBlendFunc", err);
    ok = ok && load(a.GetString, "glGetString", err);
    ok = ok && load(a.GetError, "glGetError", err);
    ok = ok && load(a.CreateShader, "glCreateShader", err);
    ok = ok && load(a.ShaderSource, "glShaderSource", err);
    ok = ok && load(a.CompileShader, "glCompileShader", err);
    ok = ok && load(a.GetShaderiv, "glGetShaderiv", err);
    ok = ok && load(a.GetShaderInfoLog, "glGetShaderInfoLog", err);
    ok = ok && load(a.DeleteShader, "glDeleteShader", err);
    ok = ok && load(a.CreateProgram, "glCreateProgram", err);
    ok = ok && load(a.AttachShader, "glAttachShader", err);
    ok = ok && load(a.LinkProgram, "glLinkProgram", err);
    ok = ok && load(a.GetProgramiv, "glGetProgramiv", err);
    ok = ok && load(a.GetProgramInfoLog, "glGetProgramInfoLog", err);
    ok = ok && load(a.DeleteProgram, "glDeleteProgram", err);
    ok = ok && load(a.UseProgram, "glUseProgram", err);
    ok = ok && load(a.GetUniformLocation, "glGetUniformLocation", err);
    ok = ok && load(a.UniformMatrix4fv, "glUniformMatrix4fv", err);
    ok = ok && load(a.Uniform3f, "glUniform3f", err);
    ok = ok && load(a.Uniform1i, "glUniform1i", err);
    ok = ok && load(a.GenVertexArrays, "glGenVertexArrays", err);
    ok = ok && load(a.BindVertexArray, "glBindVertexArray", err);
    ok = ok && load(a.DeleteVertexArrays, "glDeleteVertexArrays", err);
    ok = ok && load(a.GenBuffers, "glGenBuffers", err);
    ok = ok && load(a.BindBuffer, "glBindBuffer", err);
    ok = ok && load(a.BufferData, "glBufferData", err);
    ok = ok && load(a.DeleteBuffers, "glDeleteBuffers", err);
    ok = ok && load(a.EnableVertexAttribArray, "glEnableVertexAttribArray", err);
    ok = ok && load(a.VertexAttribPointer, "glVertexAttribPointer", err);
    ok = ok && load(a.DrawArrays, "glDrawArrays", err);
    ok = ok && load(a.LineWidth, "glLineWidth", err);
    return ok;
}

}  // namespace fbgl
