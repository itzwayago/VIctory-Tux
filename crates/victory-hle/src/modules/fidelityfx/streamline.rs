//! NVIDIA DLSS Super Resolution through NVIDIA Streamline behind the
//! title's FidelityFX upscaler HLE calls, with automatic AMD FSR fallback.

#![allow(non_snake_case)]

use std::collections::BTreeMap;
use std::ffi::c_void;
use std::path::Path;
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

use victory_gpu::object::Object;
use victory_gpu::streamline::{self, Textures, plan::Camera};
use windows::core::Interface;

use super::dlss::{
    REFUSALS, UpscaleVersion, inputs, query_dlss, state_for, version_in,
};
use super::{
    Binding, CREATE_UPSCALE, CreateUpscale, DISPATCH_UPSCALE, DispatchUpscale, Header, NO_PROVIDER,
    OK, PARAMETER, SetupError, UNKNOWN_TYPE, dispatch_output, host_state, minimum_extent,
    with_resource_states,
};

static ACTIVE: AtomicBool = AtomicBool::new(false);
static SHUT_DOWN: AtomicBool = AtomicBool::new(false);
static FFX_QUALITY: OnceLock<Option<u32>> = OnceLock::new();

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Streamline,
    Fsr(usize),
    Stopped,
}

struct Feature {
    mode: Mode,
    live: bool,
}

struct Context {
    upscale: CreateUpscale,
    version: Option<Box<UpscaleVersion>>,
    feature: Mutex<Feature>,
    frames: AtomicU64,
    refusals: AtomicU32,
}

// SAFETY: `feature` is guarded by its mutex and `upscale`/`version` are read-only.
unsafe impl Send for Context {}
// SAFETY: as above.
unsafe impl Sync for Context {}

static CONTEXTS: Mutex<BTreeMap<usize, Arc<Context>>> = Mutex::new(BTreeMap::new());
static NEXT_CONTEXT: AtomicU64 = AtomicU64::new(0x051a_5000);

pub(super) fn has_interposer(dir: Option<&Path>) -> bool {
    streamline::has_interposer(dir)
}

pub(super) fn active() -> bool {
    ACTIVE.load(Ordering::Acquire) && !SHUT_DOWN.load(Ordering::Acquire)
}

pub(super) fn start(dir: Option<&Path>, ffx_quality: Option<u32>) -> Result<String, String> {
    let mut asked = streamline::Asked::from_env()?.with_dir(dir);
    asked.dlss = true;
    let summary = streamline::init(&asked)?;
    streamline::attach_host_device()?;
    let _ = FFX_QUALITY.set(ffx_quality);
    ACTIVE.store(true, Ordering::Release);
    Ok(summary)
}

fn context_of(context: *mut *mut c_void) -> Option<Arc<Context>> {
    if context.is_null() {
        return None;
    }
    // SAFETY: the title passes its context slot.
    let handle = unsafe { *context } as usize;
    CONTEXTS
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .get(&handle)
        .cloned()
}

fn fallback_of(ctx: &Context) -> Option<(&'static super::Host, *mut c_void)> {
    let feature = ctx.feature.lock().unwrap_or_else(|e| e.into_inner());
    match feature.mode {
        Mode::Fsr(context) => super::HOST.get().map(|host| (host, context as *mut c_void)),
        _ => None,
    }
}

pub(super) fn create_context(context: *mut *mut c_void, desc: *mut Header) -> u32 {
    if context.is_null() || desc.is_null() {
        return PARAMETER;
    }
    // SAFETY: the title passes a chain of descriptions.
    let kind = unsafe { (*desc).kind };
    if kind != CREATE_UPSCALE {
        once!(
            warn,
            kind = format_args!("{kind:#x}"),
            "Streamline DLSS: only the upscaler runs on the host; another effect was refused"
        );
        return NO_PROVIDER;
    }
    // SAFETY: an upscaler description, by its type, ahead of the chain.
    let (mut upscale, version) = unsafe {
        let upscale = desc.cast::<CreateUpscale>().read();
        (upscale, version_in(upscale.header.next))
    };
    upscale.header.next = null_mut();
    let handle = NEXT_CONTEXT.fetch_add(0x10, Ordering::Relaxed) as usize;
    CONTEXTS.lock().unwrap_or_else(|e| e.into_inner()).insert(
        handle,
        Arc::new(Context {
            upscale,
            version: version.map(Box::new),
            feature: Mutex::new(Feature {
                mode: Mode::Streamline,
                live: true,
            }),
            frames: AtomicU64::new(0),
            refusals: AtomicU32::new(0),
        }),
    );
    // SAFETY: the title's context slot.
    unsafe { *context = handle as *mut c_void };
    tracing::info!(
        render = ?upscale.max_render,
        output = ?upscale.max_output,
        flags = format_args!("{:#x}", upscale.flags),
        api_version = ?version.map(|v| format!("{:#x}", v.version)),
        "Streamline DLSS: registered title upscaler context"
    );
    OK
}

pub(super) fn destroy_context(context: *mut *mut c_void) -> u32 {
    let Some(ctx) = context_of(context) else {
        return PARAMETER;
    };
    let mut feature = ctx.feature.lock().unwrap_or_else(|e| e.into_inner());
    if !feature.live {
        return PARAMETER;
    }
    feature.live = false;
    let mode = feature.mode;
    drop(feature);
    victory_gpu::external::finish_submitted();
    match mode {
        Mode::Streamline => streamline::free_resources(),
        Mode::Fsr(fallback) => {
            if let Some(host) = super::HOST.get() {
                let mut fallback = fallback as *mut c_void;
                super::destroy_on_host(host, &mut fallback, null());
            }
        }
        Mode::Stopped => {}
    }
    // SAFETY: clear title's context handle.
    let handle = unsafe { std::mem::replace(&mut *context, null_mut()) } as usize;
    CONTEXTS
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .remove(&handle);
    tracing::info!(
        frames = ctx.frames.load(Ordering::Relaxed),
        "Streamline DLSS: released upscaler context"
    );
    OK
}

pub(super) fn shut_down() {
    if !ACTIVE.swap(false, Ordering::AcqRel) {
        return;
    }
    if SHUT_DOWN.swap(true, Ordering::AcqRel) {
        return;
    }
    victory_gpu::external::finish_submitted();
    streamline::shut_down();
}

pub(super) fn configure(context: *mut *mut c_void, desc: *mut Header) -> u32 {
    match context_of(context).as_deref().and_then(fallback_of) {
        Some((host, mut fallback)) => {
            // SAFETY: FSR fallback context and title descriptor chain.
            unsafe { (host.configure)(&mut fallback, desc) }
        }
        None => OK,
    }
}

pub(super) fn query(context: *mut *mut c_void, desc: *mut Header) -> u32 {
    if desc.is_null() {
        return PARAMETER;
    }
    if let Some((host, mut fallback)) = context_of(context).as_deref().and_then(fallback_of) {
        return super::query_on_host(host, &mut fallback, desc);
    }
    query_dlss(desc, FFX_QUALITY.get().copied().flatten())
}

enum DispatchError {
    Refused(u32, &'static str),
    Failed(String),
}

impl From<SetupError> for DispatchError {
    fn from(error: SetupError) -> Self {
        match error {
            SetupError::Aliased(index) => {
                once!(
                    warn,
                    index,
                    "Streamline DLSS: aliased arguments require conflicting resource states"
                );
                Self::Refused(PARAMETER, "conflicting states for one texture")
            }
            SetupError::Input(index) => {
                once!(
                    warn,
                    index,
                    "Streamline DLSS: an input could not be prepared on the title's list"
                );
                Self::Refused(PARAMETER, "an input not prepared")
            }
        }
    }
}

type Outcome = Result<(), DispatchError>;

fn dispatch_fallback(ctx: &Context, desc: *mut Header) -> u32 {
    match fallback_of(ctx) {
        Some((host, mut fallback)) => super::dispatch_on_host(host, &mut fallback, desc),
        None => NO_PROVIDER,
    }
}

fn stop(ctx: &Context, why: &str, device_removed: bool) -> Mode {
    let mut feature = ctx.feature.lock().unwrap_or_else(|e| e.into_inner());
    if feature.mode != Mode::Streamline {
        return feature.mode;
    }
    let host = super::HOST.get().filter(|_| !device_removed);
    feature.mode = host.map_or(Mode::Stopped, |host| {
        let mut upscale = ctx.upscale;
        upscale.header.next = ctx
            .version
            .as_deref()
            .map_or(null_mut(), |v| (&raw const v.header).cast_mut());
        let mut fallback = null_mut();
        let code = super::create_on_host(host, &mut fallback, &mut upscale.header, null());
        if code == OK && !fallback.is_null() {
            Mode::Fsr(fallback as usize)
        } else {
            tracing::error!(code, "Streamline DLSS: FSR fallback refused upscaler context");
            Mode::Stopped
        }
    });
    let fallback_version = match feature.mode {
        Mode::Fsr(_) => host.map(|h| h.version),
        _ => None,
    };
    tracing::error!(
        reason = why,
        ?fallback_version,
        frames = ctx.frames.load(Ordering::Relaxed),
        "Streamline DLSS: stopped for this upscaler context"
    );
    feature.mode
}

fn refused(ctx: &Context, desc: *mut Header, code: u32, why: &str) -> u32 {
    let ending = SHUT_DOWN.load(Ordering::Acquire)
        || !ctx.feature.lock().unwrap_or_else(|e| e.into_inner()).live;
    if ending || ctx.refusals.fetch_add(1, Ordering::Relaxed) + 1 < REFUSALS {
        return code;
    }
    let why = format!("{REFUSALS} dispatches in a row refused, the last as {why}");
    match stop(ctx, &why, false) {
        Mode::Fsr(_) => dispatch_fallback(ctx, desc),
        _ => code,
    }
}

pub(super) fn dispatch(context: *mut *mut c_void, desc: *mut Header) -> u32 {
    if !active() || !streamline::ready() {
        return NO_PROVIDER;
    }
    if desc.is_null() {
        return PARAMETER;
    }
    // SAFETY: the title passes a description.
    let kind = unsafe { (*desc).kind };
    if kind != DISPATCH_UPSCALE {
        once!(
            warn,
            kind = format_args!("{kind:#x}"),
            "Streamline DLSS: only upscaling runs on the host; a dispatch was refused"
        );
        return UNKNOWN_TYPE;
    }
    let Some(ctx) = context_of(context) else {
        once!(warn, "Streamline DLSS: dispatch names an unregistered context");
        return PARAMETER;
    };
    let mode = ctx.feature.lock().unwrap_or_else(|e| e.into_inner()).mode;
    match mode {
        Mode::Streamline if SHUT_DOWN.load(Ordering::Acquire) => return NO_PROVIDER,
        Mode::Streamline => {}
        Mode::Fsr(_) => return dispatch_fallback(&ctx, desc),
        Mode::Stopped => return NO_PROVIDER,
    }
    if let Some(device) = victory_gpu::external::host_device() {
        // SAFETY: plain device query.
        if let Err(error) = unsafe { device.GetDeviceRemovedReason() } {
            stop(&ctx, &format!("the device was removed ({error})"), true);
            return NO_PROVIDER;
        }
    }
    // SAFETY: an upscaling, by its type.
    let dispatch = unsafe { desc.cast::<DispatchUpscale>().read() };
    if let Some(index) = [0, 1, 2, 6]
        .into_iter()
        .find(|&i| dispatch.resources[i].resource.is_null())
    {
        once!(warn, index, "Streamline DLSS: dispatch missing a required texture");
        return refused(&ctx, desc, PARAMETER, "a missing texture");
    }
    let Some(output_size) = dispatch_output(
        dispatch.render_size,
        dispatch.upscale_size,
        ctx.upscale.max_render,
        ctx.upscale.max_output,
    ) else {
        once!(
            warn,
            render = ?dispatch.render_size,
            output = ?dispatch.upscale_size,
            max_render = ?ctx.upscale.max_render,
            max_output = ?ctx.upscale.max_output,
            "Streamline DLSS: dispatch dimensions outside context bounds"
        );
        return refused(&ctx, desc, PARAMETER, "sizes outside context bounds");
    };
    let list = dispatch.list.cast::<Object>().cast_const();
    let outcome = victory_gpu::external::record(list, |list| {
        record_dispatch(list, &ctx, &dispatch, output_size)
    });
    match outcome {
        Some(Ok(())) => {
            ctx.refusals.store(0, Ordering::Relaxed);
            OK
        }
        Some(Err(DispatchError::Refused(code, why))) => refused(&ctx, desc, code, why),
        Some(Err(DispatchError::Failed(why))) => match stop(&ctx, &why, false) {
            Mode::Fsr(_) => dispatch_fallback(&ctx, desc),
            _ => NO_PROVIDER,
        },
        None => {
            once!(warn, "Streamline DLSS: could not record to title command list");
            refused(&ctx, desc, PARAMETER, "no title list to record on")
        }
    }
}

fn record_dispatch(
    list: &victory_gpu::external::Recording<'_>,
    ctx: &Context,
    dispatch: &DispatchUpscale,
    output_size: [u32; 2],
) -> Outcome {
    let feature = ctx.feature.lock().unwrap_or_else(|e| e.into_inner());
    if !feature.live || feature.mode != Mode::Streamline {
        return Err(DispatchError::Refused(
            PARAMETER,
            "context no longer served by Streamline DLSS",
        ));
    }
    drop(feature);
    let flags = ctx.upscale.flags;
    let reactive = streamline::reactive_enabled();
    let mut bindings = [None; 7];
    for index in inputs(dispatch, flags, reactive) {
        let resource = dispatch.resources[index].resource.cast::<Object>().cast_const();
        let declared = host_state(dispatch.resources[index].state);
        let used = state_for(index == 6, declared);
        let Some(before) = list.texture_binding(resource) else {
            once!(
                warn,
                index,
                "Streamline DLSS: resource has no host texture; upscaling skipped"
            );
            return Err(DispatchError::Refused(
                PARAMETER,
                "resource without a host texture",
            ));
        };
        bindings[index] = Some(Binding {
            before,
            declared: declared.unwrap_or(used),
            used,
            on_failure: declared.or(before.1),
        });
    }
    let outcome = with_resource_states(
        bindings,
        |index| {
            list.prepare_input(dispatch.resources[index].resource.cast::<Object>())
                .is_some()
        },
        |index, used| {
            let resource = dispatch.resources[index].resource.cast::<Object>();
            let Some((texture, state)) = list.texture(resource, used) else {
                return Err(DispatchError::Refused(
                    PARAMETER,
                    "resource without a host texture",
                ));
            };
            if state != used {
                once!(
                    warn,
                    index,
                    state,
                    used,
                    "Streamline DLSS: resource cannot be placed in required state"
                );
                return Err(DispatchError::Refused(
                    PARAMETER,
                    "resource in unsupported state",
                ));
            }
            // SAFETY: live texture.
            let desc = unsafe { texture.GetDesc() };
            let needed = minimum_extent(index, flags, dispatch.render_size, output_size);
            if desc.Width < u64::from(needed[0]) || desc.Height < needed[1] {
                once!(
                    warn,
                    index,
                    ?needed,
                    width = desc.Width,
                    height = desc.Height,
                    "Streamline DLSS: resource smaller than dispatch rectangle"
                );
                return Err(DispatchError::Refused(
                    PARAMETER,
                    "resource smaller than dispatch",
                ));
            }
            Ok((texture, state))
        },
        |index| list.existing_texture_binding(dispatch.resources[index].resource.cast::<Object>()),
        |index, state| {
            let _ = list.texture(dispatch.resources[index].resource.cast::<Object>(), state);
        },
        |textures| {
            if SHUT_DOWN.load(Ordering::Acquire) {
                return Err(DispatchError::Refused(
                    NO_PROVIDER,
                    "dispatch after Streamline shut down",
                ));
            }
            let pre_exposure_raw = f32::from_bits(dispatch.settings[3]);
            let camera = Camera {
                jitter: dispatch.jitter,
                motion_scale: dispatch.motion_scale.map(|v| if v == 0.0 { 1.0 } else { v }),
                render: dispatch.render_size,
                output: output_size,
                near: f32::from_bits(dispatch.settings[5]),
                far: f32::from_bits(dispatch.settings[6]),
                fov_y: f32::from_bits(dispatch.settings[7]),
                reset: dispatch.settings[4] & 0xff != 0,
                flags,
            };
            let id = streamline::next_id();
            let mut sl_textures: Textures = Default::default();
            for (slot, item) in textures.iter().enumerate() {
                if let Some((tex, st)) = item {
                    sl_textures[slot] = Some((tex.clone(), *st));
                }
            }
            let recorded = streamline::record(
                list.commands().as_raw(),
                &sl_textures,
                &camera,
                pre_exposure_raw,
                id,
            )
            .map_err(DispatchError::Failed)?;
            let frames = ctx.frames.fetch_add(1, Ordering::Relaxed) + 1;
            if frames == 1 || recorded.changed {
                tracing::info!(
                    render = ?camera.render,
                    output = ?camera.output,
                    mode = streamline::plan::sl_mode_name(recorded.mode),
                    optimal = ?recorded.optimal,
                    jitter = ?recorded.jitter,
                    mvec_scale = ?recorded.mvec_scale,
                    frames,
                    "Streamline DLSS: evaluated title frame"
                );
            }
            Ok(())
        },
    );
    if outcome.is_ok() {
        victory_gpu::external::output_written(dispatch.resources[6].resource.cast::<Object>());
    }
    outcome
}
