//! [`FENCES`]: the group barriers of a program in which no lane can have touched a UAV before
//! any of them ask for no UAV fence.
//!
//! Ported from Darner 6a86c2e2 (trustno1-coder, GPL-3.0).

use super::{Const, Effect, Module, Op, V, successors};

impl Module {
    /// Every barrier of mode 11 (the group meets, with a UAV fence and a group memory fence)
    /// becomes one of mode 9 (no UAV fence), if no lane can have touched a UAV when it comes to
    /// any UAV fence of the program.
    ///
    /// A UAV fence orders the UAV accesses its lanes made before it against those they make
    /// after it. With none before, there is nothing to order or to make visible. This holds for
    /// globally coherent views too: what another group wrote is ordered against this group's
    /// reads only once this group has seen something of it, by a UAV read or an atomic, and that
    /// is an access before the fence. Reads count for this reason, and because a lane may write
    /// after the fence what another lane read before it.
    ///
    /// Reads through a view known to be read-only hold no fence: a UAV fence orders UAV accesses
    /// alone, and the host has no state in which one resource is read through such a view and
    /// written through a UAV at once.
    ///
    /// All of the program's fences or none: lanes of a group that meet at different barriers are
    /// then in the same position, whichever way each of them came.
    pub(super) fn drop_idle_uav_fences(&mut self) {
        if self.blocks.is_empty() {
            return;
        }
        let effects = self.effects();
        let touches: Vec<bool> =
            self.blocks.iter().map(|blk| blk.body.iter().any(|&i| self.may_touch_uav(&effects, i))).collect();
        // Per block: whether a UAV access may have run when a lane enters it, over every way
        // there (round a loop as well); `None` where no lane comes.
        let mut entry: Vec<Option<bool>> = vec![None; self.blocks.len()];
        entry[0] = Some(false);
        let mut work = vec![0usize];
        while let Some(b) = work.pop() {
            let out = Some(entry[b] == Some(true) || touches[b]);
            for &s in successors(self.blocks[b].term).iter() {
                // (`None` < `Some(false)` < `Some(true)`: each block is gone through twice at most)
                if entry[s] < out {
                    entry[s] = out;
                    work.push(s);
                }
            }
        }
        let mut idle = Vec::new();
        for (b, blk) in self.blocks.iter().enumerate() {
            let Some(mut touched) = entry[b] else { continue };
            for &i in &blk.body {
                let Some(mode) = self.fence_mode(i) else {
                    touched |= self.may_touch_uav(&effects, i);
                    continue;
                };
                // Bits 1 and 2: the UAV fences, of the whole device and of the group.
                match mode {
                    Some(mode) if mode & 6 == 0 => {}
                    Some(mode) if !touched => {
                        if mode == 11 {
                            idle.push(i);
                        }
                    }
                    _ => return,
                }
            }
        }
        if idle.is_empty() {
            return;
        }
        let mode = self.i32(9);
        for i in idle {
            if let Op::Call(_, args) = &mut self.insts[i as usize].op {
                args[1] = mode;
            }
        }
    }

    /// `None`: not a barrier. `Some(None)`: a barrier whose mode is no constant.
    fn fence_mode(&self, i: u32) -> Option<Option<u64>> {
        let Op::Call(f, args) = &self.insts[i as usize].op else { return None };
        (self.funcs[*f as usize].name == "dx.op.barrier")
            .then(|| args.get(1).and_then(|&mode| self.int_k(mode)).map(|(_, k)| k))
    }

    /// Whether `i` may read or write a UAV: any call with an effect but a barrier, and any read
    /// of memory but through a view known to be read-only. (A pointer is to group memory or the
    /// lane's own: DXIL has none to a UAV.)
    fn may_touch_uav(&self, effects: &[Effect], i: u32) -> bool {
        let Op::Call(f, args) = &self.insts[i as usize].op else { return false };
        let name = self.funcs[*f as usize].name.as_str();
        if name == "dx.op.barrier" || name.starts_with("dx.op.createHandle") {
            return false;
        }
        match effects[*f as usize] {
            Effect::Pure | Effect::Lanes => false,
            Effect::Reads => !args.get(1).is_some_and(|&view| self.read_only_view(view)),
            Effect::Writes => true,
        }
    }

    /// Whether `view` is a handle annotated in place as no UAV (bit 12 of the first word of its
    /// properties clear).
    fn read_only_view(&self, view: V) -> bool {
        let V::Inst(i) = view else { return false };
        let Op::Call(f, args) = &self.insts[i as usize].op else { return false };
        if self.funcs[*f as usize].name != "dx.op.annotateHandle" {
            return false;
        }
        let Some(&V::Const(props)) = args.get(2) else { return false };
        let Const::Aggregate(words) = &self.consts[props as usize].1 else { return false };
        words.first().and_then(|&w| self.int_k(V::Const(w))).is_some_and(|(bits, k)| bits == 32 && k & 0x1000 == 0)
    }
}

#[cfg(test)]
mod tests {
    use super::super::super::{Attr, Bin, Cast, Module, Term, V, pred};
    use super::super::tests::{Kit, kit};
    use super::super::{ALL, DEFAULT, FENCES};
    use crate::emit::shader::Shader;

    /// A barrier of `mode` in block `b`. (The kit comes last here and below: `k.b` and its
    /// functions are read before it is borrowed.)
    fn fence(b: usize, mode: u32, k: &mut Kit) {
        let (op80, mode) = (k.m.i32(80), k.m.i32(mode));
        fence_of(b, op80, mode, k);
    }

    fn fence_of(b: usize, op80: V, mode: V, k: &mut Kit) {
        let i32t = k.m.int(32);
        let void = k.m.void();
        let fty = k.m.func_ty(void, vec![i32t, i32t]);
        k.m.ptr(fty);
        let barrier = k.m.function("dx.op.barrier", fty, Some(Attr::NoDuplicate), false);
        k.m.call(b, barrier, vec![op80, mode]);
    }

    /// A call of `f` (one of the kit's functions) in block `b`.
    fn touch(b: usize, f: V, k: &mut Kit) {
        let zero = k.m.i32(0);
        k.m.call(b, f, vec![zero, zero]);
    }

    /// Ends block `b` with a branch on a value no pass knows.
    fn fork(b: usize, t: usize, f: usize, k: &mut Kit) {
        let zero = k.m.i32(0);
        let x = k.m.call(b, k.pure, vec![zero, zero]);
        let c = k.m.cmp(b, pred::EQ, x, zero);
        k.m.terminate(b, Term::CondBr(c, t, f));
    }

    /// The barriers' modes, block by block (`u32::MAX`: not a constant).
    fn modes(m: &Module) -> Vec<u32> {
        m.blocks
            .iter()
            .flat_map(|blk| &blk.body)
            .filter_map(|&i| m.fence_mode(i))
            .map(|mode| mode.map_or(u32::MAX, |k| k as u32))
            .collect()
    }

    /// The modes after [`FENCES`] alone of the program `build` makes (which ends its own blocks).
    fn fenced(build: impl Fn(&mut Kit)) -> Vec<u32> {
        let mut k = kit();
        build(&mut k);
        k.m.optimise(FENCES);
        modes(&k.m)
    }

    #[test]
    fn a_uav_fence_stays_only_after_an_access() {
        // no access at all
        assert_eq!(fenced(|k| {
            fence(k.b, 11, k);
            k.m.terminate(k.b, Term::Ret);
        }), [9]);
        // a write after
        assert_eq!(fenced(|k| {
            fence(k.b, 11, k);
            touch(k.b, k.writes, k);
            k.m.terminate(k.b, Term::Ret);
        }), [9]);
        // a write before
        assert_eq!(fenced(|k| {
            touch(k.b, k.writes, k);
            fence(k.b, 11, k);
            k.m.terminate(k.b, Term::Ret);
        }), [11]);
        // a read before, through a view not known to be read-only: a lane may write after the
        // fence what another read before it
        assert_eq!(fenced(|k| {
            touch(k.b, k.reads, k);
            fence(k.b, 11, k);
            touch(k.b, k.writes, k);
            k.m.terminate(k.b, Term::Ret);
        }), [11]);
        // a write between two: both stay
        assert_eq!(fenced(|k| {
            fence(k.b, 11, k);
            touch(k.b, k.writes, k);
            fence(k.b, 11, k);
            k.m.terminate(k.b, Term::Ret);
        }), [11, 11]);
    }

    /// Without the bit, the other passes that look at barriers leave the fence.
    #[test]
    fn a_uav_fence_stays_without_the_bit() {
        let mut k = kit();
        fence(k.b, 11, &mut k);
        k.m.terminate(k.b, Term::Ret);
        k.m.optimise(ALL & !FENCES);
        assert_eq!(modes(&k.m), [11]);
    }

    #[test]
    fn a_write_in_one_branch_keeps_the_fence_after_the_join() {
        // entry -> (left | right) -> join: `left` writes, the fence is in `join`
        let diamond = |fences: [usize; 2]| {
            fenced(move |k| {
                let (left, right, join) = (k.m.new_block(), k.m.new_block(), k.m.new_block());
                fork(k.b, left, right, k);
                touch(left, k.writes, k);
                for b in fences {
                    if b != 0 {
                        fence(b, 11, k);
                    }
                }
                k.m.terminate(left, Term::Br(join));
                k.m.terminate(right, Term::Br(join));
                k.m.terminate(join, Term::Ret);
            })
        };
        // (the kit's own block is 0; left, right and join are 1, 2 and 3)
        assert_eq!(diamond([3, 0]), [11], "after the join");
        assert_eq!(diamond([2, 0]), [9], "in the arm that does not write");
        assert_eq!(diamond([1, 0]), [11], "in the arm that writes");
        // Lanes that meet one at each barrier: the one that wrote needs its fence, both keep it.
        assert_eq!(diamond([1, 2]), [11, 11], "one in each arm");
    }

    #[test]
    fn a_write_in_a_loop_reaches_the_fences_of_its_next_round() {
        // entry -> head -> latch -> (head | exit), with `fence` and `write` in the blocks named
        // (0: entry, 1: head, 2: latch, 3: exit)
        let looped = |at: usize, write: usize| {
            fenced(move |k| {
                let (head, latch, exit) = (k.m.new_block(), k.m.new_block(), k.m.new_block());
                // (in a block that holds both, the fence is first)
                fence(at, 11, k);
                touch(write, k.writes, k);
                k.m.terminate(k.b, Term::Br(head));
                k.m.terminate(head, Term::Br(latch));
                fork(latch, head, exit, k);
                k.m.terminate(exit, Term::Ret);
            })
        };
        assert_eq!(looped(1, 2), [11], "written later in the loop's body");
        assert_eq!(looped(1, 1), [11], "written after the fence in its own block");
        assert_eq!(looped(2, 1), [11], "written earlier in the loop's body");
        assert_eq!(looped(1, 0), [11], "written before the loop");
        assert_eq!(looped(3, 2), [11], "written in the loop, the fence after it");
        assert_eq!(looped(0, 2), [9], "the fence before the loop");
        assert_eq!(looped(1, 3), [9], "written after the loop");
    }

    /// Every way to write, and what the pass has never heard of. By-address stores are
    /// `rawBufferStore` too, through a page's view.
    #[test]
    fn every_kind_of_write_keeps_the_fence() {
        for name in [
            "dx.op.textureStore.f32",
            "dx.op.textureStore.i32",
            "dx.op.bufferStore.f32",
            "dx.op.rawBufferStore.i32",
            "dx.op.atomicBinOp.i32",
            "dx.op.atomicBinOp.i64",
            "dx.op.atomicCompareExchange.i32",
            "dx.op.bufferUpdateCounter",
            "dx.op.neverHeardOf",
            "helper",
        ] {
            let modes = fenced(|k| {
                let i32t = k.m.int(32);
                let fty = k.m.func_ty(i32t, vec![i32t, i32t]);
                let f = k.m.function(name, fty, Some(Attr::NoUnwind), false);
                touch(k.b, f, k);
                fence(k.b, 11, k);
                k.m.terminate(k.b, Term::Ret);
            });
            assert_eq!(modes, [11], "{name}");
        }
    }

    /// Group memory is not a UAV; its fence (bit 3) stays in both modes.
    #[test]
    fn a_group_memory_write_needs_no_uav_fence() {
        assert_eq!(fenced(|k| {
            let i32t = k.m.int(32);
            let shared = k.m.global("shared", i32t, 3);
            let one = k.m.i32(1);
            k.m.store(k.b, shared, one);
            fence(k.b, 11, k);
            k.m.terminate(k.b, Term::Ret);
        }), [9]);
    }

    #[test]
    fn barriers_of_other_modes_stay_as_they_are() {
        assert_eq!(fenced(|k| {
            for mode in [1, 2, 3, 8, 9, 10, 11] {
                fence(k.b, mode, k);
            }
            k.m.terminate(k.b, Term::Ret);
        }), [1, 2, 3, 8, 9, 10, 9]);
        // A UAV fence of another mode after a write keeps the others too; a barrier without one
        // does not.
        for (mode, first) in [(3, 11), (5, 11), (9, 9), (1, 9)] {
            assert_eq!(fenced(|k| {
                fence(k.b, 11, k);
                touch(k.b, k.writes, k);
                fence(k.b, mode, k);
                k.m.terminate(k.b, Term::Ret);
            }), [first, mode]);
        }
        // A mode that is no constant: not known, all stay.
        assert_eq!(fenced(|k| {
            fence(k.b, 11, k);
            let (zero, op80) = (k.m.i32(0), k.m.i32(80));
            let x = k.m.call(k.b, k.pure, vec![zero, zero]);
            fence_of(k.b, op80, x, k);
            k.m.terminate(k.b, Term::Ret);
        }), [11, u32::MAX]);
    }

    /// A compute program with a raw read, a barrier of mode 11 and a raw write; the read through
    /// a read-only view or the UAV, the write before the barrier or after it.
    fn fence_shader(read_uav: bool, write_first: bool) -> Shader {
        let mut s = Shader::new(false);
        s.threads = Some([64, 1, 1]);
        let b = s.entry;
        let (i32t, void, res_ret) = (s.t.i32, s.t.void, s.t.res_ret);
        let srv = s.root_srv_handle(0);
        let uav = s.root_uav_handle(1);
        let undef = s.m.undef(i32t);
        let (k0, k4, k11, m1) = (s.m.i32(0), s.m.i32(4), s.m.i32(11), s.m.i8(1));
        let tid = s.op(b, "flattenedThreadIdInGroup.i32", Attr::ReadNone, i32t, 96, &[]);
        let from = if read_uav { uav } else { srv };
        let r = s.op(b, "rawBufferLoad.f32", Attr::ReadOnly, res_ret, 139, &[from, k0, undef, m1, k4]);
        let x = s.m.extract(b, r, 0);
        let x = s.m.cast(b, Cast::Bitcast, x, i32t);
        let at = s.m.bin(b, Bin::Mul, tid, k4);
        let write = [uav, at, undef, x, undef, undef, undef, m1, k4];
        if write_first {
            s.op(b, "rawBufferStore.i32", Attr::NoUnwind, void, 140, &write);
        }
        s.op(b, "barrier", Attr::NoDuplicate, void, 80, &[k11]);
        if !write_first {
            s.op(b, "rawBufferStore.i32", Attr::NoUnwind, void, 140, &write);
        }
        s.m.terminate(b, Term::Ret);
        s
    }

    #[test]
    fn a_read_counts_unless_its_view_is_read_only() {
        for (read_uav, write_first, mode) in [(false, false, 9), (true, false, 11), (false, true, 11)] {
            let mut s = fence_shader(read_uav, write_first);
            s.m.optimise(DEFAULT | FENCES);
            assert_eq!(modes(&s.m), [mode], "UAV read {read_uav}, write first {write_first}");
        }
    }

    /// Typed reads, by the calls and views the lowering makes: through a UAV they count, through a
    /// read-only view they do not.
    #[test]
    fn a_typed_read_of_a_uav_keeps_the_fence() {
        // (kind 2: a 2D texture, 10: a typed buffer; 0x1000: a UAV; 0x409: four floats)
        for (texture, uav, mode) in [(true, true, 11), (true, false, 9), (false, true, 11), (false, false, 9)] {
            let mut s = Shader::new(false);
            s.threads = Some([64, 1, 1]);
            let b = s.entry;
            let (i32t, void, res_ret) = (s.t.i32, s.t.void, s.t.res_ret);
            let undef = s.m.undef(i32t);
            let (k0, k11) = (s.m.i32(0), s.m.i32(11));
            let kind = (if texture { 2 } else { 10 }) | (if uav { 0x1000 } else { 0 });
            let view = s.heap_handle(b, k0, false, false, (kind, 0x409));
            if texture {
                let mip = if uav { undef } else { k0 };
                let args = [view, mip, k0, k0, undef, undef, undef, undef];
                s.op(b, "textureLoad.f32", Attr::ReadOnly, res_ret, 66, &args);
            } else {
                s.op(b, "bufferLoad.f32", Attr::ReadOnly, res_ret, 68, &[view, k0, undef]);
            }
            s.op(b, "barrier", Attr::NoDuplicate, void, 80, &[k11]);
            s.m.terminate(b, Term::Ret);
            s.m.optimise(FENCES);
            assert_eq!(modes(&s.m), [mode], "texture {texture}, UAV {uav}");
        }
    }

    /// A view that comes from a join is not looked into: a read through it counts, though both
    /// sides are read-only here.
    #[test]
    fn a_read_through_a_view_from_a_join_keeps_the_fence() {
        let mut s = Shader::new(false);
        s.threads = Some([64, 1, 1]);
        let b = s.entry;
        let (i32t, i1t, void, res_ret, handle) = (s.t.i32, s.m.int(1), s.t.void, s.t.res_ret, s.t.handle);
        let (one, other) = (s.root_srv_handle(0), s.root_srv_handle(1));
        let undef = s.m.undef(i32t);
        let (k0, k4, k11, m1) = (s.m.i32(0), s.m.i32(4), s.m.i32(11), s.m.i8(1));
        let c = s.m.undef(i1t);
        let (left, right, join) = (s.m.new_block(), s.m.new_block(), s.m.new_block());
        s.m.terminate(b, Term::CondBr(c, left, right));
        s.m.terminate(left, Term::Br(join));
        s.m.terminate(right, Term::Br(join));
        let view = s.m.phi(join, handle);
        s.m.set_phi(view, vec![(one, left), (other, right)]);
        s.op(join, "rawBufferLoad.f32", Attr::ReadOnly, res_ret, 139, &[view, k0, undef, m1, k4]);
        s.op(join, "barrier", Attr::NoDuplicate, void, 80, &[k11]);
        s.m.terminate(join, Term::Ret);
        s.m.optimise(FENCES);
        assert_eq!(modes(&s.m), [11]);
    }

    /// A block no lane comes to: its write counts nowhere, not in the block it jumps to either, its
    /// own fence after the write holds back no other, and is left as it is.
    #[test]
    fn a_block_nothing_reaches_does_not_count() {
        assert_eq!(fenced(|k| {
            let (dead, join) = (k.m.new_block(), k.m.new_block());
            fence(k.b, 11, k);
            k.m.terminate(k.b, Term::Br(join));
            touch(dead, k.writes, k);
            fence(dead, 11, k);
            k.m.terminate(dead, Term::Br(join));
            fence(join, 11, k);
            k.m.terminate(join, Term::Ret);
        }), [9, 11, 9]);
    }

    /// The finished program: another one with the bit only where the fence goes, and one the
    /// validator takes.
    #[test]
    fn a_program_without_its_uav_fence_validates() {
        let finish = |passes: u32, write_first: bool| {
            crate::emit::with_shader_opt(passes, || fence_shader(false, write_first).finish())
        };
        let others = DEFAULT;
        assert_eq!(finish(others, true), finish(DEFAULT | FENCES, true));
        let mut dxil = finish(DEFAULT | FENCES, false);
        assert_ne!(finish(others, false), dxil);
        let Ok(mut v) = crate::emit::validator::Validator::load(crate::emit::validator::Validator::default_path().as_deref()) else {
            eprintln!("no dxil.dll: not validated");
            return;
        };
        v.validate(&mut dxil).unwrap_or_else(|e| panic!("DXIL validation failed: {e}"));
    }
}
