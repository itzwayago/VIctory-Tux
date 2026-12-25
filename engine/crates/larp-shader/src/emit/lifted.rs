//! The steps of the walks `crate::walks` found ([`Step`]) as inline DXIL ray queries.
//!
//! The query objects are made in the entry block, so a load of a hit may come wherever the
//! console's program has it; a register's bit says whether the lane traced one, and the
//! getters of a hit run only behind the test for it (they are undefined on a miss).

use super::{Attr as Memory, Bin, Cast, Inst, Lower, Reg, Term, V, Why, pred};
use crate::emit::sites::{SLOT_POSITIONS, SLOT_RTAS, USER_RTAS, USER_RTAS_HEAP};
use crate::native::RootType;
use crate::walks::lift::{At, Attr, HEAP_VIEW, Gives, Src, Step};

/// The DXIL getters of a candidate and of the committed hit.
struct Getters {
    t: u32,
    front: u32,
    bary: u32,
    to_world: u32,
    index: u32,
    id: u32,
    contribution: u32,
    geometry: u32,
    primitive: u32,
}

const CANDIDATE: Getters =
    Getters { t: 199, front: 191, bary: 193, to_world: 186, index: 201, id: 202, contribution: 214, geometry: 203, primitive: 204 };
const COMMITTED: Getters =
    Getters { t: 200, front: 192, bary: 194, to_world: 188, index: 207, id: 208, contribution: 215, geometry: 209, primitive: 210 };

impl<'a> Lower<'a> {
    pub(super) fn lifted_step(&mut self, inst: &Inst, b: usize, i: usize, step: &Step) -> Result<(), Why> {
        match step {
            Step::Init { regs } => {
                let zero = self.s.m.i32(0);
                for &r in regs {
                    self.write_placed(inst, Reg::V(r), zero, None);
                }
                Ok(())
            }
            // (read by `crate::resource::track`)
            Step::Own { .. } => Ok(()),
            Step::Trace { .. } => self.lifted_trace(inst, b, i, step),
            Step::Proceed { at, flag } => {
                let guard = self.guard(b, i)?;
                let traced = self.lifted_traced(inst, *at)?;
                let on = self.both(guard, traced);
                let rq = self.lifted_query(*at);
                let zero = self.s.m.i32(0);
                let out = self.lifted_when(on, &[zero], |l| {
                    let more = l.s.op(l.cur, "rayQuery_Proceed.i1", Memory::NoUnwind, l.s.t.i1, 180, &[rq]);
                    Ok(vec![l.s.m.cast(l.cur, Cast::ZExt, more, l.s.t.i32)])
                })?;
                // (a lane out of EXEC reads its flag through EXEC, so 0 there is as good)
                self.write_placed(inst, Reg::V(*flag), out[0], None);
                Ok(())
            }
            Step::Candidate { at, gives } => {
                let guard = self.guard(b, i)?;
                let traced = self.lifted_traced(inst, *at)?;
                let on = self.both(guard, traced);
                self.lifted_gives(inst, *at, gives, on, true, guard)
            }
            Step::Committed { at, gives } => {
                let guard = self.guard(b, i)?;
                let traced = self.lifted_traced(inst, *at)?;
                let on = self.both(guard, traced);
                self.lifted_gives(inst, *at, gives, on, false, guard)
            }
            Step::Commit { at, decision, abort } => {
                let guard = self.guard(b, i)?;
                let d = inst.read(Reg::V(*decision)).ok_or("an unread decision")?;
                let d = self.i32_of(d)?;
                let zero = self.s.m.i32(0);
                let yes = self.s.m.cmp(self.cur, pred::NE, d, zero);
                let on = self.both(guard, yes);
                let rq = self.lifted_query(*at);
                let void = self.s.t.void;
                self.lifted_when(on, &[], |l| {
                    l.s.op(l.cur, "rayQuery_CommitNonOpaqueTriangleHit", Memory::NoUnwind, void, 182, &[rq]);
                    if *abort {
                        l.s.op(l.cur, "rayQuery_Abort", Memory::NoUnwind, void, 181, &[rq]);
                    }
                    Ok(Vec::new())
                })?;
                Ok(())
            }
            Step::Load { candidate, attr, dst, dwords, select, of } => {
                let guard = self.guard(b, i)?;
                let zero = self.s.m.i32(0);
                let mut values = vec![zero; usize::from(*dwords)];
                let named = match select {
                    Some(r) => {
                        let v = inst.read(Reg::V(*r)).ok_or("an unread query name")?;
                        Some(self.i32_of(v)?)
                    }
                    None => None,
                };
                for &(name, at) in of {
                    let mut on = self.lifted_traced(inst, at)?;
                    if let Some(v) = named {
                        let name = self.s.m.i32(name);
                        let this = self.s.m.cmp(self.cur, pred::EQ, v, name);
                        on = self.s.m.bin(self.cur, Bin::And, on, this);
                    }
                    let on = self.both(guard, on);
                    let rq = self.lifted_query(at);
                    values = if *candidate {
                        self.lifted_when(on, &values, |l| l.lifted_attr(rq, at, &CANDIDATE, *attr, usize::from(*dwords)))?
                    } else {
                        let miss = values.clone();
                        self.lifted_when(on, &values, |l| {
                            let hit = l.lifted_hit(rq);
                            l.lifted_when(hit, &miss, |l| l.lifted_attr(rq, at, &COMMITTED, *attr, usize::from(*dwords)))
                        })?
                    };
                }
                for (k, &v) in values.iter().enumerate() {
                    self.write_placed(inst, Reg::V(dst + k as u8), v, guard);
                }
                Ok(())
            }
        }
    }

    fn both(&mut self, guard: Option<V>, on: V) -> V {
        match guard {
            Some(g) => self.s.m.bin(self.cur, Bin::And, g, on),
            None => on,
        }
    }

    /// `f` where `on`, its values or `other` where not.
    fn lifted_when(&mut self, on: V, other: &[V], f: impl FnOnce(&mut Self) -> Result<Vec<V>, Why>) -> Result<Vec<V>, Why> {
        let gate = self.begin_guarded(Some(on));
        let values = f(self)?;
        let values: Vec<(V, V)> = values.into_iter().zip(other.iter().copied()).collect();
        Ok(self.end_guarded(gate, &values))
    }

    /// The query object of `at`'s slot.
    fn lifted_query(&mut self, at: At) -> V {
        if let Some(&rq) = self.lifted_queries.get(&at.slot) {
            return rq;
        }
        let (entry, i32t) = (self.s.entry, self.s.t.i32);
        let flags = self.s.m.i32(at.flags);
        let rq = self.s.op(entry, "allocateRayQuery", Memory::NoUnwind, i32t, 178, &[flags]);
        self.lifted_queries.insert(at.slot, rq);
        rq
    }

    /// Whether the lane traced `at`.
    fn lifted_traced(&mut self, inst: &Inst, at: At) -> Result<V, Why> {
        let v = inst.read(Reg::V(at.traced)).ok_or("an unread register of traced walks")?;
        let v = self.i32_of(v)?;
        let bit = self.s.m.i32(1 << at.bit);
        let zero = self.s.m.i32(0);
        let v = self.s.m.bin(self.cur, Bin::And, v, bit);
        Ok(self.s.m.cmp(self.cur, pred::NE, v, zero))
    }

    /// Whether the query holds a triangle hit (in `self.cur`).
    fn lifted_hit(&mut self, rq: V) -> V {
        let status = self.s.op(self.cur, "rayQuery_StateScalar.i32", Memory::ReadOnly, self.s.t.i32, 184, &[rq]);
        let one = self.s.m.i32(1);
        self.s.m.cmp(self.cur, pred::EQ, status, one)
    }

    fn lifted_src(&mut self, inst: &Inst, s: Src) -> Result<V, Why> {
        match s {
            Src::Const(k) => Ok(self.s.m.i32(k)),
            Src::Reg(r) => {
                let v = inst.read(r).ok_or("an unread register of a ray")?;
                self.i32_of(v)
            }
        }
    }

    fn lifted_trace(&mut self, inst: &Inst, b: usize, i: usize, step: &Step) -> Result<(), Why> {
        let Step::Trace { at, view, flags, dynamic, mask, shift, ray, run } = step else { return Err("not a trace") };
        let guard = self.guard(b, i)?;
        let handle = if at.view == HEAP_VIEW {
            // The host shows its own structure in the slot of each view the title makes of one.
            let load = self.load_at(*view)?;
            let a = self.scalar.get(&load).copied().ok_or("an untracked structure view load")?;
            let root = self.x.native.layout.get(a.param).map(|p| p.root);
            if root != Some(RootType::ResourceHeap) {
                return Err("a structure view outside the view heap");
            }
            self.host_word(RootType::Other(USER_RTAS_HEAP), 0, 0);
            let index = self.heap_index(load, 0, false)?;
            let per_lane = self.x.res.waterfall.loads.contains(&load);
            self.s.flags |= crate::emit::shader::flags::RAYTRACING_TIER_1_1;
            // (shape 16: a ray-tracing structure)
            self.s.heap_handle(self.cur, index, false, per_lane, (16, 0))
        } else {
            let (slot, dword) = self.rtas_view(*view)?;
            self.host_word(RootType::Other(USER_RTAS + at.view), slot, dword);
            self.s.rtas_handle(SLOT_RTAS + at.view as u8)
        };
        let rq = self.lifted_query(*at);
        let mut words = Vec::with_capacity(8);
        for &s in ray {
            words.push(self.lifted_src(inst, s)?);
        }
        words[7] = super::rayquery::clamp_tmin(&mut self.s, self.cur, words[7]);
        let x: Vec<V> = words.iter().map(|&w| self.as_float(w)).collect();
        let (tmax, origin, direction, tmin) = (x[0], [x[1], x[2], x[3]], [x[4], x[5], x[6]], x[7]);
        let mut all = self.s.m.i32(*flags);
        if let &Some((s, bits)) = dynamic {
            let v = self.lifted_src(inst, s)?;
            let bits = self.s.m.i32(bits);
            let v = self.s.m.bin(self.cur, Bin::And, v, bits);
            all = self.s.m.bin(self.cur, Bin::Or, all, v);
        }
        let mut mask = self.lifted_src(inst, *mask)?;
        if *shift != 0 {
            let by = self.s.m.i32(*shift);
            mask = self.s.m.bin(self.cur, Bin::LShr, mask, by);
        }
        let byte = self.s.m.i32(0xFF);
        let mask = self.s.m.bin(self.cur, Bin::And, mask, byte);
        let valid = self.ray_valid(tmin, tmax, origin, direction);
        let on = self.both(guard, valid);
        let mut args = vec![rq, handle, all, mask];
        args.extend(origin);
        args.push(tmin);
        args.extend(direction);
        args.push(tmax);
        let (i1, void) = (self.s.t.i1, self.s.t.void);
        self.lifted_when(on, &[], |l| {
            l.s.op(l.cur, "rayQuery_TraceRayInline", Memory::NoUnwind, void, 179, &args);
            if *run {
                let (walk, done) = (l.s.m.new_block(), l.s.m.new_block());
                l.s.m.terminate(l.cur, Term::Br(walk));
                let more = l.s.op(walk, "rayQuery_Proceed.i1", Memory::NoUnwind, i1, 180, &[rq]);
                l.s.m.terminate(walk, Term::CondBr(more, walk, done));
                l.cur = done;
            }
            Ok(Vec::new())
        })?;
        // The lane's bit: whether this ray, of those the query traced, is one to ask about.
        let old = inst.read(Reg::V(at.traced)).ok_or("an unread register of traced walks")?;
        let old = self.i32_of(old)?;
        let (bit, rest) = (self.s.m.i32(1 << at.bit), self.s.m.i32(!(1 << at.bit)));
        let without = self.s.m.bin(self.cur, Bin::And, old, rest);
        let with = self.s.m.bin(self.cur, Bin::Or, old, bit);
        let new = self.s.m.select(self.cur, valid, with, without);
        self.write_placed(inst, Reg::V(at.traced), new, guard);
        Ok(())
    }

    /// The registers a candidate (`candidate`) or the walk's end gives, in the lanes of `on`;
    /// where there is no committed hit, what [`Gives`] says.
    fn lifted_gives(&mut self, inst: &Inst, at: At, gives: &[(u8, Gives)], on: V, candidate: bool, guard: Option<V>) -> Result<(), Why> {
        let rq = self.lifted_query(at);
        let of_hit = |g: Gives| matches!(g, Gives::HitT(_) | Gives::HitConst(_) | Gives::HitU | Gives::HitV | Gives::HitFace);
        // What each has without a hit.
        let mut other = Vec::with_capacity(gives.len());
        for &(r, g) in gives {
            let kept = |l: &mut Self, r: u8| -> Result<V, Why> {
                let v = inst.read(Reg::V(r)).ok_or("an unread register a walk leaves")?;
                l.i32_of(v)
            };
            other.push(match g {
                Gives::HitT(t) => kept(self, t)?,
                // (the body's: 0 and a back face before the first hit; the walk's own: as it came in)
                Gives::HitU | Gives::HitV if candidate => self.s.m.i32(0),
                Gives::HitFace if candidate => self.s.m.i32(0xFF),
                Gives::HitU | Gives::HitV | Gives::HitFace => kept(self, r)?,
                Gives::Const(k) => self.s.m.i32(k),
                _ => self.s.m.i32(0),
            });
        }
        let first = other.clone();
        let list = gives.to_vec();
        let out = self.lifted_when(on, &other, |l| {
            let mut now = first;
            for (v, &(_, g)) in now.iter_mut().zip(&list) {
                if !of_hit(g) {
                    *v = l.lifted_value(rq, &CANDIDATE, g)?;
                }
            }
            if !list.iter().any(|g| of_hit(g.1)) {
                return Ok(now);
            }
            let hit = l.lifted_hit(rq);
            let miss = now.clone();
            l.lifted_when(hit, &miss, |l| {
                for (v, &(_, g)) in now.iter_mut().zip(&list) {
                    if of_hit(g) {
                        *v = l.lifted_value(rq, &COMMITTED, g)?;
                    }
                }
                Ok(now)
            })
        })?;
        for (&(r, _), v) in gives.iter().zip(out) {
            self.write_placed(inst, Reg::V(r), v, guard);
        }
        Ok(())
    }

    fn lifted_value(&mut self, rq: V, get: &Getters, g: Gives) -> Result<V, Why> {
        let (i1, f32t, i32t) = (self.s.t.i1, self.s.t.f32, self.s.t.i32);
        let c = self.cur;
        let pick = |l: &mut Self, front: u32, back: u32| {
            let f = l.s.op(c, "rayQuery_StateScalar.i1", Memory::ReadOnly, i1, get.front, &[rq]);
            let (a, b) = (l.s.m.i32(front), l.s.m.i32(back));
            l.s.m.select(c, f, a, b)
        };
        Ok(match g {
            Gives::Const(k) | Gives::HitConst(k) => self.s.m.i32(k),
            Gives::T | Gives::HitT(_) => {
                let t = self.s.op(c, "rayQuery_StateScalar.f32", Memory::ReadOnly, f32t, get.t, &[rq]);
                self.s.m.cast(c, Cast::Bitcast, t, i32t)
            }
            Gives::Sign => pick(self, 1.0f32.to_bits(), (-1.0f32).to_bits()),
            Gives::Face | Gives::HitFace => pick(self, 0xFE, 0xFF),
            Gives::Front => pick(self, 1, 0),
            Gives::U | Gives::V | Gives::HitU | Gives::HitV => {
                let which = self.s.m.i8(u8::from(matches!(g, Gives::V | Gives::HitV)).into());
                let v = self.s.op(c, "rayQuery_StateVector.f32", Memory::ReadOnly, f32t, get.bary, &[rq, which]);
                self.s.m.cast(c, Cast::Bitcast, v, i32t)
            }
        })
    }

    fn lifted_attr(&mut self, rq: V, at: At, get: &Getters, attr: Attr, dwords: usize) -> Result<Vec<V>, Why> {
        let (i32t, f32t) = (self.s.t.i32, self.s.t.f32);
        let c = self.cur;
        let op = match attr {
            Attr::InstanceId => get.id,
            Attr::InstanceContribution => get.contribution,
            Attr::InstanceIndex => get.index,
            Attr::GeometryIndexShl8 => get.geometry,
            Attr::PrimitiveIndex => get.primitive,
            Attr::ObjectToWorld(row) => {
                let row = self.s.m.i32(row);
                return Ok((0..dwords)
                    .map(|k| {
                        let col = self.s.m.i8(k as u8 as _);
                        let v = self.s.op(c, "rayQuery_StateMatrix.f32", Memory::ReadOnly, f32t, get.to_world, &[rq, row, col]);
                        self.s.m.cast(c, Cast::Bitcast, v, i32t)
                    })
                    .collect());
            }
            Attr::Vertex(k) => return self.lifted_vertex(rq, at, get, k, dwords),
        };
        if dwords != 1 {
            return Err("a load of more of a hit than its one dword");
        }
        let mut v = self.s.op(c, "rayQuery_StateScalar.i32", Memory::ReadOnly, i32t, op, &[rq]);
        if attr == Attr::GeometryIndexShl8 {
            let eight = self.s.m.i32(8);
            v = self.s.m.bin(c, Bin::Shl, v, eight);
        }
        Ok(vec![v])
    }

    /// A vertex of a hit's triangle, in the space of its bottom level: from the host's copy
    /// ([`SLOT_POSITIONS`]); 0 where there is none.
    fn lifted_vertex(&mut self, rq: V, at: At, get: &Getters, vertex: u32, dwords: usize) -> Result<Vec<V>, Why> {
        if at.view == HEAP_VIEW || dwords > 3 {
            return Err("the vertices of a triangle of a structure picked from the heap");
        }
        let i32t = self.s.t.i32;
        let (pool, array) = (self.s.root_uav_handle(SLOT_POSITIONS), self.s.root_uav_handle(SLOT_RTAS + at.view as u8));
        let ask = |l: &mut Self, op: u32| l.s.op(l.cur, "rayQuery_StateScalar.i32", Memory::ReadOnly, i32t, op, &[rq]);
        let (instance, geometry, primitive) = (ask(self, get.index), ask(self, get.geometry), ask(self, get.primitive));
        let two = self.s.m.i32(2);
        let four = self.s.m.i32(4);
        let byte = self.s.m.bin(self.cur, Bin::Shl, instance, two);
        let copy = self.lifted_dwords(array, byte, 1)[0];
        let none = self.s.m.i32(u32::MAX);
        let there = self.s.m.cmp(self.cur, pred::NE, copy, none);
        let zero = self.s.m.i32(0);
        self.lifted_when(there, &vec![zero; dwords], |l| {
            let count = l.lifted_dwords(pool, copy, 1)[0];
            let c = l.cur;
            let known = l.s.m.cmp(c, pred::IULT, geometry, count);
            l.lifted_when(known, &vec![zero; dwords], |l| {
                let c = l.cur;
                let table = l.s.m.bin(c, Bin::Add, copy, four);
                let of = l.s.m.bin(c, Bin::Shl, geometry, two);
                let of = l.s.m.bin(c, Bin::Add, table, of);
                let first = l.lifted_dwords(pool, of, 1)[0];
                let triangle = l.s.m.bin(c, Bin::Add, first, primitive);
                let (size, corner) = (l.s.m.i32(36), l.s.m.i32(12 * vertex + 4));
                let at = l.s.m.bin(c, Bin::Mul, triangle, size);
                let after = l.s.m.bin(c, Bin::Shl, count, two);
                let at = l.s.m.bin(c, Bin::Add, at, after);
                let at = l.s.m.bin(c, Bin::Add, at, table);
                let at = l.s.m.bin(c, Bin::Add, at, corner);
                Ok(l.lifted_dwords(pool, at, dwords))
            })
        })
    }

    /// `n` dwords (up to 4) of the raw buffer `h` from byte `at`.
    fn lifted_dwords(&mut self, h: V, at: V, n: usize) -> Vec<V> {
        let iu = self.s.m.undef(self.s.t.i32);
        let (mask, align) = (self.s.m.i8([0, 1, 3, 7, 15][n]), self.s.m.i32(4));
        let ret = self.s.m.named_struct("dx.types.ResRet.i32", vec![self.s.t.i32; 5]);
        let r = self.s.op(self.cur, "rawBufferLoad.i32", Memory::ReadOnly, ret, 139, &[h, at, iu, mask, align]);
        (0..n).map(|k| self.s.m.extract(self.cur, r, k as u32)).collect()
    }
}
