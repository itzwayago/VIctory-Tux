//! Reservation-scoped, bounded submission write-watch queries
//! (`VICTORY_WATCH_RESERVATION=1`; off by default).
//!
//! Groups nearby private ranges within the same virtual memory reservation so
//! `ask_once` submits fewer `GetWriteWatch` calls per frame while preserving
//! the `RwLock<Journal>` + sharded `Notes` + `Ahead` layout.

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

use super::*;

static STATS: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];

pub(super) fn enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| {
        std::env::var_os("VICTORY_WATCH_RESERVATION").is_some_and(|v| v == "1")
            && !["VICTORY_VIEW_ASK", "VICTORY_GUARD_ASK"]
                .iter()
                .any(|name| std::env::var_os(name).is_some_and(|v| v == "1"))
    })
}

fn stats() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("VICTORY_WATCH_STATS").is_some_and(|v| v == "1"))
}

pub(crate) fn line(frames: f64) {
    if stats() && frames > 0.0 {
        let [calls, pages, regions] = STATS.each_ref().map(|n| n.swap(0, Relaxed) as f64 / frames);
        tracing::info!(
            calls,
            pages,
            regions,
            "write watch reservation/frame: GetWriteWatch calls, 64 KiB pages queried, region queries"
        );
    }
}

#[repr(C)]
#[derive(Default)]
struct MemoryRegionInformation {
    allocation_base: *mut std::ffi::c_void,
    allocation_protect: u32,
    flags: u32,
    region_size: usize,
    commit_size: usize,
}

type QueryVirtualMemoryInformationFn = unsafe extern "system" fn(
    process: windows_sys::Win32::Foundation::HANDLE,
    virtual_address: *const std::ffi::c_void,
    memory_information_class: i32,
    memory_information: *mut std::ffi::c_void,
    memory_information_size: usize,
    return_size: *mut usize,
) -> i32;

fn query_virtual_memory_info_fn() -> Option<QueryVirtualMemoryInformationFn> {
    static FN: std::sync::OnceLock<Option<QueryVirtualMemoryInformationFn>> = std::sync::OnceLock::new();
    *FN.get_or_init(|| {
        use windows_sys::Win32::System::LibraryLoader::{GetModuleHandleA, GetProcAddress};
        // SAFETY: static NUL-terminated ASCII names; `kernelbase.dll` is always loaded in-process.
        unsafe {
            let module = GetModuleHandleA(b"kernelbase.dll\0".as_ptr());
            if module.is_null() {
                return None;
            }
            let proc = GetProcAddress(module, b"QueryVirtualMemoryInformation\0".as_ptr())?;
            Some(std::mem::transmute::<
                unsafe extern "system" fn() -> isize,
                QueryVirtualMemoryInformationFn,
            >(proc))
        }
    })
}

/// Returns `(first_page, end_page, is_private)` for the reservation containing `page`.
fn region(page: usize) -> Option<(usize, usize, bool)> {
    use windows_sys::Win32::System::Memory::{MEM_PRIVATE, MEMORY_BASIC_INFORMATION, VirtualQuery};
    use windows_sys::Win32::System::Threading::GetCurrentProcess;
    let addr = page.checked_mul(PAGE)?;
    if stats() {
        STATS[2].fetch_add(1, Relaxed);
    }
    if let Some(query_fn) = query_virtual_memory_info_fn() {
        let mut info = MemoryRegionInformation::default();
        // SAFETY: valid process handle, valid out pointer and exact size.
        let ok = unsafe {
            query_fn(
                GetCurrentProcess(),
                addr as *const _,
                0, // MemoryRegionInfo
                (&raw mut info).cast(),
                size_of_val(&info),
                std::ptr::null_mut(),
            )
        };
        if ok != 0 {
            let base = info.allocation_base as usize;
            let end = base.checked_add(info.region_size)?;
            return Some((base.div_ceil(PAGE), end / PAGE, info.flags & 1 != 0));
        }
    }
    // Fallback when QueryVirtualMemoryInformation is unavailable or fails.
    let mut info: MEMORY_BASIC_INFORMATION = unsafe { std::mem::zeroed() };
    // SAFETY: valid out pointer.
    let n = unsafe { VirtualQuery(addr as *const _, &mut info, size_of_val(&info)) };
    if n == 0 {
        return None;
    }
    let base = info.BaseAddress as usize;
    let end = base.checked_add(info.RegionSize)?;
    Some((base.div_ceil(PAGE), end / PAGE, info.Type == MEM_PRIVATE))
}

fn can_join(first: usize, last: usize, next: (usize, usize)) -> bool {
    last.max(next.1).saturating_sub(first) <= AHEAD_MAX
        && next.0.saturating_sub(last) <= AHEAD_GAP.max((last - first).min(next.1 - next.0))
}

fn push_covered(ahead: &mut Vec<(usize, usize)>, pieces: &[(usize, usize)]) {
    let mut same_call = false;
    for &(start, end) in pieces {
        if let Some((_, last)) = ahead.last_mut() {
            if end <= *last {
                continue;
            }
            if same_call && start <= *last {
                *last = end;
                continue;
            }
        }
        ahead.push((start, end));
        same_call = true;
    }
}

/// Reservation-batched replacement for `ask_ahead_held` + `ask_rest` inside
/// `ask_once`. Caller must hold `Asking::hold_all()`.
pub(super) fn ask(ranges: &[(usize, usize)]) {
    let mut pieces: Vec<(usize, usize)> = ranges
        .iter()
        .filter(|&&(a, b)| a < b && !published(a, b) && !refused_as_view(a, b))
        .map(|&(a, b)| (a / PAGE, b.div_ceil(PAGE)))
        .collect();
    if pieces.is_empty() {
        return;
    }
    pieces.sort_unstable();
    pieces.dedup();
    let Some(_mapping) = title_memory_reading_now() else {
        return;
    };
    pieces.retain(|&(a, b)| {
        let Some(start) = a.checked_mul(PAGE) else {
            return false;
        };
        let Some(end) = b.checked_mul(PAGE) else {
            return false;
        };
        start < end && !published(start, end) && !refused_as_view(start, end)
    });
    if pieces.is_empty() {
        return;
    }

    // Group adjacent pieces that share one MEM_PRIVATE reservation.
    let mut groups: Vec<(usize, usize, std::ops::Range<usize>)> = Vec::new();
    let mut allocation: Option<(usize, usize, bool)> = None;
    let mut idx = 0usize;
    while idx < pieces.len() {
        let (first, end) = pieces[idx];
        if allocation.is_none_or(|(a, b, _)| first < a || first >= b) {
            allocation = if pieces.get(idx + 1).is_some_and(|&n| can_join(first, end, n)) {
                region(first)
            } else {
                None
            };
        }
        let (_, limit, private) = allocation.unwrap_or((first, end, true));
        let mut last = end;
        let mut n = 1;
        while let Some(&next) = pieces.get(idx + n) {
            if last > limit || next.1 > limit || !can_join(first, last, next) {
                break;
            }
            last = last.max(next.1);
            n += 1;
        }
        if private && last <= limit && last - first <= AHEAD_MAX {
            groups.push((first, last, idx..idx + n));
        }
        idx += n;
    }

    let results = spread_each(groups.len(), |g| {
        let (first, last, ref slice_range) = groups[g];
        let group_pieces = &pieces[slice_range.clone()];
        let mut local_ahead = Vec::new();
        let mut local_written = Vec::new();
        if stats() {
            STATS[0].fetch_add(1, Relaxed);
            STATS[1].fetch_add((last - first) as u64, Relaxed);
        }
        if let Some(pages) = kernel_written(first, last) {
            local_written.extend(pages);
            push_covered(&mut local_ahead, group_pieces);
        } else if group_pieces.len() > 1 {
            for &piece in group_pieces {
                if piece.1 - piece.0 <= AHEAD_MAX {
                    if stats() {
                        STATS[0].fetch_add(1, Relaxed);
                        STATS[1].fetch_add((piece.1 - piece.0) as u64, Relaxed);
                    }
                    if let Some(pages) = kernel_written(piece.0, piece.1) {
                        local_written.extend(pages);
                        push_covered(&mut local_ahead, &[piece]);
                    }
                }
            }
        }
        (local_ahead, local_written)
    });

    let mut ahead = Vec::new();
    let mut written = Vec::new();
    for (a, w) in results {
        ahead.extend(a);
        written.extend(w);
    }
    note_hot(&written);
    if port_journal() {
        let now = note_shared(&written);
        let mut j = journal_mut();
        j.ahead_asked = now;
        j.kept = !ahead.is_empty();
        j.ahead.set(ahead);
        return;
    }
    let mut j = journal_mut();
    let now = next_asking();
    j.ahead_asked = now;
    for (page, parts) in written {
        j.notes.note(page, parts, now);
    }
    j.kept = !ahead.is_empty();
    j.ahead.set(ahead);
}

/// Marks pages written by a completed external write (DirectStorage/kernel)
/// when a reservation-batched asking is standing.
pub(super) fn completed_write(at: usize, len: usize) {
    if !enabled() || len == 0 {
        return;
    }
    if port_journal() && !journal().kept {
        return;
    }
    let first = at / PAGE;
    let last = at.saturating_add(len).div_ceil(PAGE);
    let mut j = journal_mut();
    if !j.kept {
        return;
    }
    let mut epoch = None;
    let ranges: Vec<(usize, usize)> = j
        .ahead
        .ranges
        .iter()
        .filter_map(|&(a, b)| {
            let from = a.max(first);
            let to = b.min(last);
            (from < to).then_some((from, to))
        })
        .collect();
    for (from, to) in ranges {
        let now = *epoch.get_or_insert_with(|| {
            let n = next_asking();
            j.ahead_asked = n;
            n
        });
        for page in from..to {
            j.notes.note(page, WHOLE, now);
        }
    }
}
