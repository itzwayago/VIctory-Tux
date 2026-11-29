//! A stand-in for the indirect light the title traces rays for.
//!
//! With the ray-tracing structure builder off (`crate::pipeline::builder_runs`)
//! the title's rays find nothing. Its program that resolves the diffuse light
//! of its screen probes (`CS_ScreenProbes_TemporalResolve_*`) then leaves the
//! sky's light outdoors, nothing indoors (walls are black where no lamp or
//! sun reaches) and, in blocks of the picture's tiles, what the probes'
//! memory held. Right after that program the light is raised to an estimate
//! and bounded by a multiple of it.
//!
//! That a stand-in can be put there, and in which of the program's images,
//! is beloooo's find (VIctory-Belobug-AMD, 06031237, 4f45ab88, cd9f78ce,
//! GPL-3.0-or-later), which puts a constant there, shaded in creases from the
//! scene's depth. The estimate here is worked out from the frame instead, so
//! it follows the hour, the room and its lamps by itself: the light the
//! visible surfaces send out (the title keeps it for its own screen traces:
//! `CS_CacheScreenSpaceRadiance`, the frame before) is averaged in 64x36
//! cells, and every point gets the mean of the cells weighted by the share of
//! its surroundings they cover, as a directional value (first-order harmonics
//! at 160x90 points, taken between them by depth).
//!
//! What it assumes: what is not on screen sends out what is (with a slow
//! mean of the last seconds, so that turning into a dark corner is not black
//! at once). No occlusion but the creases'.
//!
//! `VICTORY_AMBIENT`:
//! - unset or `0`/`off`: the title's own output.
//! - a number: that share of the estimate (1: all of it).
//! - `constant:<level>`: the constant, as beloooo's fork has it.
//!
//! `VICTORY_AMBIENT_SHADE=<strength>,<radius in metres>` sets the creases.
//!
//! The air of a room is lit by the same probes: without rays they hold the
//! sky's light indoors too, a brown veil at sunset. `VICTORY_AMBIENT_AIR`
//! bounds what the air scatters by a multiple of the light around.
//!
//! Reflections are traced too, at half the picture's size: rays the title's
//! screen-space march resolves (`CS_ResolveScreenSpace`) take the light seen
//! on screen; the others go to the structures, find nothing, and `CS_RayMiss`
//! gives each the sky's light from the sky's cube maps (much brighter than a
//! dim room and blue). `VICTORY_AMBIENT_SPECULAR` replaces that miss output
//! right after `CS_RayMiss` with the directional estimate along the reflected
//! direction (`Role::Miss`); `CS_ResolveScreenSpace` still writes screen-space
//! hits over it.

use std::sync::atomic::{AtomicU64, Ordering as AtomicOrdering};
use std::sync::{Mutex, OnceLock};

use windows::Win32::Graphics::Direct3D12::*;
use windows::core::s;

use crate::host::{HostList, host};

/// Programs of the title the stand-in follows.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Role {
    /// Resolves the diffuse light.
    Resolve,
    /// Keeps the light visible surfaces send out.
    Radiance,
    /// Adds the lamps' light to what the air scatters (the last program
    /// that writes that volume before it is summed up along the view).
    Air,
    /// Resolves the traced reflections.
    Reflect,
    /// Gives the reflection rays that found nothing the sky's light
    /// (`CS_RayMiss`, not `CS_RayMiss_Volumetrics` nor the screen probes').
    Miss,
}

/// The program's part in this, by its name in the container.
pub(crate) fn role(container: &[u8]) -> Option<Role> {
    let has = |name: &[u8]| container.windows(name.len()).any(|w| w == name);
    if has(b"CS_TemporalResolve2_Opaque") || has(b"CS_TemporalResolve1_Alpha") {
        Some(Role::Reflect)
    } else if has(b"CS_ScreenProbes_TemporalResolve") {
        Some(Role::Resolve)
    } else if has(b"CS_CacheScreenSpaceRadiance") {
        Some(Role::Radiance)
    } else if has(b"CS_AccumulateLocalLightInscatteringVolume") {
        Some(Role::Air)
    } else if is_miss(container) {
        Some(Role::Miss)
    } else {
        None
    }
}

/// `CS_RayMiss_` and the eight hex digits of a variant's hash.
fn is_miss(container: &[u8]) -> bool {
    const NAME: &[u8] = b"CS_RayMiss_";
    container.windows(NAME.len() + 9).any(|w| {
        w.starts_with(NAME) && w[NAME.len()..NAME.len() + 8].iter().all(u8::is_ascii_hexdigit) && w[NAME.len() + 8] == b'_'
    })
}

/// Where the resolve writes the diffuse light (R9G9B9E5 as 32-bit integers)
/// and reads the scene's depth, and where the other writes the light of
/// visible surfaces: root parameter and place in its table, in dwords.
pub(crate) const LIGHT: (u8, u32) = (1, 176);
pub(crate) const DEPTH: (u8, u32) = (0, 464);
pub(crate) const RADIANCE: (u8, u32) = (1, 16);
/// Where the light the air scatters is.
pub(crate) const AIR: (u8, u32) = (1, 32);
/// Where the reflections' resolves write them: the first of these places
/// that holds a 2D image of their format.
pub(crate) const REFLECTIONS: [(u8, u32); 2] = [(1, 128), (1, 136)];
/// Where the miss program writes the reflected light (R11G11B10, half the
/// picture's size) and where it reads the depth it is given (half-res
/// R32_FLOAT at (1, 96) or full-res D32).
pub(crate) const MISS_LIGHT: (u8, u32) = (1, 104);
pub(crate) const MISS_DEPTH: (u8, u32) = (1, 96);
/// The miss program's first root constant: which surfaces its rays are of.
pub(crate) const MISS_OPAQUE: u32 = 0;
pub(crate) const MISS_ALPHA: u32 = 1;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Set {
    Off,
    Estimate(f32),
    Constant(f32),
}

fn parse(set: &str) -> Set {
    let set = set.trim();
    let number = |t: &str| t.trim().parse::<f32>().ok().filter(|v| v.is_finite() && *v > 0.0);
    match set.strip_prefix("constant:") {
        Some(level) => number(level).map_or(Set::Off, Set::Constant),
        None => number(set).map_or(Set::Off, Set::Estimate),
    }
}

fn set() -> Set {
    static SET: OnceLock<Set> = OnceLock::new();
    *SET.get_or_init(|| parse(&std::env::var("VICTORY_AMBIENT").unwrap_or_default()))
}

/// `VICTORY_AMBIENT_SPECULAR=<share>[,<sky>]`: reflections whose rays found
/// nothing take `share` of the estimate along the reflected direction instead
/// of the sky's light; `sky` (0 to 1, 0 if not given) of them stays the
/// title's sky, made no brighter than the estimate. Unset or 0: the title's
/// sky.
#[derive(Clone, Copy, PartialEq, Debug)]
struct Specular {
    share: f32,
    sky: f32,
}

fn parse_specular(set: &str) -> Option<Specular> {
    let mut parts = set.split(',').map(|t| t.trim().parse::<f32>().ok().filter(|v| v.is_finite()));
    let share = parts.next().flatten().filter(|v| *v > 0.0)?;
    let sky = parts.next().flatten().map_or(0.0, |v| v.clamp(0.0, 1.0));
    Some(Specular { share, sky })
}

fn specular() -> Option<Specular> {
    static SET: OnceLock<Option<Specular>> = OnceLock::new();
    *SET.get_or_init(|| parse_specular(&std::env::var("VICTORY_AMBIENT_SPECULAR").unwrap_or_default()))
}

/// Minimum floor of the slow room mean applied after crease darkening
/// (`VICTORY_AMBIENT_FLOOR=<fraction>`, default `0.22`; `0` disables) so
/// shaded faces and dim rooms do not crush shadows to pure black.
fn shadow_floor() -> f32 {
    static SET: OnceLock<f32> = OnceLock::new();
    *SET.get_or_init(|| parse_floor(&std::env::var("VICTORY_AMBIENT_FLOOR").unwrap_or_default()))
}

fn parse_floor(set: &str) -> f32 {
    let set = set.trim();
    if set.is_empty() {
        return 0.22;
    }
    set.parse::<f32>()
        .ok()
        .filter(|v| v.is_finite() && *v >= 0.0)
        .map_or(0.22, |v| v.clamp(0.0, 1.0))
}

/// Maximum multiple of the estimate kept from the title's own diffuse resolve
/// (`VICTORY_AMBIENT_MOST=<multiple>`, default `2.0`).
fn most_bound() -> f32 {
    static SET: OnceLock<f32> = OnceLock::new();
    *SET.get_or_init(|| parse_most(&std::env::var("VICTORY_AMBIENT_MOST").unwrap_or_default()))
}

fn parse_most(set: &str) -> f32 {
    let set = set.trim();
    if set.is_empty() {
        return 2.0;
    }
    set.parse::<f32>()
        .ok()
        .filter(|v| v.is_finite() && *v >= 0.0)
        .unwrap_or(2.0)
}

/// Select the original magenta-only probe filter (`VICTORY_AMBIENT_MAGENTA=1`).
/// When unset, [`ambient_filter`] controls magenta, neon green, and blue outlier rejection.
fn magenta_only() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("VICTORY_AMBIENT_MAGENTA").is_some_and(|s| s == "1"))
}

/// Probe colours taken as uninitialized garbage (`VICTORY_AMBIENT_FILTER`):
/// `0` none, `1` magenta and neon green, `2` (default) electric blue too.
/// Filtering neon-green/blue probe outliers prevents tinted foliage.
fn ambient_filter() -> f32 {
    static SET: OnceLock<f32> = OnceLock::new();
    *SET.get_or_init(|| {
        let set = std::env::var("VICTORY_AMBIENT_FILTER").unwrap_or_default();
        let v = set.trim().parse().ok().filter(|v: &f32| v.is_finite() && *v >= 0.0).unwrap_or(2.0);
        if v > 0.0 {
            tracing::info!(filter = v, "probe colours taken as garbage (VICTORY_AMBIENT_FILTER)");
        }
        v
    })
}

/// Whether `place` + `gather` are shared across `Role::Resolve` and
/// `Role::Miss` within the same title frame (`VICTORY_AMBIENT_GATHER_ONCE=0`
/// runs them independently on every role).
fn gather_once() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("VICTORY_AMBIENT_GATHER_ONCE").is_none_or(|v| v != "0"))
}

/// Whether `gather` samples every other radiance cell in a checkerboard pattern
/// (`VICTORY_AMBIENT_HALF_GATHER=0` visits all 2304 cells per grid point).
fn half_gather() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("VICTORY_AMBIENT_HALF_GATHER").is_none_or(|v| v != "0"))
}

/// Whether the stand-in is on: set (diffuse or specular), and the title's
/// rays find nothing.
pub(crate) fn on() -> bool {
    (set() != Set::Off || specular().is_some()) && !crate::pipeline::builder_runs()
}

/// The most the air scatters, as a multiple of the light around
/// (`VICTORY_AMBIENT_AIR=<multiple>`; unset or 0: what the title has).
fn air() -> f32 {
    static SET: OnceLock<f32> = OnceLock::new();
    *SET.get_or_init(|| {
        let set = std::env::var("VICTORY_AMBIENT_AIR").unwrap_or_default();
        set.trim().parse().ok().filter(|v: &f32| v.is_finite() && *v > 0.0).unwrap_or(0.0)
    })
}

/// The most a reflection may hold, as a multiple of the light around
/// (`VICTORY_AMBIENT_REFLECT=<multiple>`; `0` or `off`: the title's own).
/// Unset: [`REFLECT`]. Active only while `VICTORY_AMBIENT` is set and the
/// builder does not run.
fn reflect() -> f32 {
    static SET: OnceLock<f32> = OnceLock::new();
    *SET.get_or_init(|| {
        let held = std::env::var("VICTORY_AMBIENT_REFLECT").map_or(REFLECT, |v| parse_reflect(&v));
        if held > 0.0 && set() != Set::Off {
            tracing::info!(
                held,
                "reflections held to a multiple of the light around (VICTORY_AMBIENT_REFLECT)"
            );
        }
        held
    })
}

/// The multiple when the switch is unset.
const REFLECT: f32 = 1.0;

fn parse_reflect(set: &str) -> f32 {
    let set = set.trim();
    if set.is_empty() {
        return REFLECT;
    }
    set.parse()
        .ok()
        .filter(|v: &f32| v.is_finite() && *v > 0.0)
        .unwrap_or(0.0)
}

/// How the slow mean of the light around follows the frames
/// (`VICTORY_AMBIENT_SETTLE=<time constant in ms>[,<jump factor>[,<fresh
/// seconds>]]`; unset: 250,3; 0: 0.04 of the way a frame, as before, which is 25
/// frames: 0.8 s at the console's 30 frames a second, 2-4 s at 7-13). Set,
/// it is the same share of the way a second whatever the frame rate, and a
/// change by more than the jump factor (default 3; 0: none) is taken at
/// once. Fresh seconds (default 0: none): for that long after such a jump
/// the light the title's own resolve left is bounded by the estimate, not
/// four times it, rising back to four times by the end.
#[derive(Clone, Copy)]
struct Settle {
    ms: f32,
    jump: f32,
    fresh: f32,
}

fn settle() -> Option<Settle> {
    static SET: OnceLock<Option<Settle>> = OnceLock::new();
    *SET.get_or_init(|| {
        // Default on (250 ms, jump factor 3: reports/LIGHT-POPIN.md); `0`
        // gives the old 0.04 of the way a frame.
        let set = std::env::var("VICTORY_AMBIENT_SETTLE").unwrap_or_else(|_| "250,3,1.5".to_owned());
        let mut parts = set.split(',').map(|p| p.trim().parse::<f32>().ok());
        let ms = parts.next().flatten().filter(|v| v.is_finite() && *v > 0.0)?;
        let jump = parts.next().flatten().filter(|v| v.is_finite() && *v >= 0.0).unwrap_or(3.0);
        let fresh = parts.next().flatten().filter(|v| v.is_finite() && *v >= 0.0).unwrap_or(1.5);
        tracing::info!(
            ms,
            jump,
            fresh,
            "the stand-in's mean of the light around settles by the clock (VICTORY_AMBIENT_SETTLE)"
        );
        Some(Settle { ms, jump, fresh })
    })
}

/// Mean interpolation weight and elapsed seconds, sampled once per Radiance
/// dispatch so `follow` and `dt` stay consistent across clock boundaries.
fn follow(role: Role) -> (f32, f32) {
    if role == Role::Radiance
        && let Some(settle) = settle()
    {
        let dt = frame_ms();
        return (-(-dt / settle.ms).exp_m1(), dt / 1000.0);
    }
    (0.04, 0.0)
}

/// Milliseconds since the last keeping (`Role::Radiance`, once a frame);
/// the first, and after a pause of over a second, as a frame of 30.
fn frame_ms() -> f32 {
    static LAST: Mutex<Option<u64>> = Mutex::new(None);
    let mut last = LAST.lock().unwrap_or_else(|e| e.into_inner());
    let now = crate::host::now_ms();
    match last.replace(now).map(|t| now.saturating_sub(t)) {
        Some(dt @ 0..=1000) => dt.max(1) as f32,
        _ => 33.0,
    }
}

/// Strength and radius of the creases' shade.
fn shade() -> [f32; 2] {
    static SET: OnceLock<[f32; 2]> = OnceLock::new();
    *SET.get_or_init(|| {
        let mut shade = [1.0, 0.6];
        let set = std::env::var("VICTORY_AMBIENT_SHADE").unwrap_or_default();
        for (to, v) in shade.iter_mut().zip(set.split(',')) {
            if let Ok(v) = v.trim().parse() {
                *to = v;
            }
        }
        shade
    })
}

const SOURCE: &str = r#"
#define RS "RootConstants(num32BitConstants=16, b0), DescriptorTable(SRV(t0)), DescriptorTable(UAV(u0)), UAV(u1), UAV(u2), UAV(u3)"
#define CX 64
#define CY 36
#define CELLS (CX * CY)
#define PX 160
#define PY 90
cbuffer Set : register(b0) {
    float level; float constant; float strength; float radius;
    float near; float tan_y; uint width; uint height;
    float follow; float most; float air; uint probe;
    float jump; float fresh; float dt; float floor_frac;
};
Texture2D<float> depth : register(t0);
// Cells: the light they send out (then, at CELLS, the slow mean), from
// CELLS + 1 on where they are.
RWStructuredBuffer<float4> cells : register(u1);
// Three a point: red, green and blue, each a mean and a direction.
RWStructuredBuffer<float4> points : register(u2);
// For the light probe (`crate::lightprobe`): sampled pixels, and the sums of
// what the title's resolve left, what was found and what was written.
RWByteAddressBuffer stats : register(u3);
static const float3 LUMA = float3(0.2126, 0.7152, 0.0722);

// The point seen at a texel, in metres from the eye (x right, y up, z away).
float3 seen(int2 p, float2 size) {
    p = clamp(p, int2(0, 0), int2(size) - 1);
    float d = depth.Load(int3(p, 0));
    float z = min(near / max(d, 1e-7), 1000.0);
    float2 ndc = (float2(p) + 0.5) / size * 2.0 - 1.0;
    return float3(ndc.x * tan_y * size.x / size.y * z, -ndc.y * tan_y * z, z);
}

#ifdef KEEP
RWTexture2D<float3> radiance : register(u0);
[RootSignature(RS)]
[numthreads(8, 4, 1)]
void keep(uint3 at : SV_DispatchThreadID) {
    uint w, h;
    radiance.GetDimensions(w, h);
    float3 sum = 0;
    for (uint y = 0; y < 5; y++) for (uint x = 0; x < 5; x++) {
        uint2 p = uint2((float2(at.xy) + (float2(x, y) + 0.5) / 5.0) * float2(w, h) / float2(CX, CY));
        float3 c = max(radiance[p], 0.0);
        c = any((asuint(c) & 0x7f800000u) == 0x7f800000u) ? 0.0 : c;
        // Softly compress direct-sun hotspots above luma 1.0 so white surfaces
        // cannot self-bounce into bloom feedback, while keeping dim/normal scenes linear.
        sum += c / (1.0 + max(dot(c, LUMA) - 1.0, 0.0) / 16.0);
    }
    cells[at.y * CX + at.x] = float4(sum / 25.0, 1.0);
}
[RootSignature(RS)]
[numthreads(1, 1, 1)]
void mean() {
    float3 sum = 0;
    for (uint i = 0; i < CELLS; i++) sum += cells[i].rgb;
    float4 was = cells[CELLS];
    float3 now = sum / CELLS;
    // (`jump` > 0: a change of more than that factor either way is
    // followed at once, as a new room is.)
    float a = max(dot(now, LUMA), 1e-5), b = max(dot(was.rgb, LUMA), 1e-5);
    bool jumped = jump > 0.0 && max(a / b, b / a) > jump;
    // Its fourth part: seconds since the light around last jumped (from
    // 0.001; 0: nothing kept yet).
    float age = was.a > 0.0 && !jumped ? was.a + dt : 0.001;
    cells[CELLS] = float4(was.a > 0.0 ? lerp(was.rgb, now, jumped ? 1.0 : follow) : now, age);
}
#endif

#ifdef PLACE
[RootSignature(RS)]
[numthreads(8, 4, 1)]
void place(uint3 at : SV_DispatchThreadID) {
    float2 size = float2(width, height);
    float3 p = seen(int2((float2(at.xy) + 0.5) * size / float2(CX, CY)), size);
    cells[CELLS + 1 + at.y * CX + at.x] = float4(p, p.z * p.z);
}
#endif

#ifdef GATHER
[RootSignature(RS)]
[numthreads(8, 2, 1)]
void gather(uint3 at : SV_DispatchThreadID) {
    float2 size = float2(width, height);
    float3 p = seen(int2((float2(at.xy) + 0.5) * size / float2(PX, PY)), size);
    float r2 = 0.25 + 0.0025 * p.z * p.z;
    float whole = 0;
    float3 toward = 0, light = 0, red = 0, green = 0, blue = 0;
#ifdef HALF_GATHER
    uint start_cell = (at.x ^ at.y) & 1u;
    for (uint i = start_cell; i < CELLS; i += 2u) {
#else
    for (uint i = 0; i < CELLS; i++) {
#endif
        float4 c = cells[CELLS + 1 + i];
        float3 L = cells[i].rgb;
        float3 d = c.xyz - p;
        float dd = dot(d, d);
        float w = c.w / (dd + r2);
        float3 dir = d / sqrt(dd + 0.25 * r2);
        whole += w;
        toward += w * dir;
        light += w * L;
        red += w * L.r * dir;
        green += w * L.g * dir;
        blue += w * L.b * dir;
    }
    whole = max(whole, 1e-6);
    light /= whole;
    toward /= whole;
    uint at0 = (at.y * PX + at.x) * 3;
    points[at0] = float4(red / whole - light.r * toward, light.r);
    points[at0 + 1] = float4(green / whole - light.g * toward, light.g);
    points[at0 + 2] = float4(blue / whole - light.b * toward, light.b);
}
#endif

#ifdef AIR
RWTexture3D<float3> scattered : register(u0);
// No more than a multiple of the light around: of the room as the last
// seconds showed it, and of the surface seen in this direction (towards a
// window the air outside may be as bright as the sky is).
[RootSignature(RS)]
[numthreads(8, 8, 2)]
void clear_air(uint3 at : SV_DispatchThreadID) {
    uint w, h, d;
    scattered.GetDimensions(w, h, d);
    if (at.x >= w || at.y >= h || at.z >= d) return;
    uint2 q = min(uint2((float2(at.xy) + 0.5) / float2(w, h) * float2(PX, PY)), uint2(PX - 1, PY - 1));
    uint at0 = (q.y * PX + q.x) * 3;
    float3 seen_there = float3(points[at0].w, points[at0 + 1].w, points[at0 + 2].w);
    float far = float(at.z) / float(d);
    float cap = air * lerp(dot(cells[CELLS].rgb, LUMA), dot(seen_there, LUMA), far);
    float3 c = scattered[at];
    if (any((asuint(c) & 0x7f800000u) == 0x7f800000u)) {
        scattered[at] = 0.0;
        return;
    }
    float has = dot(c, LUMA);
    if (has > cap) scattered[at] = c * (cap / has);
}
#endif

#ifdef MISS_REFLECT
RWTexture2D<float3> reflected : register(u0);
// Each texel of the reflections' image (half the picture's size): the light
// the points around send along the reflected direction, as `raise` takes it
// along the normal; `level` is the share, `constant` the share of the
// title's sky kept, made no brighter than that.
[RootSignature(RS)]
[numthreads(8, 8, 1)]
void reflect_light(uint3 at : SV_DispatchThreadID) {
    uint w, h;
    reflected.GetDimensions(w, h);
    if (at.x >= w || at.y >= h) return;
    float2 size = float2(width, height);
    int2 p = int2((float2(at.xy) + 0.5) * size / float2(w, h));
    float3 c = seen(p, size);
    // Nothing is reflected by the sky.
    if (c.z >= 999.0) return;
    float3 l = seen(p + int2(-1, 0), size), r = seen(p + int2(1, 0), size);
    float3 u = seen(p + int2(0, -1), size), d = seen(p + int2(0, 1), size);
    float3 dx = (p.x > 0 && (p.x + 1 >= int(width) || abs(l.z - c.z) < abs(r.z - c.z))) ? c - l : r - c;
    float3 dy = (p.y > 0 && (p.y + 1 >= int(height) || abs(u.z - c.z) < abs(d.z - c.z))) ? c - u : d - c;
    float3 n = normalize(cross(dy, dx) + float3(0, 0, -1e-9));
    if (dot(n, c) > 0.0) n = -n;
    float3 v = normalize(c);
    float3 ray = v - 2.0 * dot(v, n) * n;
    float2 g = (float2(p) + 0.5) / size * float2(PX, PY) - 0.5;
    int2 g0 = int2(floor(g));
    float2 f = g - float2(g0);
    float4 sr = 0, sg = 0, sb = 0;
    float sum = 0;
    for (int k = 0; k < 4; k++) {
        int2 q = clamp(g0 + int2(k & 1, k >> 1), int2(0, 0), int2(PX, PY) - 1);
        float z = seen(int2((float2(q) + 0.5) * size / float2(PX, PY)), size).z;
        float2 b = float2(k & 1 ? f.x : 1 - f.x, k >> 1 ? f.y : 1 - f.y);
        float wgt = (b.x * b.y + 1e-3) / (0.02 + abs(z - c.z) / c.z);
        uint at0 = (q.y * PX + q.x) * 3;
        sr += wgt * points[at0];
        sg += wgt * points[at0 + 1];
        sb += wgt * points[at0 + 2];
        sum += wgt;
    }
    float3 all = float3(sr.w, sg.w, sb.w) / sum;
    float3 found = all + 2.0 * float3(dot(sr.xyz, ray), dot(sg.xyz, ray), dot(sb.xyz, ray)) / sum;
    found = clamp(found, 0.1 * all, 3.0 * all);
    found = lerp(found, cells[CELLS].rgb, 0.2) * level;
    float room_luma = dot(cells[CELLS].rgb, LUMA);
    // Only lift crushed reflections in dim rooms; outdoors in bright daylight
    // we cap over-bright misses without injecting extra HDR energy into bloom.
    float dark_room = saturate(1.0 - room_luma * 1.2);
    if (floor_frac > 0.0 && dark_room > 0.0) {
        // Bare metal in dark corners depends on specular misses to read at all;
        // lift reflections gently indoors while keeping daylight lift at zero.
        float metal_floor = min(floor_frac * 1.6, 0.45);
        found = max(found, cells[CELLS].rgb * (metal_floor * level * dark_room));
    }
    found = any((asuint(found) & 0x7f800000u) == 0x7f800000u) ? 0.0 : max(found, 0.0);
    float3 was = reflected[at.xy];
    was = any((asuint(was) & 0x7f800000u) == 0x7f800000u) ? 0.0 : max(was, 0.0);
    float has = dot(was, LUMA);
    float want = dot(found, LUMA);
    float3 capped = was * min(1.0, want / max(has, 1e-6));
    float3 lifted = lerp(capped, found, dark_room);
    reflected[at.xy] = lerp(lifted, capped, constant);
}
#endif

#if defined(RAISE) || defined(HOLD)
RWTexture2D<uint> light : register(u0);
float3 unpack(uint v) {
    return float3(v & 511, (v >> 9) & 511, (v >> 18) & 511) * exp2(float(v >> 27) - 24.0);
}
uint pack(float3 c) {
    c = clamp(c, 0.0, 65408.0);
    float top = max(c.r, max(c.g, c.b));
    int e = clamp(int(floor(log2(max(top, 1e-9)))) + 16, 0, 31);
    float scale = exp2(float(24 - e));
    if (top * scale >= 511.5) { e = min(e + 1, 31); scale = exp2(float(24 - e)); }
    uint3 m = min(uint3(c * scale + 0.5), 511u);
    return m.r | (m.g << 9) | (m.b << 18) | (uint(e) << 27);
}
#endif

#ifdef HOLD
// The reflections: no brighter than `most` times the light around, as the
// estimate has it at the four points about the texel (with a fifth of the
// room's slow mean), or the constant.
[RootSignature(RS)]
[numthreads(8, 8, 1)]
void hold(uint3 at : SV_DispatchThreadID) {
    uint w, h;
    light.GetDimensions(w, h);
    if (at.x >= w || at.y >= h) return;
    float3 around = float3(1.0, 0.98, 0.94) * constant;
    if (constant <= 0.0) {
        float2 g = (float2(at.xy) + 0.5) / float2(w, h) * float2(PX, PY) - 0.5;
        int2 g0 = int2(floor(g));
        float2 f = g - float2(g0);
        around = 0;
        for (int k = 0; k < 4; k++) {
            int2 q = clamp(g0 + int2(k & 1, k >> 1), int2(0, 0), int2(PX, PY) - 1);
            float2 b = float2(k & 1 ? f.x : 1 - f.x, k >> 1 ? f.y : 1 - f.y);
            uint at0 = (q.y * PX + q.x) * 3;
            around += b.x * b.y * float3(points[at0].w, points[at0 + 1].w, points[at0 + 2].w);
        }
        around = lerp(around, cells[CELLS].rgb, 0.2);
    }
    float top = most * dot(around, LUMA);
    float3 c = unpack(light[at.xy]);
    float has = dot(c, LUMA);
    if (has > top) light[at.xy] = pack(c * (top / has));
}
#endif

#ifdef RAISE
[RootSignature(RS)]
[numthreads(8, 8, 1)]
void raise(uint3 at : SV_DispatchThreadID) {
    float2 size = float2(width, height);
    if (at.x >= width || at.y >= height) return;
    int2 p = int2(at.xy);
    float3 c = seen(p, size);
    float3 l = seen(p + int2(-1, 0), size), r = seen(p + int2(1, 0), size);
    float3 u = seen(p + int2(0, -1), size), d = seen(p + int2(0, 1), size);
    float3 dx = (p.x > 0 && (p.x + 1 >= int(width) || abs(l.z - c.z) < abs(r.z - c.z))) ? c - l : r - c;
    float3 dy = (p.y > 0 && (p.y + 1 >= int(height) || abs(u.z - c.z) < abs(d.z - c.z))) ? c - u : d - c;
    float3 n = normalize(cross(dy, dx) + float3(0, 0, -1e-9));
    if (dot(n, c) > 0.0) n = -n;
    // How open it is (as in beloooo's cd9f78ce).
    float open = 1.0;
    float px = min(radius * size.y / (2.0 * tan_y * c.z), 128.0);
    float noise = frac(52.9829189 * frac(dot(float2(p), float2(0.06711056, 0.00583715))));
    if (strength > 0.0 && px >= 1.5 && c.z < 400.0) {
        float sum = 0.0;
        float taken = 0.0;
        const int N = 12;
        for (int i = 0; i < N; i++) {
            float a = i * 2.399963 + noise * 6.2831853;
            float2 o = float2(cos(a), sin(a)) * (sqrt((i + 0.5) / N) * px);
            int2 sp = p + int2(round(o));
            if (sp.x < 0 || sp.y < 0 || sp.x >= int(width) || sp.y >= int(height)) continue;
            float3 v = seen(sp, size) - c;
            float vv = dot(v, v);
            float over = dot(v, n) - 0.004 * c.z - 0.005;
            sum += max(over, 0.0) / sqrt(vv + 1e-6) * saturate(1.0 - vv / (radius * radius));
            taken += 1.0;
        }
        if (taken > 0.0) {
            open = saturate(1.0 - strength * 2.0 * sum / taken);
        }
    }
    float3 found;
    if (constant > 0.0) {
        float lit = floor_frac > 0.0 ? max(open, floor_frac) : open;
        found = float3(1.0, 0.98, 0.94) * constant * lit;
        light[p] = pack(found);
        return;
    }
    // Between the four points around, those at its own depth first; keep the
    // dither subtle so smooth shading never picks up stipple noise.
    float2 g = (float2(p) + 0.5) / size * float2(PX, PY) - 0.5 + (noise - 0.5) * 0.15;
    int2 g0 = int2(floor(g));
    float2 f = g - float2(g0);
    float4 sr = 0, sg = 0, sb = 0;
    float sum = 0;
    for (int k = 0; k < 4; k++) {
        int2 q = clamp(g0 + int2(k & 1, k >> 1), int2(0, 0), int2(PX, PY) - 1);
        float z = seen(int2((float2(q) + 0.5) * size / float2(PX, PY)), size).z;
        float2 b = float2(k & 1 ? f.x : 1 - f.x, k >> 1 ? f.y : 1 - f.y);
        float w = (b.x * b.y + 1e-2) / (0.05 + abs(z - c.z) / c.z);
        uint at0 = (q.y * PX + q.x) * 3;
        sr += w * points[at0];
        sg += w * points[at0 + 1];
        sb += w * points[at0 + 2];
        sum += w;
    }
    float3 all = float3(sr.w, sg.w, sb.w) / sum;
    found = all + 0.85 * float3(dot(sr.xyz, n), dot(sg.xyz, n), dot(sb.xyz, n)) / sum;
    found = clamp(found, 0.35 * all, 2.2 * all);
    found = lerp(found, cells[CELLS].rgb, 0.35) * level * open;
    float room_luma = dot(cells[CELLS].rgb, LUMA);
    // Indirect diffuse bounce cannot explode far above the room/scene mean on a
    // single sunlit spot; capping local `found` stops sunlit cloth/concrete bloom.
    float found_luma = dot(found, LUMA);
    float local_cap = max(room_luma * 3.0 * level, 0.15);
    if (found_luma > local_cap) {
        found *= local_cap / found_luma;
    }
    float dark_room = saturate(1.0 - room_luma * 1.2);
    // Lift the shaded floor enough that faces and crevices never crush to pure
    // black even where screen probes missed.
    if (floor_frac > 0.0) {
        float outdoor_floor = lerp(0.75, 1.0, open);
        float floor_scale = lerp(outdoor_floor, 1.15, dark_room);
        found = max(found, cells[CELLS].rgb * (floor_frac * level * floor_scale));
        // Guarantee a gentle minimum lift in very dark rooms so interiors never crush to pure black silhouettes.
        found = max(found, float3(0.015, 0.014, 0.013) * level * max(open, 0.35) * dark_room);
    }
    bool3 bad_f = (asuint(found) & 0x7f800000u) == 0x7f800000u;
    found = float3(
        bad_f.x ? 0.0 : max(found.x, 0.0),
        bad_f.y ? 0.0 : max(found.y, 0.0),
        bad_f.z ? 0.0 : max(found.z, 0.0)
    );
    float3 was = unpack(light[p]);
    bool3 bad_w = (asuint(was) & 0x7f800000u) == 0x7f800000u;
    was = float3(
        bad_w.x ? 0.0 : max(was.x, 0.0),
        bad_w.y ? 0.0 : max(was.y, 0.0),
        bad_w.z ? 0.0 : max(was.z, 0.0)
    );
#ifdef PROBE_FILTER
    // Magenta (green far below red and blue) is what the probes' memory held, not light.
    if (was.g < 0.5 * min(was.r, was.b) && max(was.r, was.b) > 0.02) was = 0.0;
    // Neon green probe-memory garbage (keeps natural foliage green intact).
    if (was.g > 2.5 * max(was.r, was.b) && was.g > 0.02) was = 0.0;
    // Bluer probe-memory garbage left as faint violet above (sky keeps green
    // above 0.4x blue and sunsets keep blue low, so neither is touched).
#ifndef MAGENTA_ONLY
    if (was.b > 2.5 * was.g && was.b > was.r && was.b > 0.02) was = 0.0;
#endif
#endif
    float left = dot(was, LUMA);
    // What the program left counts as far as it can be true: the sky's light
    // outdoors, not the 16x16 screen-probe blocks of other memory.
    // For `fresh` seconds after the light around jumped (a new room) the
    // title's leftover counts for no more than the estimate, then up to
    // `most` times it again: its history holds the place before.
    float settled = fresh > 0.0 ? saturate(cells[CELLS].a / fresh) : 1.0;
    float bound = fresh > 0.0 ? lerp(1.0, most, settled) : most;
    float top = max(dot(found, LUMA) * bound, 1e-6);
    float has = dot(was, LUMA);
    was *= min(1.0, top / max(has, 1e-6));
    float3 written = max(was, found);
    light[p] = pack(written);
    if (probe != 0 && (at.x & 15) == 0 && (at.y & 15) == 0) {
        uint ignored;
        stats.InterlockedAdd(0, 1, ignored);
        stats.InterlockedAdd(4, uint(min(left, 1000.0) * 256.0), ignored);
        stats.InterlockedAdd(8, uint(min(dot(found, LUMA), 1000.0) * 256.0), ignored);
        stats.InterlockedAdd(12, uint(min(dot(written, LUMA), 1000.0) * 256.0), ignored);
    }
}
#endif
"#;

/// Bytes of the cells' buffer and of the points'.
const CELLS: u64 = 64 * 36;
const CELL_BYTES: u64 = (2 * CELLS + 1) * 16;
const POINT_BYTES: u64 = 160 * 90 * 48;
/// Where the slow mean is among the cells (float4s).
pub(crate) const CELLS_AT: u32 = CELLS as u32;

struct Pass {
    root: ID3D12RootSignature,
    keep: ID3D12PipelineState,
    mean: ID3D12PipelineState,
    place: ID3D12PipelineState,
    gather: ID3D12PipelineState,
    raise: ID3D12PipelineState,
    air: ID3D12PipelineState,
    hold: ID3D12PipelineState,
    miss: ID3D12PipelineState,
    cells: ID3D12Resource,
    points: ID3D12Resource,
    stats: ID3D12Resource,
}
// SAFETY: D3D12 objects are free-threaded.
unsafe impl Send for Pass {}
// SAFETY: as above.
unsafe impl Sync for Pass {}

fn make(device: &ID3D12Device, buffer: impl Fn(u64) -> Option<ID3D12Resource>) -> windows::core::Result<Pass> {
    let mut root: Option<ID3D12RootSignature> = None;
    let filter_level = ambient_filter();
    let mag_only = magenta_only();
    let mut pipeline = |part: &str, entry| -> windows::core::Result<ID3D12PipelineState> {
        let mut filter = String::new();
        if part == "RAISE" {
            if filter_level >= 0.5 {
                filter.push_str("#define PROBE_FILTER\n");
            }
            if mag_only || filter_level < 1.5 {
                filter.push_str("#define MAGENTA_ONLY\n");
            }
        }
        let code = crate::host::compile(&format!("#define {part}\n{filter}{SOURCE}"), entry, s!("cs_5_1"))?;
        // SAFETY: the root signature is inside the shader; plain creations.
        unsafe {
            if root.is_none() {
                root = Some(device.CreateRootSignature(0, &code)?);
            }
            let desc = D3D12_COMPUTE_PIPELINE_STATE_DESC {
                pRootSignature: std::mem::transmute_copy(&root),
                CS: D3D12_SHADER_BYTECODE { pShaderBytecode: code.as_ptr().cast(), BytecodeLength: code.len() },
                ..Default::default()
            };
            device.CreateComputePipelineState(&desc)
        }
    };
    let keep = pipeline("KEEP", s!("keep"))?;
    let mean = pipeline("KEEP", s!("mean"))?;
    let place = pipeline("PLACE", s!("place"))?;
    let gather_part = if half_gather() { "GATHER\n#define HALF_GATHER" } else { "GATHER" };
    let gather = pipeline(gather_part, s!("gather"))?;
    let raise = pipeline("RAISE", s!("raise"))?;
    let air = pipeline("AIR", s!("clear_air"))?;
    let hold = pipeline("HOLD", s!("hold"))?;
    let miss = pipeline("MISS_REFLECT", s!("reflect_light"))?;
    let made = |bytes| buffer(bytes).ok_or_else(windows::core::Error::empty);
    Ok(Pass {
        root: root.ok_or_else(windows::core::Error::empty)?,
        keep,
        mean,
        place,
        gather,
        raise,
        air,
        hold,
        miss,
        cells: made(CELL_BYTES)?,
        points: made(POINT_BYTES)?,
        stats: made(256)?,
    })
}

fn pass() -> Option<&'static Pass> {
    static PASS: OnceLock<Option<Pass>> = OnceLock::new();
    PASS.get_or_init(|| {
        let host = host()?;
        make(&host.device, |bytes| host.uav_buffer(bytes))
            .inspect_err(|e| tracing::warn!(error = %e, "no stand-in for the indirect light"))
            .ok()
    })
    .as_ref()
}

/// The probe's sums and the cells (with the slow mean), once the passes are
/// made and the stand-in is on.
pub(crate) fn probe_buffers() -> Option<(ID3D12Resource, ID3D12Resource)> {
    if !on() {
        return None;
    }
    pass().map(|p| (p.stats.clone(), p.cells.clone()))
}

fn uav_barrier(list: &ID3D12GraphicsCommandList) {
    let barrier = D3D12_RESOURCE_BARRIER { Type: D3D12_RESOURCE_BARRIER_TYPE_UAV, ..Default::default() };
    // SAFETY: an open list; the barrier names no resource.
    unsafe { list.ResourceBarrier(&[barrier]) };
}

/// Whether the light of a frame has been kept: the estimate has something
/// to begin with.
static KEPT: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// Last title frame whose `place` + `gather` grid was built, so `Role::Resolve`
/// and `Role::Miss` share one gather pass per frame.
static GATHERED_FRAME: AtomicU64 = AtomicU64::new(u64::MAX);

/// What the passes read and write, as views in the heap the list has set.
pub(crate) struct Views {
    /// The image the title's program just wrote.
    pub(crate) image: D3D12_GPU_DESCRIPTOR_HANDLE,
    /// The scene's depth, for [`Role::Resolve`] and [`Role::Miss`].
    pub(crate) depth: Option<D3D12_GPU_DESCRIPTOR_HANDLE>,
    /// The size of the image, and how many slices it has.
    pub(crate) size: [u32; 2],
    pub(crate) slices: u32,
    /// The size of the depth texture (equal to `size` except for [`Role::Miss`]).
    pub(crate) depth_size: [u32; 2],
}

/// For the periodic summary line: what the stand-in for reflections did.
struct SaidMiss {
    ran: AtomicU64,
    frames: AtomicU64,
    water: AtomicU64,
    not_ready: AtomicU64,
    last_frame: AtomicU64,
    layers: AtomicU64,
}

static SAID_MISS: SaidMiss = SaidMiss {
    ran: AtomicU64::new(0),
    frames: AtomicU64::new(0),
    water: AtomicU64::new(0),
    not_ready: AtomicU64::new(0),
    last_frame: AtomicU64::new(u64::MAX),
    layers: AtomicU64::new(0),
};

/// What came of a dispatch of the miss program, counted for the summary line.
#[derive(Clone, Copy, PartialEq, Debug)]
pub(crate) enum MissNote {
    Ran(u32),
    Water,
    NotReady,
}

/// Counts what came of a dispatch of the miss program and logs every ten seconds.
pub(crate) fn note_miss(note: MissNote) {
    use AtomicOrdering::Relaxed;
    if specular().is_none() {
        return;
    }
    let s = &SAID_MISS;
    match note {
        MissNote::Ran(layer) => {
            s.ran.fetch_add(1, Relaxed);
            s.layers.fetch_or(1 << layer.min(3), Relaxed);
            let frame = crate::frame::current();
            if s.last_frame.swap(frame, Relaxed) != frame {
                s.frames.fetch_add(1, Relaxed);
            }
        }
        MissNote::Water => {
            s.water.fetch_add(1, Relaxed);
        }
        MissNote::NotReady => {
            s.not_ready.fetch_add(1, Relaxed);
        }
    }
    static LAST: Mutex<Option<std::time::Instant>> = Mutex::new(None);
    let mut last = LAST.lock().unwrap_or_else(|e| e.into_inner());
    let now = std::time::Instant::now();
    let Some(since) = *last else {
        *last = Some(now);
        return;
    };
    if now.duration_since(since).as_secs_f32() < 10.0 {
        return;
    }
    *last = Some(now);
    let layers = s.layers.swap(0, Relaxed);
    let named: Vec<&str> = [(1, "opaque"), (2, "alpha"), (4, "water"), (8, "other")]
        .iter()
        .filter(|(bit, _)| layers & bit != 0)
        .map(|(_, name)| *name)
        .collect();
    let Specular { share, sky } = specular().unwrap_or(Specular { share: 0.0, sky: 0.0 });
    tracing::info!(
        "a stand-in for reflections (VICTORY_AMBIENT_SPECULAR={share},{sky}) in the last {:.0} s: \
         {} frames, {} dispatches of CS_RayMiss followed (surfaces: {}), {} of water/alpha \
         and {} before a frame's light was kept left as the title had them",
        now.duration_since(since).as_secs_f32(),
        s.frames.swap(0, Relaxed),
        s.ran.swap(0, Relaxed),
        if named.is_empty() { "none".to_owned() } else { named.join(", ") },
        s.water.swap(0, Relaxed),
        s.not_ready.swap(0, Relaxed),
    );
}

/// After the title's program of that role, in `list` with the program's view
/// heap set. Replaces the list's compute root signature and pipeline; false
/// if it recorded nothing.
pub(crate) fn after(list: &HostList, role: Role, views: &Views) -> bool {
    use std::sync::atomic::Ordering;
    let Some(pass) = pass() else {
        return false;
    };
    let (level, constant) = match (role, set(), specular()) {
        (Role::Miss, _, Some(s)) => (s.share, s.sky),
        (Role::Miss, _, None) => return false,
        (Role::Radiance, Set::Off, Some(_)) => (0.0, 0.0),
        (_, Set::Off, _) => return false,
        (_, Set::Estimate(level), _) => (level, 0.0f32),
        (_, Set::Constant(level), _) => (0.0, level),
    };
    let estimate = role == Role::Miss || constant == 0.0;
    if role != Role::Radiance && estimate && !KEPT.load(Ordering::Relaxed) {
        if role == Role::Miss {
            note_miss(MissNote::NotReady);
        }
        return false;
    }
    // The air's bound works with constant mode too: the cells are kept in
    // both forms and points are gathered in Resolve when air() > 0.
    if role == Role::Air && (air() == 0.0 || !KEPT.load(Ordering::Relaxed)) {
        return false;
    }
    if role == Role::Reflect && reflect() == 0.0 {
        return false;
    }
    static SAID_ROLES: AtomicU64 = AtomicU64::new(0);
    let bit = 1u64 << (role as u32);
    if SAID_ROLES.fetch_or(bit, Ordering::Relaxed) & bit == 0 {
        tracing::info!(?role, size = ?views.size, depth_size = ?views.depth_size, level, constant, "a stand-in for the indirect light");
    }
    list.keep(&pass.cells);
    list.keep(&pass.points);
    list.keep(&pass.stats);
    let [strength, radius] = shade();
    let floats = [level, constant, strength, radius, 0.1, 0.45];
    let mut words = [0u32; 16];
    for (to, v) in words.iter_mut().zip(floats) {
        *to = v.to_bits();
    }
    words[6] = views.depth_size[0];
    words[7] = views.depth_size[1];
    let (weight, seconds) = follow(role);
    words[8] = weight.to_bits();
    let most = match role {
        Role::Reflect => reflect(),
        _ => most_bound(),
    };
    words[9] = most.to_bits();
    words[10] = air().to_bits();
    words[11] = u32::from(crate::lightprobe::on());
    words[12] = settle().map_or(0.0, |s| s.jump).to_bits();
    words[13] = settle().map_or(0.0, |s| s.fresh).to_bits();
    words[14] = seconds.to_bits();
    words[15] = shadow_floor().to_bits();
    let l = &list.list;
    // SAFETY: an open list with the heap of the views set; the title's
    // program has just used both views, so their textures are in the states
    // these views need; buffers the list keeps.
    unsafe {
        uav_barrier(l);
        l.SetComputeRootSignature(&pass.root);
        l.SetComputeRoot32BitConstants(0, 16, words.as_ptr().cast(), 0);
        if let Some(depth) = views.depth {
            l.SetComputeRootDescriptorTable(1, depth);
        }
        l.SetComputeRootDescriptorTable(2, views.image);
        l.SetComputeRootUnorderedAccessView(3, pass.cells.GetGPUVirtualAddress());
        l.SetComputeRootUnorderedAccessView(4, pass.points.GetGPUVirtualAddress());
        l.SetComputeRootUnorderedAccessView(5, pass.stats.GetGPUVirtualAddress());
        let run = |pso: &ID3D12PipelineState, x, y, z| {
            l.SetPipelineState(pso);
            l.Dispatch(x, y, z);
            uav_barrier(l);
        };
        match role {
            Role::Radiance => {
                run(&pass.keep, 8, 9, 1);
                run(&pass.mean, 1, 1, 1);
                KEPT.store(true, Ordering::Relaxed);
            }
            Role::Air => run(&pass.air, views.size[0].div_ceil(8), views.size[1].div_ceil(8), views.slices.div_ceil(2)),
            Role::Reflect => {
                let [w, h] = views.size;
                run(&pass.hold, w.div_ceil(8), h.div_ceil(8), 1)
            }
            Role::Resolve => {
                if constant == 0.0 || air() > 0.0 {
                    let frame = crate::frame::current();
                    if !gather_once() || GATHERED_FRAME.swap(frame, Ordering::Relaxed) != frame {
                        run(&pass.place, 8, 9, 1);
                        run(&pass.gather, 20, 45, 1);
                    }
                }
                run(&pass.raise, views.size[0].div_ceil(8), views.size[1].div_ceil(8), 1);
            }
            Role::Miss => {
                let frame = crate::frame::current();
                if !gather_once() || GATHERED_FRAME.swap(frame, Ordering::Relaxed) != frame {
                    run(&pass.place, 8, 9, 1);
                    run(&pass.gather, 20, 45, 1);
                }
                run(&pass.miss, views.size[0].div_ceil(8), views.size[1].div_ceil(8), 1);
            }
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn settings() {
        assert_eq!(parse(""), Set::Off);
        assert_eq!(parse("off"), Set::Off);
        assert_eq!(parse("0"), Set::Off);
        assert_eq!(parse("0.8"), Set::Estimate(0.8));
        assert_eq!(parse("constant:0.3"), Set::Constant(0.3));
        assert_eq!(parse("constant:nan"), Set::Off);
        assert_eq!(parse_reflect(""), REFLECT);
        assert_eq!(parse_reflect("off"), 0.0);
        assert_eq!(parse_reflect("0"), 0.0);
        assert_eq!(parse_reflect("1.5"), 1.5);
        assert_eq!(parse_specular(""), None);
        assert_eq!(parse_specular("0"), None);
        assert_eq!(parse_specular("1"), Some(Specular { share: 1.0, sky: 0.0 }));
        assert_eq!(parse_specular("0.8,0.2"), Some(Specular { share: 0.8, sky: 0.2 }));
        assert_eq!(parse_floor(""), 0.22);
        assert_eq!(parse_floor("0"), 0.0);
        assert_eq!(parse_floor("0.22"), 0.22);
        assert_eq!(parse_most(""), 2.0);
        assert_eq!(parse_most("0"), 0.0);
        assert_eq!(parse_most("1.5"), 1.5);
        assert_eq!(parse_most("nan"), 2.0);
    }

    #[test]
    fn roles_by_name() {
        assert_eq!(role(b"..CS_ScreenProbes_TemporalResolve_a911b49c_Wrapped.."), Some(Role::Resolve));
        assert_eq!(role(b"..CS_CacheScreenSpaceRadiance_eed2fc35.."), Some(Role::Radiance));
        assert_eq!(role(b"CS_AccumulateLocalLightInscatteringVolume_7e2f5eef"), Some(Role::Air));
        assert_eq!(role(b"CS_TemporalResolve2_Opaque_FrameStatistics_357e0818"), Some(Role::Reflect));
        assert_eq!(role(b"CS_TemporalResolve1_Alpha_68979fba"), Some(Role::Reflect));
        assert_eq!(role(b"..CS_RayMiss_1234abcd_Opaque.."), Some(Role::Miss));
        assert_eq!(role(b"..CS_RayMiss_Volumetrics_1234abcd.."), None);
        assert_eq!(role(b"CS_TemporalResolve"), None);
    }

    /// The passes compile with the system's compiler and the host takes them.
    #[test]
    fn the_passes_build() {
        let Some(host) = host() else {
            return;
        };
        make(&host.device, |bytes| host.uav_buffer(bytes)).expect("the passes");
    }
}
