// light.cpp: a small path tracer written for "Night Windows". It follows every ray of light through the building.
// g++ -O3 -march=native -ffast-math -fno-finite-math-only -fopenmp light.cpp -o light ;  light SCENE OUT.pfm WIDTH HEIGHT SAMPLES
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
using std::max; using std::min;
struct V { float x, y, z; };
static inline V v(float a) { return {a, a, a}; }
static inline V operator+(V a, V b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static inline V operator-(V a, V b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static inline V operator*(V a, V b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
static inline V operator*(V a, float s) { return {a.x * s, a.y * s, a.z * s}; }
static inline float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V cross(V a, V b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
static inline float len(V a) { return sqrtf(dot(a, a)); }
static inline V norm(V a) { return a * (1 / len(a)); }
static inline bool sane(float f) { uint32_t u; memcpy(&u, &f, 4); return (u & 0x7f800000u) != 0x7f800000u; }   // works even with -ffast-math
static inline float mx(V a) { return max(a.x, max(a.y, a.z)); }
struct Rng { uint64_t s; float operator()() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (s >> 40) * (1.f / 16777216.f); } };
// kind 0 box (a centre, b half size, w angle about z, r round-off unused) | 1 capsule a-b radius r | 2 ellipsoid (a centre, b radii, w angle)
struct Prim { float kind; V a, b; float r, w; V col; float emit, gloss, light; float pad[2]; };
static_assert(sizeof(Prim) == 68, "size");
struct Head { V eye, look; float fov, lens, focus, exposure; V skyLow, skyHigh; float ground; float cellX, cellY, cellW, cellH, cols, rows, depth; float moon; };
struct Hit { float t; int id; V n; };
static std::vector<Prim> P; static Head H;
struct Node { V lo, hi; int left, n; };
static std::vector<Node> N; static std::vector<int> I;
static void bounds(const Prim& p, V& lo, V& hi) {
  if (p.kind == 1) { V r = v(p.r); lo = {min(p.a.x, p.b.x), min(p.a.y, p.b.y), min(p.a.z, p.b.z)}; hi = {max(p.a.x, p.b.x), max(p.a.y, p.b.y), max(p.a.z, p.b.z)}; lo = lo - r; hi = hi + r; return; }
  float c = fabsf(cosf(p.w)), s = fabsf(sinf(p.w)); V e = {p.b.x * c + p.b.y * s, p.b.x * s + p.b.y * c, p.b.z}; lo = p.a - e; hi = p.a + e;
}
static int build(int from, int to) {
  int id = N.size(); N.push_back({}); V lo = v(1e30f), hi = v(-1e30f), cl = lo, ch = hi;
  for (int i = from; i < to; i++) { V a, b; bounds(P[I[i]], a, b); lo = {min(lo.x, a.x), min(lo.y, a.y), min(lo.z, a.z)}; hi = {max(hi.x, b.x), max(hi.y, b.y), max(hi.z, b.z)}; V c = (a + b) * .5f; cl = {min(cl.x, c.x), min(cl.y, c.y), min(cl.z, c.z)}; ch = {max(ch.x, c.x), max(ch.y, c.y), max(ch.z, c.z)}; }
  N[id].lo = lo - v(.01f); N[id].hi = hi + v(.01f); int n = to - from; if (n <= 3) { N[id].left = from; N[id].n = n; return id; }
  V e = ch - cl; int ax = e.x > e.y ? (e.x > e.z ? 0 : 2) : (e.y > e.z ? 1 : 2);
  auto key = [&](int i) { V a, b; bounds(P[i], a, b); V c = a + b; return ax == 0 ? c.x : ax == 1 ? c.y : c.z; };
  int m = (from + to) / 2; std::nth_element(I.begin() + from, I.begin() + m, I.begin() + to, [&](int a, int b) { return key(a) < key(b); });
  build(from, m); int r = build(m, to); N[id].left = r; N[id].n = 0; return id;
}
static inline bool test(const Prim& p, V o, V d, float tmax, float& t, V& n) {
  if (p.kind == 1) {
    V ba = p.b - p.a, oa = o - p.a; float baba = dot(ba, ba), bard = dot(ba, d), baoa = dot(ba, oa), rdoa = dot(d, oa), oaoa = dot(oa, oa), r2 = p.r * p.r;
    float a = baba - bard * bard, b = baba * rdoa - baoa * bard, c = baba * oaoa - baoa * baoa - r2 * baba, h = b * b - a * c;
    if (baba > 1e-6f && a > 1e-7f && h >= 0) { float q = (-b - sqrtf(h)) / a, y = baoa + q * bard; if (y > 0 && y < baba) { if (q > 1e-3f && q < tmax) { t = q; n = (oa + d * q - ba * (y / baba)) * (1 / p.r); return true; } return false; } }
    bool got = false; for (V e : {p.a, p.b}) { V oc = o - e; float b2 = dot(d, oc), c2 = dot(oc, oc) - r2, h2 = b2 * b2 - c2; if (h2 > 0) { float q = -b2 - sqrtf(h2); if (q > 1e-3f && q < tmax) { tmax = t = q; n = (oc + d * q) * (1 / p.r); got = true; } } } return got;
  }
  float c = 1, s = 0; if (p.w != 0) { c = cosf(p.w); s = sinf(p.w); }
  V q = o - p.a; V lo = {q.x * c + q.y * s, -q.x * s + q.y * c, q.z}, ld = {d.x * c + d.y * s, -d.x * s + d.y * c, d.z}; V ln;
  if (p.kind == 0) {
    V m = {1 / ld.x, 1 / ld.y, 1 / ld.z}, k = {fabsf(m.x) * p.b.x, fabsf(m.y) * p.b.y, fabsf(m.z) * p.b.z}, t1 = v(0) - m * lo - k, t2 = v(0) - m * lo + k;
    float tn = max(max(t1.x, t1.y), t1.z), tf = min(min(t2.x, t2.y), t2.z); if (tn > tf || tf < 1e-3f) return false; if (tn < 1e-3f || tn > tmax) return false; t = tn;
    ln = tn == t1.x ? V{ld.x > 0 ? -1.f : 1.f, 0, 0} : tn == t1.y ? V{0, ld.y > 0 ? -1.f : 1.f, 0} : V{0, 0, ld.z > 0 ? -1.f : 1.f};
  } else {
    V iv = {1 / p.b.x, 1 / p.b.y, 1 / p.b.z}, a = lo * iv, b = ld * iv; float A = dot(b, b), B = dot(a, b), C = dot(a, a) - 1, h = B * B - A * C; if (h < 0) return false;
    float x = (-B - sqrtf(h)) / A; if (x < 1e-3f || x > tmax) return false; t = x; ln = norm((a + b * x) * iv);
  }
  n = {ln.x * c - ln.y * s, ln.x * s + ln.y * c, ln.z}; return true;
}
static bool trace(V o, V d, Hit& h, bool any = false, int skip = -1) {
  V iv = {1 / d.x, 1 / d.y, 1 / d.z}; int st[64], sp = 0; st[sp++] = 0; bool got = false;
  while (sp) { const Node& n = N[st[--sp]]; V a = (n.lo - o) * iv, b = (n.hi - o) * iv; float tn = max(max(min(a.x, b.x), min(a.y, b.y)), min(a.z, b.z)), tf = min(min(max(a.x, b.x), max(a.y, b.y)), max(a.z, b.z)); if (tn > tf || tf < 0 || tn > h.t) continue;
    if (n.n) { for (int i = n.left; i < n.left + n.n; i++) { int k = I[i]; if (k == skip || P[k].light == 2) continue;   // light 2 = a film lamp nobody sees
      float t; V m; if (test(P[k], o, d, h.t, t, m)) { if (any) { if (P[k].light == 0) return true; continue; } h.t = t; h.id = k; h.n = m; got = true; } } }
    else { int me = &n - &N[0]; int l = me + 1, r = n.left; const Node &L = N[l], &R = N[r]; float dl = dot((L.lo + L.hi) * .5f - o, d), dr = dot((R.lo + R.hi) * .5f - o, d); if (dl < dr) { st[sp++] = r; st[sp++] = l; } else { st[sp++] = l; st[sp++] = r; } } }
  return got;
}
// lights: one list for each room, one for everything outside
struct Set { std::vector<int> id; std::vector<float> cdf; float sum = 0; void add(int i, float w) { id.push_back(i); sum += w; cdf.push_back(sum); } int pick(float u, float& p) const { int k = std::lower_bound(cdf.begin(), cdf.end(), u * sum) - cdf.begin(); k = min<int>(k, id.size() - 1); p = (cdf[k] - (k ? cdf[k - 1] : 0)) / sum; return id[k]; } };
static std::vector<Set> Room; static Set All;
static int cell(V p) { if (p.z > -.05f || p.z < -H.depth - 1) return -1; int c = floorf((p.x - H.cellX) / H.cellW), r = floorf((p.y - H.cellY) / H.cellH); return c < 0 || r < 0 || c >= H.cols || r >= H.rows ? -1 : r * (int)H.cols + c; }
static float area(const Prim& p) { return p.kind == 1 ? 6.2832f * p.r * (len(p.b - p.a) + 2 * p.r) : p.kind == 0 ? 8 * (p.b.x * p.b.y + p.b.y * p.b.z + p.b.x * p.b.z) : 12.566f * powf((powf(p.b.x * p.b.y, 1.6f) + powf(p.b.x * p.b.z, 1.6f) + powf(p.b.y * p.b.z, 1.6f)) / 3, .625f); }
static V sky(V d) { float k = max(0.f, min(1.f, -d.y * 1.6f + .25f)); V a = H.skyLow * (1 - k) + H.skyHigh * k; float m = max(0.f, d.z * .8f - d.y * .5f - d.x * .35f); return a + V{.10f, .19f, .30f} * (H.moon * m * m); }
static V hemi(V n, Rng& r) { float u = 6.2832f * r(), z = r(), s = sqrtf(z); V a = fabsf(n.x) > .5f ? V{0, 1, 0} : V{1, 0, 0}, t = norm(cross(a, n)), b = cross(n, t); return norm(t * (cosf(u) * s) + b * (sinf(u) * s) + n * sqrtf(max(0.f, 1 - z))); }
static V direct(V x, V n, Rng& r) {                       // one ray straight to one lamp
  int c = cell(x); const Set* own = c >= 0 && Room[c].id.size() ? &Room[c] : nullptr; float po = own ? .75f : 0, p; int id; if (!All.id.size()) return v(0);
  if (r() < po) id = own->pick(r(), p); else id = All.pick(r(), p);
  // true chance of this lamp over both ways of picking it
  float pa = 0, pb = 0; const Prim& L = P[id]; pa = L.pad[0] / All.sum; if (own && (int)L.pad[1] == c + 1) pb = L.pad[0] / own->sum; p = po * pb + (1 - po) * pa;
  V y; float A; if (L.kind == 1) { float k = r(); V m = L.a + (L.b - L.a) * k; V w = norm(x - m); y = m + w * L.r; A = 2 * L.r * (len(L.b - L.a) + 1.57f * L.r); V d = y - x; float q = dot(d, d), t = sqrtf(q); d = d * (1 / t); float cs = dot(n, d); if (cs <= 0) return v(0); Hit h{t - .05f, -1, {}}; if (trace(x, d, h, true)) return v(0); return L.col * (L.emit * cs * A / (q + 30) / p * .3183f); }
  if (L.kind == 0 && L.w == 0) {                          // a flat lamp: a point on one of the sides that x can see
    V o = x - L.a, h = L.b; float ax = fabsf(o.x) > h.x ? 4 * h.y * h.z : 0, ay = fabsf(o.y) > h.y ? 4 * h.x * h.z : 0, az = fabsf(o.z) > h.z ? 4 * h.x * h.y : 0, S = ax + ay + az; if (S <= 0) return v(0);
    float u = r() * S, a = 2 * r() - 1, b = 2 * r() - 1; V m; if (u < ax) { m = {o.x > 0 ? 1.f : -1.f, 0, 0}; y = {m.x * h.x, a * h.y, b * h.z}; } else if (u < ax + ay) { m = {0, o.y > 0 ? 1.f : -1.f, 0}; y = {a * h.x, m.y * h.y, b * h.z}; } else { m = {0, 0, o.z > 0 ? 1.f : -1.f}; y = {a * h.x, b * h.y, m.z * h.z}; }
    V d = L.a + y - x; float q = dot(d, d), t = sqrtf(q); d = d * (1 / t); float cs = dot(n, d), cl = -dot(m, d); if (cs <= 0 || cl <= 0) return v(0); Hit k{t - .05f, -1, {}}; if (k.t > 0 && trace(x, d, k, true)) return v(0);
    return L.col * (L.emit * cs * cl * S / (q + 30) / p * .3183f);
  }
  V d0 = L.a - x; float R = min(L.b.x, min(L.b.y, L.b.z)); y = L.a + norm(V{r() - .5f, r() - .5f, r() - .5f}) * R; V d = y - x; float q = dot(d, d), t = sqrtf(q); d = d * (1 / t); float cs = dot(n, d); if (cs <= 0) return v(0); Hit h{t - R * 1.05f, -1, {}}; if (h.t > 0 && trace(x, d, h, true)) return v(0); (void)d0;
  return L.col * (L.emit * cs * 3.1416f * R * R / (q + 30) / p * .3183f);
}
static float grain(int x, int y) { uint32_t h = x * 374761393u + y * 668265263u; h = (h ^ (h >> 13)) * 1274126177u; return ((h ^ (h >> 16)) & 0xffff) / 65535.f; }
static float cloud(float x, float y) { int a = floorf(x), b = floorf(y); float u = x - a, w = y - b; u = u * u * (3 - 2 * u); w = w * w * (3 - 2 * w); return (grain(a, b) * (1 - u) + grain(a + 1, b) * u) * (1 - w) + (grain(a, b + 1) * (1 - u) + grain(a + 1, b + 1) * u) * w; }
struct Px { V c, alb, n; float z; };
static Px shoot(V o, V d, Rng& r) {
  Px out{{0, 0, 0}, {1, 1, 1}, {0, 0, 0}, 1e5f}; V thr = v(1); bool first = true, mirror = true;
  for (int k = 0; k < 6; k++) {
    Hit h{1e9f, -1, {}}; if (!trace(o, d, h)) { out.c = out.c + thr * sky(d); break; }
    const Prim& p = P[h.id]; V x = o + d * h.t, n = dot(h.n, d) < 0 ? h.n : h.n * -1.f;
    if (first) { out.z = h.t; out.n = n; }
    if (p.emit > 0 && (mirror || p.light == 0)) { V e = p.col * p.emit; if (first && p.light) { float f = max(0.f, -dot(d, n)); e = e * (.55f + .45f * f); } out.c = out.c + thr * e; if (p.light) break; }
    else if (p.emit > 0 && p.light) break;
    if (!sane(x.x + x.y + x.z)) break;
    V col = p.col; float g = p.gloss; V nn = n;
    if (g > 1.5f) {                                       // wet street: smooth puddles between rough stone
      float a = cloud(x.x / 210, x.z / 120) * 1.1f + cloud(x.x / 74 + 9, x.z / 46) * .6f + cloud(x.x / 23, x.z / 15) * .3f - .72f, wet = max(0.f, min(1.f, a * 3.2f + .2f)); g = .25f + .72f * wet;
      float rp = (1 - wet) * .10f + .012f; nn = norm(n + V{(r() - .5f) * rp + .012f * sinf(x.x * .3f + x.z * .11f), 0, (r() - .5f) * rp * 2.2f}); col = col * (1 - .55f * wet);
    }
    float cs = max(0.f, -dot(d, nn)), F = (g > 1e-3f ? .04f + .96f * powf(max(0.f, 1 - cs), 5) : 0) * min(1.f, g * 1.35f); if (p.gloss > 1.5f) F = min(1.f, F * 1.9f + .05f * g);
    F = min(F, .95f);
    if (first) out.alb = V{max(col.x, .03f), max(col.y, .03f), max(col.z, .03f)};
    if (r() < max(F, g > 1e-3f ? .08f : 0.f)) { float pr = max(F, .08f); thr = thr * (F / pr); V rd = d - nn * (2 * dot(d, nn)); float ro = p.gloss > 1.5f ? 0 : .22f * (1 - g); if (ro > 0) rd = norm(rd + V{r() - .5f, r() - .5f, r() - .5f} * ro); if (dot(rd, n) <= 0) rd = d - n * (2 * dot(d, n)); d = rd; o = x + n * .04f; mirror = true; first = false; continue; }
    thr = thr * (1 / (1 - max(F, g > 1e-3f ? .08f : 0.f))) * (1 - F); x = x + n * .04f; V td = thr * col; V L = td * direct(x, n, r);
    if (k) { float m = mx(L); if (m > 6) L = L * (6 / m); }
    out.c = out.c + L; thr = td; first = false; mirror = false; if (k > 1) { float q = min(.95f, mx(thr)); if (r() > q) break; thr = thr * (1 / q); } d = hemi(n, r); o = x;
  }
  out.c = {max(out.c.x, 0.f), max(out.c.y, 0.f), max(out.c.z, 0.f)}; if (!sane(out.c.x) || !sane(out.c.y) || !sane(out.c.z)) out.c = v(0); if (!sane(out.n.x + out.n.y + out.n.z)) out.n = {0, 0, 1}; if (!sane(out.alb.x + out.alb.y + out.alb.z)) out.alb = v(1); if (!sane(out.z)) out.z = 1e5f; return out;
}
int main(int ac, char** av) {
  FILE* f = fopen(av[1], "rb"); if (!f || fread(&H, sizeof H, 1, f) != 1) return 1; Prim p; while (fread(&p, sizeof p, 1, f) == 1) P.push_back(p); fclose(f);
  int W = atoi(av[3]), HH = atoi(av[4]), S = atoi(av[5]); I.resize(P.size()); for (size_t i = 0; i < P.size(); i++) I[i] = i; N.reserve(P.size() * 2); build(0, P.size());
  Room.resize((int)(H.cols * H.rows)); for (size_t i = 0; i < P.size(); i++) if (P[i].light && P[i].emit > 0) { float w = area(P[i]) * P[i].emit * (P[i].col.x + P[i].col.y + P[i].col.z) * (P[i].light == 3 ? 40 : 1); int c = cell(P[i].a); P[i].pad[0] = w; P[i].pad[1] = c + 1; All.add(i, w); if (c >= 0) Room[c].add(i, w); }
  V fw = norm(H.look - H.eye), rt = norm(cross({0, -1, 0}, fw)), up = cross(rt, fw); rt = rt * -1.f; if (rt.x < 0) rt = rt * -1.f; up = V{0, 0, 0} - cross(fw, rt); if (up.y > 0) up = up * -1.f; float sc = tanf(H.fov * .5f);
  std::vector<Px> img(W * HH);
#pragma omp parallel for schedule(dynamic, 4)
  for (int y = 0; y < HH; y++) for (int x = 0; x < W; x++) {
    Rng r{(uint64_t)(y * 73856093u ^ x * 19349663u) * 2654435761u + 88172645463325252ull}; for (int i = 0; i < 6; i++) r(); Px a{{0, 0, 0}, {0, 0, 0}, {0, 0, 0}, 0};
    int q = max(1, (int)sqrtf(S)); int n = 0;
    for (int s = 0; s < S; s++) { float jx = (s % q + r()) / q, jy = ((s / q) % q + r()) / q; float px = ((x + jx) / W * 2 - 1) * sc, py = (1 - (y + jy) / HH * 2) * sc * HH / W; V d = norm(fw + rt * px + up * py), o = H.eye;
      if (H.lens > 0) { V at = o + d * (H.focus / dot(d, fw)); float an = 6.2832f * r(), ra = H.lens * sqrtf(r()); o = o + rt * (cosf(an) * ra) + up * (sinf(an) * ra); d = norm(at - o); }
      Px b = shoot(o, d, r); float m = mx(b.c); if (m > 14) b.c = b.c * (14 / m); a.c = a.c + b.c; a.alb = a.alb + b.alb; a.n = a.n + b.n; a.z += min(b.z, 1e5f); n++; }
    float k = 1.f / n; a.c = a.c * k; a.alb = a.alb * k; a.n = a.n * k; a.z *= k; img[y * W + x] = a;
  }
  // calm the last grain: a small edge-aware blur of the light only, never of colours or edges
  int passes = ac > 6 ? atoi(av[6]) : 4; std::vector<V> L(W * HH), M(W * HH); for (int i = 0; i < W * HH; i++) L[i] = {img[i].c.x / max(img[i].alb.x, .02f), img[i].c.y / max(img[i].alb.y, .02f), img[i].c.z / max(img[i].alb.z, .02f)};
  for (int k = 0; k < passes; k++) { int st = 1 << k; float sl = 1.6f / (1 << k) * (S < 48 ? 1.6f : 1);
#pragma omp parallel for schedule(dynamic, 8)
    for (int y = 0; y < HH; y++) for (int x = 0; x < W; x++) { int i = y * W + x; const Px& c = img[i]; V s = v(0); float ws = 0; static const float g[3] = {.375f, .25f, .0625f}; float lc = log1pf(mx(L[i]) * 4);
      for (int dy = -2; dy <= 2; dy++) for (int dx = -2; dx <= 2; dx++) { int X = x + dx * st, Y = y + dy * st; if (X < 0 || Y < 0 || X >= W || Y >= HH) continue; int j = Y * W + X; const Px& q = img[j]; V da = q.alb - c.alb, dn = q.n - c.n; float w = g[abs(dx)] * g[abs(dy)] * expf(-dot(da, da) * 160 - dot(dn, dn) * 9 - fabsf(q.z - c.z) / (c.z * .004f + 1) - fabsf(log1pf(mx(L[j]) * 4) - lc) / sl); s = s + L[j] * w; ws += w; }
      M[i] = s * (1 / ws); } std::swap(L, M); }
  f = fopen(av[2], "wb"); fprintf(f, "PF\n%d %d\n-1.0\n", W, HH); for (int y = HH - 1; y >= 0; y--) for (int x = 0; x < W; x++) { const Px& c = img[y * W + x]; V o = {L[y * W + x].x * max(c.alb.x, .02f), L[y * W + x].y * max(c.alb.y, .02f), L[y * W + x].z * max(c.alb.z, .02f)}; fwrite(&o, 12, 1, f); } fclose(f); return 0;
}
