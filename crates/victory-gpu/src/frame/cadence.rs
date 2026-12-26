//! Split a capped flip across title work and the host's direct Present.
//! Adapted for VIctory's queued presenter from SKUZA's VODKA 0.9.2
//! (330ec304, crates/larp-gpu/src/frame/cadence.rs, GPL-3.0-or-later).
//! The gate travels with the queued frame. No frame clock lock spans a sleep.

use std::sync::OnceLock;
use std::time::{Duration, Instant};

const INITIAL: Duration = Duration::from_millis(4);
const MARGIN: Duration = Duration::from_micros(300);
const MAX: Duration = Duration::from_millis(6);
const GAP: Duration = Duration::from_millis(250);
const TAIL: Duration = Duration::from_micros(350);

pub(super) fn enabled() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let active = std::env::var_os("VICTORY_PRESENT_GATE").is_some_and(|s| s == "1");
        if active {
            tracing::info!("Split frame pacing requested for capped direct presents");
        }
        active
    })
}

pub(super) fn direct() -> bool {
    #[cfg(windows)]
    {
        static REQUESTED: OnceLock<bool> = OnceLock::new();
        !*REQUESTED.get_or_init(|| {
            ["VICTORY_FRAMEGEN", "VICTORY_FSR_FRAMEGEN"]
                .iter()
                .any(|key| std::env::var_os(key).is_some_and(|v| !v.is_empty() && v != "0"))
        }) && !crate::streamline::framegen_live()
    }
    #[cfg(not(windows))]
    false
}

/// Only adjust the known rounded periods. Leave custom caps alone.
fn precise(period: Duration) -> Duration {
    for rate in [30u64, 40, 45, 50, 60, 72, 90, 120] {
        if period == Duration::from_micros((1_000_000 + rate / 2) / rate) {
            return Duration::from_nanos((1_000_000_000 + rate / 2) / rate);
        }
    }
    period
}

#[derive(Default)]
pub(super) struct Cadence {
    anchor: Option<Instant>,
    peak: Duration,
    pending: Option<Gate>,
    pub(super) serial: u64,
}

pub(crate) struct Gate {
    epoch: u64,
    serial: u64,
    deadline: Instant,
    release: Instant,
}

impl Cadence {
    /// Called only for a blocking FLIP. Never reuse an abandoned deadline.
    pub(super) fn plan(
        &mut self,
        now: Instant,
        interval: Duration,
        first_wait: Duration,
    ) -> Instant {
        self.serial = self.serial.wrapping_add(1);
        let abandoned = self.pending.take().is_some();
        let previous = self
            .anchor
            .filter(|&at| !abandoned && now.saturating_duration_since(at) <= GAP);
        if previous.is_none() {
            self.peak = INITIAL;
        }
        let interval = precise(interval);
        let target = previous
            .and_then(|at| at.checked_add(interval))
            .unwrap_or_else(|| now + first_wait.min(interval));
        // A missed frame starts a new period. Never pay back old frames in a burst.
        let deadline = target.max(now).min(now + interval + MAX);
        self.anchor = Some(deadline);
        let reserve =
            (self.peak + MARGIN).clamp(Duration::from_millis(1), MAX.min(interval * 55 / 100));
        deadline - reserve.min(deadline.duration_since(now))
    }

    pub(super) fn arm(&mut self, epoch: u64, release: Instant) {
        if let Some(deadline) = self.anchor {
            self.pending = Some(Gate {
                epoch,
                serial: self.serial,
                deadline,
                release,
            });
        }
    }

    pub(super) fn reset(&mut self) {
        self.serial = self.serial.wrapping_add(1);
        self.anchor = None;
        self.pending = None;
    }

    pub(super) fn take(&mut self) -> Option<Gate> {
        self.pending.take()
    }

    fn finish(
        &mut self,
        gate: &Gate,
        ready: Instant,
        entry: Instant,
        interval: Duration,
        accepted: bool,
    ) {
        if self.serial != gate.serial {
            return;
        }
        let work = ready.saturating_duration_since(gate.release);
        if !accepted || work > GAP {
            self.anchor = None;
            self.peak = INITIAL;
            return;
        }
        self.peak = work.max(self.peak - self.peak / 500).min(MAX - MARGIN);
        let tolerance = (interval * 3 / 100).min(Duration::from_micros(500));
        if ready > gate.deadline || entry.saturating_duration_since(gate.deadline) > tolerance {
            self.anchor = Some(entry);
        }
    }
}

/// Keep sleeps short on coarse Wine timers. The spin tail is bounded even when late.
pub(super) fn wait_until(deadline: Instant) {
    let coarse = deadline
        .saturating_duration_since(Instant::now())
        .saturating_sub(TAIL);
    if !coarse.is_zero() {
        std::thread::sleep(coarse);
    }
    while Instant::now() < deadline {
        std::hint::spin_loop();
    }
}

#[cfg(windows)]
pub(crate) struct Arrival {
    gate: Gate,
    ready: Instant,
    entry: Instant,
}

#[cfg(windows)]
impl Gate {
    pub(crate) fn arrive(self) -> Option<Arrival> {
        if !direct() || super::EPOCH.load(super::Ordering::Acquire) != self.epoch {
            return None;
        }
        let ready = Instant::now();
        if self.deadline.saturating_duration_since(ready) > MAX {
            return None;
        }
        static FIRST: std::sync::Once = std::sync::Once::new();
        FIRST.call_once(|| tracing::info!("Split frame pacing reached the direct presenter"));
        wait_until(self.deadline);
        Some(Arrival {
            gate: self,
            ready,
            entry: Instant::now(),
        })
    }
}

#[cfg(windows)]
impl Arrival {
    pub(crate) fn finish(self, accepted: bool) {
        let mut clock = super::clock();
        if let Some(c) = clock.as_mut()
            && c.epoch == self.gate.epoch
        {
            c.cadence
                .finish(&self.gate, self.ready, self.entry, c.interval, accepted);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const PERIOD: Duration = Duration::from_millis(25);

    fn plan(c: &mut Cadence, now: Instant) -> Gate {
        let release = c.plan(now, PERIOD, PERIOD);
        c.arm(7, release);
        c.take().unwrap()
    }

    #[test]
    fn one_deadline_not_two_full_waits() {
        let start = Instant::now();
        let mut c = Cadence::default();
        let gate = plan(&mut c, start);
        assert!(c.take().is_none());
        assert_eq!(gate.epoch, 7);
        assert_eq!(gate.deadline - start, PERIOD);
        assert_eq!(gate.deadline - gate.release, INITIAL + MARGIN);
        assert_eq!(
            gate.deadline - (gate.release + Duration::from_millis(2)),
            Duration::from_micros(2300)
        );
    }

    #[test]
    fn submillisecond_jitter_does_not_accumulate() {
        let start = Instant::now();
        let mut c = Cadence::default();
        let mut now = start;
        for i in 1..=600 {
            let g = plan(&mut c, now);
            assert_eq!(g.deadline, start + PERIOD * i);
            now = g.deadline + Duration::from_micros(200);
            c.finish(
                &g,
                g.release + Duration::from_micros(800),
                now,
                PERIOD,
                true,
            );
        }
    }

    #[test]
    fn stalls_and_rejected_presents_do_not_create_catchup_credit() {
        let mut c = Cadence::default();
        let g = plan(&mut c, Instant::now());
        let late = g.deadline + Duration::from_millis(40);
        c.finish(&g, late, late, PERIOD, true);
        let next = plan(&mut c, late);
        assert_eq!(next.deadline, late + PERIOD);
        assert_eq!(next.deadline - next.release, MAX);
        c.finish(&next, next.deadline, next.deadline, PERIOD, false);
        assert!(c.anchor.is_none());
        let resume = plan(&mut c, late + Duration::from_secs(2));
        assert_eq!(resume.deadline - resume.release, INITIAL + MARGIN);
    }

    #[test]
    fn stale_queue_completion_cannot_move_a_newer_frame() {
        let mut c = Cadence::default();
        let old = plan(&mut c, Instant::now());
        let fresh = plan(&mut c, old.release);
        c.finish(&old, old.deadline, old.deadline, PERIOD, false);
        assert_eq!(c.anchor, Some(fresh.deadline));
    }

    #[test]
    fn abandoned_and_reset_frames_discard_pending_work() {
        let start = Instant::now();
        let mut c = Cadence::default();
        let release = c.plan(start, PERIOD, PERIOD);
        c.arm(2, release);
        let now = release + Duration::from_millis(1);
        let fresh = plan(&mut c, now);
        assert_eq!(fresh.deadline, now + PERIOD);
        c.arm(3, now);
        c.reset();
        assert!(c.take().is_none());
        c.finish(&fresh, now, fresh.deadline, PERIOD, true);
        assert!(c.anchor.is_none());
    }

    #[test]
    fn precise_period_respects_custom_intervals_and_short_waits() {
        assert_eq!(
            precise(Duration::from_micros(16_667)),
            Duration::from_nanos(16_666_667)
        );
        assert_eq!(
            precise(Duration::from_micros(18_123)),
            Duration::from_micros(18_123)
        );
        let now = Instant::now();
        let mut c = Cadence::default();
        assert_eq!(c.plan(now, PERIOD, Duration::ZERO), now);
        let mut c = Cadence::default();
        assert_eq!(
            c.plan(now, Duration::from_millis(4), PERIOD) - now,
            Duration::from_micros(1800)
        );
    }
}
