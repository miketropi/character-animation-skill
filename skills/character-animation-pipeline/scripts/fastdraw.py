"""Draw flat-coloured characters directly, many times faster than Cycles and with the same look.

Blender still does the posing; this reads the posed meshes and fills the triangles in C. It needs a C compiler (cc, gcc
or clang). Without one, or with CHARKIT_RENDER=cycles in the environment, everything renders with Cycles as before.
"""
import ctypes
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SOURCE = r"""
#include <math.h>
#include <string.h>
typedef struct { const unsigned char *px; int w, h; } Tex;
typedef struct {
    float base[3], shade[3], rim[3];     /* 0-255; shade is a factor when multiply is set */
    float shade_at, rim_at;
    int has_shade, has_rim, multiply, has_base, decals;
    Tex tex, mask, decal[4];
} Mat;
static void sample(const Tex *t, float u, float v, float *o) {
    float x = u * t->w - .5f, y = (1 - v) * t->h - .5f;
    int x0 = (int)floorf(x), y0 = (int)floorf(y);
    float a = x - x0, b = y - y0;
    for (int c = 0; c < 4; c++) o[c] = 0;
    for (int j = 0; j < 2; j++) for (int i = 0; i < 2; i++) {
        int X = x0 + i, Y = y0 + j;
        X = X < 0 ? 0 : X >= t->w ? t->w - 1 : X; Y = Y < 0 ? 0 : Y >= t->h ? t->h - 1 : Y;
        const unsigned char *p = t->px + 4 * ((long)Y * t->w + X);
        float k = (i ? a : 1 - a) * (j ? b : 1 - b);
        for (int c = 0; c < 4; c++) o[c] += k * p[c];
    }
}
/* P: n*3 corners of (x, y, depth) in pixels. N: n*3 normals. uv: n*3*2 for the base, then for each decal. dm: decal masks n*3 each. */
void fill(int n, const float *P, const float *N, const float *uv, const float *duv, const float *dm, const Mat *m,
          const float *light, const float *view, int W, int H, float *zb, unsigned char *out) {
    for (int t = 0; t < n; t++) {
        const float *a = P + 9 * t, *b = a + 3, *c = a + 6;
        float area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
        if (fabsf(area) < 1e-9f) continue;
        float lx = fminf(a[0], fminf(b[0], c[0])), hx = fmaxf(a[0], fmaxf(b[0], c[0]));
        float ly = fminf(a[1], fminf(b[1], c[1])), hy = fmaxf(a[1], fmaxf(b[1], c[1]));
        int x0 = (int)ceilf(lx - .5f), x1 = (int)floorf(hx - .5f), y0 = (int)ceilf(ly - .5f), y1 = (int)floorf(hy - .5f);
        if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 >= W) x1 = W - 1; if (y1 >= H) y1 = H - 1;
        float inv = 1 / area;
        const float *na = N + 9 * t, *nb = na + 3, *nc = na + 6;
        for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
            float px = x + .5f, py = y + .5f;
            float w1 = ((px - a[0]) * (c[1] - a[1]) - (py - a[1]) * (c[0] - a[0])) * inv;
            float w2 = ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) * inv;
            float w0 = 1 - w1 - w2;
            if (w0 < -1e-5f || w1 < -1e-5f || w2 < -1e-5f) continue;
            long i = (long)y * W + x;
            float z = w0 * a[2] + w1 * b[2] + w2 * c[2];
            if (z >= zb[i]) continue;
            float u = 0, v = 0, s[4], col[3];
            if (uv) { const float *q = uv + 6 * t; u = w0 * q[0] + w1 * q[2] + w2 * q[4]; v = w0 * q[1] + w1 * q[3] + w2 * q[5]; }
            if (m->mask.px) { sample(&m->mask, u, v, s); if (s[3] < 128) continue; }
            if (m->tex.px && uv) { sample(&m->tex, u, v, s); col[0] = s[0]; col[1] = s[1]; col[2] = s[2]; }
            else { col[0] = m->base[0]; col[1] = m->base[1]; col[2] = m->base[2]; }
            float nx = w0 * na[0] + w1 * nb[0] + w2 * nc[0], ny = w0 * na[1] + w1 * nb[1] + w2 * nc[1], nz = w0 * na[2] + w1 * nb[2] + w2 * nc[2];
            float l = 1 / (sqrtf(nx * nx + ny * ny + nz * nz) + 1e-12f), f = (nx * view[0] + ny * view[1] + nz * view[2]) * l;
            if (f < 0) { l = -l; f = -f; }
            if (m->has_shade && (nx * light[0] + ny * light[1] + nz * light[2]) * l < m->shade_at)
                for (int k = 0; k < 3; k++) col[k] = m->multiply ? col[k] * m->shade[k] : m->shade[k];
            if (m->has_rim && 1 - f > m->rim_at) for (int k = 0; k < 3; k++) col[k] = m->rim[k];
            for (int d = 0; d < m->decals; d++) {
                const float *q = duv + (6L * n) * d + 6 * t, *g = dm + (3L * n) * d + 3 * t;
                float w = w0 * g[0] + w1 * g[1] + w2 * g[2];
                if (w <= 0.001f) continue;
                float du = w0 * q[0] + w1 * q[2] + w2 * q[4], dv = w0 * q[1] + w1 * q[3] + w2 * q[5];
                if (du < 0 || dv < 0 || du > 1 || dv > 1) continue;
                sample(&m->decal[d], du, dv, s);
                w *= s[3] / 255;
                for (int k = 0; k < 3; k++) col[k] += (s[k] - col[k]) * w;
            }
            zb[i] = z;
            unsigned char *o = out + 4 * i;
            for (int k = 0; k < 3; k++) o[k] = (unsigned char)(col[k] < 0 ? 0 : col[k] > 255 ? 255 : col[k] + .5f);
            o[3] = 255;
        }
    }
}
/* average s*s samples into one pixel, colour weighted by coverage */
void shrink(const unsigned char *in, int W, int H, int s, unsigned char *out) {
    int w = W / s, h = H / s;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        int r[3] = {0, 0, 0}, n = 0;
        for (int j = 0; j < s; j++) {
            const unsigned char *p = in + 4 * ((long)(y * s + j) * W + x * s);
            for (int i = 0; i < s; i++, p += 4) if (p[3]) { n++; r[0] += p[0]; r[1] += p[1]; r[2] += p[2]; }
        }
        unsigned char *o = out + 4 * ((long)y * w + x);
        for (int k = 0; k < 3; k++) o[k] = n ? (r[k] + n / 2) / n : 0;
        o[3] = (255 * n + s * s / 2) / (s * s);
    }
}
/* for every k*k block the palette colour with the most (weighted) pixels, or -1 when less than half of it is covered */
void vote(const unsigned char *in, int W, int H, int k, const float *pal, const float *boost, int n, int *out) {
    int w = W / k, h = H / k, last = 0;
    unsigned seen = 0;
    int have = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        float c[256] = {0};
        int solid = 0;
        for (int j = 0; j < k; j++) {
            const unsigned char *p = in + 4 * ((long)(y * k + j) * W + x * k);
            for (int i = 0; i < k; i++, p += 4) {
                if (p[3] < 128) continue;
                solid++;
                unsigned key = p[0] << 16 | p[1] << 8 | p[2];
                if (!have || key != seen) {
                    float best = 1e30f;
                    for (int q = 0; q < n; q++) {
                        float r = p[0] - pal[3 * q], g = p[1] - pal[3 * q + 1], b = p[2] - pal[3 * q + 2];
                        float d = .3f * r * r + .59f * g * g + .11f * b * b;
                        if (d < best) { best = d; last = q; }
                    }
                    seen = key; have = 1;
                }
                c[last] += boost[last];
            }
        }
        int win = 0;
        for (int q = 1; q < n; q++) if (c[q] > c[win]) win = q;
        out[(long)y * w + x] = 2 * solid >= k * k ? win : -1;
    }
}
"""


class Tex(ctypes.Structure):
    _fields_ = [("px", ctypes.c_void_p), ("w", ctypes.c_int), ("h", ctypes.c_int)]


class Mat(ctypes.Structure):
    _fields_ = [("base", ctypes.c_float * 3), ("shade", ctypes.c_float * 3), ("rim", ctypes.c_float * 3),
                ("shade_at", ctypes.c_float), ("rim_at", ctypes.c_float),
                *[(n, ctypes.c_int) for n in ("has_shade", "has_rim", "multiply", "has_base", "decals")],
                ("tex", Tex), ("mask", Tex), ("decal", Tex * 4)]


_lib = None


def library():
    """The compiled code, or None when it cannot be used here."""
    global _lib
    if _lib is None:
        _lib = False
        cc = next((c for c in ("cc", "gcc", "clang") if shutil.which(c)), None)
        if cc and os.environ.get("CHARKIT_RENDER") != "cycles":
            name = "charkit_" + hashlib.sha256(SOURCE.encode()).hexdigest()[:12] + ".so"
            folder = Path(tempfile.gettempdir()) / f"charkit-{os.getuid() if hasattr(os, 'getuid') else 'user'}"
            folder.mkdir(mode=0o700, exist_ok=True)
            mine = not hasattr(os, "getuid") or folder.stat().st_uid == os.getuid()
            lib = folder / name
            if mine and not lib.exists():
                part = folder / f"{name}.{os.getpid()}"
                done = subprocess.run([cc, "-O3", "-ffast-math", "-shared", "-fPIC", "-x", "c", "-", "-o", str(part), "-lm"],
                                      input=SOURCE.encode(), capture_output=True)
                if done.returncode == 0:
                    part.replace(lib)
            if mine and lib.exists():
                try:
                    _lib = ctypes.CDLL(str(lib))
                except OSError:
                    pass
    return _lib or None


def pixels(image):
    """A picture as an array of RGBA bytes: from a path, a PIL image or a Blender image."""
    from PIL import Image
    if hasattr(image, "has_data"):
        path = image.filepath_from_user() if image.filepath else ""
        if path and os.path.exists(path) and not image.packed_file:
            return pixels(path)
        w, h = image.size
        a = np.empty(w * h * 4, np.float32)
        image.pixels.foreach_get(a)
        return np.ascontiguousarray((a.reshape(h, w, 4)[::-1] * 255 + .5).clip(0, 255).astype(np.uint8))
    im = Image.open(image) if isinstance(image, (str, os.PathLike)) else image
    return np.ascontiguousarray(np.asarray(im.convert("RGBA")))


def _tex(a):
    return Tex(a.ctypes.data, a.shape[1], a.shape[0]) if a is not None else Tex(None, 0, 0)


def draw(objects, looks, camera, size, region=(0, 1, 0, 1), smooth=3):
    """Objects posed at the current frame -> RGBA array. looks: {material name: look dict}. region: left, right, low, high, 0-1."""
    import bpy
    lib = library()
    W, H = size
    left, right, low, high = int(region[0] * W + 1e-3), int(np.ceil(region[1] * W - 1e-3)), int((1 - region[3]) * H + 1e-3), int(np.ceil((1 - region[2]) * H - 1e-3))
    w, h = (right - left) * smooth, (high - low) * smooth
    zb, out = np.full(w * h, 1e9, np.float32), np.zeros(w * h * 4, np.uint8)
    m = np.array(camera.matrix_world)
    axis_x, axis_y, toward, at = m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3]
    k = max(W, H) / camera.data.ortho_scale * smooth
    light = np.array([.55, -.55, .6])
    light = np.ascontiguousarray(light / np.linalg.norm(light), np.float32)
    view = np.ascontiguousarray(toward / np.linalg.norm(toward), np.float32)
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p) if a is not None else None  # noqa: E731
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objects:
        look = looks[o.data.materials[0].name]
        e = o.evaluated_get(deps)
        me = e.data
        nv = len(me.vertices)
        co, no = np.empty(nv * 3, np.float32), np.empty(nv * 3, np.float32)
        me.vertices.foreach_get("co", co)
        me.vertex_normals.foreach_get("vector", no)
        if "tri" not in look.setdefault("cache", {}).setdefault(o.name, {}):      # the faces never change, only the points move
            src = o.data
            src.calc_loop_triangles()
            nt = len(src.loop_triangles)
            tri, loops = np.empty(nt * 3, np.int32), np.empty(nt * 3, np.int32)
            src.loop_triangles.foreach_get("vertices", tri)
            src.loop_triangles.foreach_get("loops", loops)

            def corner(layer):
                a = np.empty(len(src.loops) * 2, np.float32)
                layer.data.foreach_get("uv", a)
                return np.ascontiguousarray(a.reshape(-1, 2)[loops])
            uvs = None
            if src.uv_layers:
                uvs = corner(src.uv_layers[look["uv"]] if (look.get("uv") or "") in src.uv_layers else src.uv_layers[0])
            duv, dm = [], []
            for d in look.get("decals", []):
                duv.append(corner(src.uv_layers[d["uv"]]))
                att = src.color_attributes[d["mask"]]
                a = np.empty(len(att.data) * 4, np.float32)
                att.data.foreach_get("color", a)
                dm.append(a.reshape(-1, 4)[tri if att.domain == "POINT" else loops, 0])
            look["cache"][o.name] = dict(tri=tri, uv=uvs, duv=np.ascontiguousarray(np.concatenate(duv)) if duv else None,
                                         dm=np.ascontiguousarray(np.concatenate(dm)) if dm else None)
        g = look["cache"][o.name]
        p = co.reshape(-1, 3) - at
        P = np.ascontiguousarray(np.c_[(p @ axis_x) * k + W * smooth / 2 - left * smooth, H * smooth / 2 - (p @ axis_y) * k - low * smooth,
                                       -(p @ toward)], np.float32)[g["tri"]]
        N = np.ascontiguousarray(no.reshape(-1, 3)[g["tri"]])
        s = Mat()
        s.base[:], s.shade[:], s.rim[:] = look.get("color") or (0, 0, 0), look.get("shade") or (0, 0, 0), look.get("rim") or (0, 0, 0)
        s.has_shade, s.has_rim, s.multiply = bool(look.get("shade")), bool(look.get("rim")), bool(look.get("multiply"))
        s.shade_at, s.rim_at = look.get("shade_at", -.1), look.get("rim_at", .75)
        s.tex, s.mask = _tex(look.get("image")), _tex(look.get("cut"))
        s.decals = len(look.get("decals", []))
        for i, d in enumerate(look.get("decals", [])):
            s.decal[i] = _tex(d["image"])
        lib.fill(len(g["tri"]) // 3, ptr(P), ptr(N), ptr(g["uv"]), ptr(g["duv"]), ptr(g["dm"]), ctypes.byref(s), ptr(light), ptr(view), w, h, ptr(zb), ptr(out))
    small = np.empty((h // smooth, w // smooth, 4), np.uint8)
    lib.shrink(ptr(out), w, h, smooth, ptr(small))
    return small, (left, low)
