//! Fetch buffers that step down under memory pressure instead of terminating
//! the process.
//!
//! Fetching shader-written ranges back from card memory allocates a system
//! buffer up to `16 MiB`-aligned chunks so subsequent fetches fit. If a `16 MiB`
//! allocation fails, stepping down to `1 MiB` and then `64 KiB` (plus one retry
//! after a short pause) keeps the title alive without fatal errors.

use std::sync::OnceLock;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// Whether fetch buffer step-down and non-fatal fetch skipping are active
/// (`VICTORY_FETCH_STEPDOWN=0` restores single `16 MiB` attempts).
pub(crate) fn on() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("VICTORY_FETCH_STEPDOWN").is_none_or(|v| v != "0"))
}

/// Candidate fetch buffer sizes for `total` bytes: `16 MiB` aligned (unless
/// `tight`), then `1 MiB` aligned, then `64 KiB` aligned, deduplicated and
/// never below `total`.
pub(crate) fn sizes(total: u64, tight: bool) -> Vec<u64> {
    let mut out = Vec::with_capacity(3);
    if !tight {
        out.push(total.next_multiple_of(16 << 20));
    }
    out.push(total.next_multiple_of(1 << 20));
    out.push(total.next_multiple_of(1 << 16).max(1 << 16));
    out.dedup();
    out
}

/// Counts `[skipped_fetches, stale_bytes, smaller_buffers_allocated]`.
static COUNTS: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];

/// Attempts to allocate a fetch buffer of at least `total` bytes using
/// stepped-down sizes and one retry of the smallest size after `pause`.
pub(crate) fn buffer<T>(
    total: u64,
    tight: bool,
    mut make: impl FnMut(u64) -> Option<T>,
    pause: impl FnOnce(),
) -> Option<(T, u64)> {
    if !on() {
        let size = total.next_multiple_of(16 << 20);
        return make(size).map(|b| (b, size));
    }
    let tries = sizes(total, tight);
    let usual = tries[0];
    for &size in &tries {
        if let Some(b) = make(size) {
            if size < usual {
                COUNTS[2].fetch_add(1, Relaxed);
            }
            return Some((b, size));
        }
    }
    pause();
    let least = tries[tries.len() - 1];
    let b = make(least)?;
    COUNTS[2].fetch_add(1, Relaxed);
    Some((b, least))
}

/// Records and logs a non-fatal skipped fetch when not even the smallest buffer
/// could be allocated.
pub(crate) fn skipped(what: &str, total: u64, pieces: usize) {
    let n = COUNTS[0].fetch_add(1, Relaxed) + 1;
    let all = COUNTS[1].fetch_add(total, Relaxed) + total;
    if n == 1 || n.is_power_of_two() {
        tracing::error!(
            what,
            total,
            pieces,
            skipped = n,
            stale_bytes_so_far = all,
            "fetch memory: NO MEMORY TO FETCH what shaders wrote to card memory; fetch skipped, stale bytes wait for a later pass"
        );
    }
}

#[cfg(test)]
pub(crate) fn counts() -> [u64; 3] {
    [0, 1, 2].map(|i| COUNTS[i].load(Relaxed))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fetch_buffers_shrink_in_steps_and_always_hold_the_bytes() {
        assert_eq!(
            sizes(2_686_976, false),
            vec![16 << 20, 3 << 20, 2_686_976u64.next_multiple_of(1 << 16)]
        );
        assert_eq!(sizes(2_686_976, true)[0], 3 << 20);
        assert_eq!(sizes(4128, true), vec![1 << 20, 1 << 16]);
        assert_eq!(sizes(1 << 16, true), vec![1 << 20, 1 << 16]);
        assert_eq!(sizes(1 << 20, true), vec![1 << 20]);
        for total in [1u64, 4128, 2_686_976, 40 << 20] {
            for tight in [false, true] {
                let s = sizes(total, tight);
                assert!(!s.is_empty());
                assert!(s.iter().all(|&b| b >= total));
                assert!(s.windows(2).all(|w| w[0] > w[1]));
            }
        }
    }

    #[test]
    fn buffer_retries_smallest_after_pause_and_skips_when_exhausted() {
        use std::sync::atomic::AtomicBool;
        let paused = AtomicBool::new(false);
        let mut attempts = Vec::new();
        let before = counts();
        let got = buffer(
            512 << 10,
            false,
            |sz| {
                attempts.push(sz);
                if paused.load(Relaxed) && sz == (512 << 10) {
                    Some(sz)
                } else {
                    None
                }
            },
            || {
                paused.store(true, Relaxed);
            },
        );
        assert_eq!(got, Some((512 << 10, 512 << 10)));
        assert!(paused.load(Relaxed));
        assert_eq!(attempts, vec![16 << 20, 1 << 20, 512 << 10, 512 << 10]);

        let mut paused_empty = false;
        let none = buffer::<u64>(512 << 10, true, |_| None, || paused_empty = true);
        assert!(none.is_none());
        assert!(paused_empty);
        skipped("test", 512 << 10, 3);
        let after = counts();
        assert!(after[0] > before[0]);
        assert!(after[1] >= before[1] + (512 << 10));
        assert!(after[2] > before[2]);
    }
}
