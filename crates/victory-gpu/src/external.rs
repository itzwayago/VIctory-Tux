//! Host work that a host library records into a title's command list in
//! place of a console one (the host's FidelityFX upscaler or DLSS): the host
//! device, a title texture's host copy in the state the library is told,
//! and the host list itself.

use std::any::Any;
use std::ffi::c_void;
use std::sync::Arc;
use std::sync::atomic::{AtomicU32, Ordering};

use windows::Win32::Graphics::Direct3D12::{
    ID3D12Device, ID3D12GraphicsCommandList, ID3D12Resource,
};
use windows::core::{GUID, HRESULT, IUnknown, IUnknown_Vtbl, Interface};

use crate::object::This;

/// The host D3D12 device, created on first use; `None` without a host GPU.
pub fn host_device() -> Option<ID3D12Device> {
    crate::host::host().map(|h| h.device.clone())
}

/// Minimal `IUnknown` wrapper holding an `Arc<dyn Any + Send + Sync>` so
/// `HostList::keep` keeps external provider objects (such as NGX feature
/// handles) alive until the host list is reset after its last submission ran.
#[repr(C)]
struct KeptBox {
    vtable: *const IUnknown_Vtbl,
    refs: AtomicU32,
    object: Arc<dyn Any + Send + Sync>,
}

impl KeptBox {
    const VTABLE: IUnknown_Vtbl = IUnknown_Vtbl {
        QueryInterface: Self::query_interface,
        AddRef: Self::add_ref,
        Release: Self::release,
    };

    fn into_unknown(object: Arc<dyn Any + Send + Sync>) -> IUnknown {
        let boxed = Box::into_raw(Box::new(Self {
            vtable: &Self::VTABLE,
            refs: AtomicU32::new(1),
            object,
        }));
        // SAFETY: `KeptBox` begins with a live `IUnknown_Vtbl` pointer and refcount 1.
        unsafe { IUnknown::from_raw(boxed.cast()) }
    }

    unsafe extern "system" fn query_interface(
        this: *mut c_void,
        iid: *const GUID,
        out: *mut *mut c_void,
    ) -> HRESULT {
        if out.is_null() {
            return HRESULT(-2147467261); // E_POINTER
        }
        // SAFETY: `iid` is a valid GUID pointer from COM callers; `out` is non-null.
        unsafe {
            if !iid.is_null() && *iid == IUnknown::IID {
                Self::add_ref(this);
                *out = this;
                HRESULT(0)
            } else {
                *out = std::ptr::null_mut();
                HRESULT(-2147467262) // E_NOINTERFACE
            }
        }
    }

    unsafe extern "system" fn add_ref(this: *mut c_void) -> u32 {
        // SAFETY: `this` is a live `KeptBox` while refcount > 0.
        let prev = unsafe { &*this.cast::<Self>() }
            .refs
            .fetch_add(1, Ordering::Relaxed);
        prev + 1
    }

    unsafe extern "system" fn release(this: *mut c_void) -> u32 {
        // SAFETY: `this` is a live `KeptBox`; when refcount drops to 0 no other refs remain.
        let prev = unsafe { &*this.cast::<Self>() }
            .refs
            .fetch_sub(1, Ordering::Release);
        if prev == 1 {
            std::sync::atomic::fence(Ordering::Acquire);
            // SAFETY: sole owner after final release.
            unsafe { drop(Box::from_raw(this.cast::<Self>())) };
            return 0;
        }
        prev - 1
    }
}

/// The active host list for one synchronous external recording call.
pub struct Recording<'a>(&'a crate::host::HostList);

impl Recording<'_> {
    /// Backing identity for `resource` without inspecting private list state.
    pub fn texture_binding(&self, resource: This) -> Option<(usize, Option<u32>)> {
        let copy = crate::resource::host_copy(resource)?;
        Some((Arc::as_ptr(&copy) as usize, None))
    }

    /// Existing backing identity without allocating a missing host copy.
    pub fn existing_texture_binding(&self, resource: This) -> Option<(usize, Option<u32>)> {
        let copy = crate::resource::made_copy(resource)?;
        Some((Arc::as_ptr(&copy) as usize, None))
    }

    /// Move a title texture to the state the provider will see. The list
    /// holds the backing resource through submission.
    pub fn texture(&self, resource: This, state: u32) -> Option<(ID3D12Resource, u32)> {
        let texture = crate::resource::host_resource(resource)?.clone();
        crate::list::ensure_state(self.0, resource, state);
        let state = crate::host::legal_state(&texture, state);
        Some((texture, state))
    }

    /// Prepare aliases, mip uploads and depth twins like a compute SRV.
    pub fn prepare_input(&self, resource: This) -> Option<()> {
        let texture = crate::resource::host_resource(resource)?;
        let aliased = crate::resource::alias_of(resource)
            .is_some_and(|source| crate::texture::alias(self.0, resource, source));
        if !aliased && crate::texture::title_written(texture) {
            crate::texture::upload_from(self.0, resource, 0);
        }
        self.0.twin_use(resource, false, false);
        Some(())
    }

    /// Holds a reference to `object` (what the provider recorded uses, such
    /// as a DLSS feature) until the host list is reset, after its last
    /// submission has run.
    pub fn keep(&self, object: Arc<dyn Any + Send + Sync>) {
        let unknown = KeptBox::into_unknown(object);
        self.0.keep(&unknown);
    }

    /// Access flushes any pending host barriers before the provider runs.
    pub fn commands(&self) -> &ID3D12GraphicsCommandList {
        &self.0.list
    }
}

/// The producer recorded its output on the host's command list.
pub fn output_written(resource: This) {
    crate::texture::host_written(resource);
}

/// Settle submitted title work before releasing a provider's private GPU resources.
pub fn finish_submitted() {
    crate::queue::before_sync();
    crate::host::settle_for_fence();
}

/// Runs `f` with the host list behind the title list `list` (open for
/// recording); `None` without one. What `f` binds (descriptor heaps, root
/// signatures, pipeline) is replaced before the list's next draw or
/// dispatch.
pub fn record<R>(list: This, f: impl FnOnce(&Recording<'_>) -> R) -> Option<R> {
    let list = crate::list::thin::for_external(list)?;
    let mut out = None;
    crate::list::with_state(list, |host, state| {
        out = Some(f(&Recording(host)));
        state.external_compute();
    });
    out
}
