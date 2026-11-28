#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <gl/GL.h>
#include <cstdint>
#include <cstring>

namespace {

constexpr uint32_t HUD_MAGIC = 0x444E4C48u; // "DNLH"
constexpr uint32_t MAX_HUD_W = 700;
constexpr uint32_t MAX_HUD_H = 450;
constexpr wchar_t SHM_NAME[] = L"Local\\DanielOverlayHUD_v1";
constexpr wchar_t SHUTDOWN_EVENT_NAME[] = L"Local\\DanielOverlayShutdown_v1";

#pragma pack(push, 1)
struct HudHeader {
    uint32_t magic;
    uint32_t seq;
    uint32_t width;
    uint32_t height;
    int32_t pos_x;
    int32_t pos_y;
    uint32_t visible;
    uint32_t ack_seq;
};
#pragma pack(pop)

// Minimal OpenGL 3.x types/constants to avoid needing glext.h headers.
using GLsizeiptr = ptrdiff_t;
using GLchar = char;

constexpr GLenum GL_ARRAY_BUFFER_EXT = 0x8892;
constexpr GLenum GL_ARRAY_BUFFER_BINDING_EXT = 0x8894;
constexpr GLenum GL_STATIC_DRAW_EXT = 0x88E4;
constexpr GLenum GL_FRAGMENT_SHADER_EXT = 0x8B30;
constexpr GLenum GL_VERTEX_SHADER_EXT = 0x8B31;
constexpr GLenum GL_COMPILE_STATUS_EXT = 0x8B81;
constexpr GLenum GL_LINK_STATUS_EXT = 0x8B82;
constexpr GLenum GL_CURRENT_PROGRAM_EXT = 0x8B8D;
constexpr GLenum GL_VERTEX_ARRAY_BINDING_EXT = 0x85B5;
constexpr GLenum GL_ACTIVE_TEXTURE_EXT = 0x84E0;
constexpr GLenum GL_TEXTURE0_EXT = 0x84C0;
constexpr GLenum GL_CLAMP_TO_EDGE_EXT = 0x812F;
constexpr GLenum GL_SAMPLER_BINDING_EXT = 0x8919;
constexpr GLenum GL_DRAW_FRAMEBUFFER_BINDING_EXT = 0x8CA6;
constexpr GLenum GL_FRAMEBUFFER_EXT = 0x8D40;
constexpr GLenum GL_PIXEL_UNPACK_BUFFER_EXT = 0x88EC;
constexpr GLenum GL_PIXEL_UNPACK_BUFFER_BINDING_EXT = 0x88EF;
constexpr GLenum GL_BLEND_SRC_RGB_EXT = 0x80C9;
constexpr GLenum GL_BLEND_DST_RGB_EXT = 0x80C8;
constexpr GLenum GL_BLEND_SRC_ALPHA_EXT = 0x80CB;
constexpr GLenum GL_BLEND_DST_ALPHA_EXT = 0x80CA;
constexpr GLenum GL_FRAMEBUFFER_SRGB_EXT = 0x8DB9;
constexpr GLenum GL_RGBA8_EXT = 0x8058;

using PFN_glCreateShader = GLuint(APIENTRY*)(GLenum);
using PFN_glShaderSource = void(APIENTRY*)(GLuint, GLsizei, const GLchar* const*, const GLint*);
using PFN_glCompileShader = void(APIENTRY*)(GLuint);
using PFN_glGetShaderiv = void(APIENTRY*)(GLuint, GLenum, GLint*);
using PFN_glDeleteShader = void(APIENTRY*)(GLuint);
using PFN_glCreateProgram = GLuint(APIENTRY*)();
using PFN_glAttachShader = void(APIENTRY*)(GLuint, GLuint);
using PFN_glLinkProgram = void(APIENTRY*)(GLuint);
using PFN_glGetProgramiv = void(APIENTRY*)(GLuint, GLenum, GLint*);
using PFN_glDeleteProgram = void(APIENTRY*)(GLuint);
using PFN_glUseProgram = void(APIENTRY*)(GLuint);
using PFN_glGetUniformLocation = GLint(APIENTRY*)(GLuint, const GLchar*);
using PFN_glUniform4f = void(APIENTRY*)(GLint, GLfloat, GLfloat, GLfloat, GLfloat);
using PFN_glUniform1i = void(APIENTRY*)(GLint, GLint);
using PFN_glGenVertexArrays = void(APIENTRY*)(GLsizei, GLuint*);
using PFN_glDeleteVertexArrays = void(APIENTRY*)(GLsizei, const GLuint*);
using PFN_glBindVertexArray = void(APIENTRY*)(GLuint);
using PFN_glGenBuffers = void(APIENTRY*)(GLsizei, GLuint*);
using PFN_glDeleteBuffers = void(APIENTRY*)(GLsizei, const GLuint*);
using PFN_glBindBuffer = void(APIENTRY*)(GLenum, GLuint);
using PFN_glBufferData = void(APIENTRY*)(GLenum, GLsizeiptr, const void*, GLenum);
using PFN_glEnableVertexAttribArray = void(APIENTRY*)(GLuint);
using PFN_glVertexAttribPointer = void(APIENTRY*)(GLuint, GLint, GLenum, GLboolean, GLsizei, const void*);
using PFN_glActiveTexture = void(APIENTRY*)(GLenum);
using PFN_glBindSampler = void(APIENTRY*)(GLuint, GLuint);
using PFN_glBindFramebuffer = void(APIENTRY*)(GLenum, GLuint);
using PFN_glBlendFuncSeparate = void(APIENTRY*)(GLenum, GLenum, GLenum, GLenum);

struct GLProcs {
    bool loaded = false;
    PFN_glCreateShader CreateShader = nullptr;
    PFN_glShaderSource ShaderSource = nullptr;
    PFN_glCompileShader CompileShader = nullptr;
    PFN_glGetShaderiv GetShaderiv = nullptr;
    PFN_glDeleteShader DeleteShader = nullptr;
    PFN_glCreateProgram CreateProgram = nullptr;
    PFN_glAttachShader AttachShader = nullptr;
    PFN_glLinkProgram LinkProgram = nullptr;
    PFN_glGetProgramiv GetProgramiv = nullptr;
    PFN_glDeleteProgram DeleteProgram = nullptr;
    PFN_glUseProgram UseProgram = nullptr;
    PFN_glGetUniformLocation GetUniformLocation = nullptr;
    PFN_glUniform4f Uniform4f = nullptr;
    PFN_glUniform1i Uniform1i = nullptr;
    PFN_glGenVertexArrays GenVertexArrays = nullptr;
    PFN_glDeleteVertexArrays DeleteVertexArrays = nullptr;
    PFN_glBindVertexArray BindVertexArray = nullptr;
    PFN_glGenBuffers GenBuffers = nullptr;
    PFN_glDeleteBuffers DeleteBuffers = nullptr;
    PFN_glBindBuffer BindBuffer = nullptr;
    PFN_glBufferData BufferData = nullptr;
    PFN_glEnableVertexAttribArray EnableVertexAttribArray = nullptr;
    PFN_glVertexAttribPointer VertexAttribPointer = nullptr;
    PFN_glActiveTexture ActiveTexture = nullptr;
    PFN_glBindSampler BindSampler = nullptr;
    PFN_glBindFramebuffer BindFramebuffer = nullptr;
    PFN_glBlendFuncSeparate BlendFuncSeparate = nullptr;
};

template <typename T>
bool load_proc(T& fn, const char* name) {
    PROC p = wglGetProcAddress(name);
    if (!p) {
        HMODULE gl = GetModuleHandleA("opengl32.dll");
        if (gl) p = GetProcAddress(gl, name);
    }
    fn = reinterpret_cast<T>(p);
    return fn != nullptr;
}

bool ensure_gl_procs(GLProcs& g) {
    if (g.loaded) return true;
    bool ok = true;
    ok &= load_proc(g.CreateShader, "glCreateShader");
    ok &= load_proc(g.ShaderSource, "glShaderSource");
    ok &= load_proc(g.CompileShader, "glCompileShader");
    ok &= load_proc(g.GetShaderiv, "glGetShaderiv");
    ok &= load_proc(g.DeleteShader, "glDeleteShader");
    ok &= load_proc(g.CreateProgram, "glCreateProgram");
    ok &= load_proc(g.AttachShader, "glAttachShader");
    ok &= load_proc(g.LinkProgram, "glLinkProgram");
    ok &= load_proc(g.GetProgramiv, "glGetProgramiv");
    ok &= load_proc(g.DeleteProgram, "glDeleteProgram");
    ok &= load_proc(g.UseProgram, "glUseProgram");
    ok &= load_proc(g.GetUniformLocation, "glGetUniformLocation");
    ok &= load_proc(g.Uniform4f, "glUniform4f");
    ok &= load_proc(g.Uniform1i, "glUniform1i");
    ok &= load_proc(g.GenVertexArrays, "glGenVertexArrays");
    ok &= load_proc(g.DeleteVertexArrays, "glDeleteVertexArrays");
    ok &= load_proc(g.BindVertexArray, "glBindVertexArray");
    ok &= load_proc(g.GenBuffers, "glGenBuffers");
    ok &= load_proc(g.DeleteBuffers, "glDeleteBuffers");
    ok &= load_proc(g.BindBuffer, "glBindBuffer");
    ok &= load_proc(g.BufferData, "glBufferData");
    ok &= load_proc(g.EnableVertexAttribArray, "glEnableVertexAttribArray");
    ok &= load_proc(g.VertexAttribPointer, "glVertexAttribPointer");
    ok &= load_proc(g.ActiveTexture, "glActiveTexture");
    load_proc(g.BindSampler, "glBindSampler");       // optional (GL 3.3+)
    load_proc(g.BindFramebuffer, "glBindFramebuffer"); // optional
    load_proc(g.BlendFuncSeparate, "glBlendFuncSeparate");
    g.loaded = ok;
    return ok;
}

using SwapBuffersFn = BOOL(WINAPI*)(HDC);

HMODULE g_self = nullptr;
SwapBuffersFn* g_iatSlot = nullptr;
SwapBuffersFn g_origSwapBuffers = nullptr;
volatile LONG g_shuttingDown = 0;
volatile LONG g_inHook = 0;

HANDLE g_shmHandle = nullptr;
void* g_shmView = nullptr;
ULONGLONG g_lastOpenAttemptMs = 0;
uint32_t g_lastSeq = 0;

GLProcs g_gl{};
HGLRC g_ctx = nullptr;
GLuint g_prog = 0;
GLuint g_vao = 0;
GLuint g_vbo = 0;
GLuint g_tex = 0;
GLint g_uRect = -1;
GLint g_uTex = -1;
uint32_t g_texW = 0;
uint32_t g_texH = 0;

const char* kVertSrc = R"(#version 330 core
layout(location = 0) in vec2 aPos;
layout(location = 1) in vec2 aUV;
uniform vec4 uRect; // left, bottom, width, height in NDC
out vec2 vUV;
void main() {
    gl_Position = vec4(uRect.x + aPos.x * uRect.z, uRect.y + aPos.y * uRect.w, 0.0, 1.0);
    vUV = aUV;
}
)";

const char* kFragSrc = R"(#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
out vec4 FragColor;
void main() {
    FragColor = texture(uTex, vUV);
}
)";

GLuint compile_shader(GLProcs& g, GLenum type, const char* src) {
    GLuint s = g.CreateShader(type);
    if (!s) return 0;
    g.ShaderSource(s, 1, &src, nullptr);
    g.CompileShader(s);
    GLint ok = 0;
    g.GetShaderiv(s, GL_COMPILE_STATUS_EXT, &ok);
    if (!ok) {
        g.DeleteShader(s);
        return 0;
    }
    return s;
}

void destroy_gl_resources() {
    if (g_ctx && wglGetCurrentContext() == g_ctx && g_gl.loaded) {
        if (g_tex) glDeleteTextures(1, &g_tex);
        if (g_vbo) g_gl.DeleteBuffers(1, &g_vbo);
        if (g_vao) g_gl.DeleteVertexArrays(1, &g_vao);
        if (g_prog) g_gl.DeleteProgram(g_prog);
    }
    g_ctx = nullptr;
    g_prog = 0;
    g_vao = 0;
    g_vbo = 0;
    g_tex = 0;
    g_texW = 0;
    g_texH = 0;
    g_lastSeq = 0;
}

bool ensure_gl_resources(HGLRC ctx) {
    if (!ensure_gl_procs(g_gl)) return false;
    if (g_ctx == ctx && g_prog && g_vao && g_vbo && g_tex) return true;
    destroy_gl_resources();
    g_ctx = ctx;

    GLuint vs = compile_shader(g_gl, GL_VERTEX_SHADER_EXT, kVertSrc);
    GLuint fs = compile_shader(g_gl, GL_FRAGMENT_SHADER_EXT, kFragSrc);
    if (!vs || !fs) {
        if (vs) g_gl.DeleteShader(vs);
        if (fs) g_gl.DeleteShader(fs);
        return false;
    }
    g_prog = g_gl.CreateProgram();
    g_gl.AttachShader(g_prog, vs);
    g_gl.AttachShader(g_prog, fs);
    g_gl.LinkProgram(g_prog);
    g_gl.DeleteShader(vs);
    g_gl.DeleteShader(fs);

    GLint linked = 0;
    g_gl.GetProgramiv(g_prog, GL_LINK_STATUS_EXT, &linked);
    if (!linked) {
        g_gl.DeleteProgram(g_prog);
        g_prog = 0;
        return false;
    }

    g_uRect = g_gl.GetUniformLocation(g_prog, "uRect");
    g_uTex = g_gl.GetUniformLocation(g_prog, "uTex");

    // Unit quad (x in [0,1], y in [0,1]); texture v=1 at bottom, v=0 at top of RGBA image.
    static constexpr float kQuad[24] = {
        0.0f, 0.0f, 0.0f, 1.0f,
        1.0f, 0.0f, 1.0f, 1.0f,
        1.0f, 1.0f, 1.0f, 0.0f,
        0.0f, 0.0f, 0.0f, 1.0f,
        1.0f, 1.0f, 1.0f, 0.0f,
        0.0f, 1.0f, 0.0f, 0.0f,
    };

    GLint prevVao = 0, prevBuf = 0;
    glGetIntegerv(GL_VERTEX_ARRAY_BINDING_EXT, &prevVao);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING_EXT, &prevBuf);

    g_gl.GenVertexArrays(1, &g_vao);
    g_gl.BindVertexArray(g_vao);
    g_gl.GenBuffers(1, &g_vbo);
    g_gl.BindBuffer(GL_ARRAY_BUFFER_EXT, g_vbo);
    g_gl.BufferData(GL_ARRAY_BUFFER_EXT, sizeof(kQuad), kQuad, GL_STATIC_DRAW_EXT);
    g_gl.EnableVertexAttribArray(0);
    g_gl.VertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), reinterpret_cast<void*>(0));
    g_gl.EnableVertexAttribArray(1);
    g_gl.VertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), reinterpret_cast<void*>(2 * sizeof(float)));

    g_gl.BindBuffer(GL_ARRAY_BUFFER_EXT, static_cast<GLuint>(prevBuf));
    g_gl.BindVertexArray(static_cast<GLuint>(prevVao));

    glGenTextures(1, &g_tex);
    return g_prog && g_vao && g_vbo && g_tex;
}

void close_shm() {
    if (g_shmView) {
        UnmapViewOfFile(g_shmView);
        g_shmView = nullptr;
    }
    if (g_shmHandle) {
        CloseHandle(g_shmHandle);
        g_shmHandle = nullptr;
    }
    g_lastSeq = 0;
}

const HudHeader* get_shm_header() {
    if (g_shmView) {
        auto* hdr = static_cast<const HudHeader*>(g_shmView);
        if (hdr->magic == HUD_MAGIC) return hdr;
        return nullptr;
    }
    ULONGLONG now = GetTickCount64();
    if (now - g_lastOpenAttemptMs < 500) return nullptr;
    g_lastOpenAttemptMs = now;

    HANDLE h = OpenFileMappingW(FILE_MAP_ALL_ACCESS, FALSE, SHM_NAME);
    if (!h) h = OpenFileMappingW(FILE_MAP_READ, FALSE, SHM_NAME);
    if (!h) return nullptr;

    void* view = MapViewOfFile(h, FILE_MAP_ALL_ACCESS, 0, 0, 0);
    if (!view) view = MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0);
    if (!view) {
        CloseHandle(h);
        return nullptr;
    }
    g_shmHandle = h;
    g_shmView = view;
    auto* hdr = static_cast<const HudHeader*>(g_shmView);
    return hdr->magic == HUD_MAGIC ? hdr : nullptr;
}

void draw_hud_overlay(HDC hdc, const HudHeader* hdr) {
    if (!hdr || hdr->visible == 0 || hdr->seq == 0) return;
    if (hdr->width == 0 || hdr->height == 0 || hdr->width > MAX_HUD_W || hdr->height > MAX_HUD_H) return;

    HGLRC ctx = wglGetCurrentContext();
    if (!ctx || !ensure_gl_resources(ctx)) return;

    int clientW = 0, clientH = 0;
    HWND hwnd = WindowFromDC(hdc);
    RECT rc{};
    if (hwnd && GetClientRect(hwnd, &rc)) {
        clientW = rc.right - rc.left;
        clientH = rc.bottom - rc.top;
    }

    GLint prevProg = 0, prevVao = 0, prevArrayBuf = 0, prevUnpackBuf = 0;
    GLint prevActiveTex = 0, prevTex2D = 0, prevSampler = 0, prevFbo = 0;
    GLint prevViewport[4]{};
    GLint prevBlendSrcRgb = 0, prevBlendDstRgb = 0, prevBlendSrcAlpha = 0, prevBlendDstAlpha = 0;
    GLint prevUnpackRowLen = 0, prevUnpackAlign = 4;

    glGetIntegerv(GL_CURRENT_PROGRAM_EXT, &prevProg);
    glGetIntegerv(GL_VERTEX_ARRAY_BINDING_EXT, &prevVao);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING_EXT, &prevArrayBuf);
    glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING_EXT, &prevUnpackBuf);
    glGetIntegerv(GL_ACTIVE_TEXTURE_EXT, &prevActiveTex);
    glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING_EXT, &prevFbo);
    glGetIntegerv(GL_VIEWPORT, prevViewport);
    glGetIntegerv(GL_BLEND_SRC_RGB_EXT, &prevBlendSrcRgb);
    glGetIntegerv(GL_BLEND_DST_RGB_EXT, &prevBlendDstRgb);
    glGetIntegerv(GL_BLEND_SRC_ALPHA_EXT, &prevBlendSrcAlpha);
    glGetIntegerv(GL_BLEND_DST_ALPHA_EXT, &prevBlendDstAlpha);
    glGetIntegerv(GL_UNPACK_ROW_LENGTH, &prevUnpackRowLen);
    glGetIntegerv(GL_UNPACK_ALIGNMENT, &prevUnpackAlign);

    if (clientW <= 0 || clientH <= 0) {
        clientW = prevViewport[2];
        clientH = prevViewport[3];
    }
    if (clientW <= 0 || clientH <= 0) return;

    g_gl.ActiveTexture(GL_TEXTURE0_EXT);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &prevTex2D);
    if (g_gl.BindSampler) glGetIntegerv(GL_SAMPLER_BINDING_EXT, &prevSampler);

    const GLboolean prevScissor = glIsEnabled(GL_SCISSOR_TEST);
    const GLboolean prevDepth = glIsEnabled(GL_DEPTH_TEST);
    const GLboolean prevCull = glIsEnabled(GL_CULL_FACE);
    const GLboolean prevStencil = glIsEnabled(GL_STENCIL_TEST);
    const GLboolean prevBlend = glIsEnabled(GL_BLEND);
    const GLboolean prevSrgb = glIsEnabled(GL_FRAMEBUFFER_SRGB_EXT);

    if (g_gl.BindFramebuffer && prevFbo != 0) g_gl.BindFramebuffer(GL_FRAMEBUFFER_EXT, 0);
    glViewport(0, 0, clientW, clientH);

    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glDisable(GL_STENCIL_TEST);
    if (prevSrgb) glDisable(GL_FRAMEBUFFER_SRGB_EXT);

    glEnable(GL_BLEND);
    if (g_gl.BlendFuncSeparate) {
        g_gl.BlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    } else {
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    }

    glBindTexture(GL_TEXTURE_2D, g_tex);
    if (g_gl.BindSampler) g_gl.BindSampler(0, 0);

    const uint32_t curSeq = hdr->seq;
    if (curSeq != g_lastSeq) {
        const uint8_t* pixels = reinterpret_cast<const uint8_t*>(hdr) + sizeof(HudHeader);
        if (prevUnpackBuf != 0) g_gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER_EXT, 0);
        glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 4);

        if (hdr->width != g_texW || hdr->height != g_texH) {
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE_EXT);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE_EXT);
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8_EXT, static_cast<GLsizei>(hdr->width),
                         static_cast<GLsizei>(hdr->height), 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
            g_texW = hdr->width;
            g_texH = hdr->height;
        } else {
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, static_cast<GLsizei>(hdr->width),
                            static_cast<GLsizei>(hdr->height), GL_RGBA, GL_UNSIGNED_BYTE, pixels);
        }
        g_lastSeq = curSeq;
        if (auto* mutHdr = static_cast<HudHeader*>(g_shmView)) {
            mutHdr->ack_seq = curSeq;
        }
    }

    const float fw = static_cast<float>(clientW);
    const float fh = static_cast<float>(clientH);
    POINT drawPt{ hdr->pos_x, hdr->pos_y };
    if (hwnd && !ScreenToClient(hwnd, &drawPt)) {
        drawPt.x = hdr->pos_x;
        drawPt.y = hdr->pos_y;
    }
    const float ndcW = 2.0f * static_cast<float>(hdr->width) / fw;
    const float ndcH = 2.0f * static_cast<float>(hdr->height) / fh;
    const float ndcX = 2.0f * static_cast<float>(drawPt.x) / fw - 1.0f;
    const float ndcY = 1.0f - 2.0f * static_cast<float>(drawPt.y + static_cast<int32_t>(hdr->height)) / fh;

    g_gl.UseProgram(g_prog);
    g_gl.Uniform4f(g_uRect, ndcX, ndcY, ndcW, ndcH);
    g_gl.Uniform1i(g_uTex, 0);
    g_gl.BindVertexArray(g_vao);
    glDrawArrays(GL_TRIANGLES, 0, 6);

    // Restore GL state cleanly.
    g_gl.BindVertexArray(static_cast<GLuint>(prevVao));
    g_gl.BindBuffer(GL_ARRAY_BUFFER_EXT, static_cast<GLuint>(prevArrayBuf));
    if (prevUnpackBuf != 0) g_gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER_EXT, static_cast<GLuint>(prevUnpackBuf));
    glPixelStorei(GL_UNPACK_ROW_LENGTH, prevUnpackRowLen);
    glPixelStorei(GL_UNPACK_ALIGNMENT, prevUnpackAlign);
    g_gl.UseProgram(static_cast<GLuint>(prevProg));
    if (g_gl.BindSampler) g_gl.BindSampler(0, static_cast<GLuint>(prevSampler));
    glBindTexture(GL_TEXTURE_2D, static_cast<GLuint>(prevTex2D));
    g_gl.ActiveTexture(static_cast<GLenum>(prevActiveTex));

    if (prevSrgb) glEnable(GL_FRAMEBUFFER_SRGB_EXT);
    if (prevBlend) glEnable(GL_BLEND); else glDisable(GL_BLEND);
    if (g_gl.BlendFuncSeparate) {
        g_gl.BlendFuncSeparate(static_cast<GLenum>(prevBlendSrcRgb), static_cast<GLenum>(prevBlendDstRgb),
                               static_cast<GLenum>(prevBlendSrcAlpha), static_cast<GLenum>(prevBlendDstAlpha));
    }
    if (prevStencil) glEnable(GL_STENCIL_TEST);
    if (prevCull) glEnable(GL_CULL_FACE);
    if (prevDepth) glEnable(GL_DEPTH_TEST);
    if (prevScissor) glEnable(GL_SCISSOR_TEST);

    glViewport(prevViewport[0], prevViewport[1], prevViewport[2], prevViewport[3]);
    if (g_gl.BindFramebuffer && prevFbo != 0) g_gl.BindFramebuffer(GL_FRAMEBUFFER_EXT, static_cast<GLuint>(prevFbo));
}

BOOL WINAPI Hook_SwapBuffers(HDC hdc) {
    if (!g_shuttingDown && InterlockedCompareExchange(&g_inHook, 1, 0) == 0) {
        const HudHeader* hdr = get_shm_header();
        if (hdr) draw_hud_overlay(hdc, hdr);
        InterlockedExchange(&g_inHook, 0);
    }
    return g_origSwapBuffers ? g_origSwapBuffers(hdc) : FALSE;
}

SwapBuffersFn* find_iat_slot(HMODULE mod, const char* dllName, const char* fnName) {
    if (!mod) return nullptr;
    auto* base = reinterpret_cast<uint8_t*>(mod);
    auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return nullptr;
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return nullptr;

    const auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir.VirtualAddress || !dir.Size) return nullptr;

    auto* desc = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + dir.VirtualAddress);
    for (; desc->Name; ++desc) {
        const char* modName = reinterpret_cast<const char*>(base + desc->Name);
        if (_stricmp(modName, dllName) != 0) continue;

        auto* oft = reinterpret_cast<IMAGE_THUNK_DATA*>(
            base + (desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk));
        auto* ft = reinterpret_cast<IMAGE_THUNK_DATA*>(base + desc->FirstThunk);
        for (; oft->u1.AddressOfData; ++oft, ++ft) {
            if (IMAGE_SNAP_BY_ORDINAL(oft->u1.Ordinal)) continue;
            auto* imp = reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + oft->u1.AddressOfData);
            if (std::strcmp(reinterpret_cast<const char*>(imp->Name), fnName) == 0) {
                return reinterpret_cast<SwapBuffersFn*>(&ft->u1.Function);
            }
        }
    }
    return nullptr;
}

bool patch_iat_slot(SwapBuffersFn* slot, SwapBuffersFn target, SwapBuffersFn* prevOut) {
    if (!slot || !target) return false;
    DWORD oldProt = 0;
    if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &oldProt)) return false;
    if (prevOut) *prevOut = *slot;
    *slot = target;
    VirtualProtect(slot, sizeof(void*), oldProt, &oldProt);
    return true;
}

DWORD WINAPI hook_worker(LPVOID) {
    HMODULE glfw = nullptr;
    for (int i = 0; i < 50 && !g_shuttingDown; ++i) {
        glfw = GetModuleHandleA("glfw3.dll");
        if (glfw) break;
        Sleep(100);
    }
    if (!glfw || g_shuttingDown) {
        FreeLibraryAndExitThread(g_self, 0);
        return 0;
    }

    g_iatSlot = find_iat_slot(glfw, "GDI32.dll", "SwapBuffers");
    if (!g_iatSlot) {
        FreeLibraryAndExitThread(g_self, 0);
        return 0;
    }

    if (!patch_iat_slot(g_iatSlot, &Hook_SwapBuffers, &g_origSwapBuffers)) {
        FreeLibraryAndExitThread(g_self, 0);
        return 0;
    }

    HANDLE ev = OpenEventW(SYNCHRONIZE, FALSE, SHUTDOWN_EVENT_NAME);
    if (!ev) ev = CreateEventW(nullptr, TRUE, FALSE, SHUTDOWN_EVENT_NAME);
    if (ev) {
        WaitForSingleObject(ev, INFINITE);
        CloseHandle(ev);
    }

    InterlockedExchange(&g_shuttingDown, 1);
    while (InterlockedCompareExchange(&g_inHook, 0, 0) != 0) Sleep(1);

    if (g_iatSlot && g_origSwapBuffers) {
        patch_iat_slot(g_iatSlot, g_origSwapBuffers, nullptr);
    }
    close_shm();
    Sleep(50);
    FreeLibraryAndExitThread(g_self, 0);
    return 0;
}

} // namespace

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_self = hModule;
        DisableThreadLibraryCalls(hModule);
        HANDLE th = CreateThread(nullptr, 0, hook_worker, nullptr, 0, nullptr);
        if (th) CloseHandle(th);
    } else if (reason == DLL_PROCESS_DETACH) {
        InterlockedExchange(&g_shuttingDown, 1);
        if (g_iatSlot && g_origSwapBuffers) {
            patch_iat_slot(g_iatSlot, g_origSwapBuffers, nullptr);
        }
        close_shm();
    }
    return TRUE;
}
