//! A program with the walks [`super::analyze`] found replaced by host ray queries.
//!
//! The detector gives registers and blocks of the console's code. Here each walk becomes a
//! small loop of the IR's own blocks, so that everything after it (the lane masks, the
//! resources, the scalars) reads the body of a walk as it reads any other code:
//!
//! ```text
//! E   keep the registers the body needs again; Trace                     -> P
//! P   flag = Proceed; EXEC &= flag != 0; s_cbranch_execz X'               -> C
//! C   the kept registers; Candidate (what the walk had of its triangle)  -> body
//!     the walk's own body, its masks and branches as they were           -> J
//! J   EXEC as at E; Commit where the body said so                        -> P
//! X'  Committed (what the walk left); EXEC as before E                   -> X
//! ```
//!
//! Loads from the hit's nodes become [`Step::Attr`]. The steps are synthetic instructions
//! that hold all they need in their words (`crate::emit::lifted` makes them DXIL).

use std::collections::{BTreeSet, HashMap};

use super::{AttrKind, AttrSource, CallbackBody, CommitDecision, InputSrc, InstanceMask, LiveOutKind, Plan, PreboundLane, Query, TMin, is_bvh, ray_flag};
use crate::gfx10::{Encoding, Instruction};
use crate::ir::{Block, EXEC, Exit, Inst, NONE, Program, Reg, VCC, Value};

const VNOP: u32 = 0x7E00_0000;
/// Marks a [`Step`] among an instruction's words.
const MARK: u32 = 0x5455_5851;

/// The host structures one program can trace (`crate::emit::sites::RTAS_VIEWS`).
const VIEWS: usize = crate::emit::sites::RTAS_VIEWS as usize;

/// [`At::view`] of a structure the program picks from the view heap by an index it computes.
pub(crate) const HEAP_VIEW: u32 = u32::MAX;

/// An input of a trace.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Src {
    Const(u32),
    Reg(Reg),
}

/// Where a query is: its DXIL ray query object, and the bit of a register that says the lane
/// traced it.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct At {
    pub slot: u32,
    /// The flags the object is made with: those every walk that shares it has.
    pub flags: u32,
    pub traced: u8,
    pub bit: u32,
    /// Which of the program's structure views it traces.
    pub view: u32,
}

/// What a register gets from a candidate or a committed hit.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Gives {
    Const(u32),
    /// The candidate's t, and 1.0 or -1.0 by its face (the node test's determinant).
    T,
    Sign,
    /// 0xFE for a front face, 0xFF for a back face.
    Face,
    /// 1 for a front face, else 0.
    Front,
    U,
    V,
    /// Of the committed hit; without one, the register given (the ray's t max), 0, or 0xFF.
    HitT(u8),
    HitConst(u32),
    HitU,
    HitV,
    HitFace,
}

/// How a load names what it reads of a hit.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Attr {
    InstanceId,
    InstanceContribution,
    InstanceIndex,
    GeometryIndexShl8,
    PrimitiveIndex,
    ObjectToWorld(u32),
    Vertex(u32),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum Step {
    /// At the program's start: these registers 0 in every lane.
    Init { regs: Vec<u8> },
    /// Says of the `v_readfirstlane_b32` at these offsets that they give the lane's own value:
    /// in a walk's body, what the console's wave shares because it looks at one triangle.
    Own { offsets: Vec<u32> },
    Trace {
        at: At,
        /// The scalar load that gives the structure's view, and which of the program's
        /// views it is.
        view: usize,
        flags: u32,
        /// Flags in a register, and the bits of them that count.
        dynamic: Option<(Src, u32)>,
        mask: Src,
        shift: u32,
        /// t max, origin, direction, t min.
        ray: [Src; 8],
        /// Runs to its end here: there is no body.
        run: bool,
    },
    Proceed { at: At, flag: u8 },
    Candidate { at: At, gives: Vec<(u8, Gives)> },
    Commit { at: At, decision: u8, abort: bool },
    Committed { at: At, gives: Vec<(u8, Gives)> },
    Load {
        candidate: bool,
        attr: Attr,
        dst: u8,
        dwords: u8,
        /// The register that names the query among `of`, by the value beside each.
        select: Option<u8>,
        of: Vec<(u32, At)>,
    },
}

/// Words out and in.
#[derive(Default)]
struct Words(Vec<u32>);

impl Words {
    fn u(&mut self, v: u32) {
        self.0.push(v);
    }
    fn src(&mut self, s: Src) {
        let (tag, v) = match s {
            Src::Const(k) => (0, k),
            Src::Reg(Reg::S(c)) => (1, u32::from(c)),
            Src::Reg(Reg::V(c)) => (2, u32::from(c)),
            Src::Reg(Reg::Scc) => (3, 0),
        };
        self.u(tag);
        self.u(v);
    }
    fn at(&mut self, a: At) {
        for v in [a.slot, a.flags, u32::from(a.traced), a.bit, a.view] {
            self.u(v);
        }
    }
    fn gives(&mut self, list: &[(u8, Gives)]) {
        self.u(list.len() as u32);
        for &(r, g) in list {
            let (tag, v) = match g {
                Gives::Const(k) => (0, k),
                Gives::T => (1, 0),
                Gives::Sign => (2, 0),
                Gives::Face => (3, 0),
                Gives::Front => (4, 0),
                Gives::U => (5, 0),
                Gives::V => (6, 0),
                Gives::HitT(r) => (7, u32::from(r)),
                Gives::HitConst(k) => (8, k),
                Gives::HitU => (9, 0),
                Gives::HitV => (10, 0),
                Gives::HitFace => (11, 0),
            };
            self.u(u32::from(r));
            self.u(tag);
            self.u(v);
        }
    }
}

struct Read<'a>(std::slice::Iter<'a, u32>);

impl Read<'_> {
    fn u(&mut self) -> Option<u32> {
        self.0.next().copied()
    }
    fn src(&mut self) -> Option<Src> {
        let (tag, v) = (self.u()?, self.u()?);
        Some(match tag {
            0 => Src::Const(v),
            1 => Src::Reg(Reg::S(v as u8)),
            2 => Src::Reg(Reg::V(v as u8)),
            _ => Src::Reg(Reg::Scc),
        })
    }
    fn at(&mut self) -> Option<At> {
        Some(At { slot: self.u()?, flags: self.u()?, traced: self.u()? as u8, bit: self.u()?, view: self.u()? })
    }
    fn gives(&mut self) -> Option<Vec<(u8, Gives)>> {
        let n = self.u()?;
        (0..n)
            .map(|_| {
                let (r, tag, v) = (self.u()? as u8, self.u()?, self.u()?);
                Some((
                    r,
                    match tag {
                        0 => Gives::Const(v),
                        1 => Gives::T,
                        2 => Gives::Sign,
                        3 => Gives::Face,
                        4 => Gives::Front,
                        5 => Gives::U,
                        6 => Gives::V,
                        7 => Gives::HitT(v as u8),
                        8 => Gives::HitConst(v),
                        9 => Gives::HitU,
                        10 => Gives::HitV,
                        _ => Gives::HitFace,
                    },
                ))
            })
            .collect()
    }
}

impl Step {
    fn words(&self) -> Vec<u32> {
        let mut w = Words(vec![VNOP, MARK]);
        match self {
            Step::Init { regs } => {
                w.u(0);
                w.u(regs.len() as u32);
                regs.iter().for_each(|&r| w.u(u32::from(r)));
            }
            Step::Own { offsets } => {
                w.u(7);
                w.u(offsets.len() as u32);
                offsets.iter().for_each(|&o| w.u(o));
            }
            Step::Trace { at, view, flags, dynamic, mask, shift, ray, run } => {
                w.u(1);
                w.at(*at);
                for v in [*view as u32, *flags, u32::from(*run), u32::from(dynamic.is_some())] {
                    w.u(v);
                }
                if let Some((s, bits)) = dynamic {
                    w.src(*s);
                    w.u(*bits);
                }
                w.src(*mask);
                w.u(*shift);
                ray.iter().for_each(|&s| w.src(s));
            }
            Step::Proceed { at, flag } => {
                w.u(2);
                w.at(*at);
                w.u(u32::from(*flag));
            }
            Step::Candidate { at, gives } => {
                w.u(3);
                w.at(*at);
                w.gives(gives);
            }
            Step::Commit { at, decision, abort } => {
                w.u(4);
                w.at(*at);
                w.u(u32::from(*decision));
                w.u(u32::from(*abort));
            }
            Step::Committed { at, gives } => {
                w.u(5);
                w.at(*at);
                w.gives(gives);
            }
            Step::Load { candidate, attr, dst, dwords, select, of } => {
                w.u(6);
                let (tag, v) = match *attr {
                    Attr::InstanceId => (0, 0),
                    Attr::InstanceContribution => (1, 0),
                    Attr::InstanceIndex => (2, 0),
                    Attr::GeometryIndexShl8 => (3, 0),
                    Attr::PrimitiveIndex => (4, 0),
                    Attr::ObjectToWorld(r) => (5, r),
                    Attr::Vertex(k) => (6, k),
                };
                let select = select.map_or(u32::MAX, u32::from);
                for v in [u32::from(*candidate), tag, v, u32::from(*dst), u32::from(*dwords), select, of.len() as u32] {
                    w.u(v);
                }
                for &(name, at) in of {
                    w.u(name);
                    w.at(at);
                }
            }
        }
        w.0
    }

    /// The step `inst` is, if it is one.
    pub(crate) fn of(inst: &Instruction) -> Option<Step> {
        if inst.words.len() < 3 || inst.words[0] != VNOP || inst.words[1] != MARK {
            return None;
        }
        let mut r = Read(inst.words[2..].iter());
        Some(match r.u()? {
            0 => {
                let n = r.u()?;
                Step::Init { regs: (0..n).map(|_| r.u().map(|v| v as u8)).collect::<Option<_>>()? }
            }
            1 => {
                let at = r.at()?;
                let (view, flags, run, dynamic) = (r.u()? as usize, r.u()?, r.u()? != 0, r.u()? != 0);
                let dynamic = if dynamic { Some((r.src()?, r.u()?)) } else { None };
                let (mask, shift) = (r.src()?, r.u()?);
                let mut ray = [Src::Const(0); 8];
                for s in &mut ray {
                    *s = r.src()?;
                }
                Step::Trace { at, view, flags, dynamic, mask, shift, ray, run }
            }
            2 => Step::Proceed { at: r.at()?, flag: r.u()? as u8 },
            3 => Step::Candidate { at: r.at()?, gives: r.gives()? },
            4 => Step::Commit { at: r.at()?, decision: r.u()? as u8, abort: r.u()? != 0 },
            5 => Step::Committed { at: r.at()?, gives: r.gives()? },
            6 => {
                let candidate = r.u()? != 0;
                let (tag, v) = (r.u()?, r.u()?);
                let attr = match tag {
                    0 => Attr::InstanceId,
                    1 => Attr::InstanceContribution,
                    2 => Attr::InstanceIndex,
                    3 => Attr::GeometryIndexShl8,
                    4 => Attr::PrimitiveIndex,
                    5 => Attr::ObjectToWorld(v),
                    _ => Attr::Vertex(v),
                };
                let (dst, dwords, select, n) = (r.u()? as u8, r.u()? as u8, r.u()?, r.u()?);
                let select = (select != u32::MAX).then_some(select as u8);
                let of = (0..n).map(|_| Some((r.u()?, r.at()?))).collect::<Option<_>>()?;
                Step::Load { candidate, attr, dst, dwords, select, of }
            }
            7 => {
                let n = r.u()?;
                Step::Own { offsets: (0..n).map(|_| r.u()).collect::<Option<_>>()? }
            }
            _ => return None,
        })
    }

    /// The registers written.
    pub(crate) fn writes(&self) -> Vec<Reg> {
        let v = |list: &[(u8, Gives)]| dedup(list.iter().map(|g| Reg::V(g.0)).collect());
        match self {
            Step::Init { regs } => regs.iter().map(|&r| Reg::V(r)).collect(),
            Step::Trace { at, .. } => vec![Reg::V(at.traced)],
            Step::Proceed { flag, .. } => vec![Reg::V(*flag)],
            Step::Candidate { gives, .. } | Step::Committed { gives, .. } => v(gives),
            Step::Commit { .. } | Step::Own { .. } => Vec::new(),
            Step::Load { dst, dwords, .. } => (0..*dwords).map(|k| Reg::V(dst.saturating_add(k))).collect(),
        }
    }

    /// The registers read as operands, without the old value of one it only writes.
    pub(crate) fn operand_reads(&self, lanes: u8) -> Vec<Reg> {
        let mut out: Vec<Reg> = Vec::new();
        let mut src = |s: &Src| {
            if let Src::Reg(r) = s {
                out.push(*r);
            }
        };
        match self {
            Step::Init { .. } | Step::Own { .. } => return Vec::new(),
            Step::Trace { at, dynamic, mask, ray, .. } => {
                ray.iter().chain([mask]).chain(dynamic.iter().map(|d| &d.0)).for_each(&mut src);
                out.push(Reg::V(at.traced));
            }
            Step::Proceed { at, .. } => out.push(Reg::V(at.traced)),
            Step::Commit { decision, .. } => out.push(Reg::V(*decision)),
            Step::Candidate { at, gives } | Step::Committed { at, gives } => {
                out.push(Reg::V(at.traced));
                for (r, g) in gives {
                    match g {
                        Gives::HitT(t) => out.push(Reg::V(*t)),
                        // (kept where there is no hit)
                        Gives::HitU | Gives::HitV | Gives::HitFace => out.push(Reg::V(*r)),
                        _ => {}
                    }
                }
            }
            Step::Load { select, of, .. } => {
                out.extend(select.map(Reg::V));
                out.extend(of.iter().map(|o| Reg::V(o.1.traced)));
            }
        }
        out.extend((0..lanes).map(|i| Reg::S(EXEC + i)));
        dedup(out)
    }

    fn inst(&self, offset: usize, wave64: bool) -> Inst {
        let machine = Instruction { offset, encoding: Encoding::Vop1, opcode: 0, words: self.words() };
        let fields = machine.fields(wave64);
        let writes = self.writes();
        let mut reads = self.operand_reads(1 + u8::from(wave64));
        if !matches!(self, Step::Init { .. } | Step::Own { .. }) {
            // (a VGPR written keeps its value in the other lanes)
            reads.extend(writes.iter().copied());
        }
        let unset = |regs: Vec<Reg>| regs.into_iter().map(|r| (r, NONE)).collect();
        Inst { machine, fields, reads: unset(dedup(reads)), writes: unset(writes) }
    }
}

fn dedup(mut regs: Vec<Reg>) -> Vec<Reg> {
    let mut seen = Vec::with_capacity(regs.len());
    regs.retain(|r| !seen.contains(r) && {
        seen.push(*r);
        true
    });
    regs
}

type Why = String;

/// The program's instructions as this module writes them.
struct Asm {
    offset: usize,
    wave64: bool,
    vgprs: u16,
}

impl Asm {
    fn real(&self, words: Vec<u32>, encoding: Encoding, opcode: u16, name: &str) -> Result<Inst, Why> {
        let machine = Instruction { offset: self.offset, encoding, opcode, words };
        let inst = crate::ir::inst_of(machine, self.wave64, self.vgprs).map_err(|e| e.to_string())?.ok_or("an instruction the IR drops")?;
        if inst.name() != name {
            return Err(format!("{name} decodes as {}", inst.name()));
        }
        Ok(inst)
    }

    fn vmov(&self, dst: u8, src: Reg) -> Result<Inst, Why> {
        let src = match src {
            Reg::V(v) => 256 + u32::from(v),
            Reg::S(s) if s < 128 => u32::from(s),
            _ => return Err("a move from SCC".into()),
        };
        self.real(vec![0x7E00_0200 | u32::from(dst) << 17 | src], Encoding::Vop1, 1, "v_mov_b32")
    }

    /// `s_mov` of a lane mask or of one dword.
    fn smov(&self, dst: u8, src: u32, wide: bool) -> Result<Inst, Why> {
        let (op, name) = if wide { (4, "s_mov_b64") } else { (3, "s_mov_b32") };
        self.real(vec![0xBE80_0000 | u32::from(dst) << 16 | op << 8 | src], Encoding::Sop1, op as u16, name)
    }

    fn mask(&self, dst: u8, src: u8) -> Result<Inst, Why> {
        self.smov(dst, u32::from(src), self.wave64)
    }

    fn and_exec(&self, mask: u8) -> Result<Inst, Why> {
        let (op, name) = if self.wave64 { (15, "s_and_b64") } else { (14, "s_and_b32") };
        let exec = u32::from(EXEC);
        self.real(vec![0x8000_0000 | op << 23 | exec << 16 | u32::from(mask) << 8 | exec], Encoding::Sop2, op as u16, name)
    }

    /// `dst` = 1 where the lane's bit of `mask` is set, else 0; the other way round if `invert`.
    fn bit(&self, dst: u8, mask: u8, invert: bool) -> Result<Inst, Why> {
        let (off, on) = if invert { (129, 128) } else { (128, 129) };
        let words = vec![0xD400_0000 | 0x101 << 16 | u32::from(dst), off | on << 9 | u32::from(mask) << 18];
        self.real(words, Encoding::Vop3, 0x101, "v_cndmask_b32")
    }

    /// The lanes where `src` is not 0, as a mask in `dst`.
    fn lanes(&self, dst: u8, src: u8) -> Result<Inst, Why> {
        let words = vec![0xD400_0000 | 0xC5 << 16 | u32::from(dst), 128 | (256 + u32::from(src)) << 9];
        self.real(words, Encoding::Vop3, 0xC5, "v_cmp_ne_u32")
    }
}

/// Registers the program does not name.
struct Spare {
    vgpr: u16,
    sgprs: Vec<u8>,
    pairs: Vec<u8>,
}

impl Spare {
    fn of(p: &Program) -> Self {
        let mut used = [false; 256];
        let mut top = p.vgprs;
        let mut see = |r: Reg| match r {
            Reg::S(s) => used[usize::from(s)] = true,
            Reg::V(v) => top = top.max(u16::from(v) + 1),
            Reg::Scc => {}
        };
        p.inputs.iter().for_each(|i| see(i.0));
        for inst in p.blocks.iter().flat_map(|b| &b.insts) {
            inst.reads.iter().chain(&inst.writes).for_each(|r| see(r.0));
        }
        let free = |s: u8| !used[usize::from(s)];
        let pairs: Vec<u8> = (0..104).step_by(2).filter(|&s| free(s) && free(s + 1)).collect();
        Spare { vgpr: top, sgprs: (0..106).filter(|&s| free(s)).collect(), pairs }
    }

    fn v(&mut self) -> Result<u8, Why> {
        let r = u8::try_from(self.vgpr).map_err(|_| "no spare VGPR")?;
        self.vgpr += 1;
        Ok(r)
    }

    fn s(&mut self) -> Result<u8, Why> {
        let r = self.sgprs.pop().ok_or("no spare SGPR")?;
        self.pairs.retain(|&p| p != r & !1);
        Ok(r)
    }

    /// A register for a lane mask.
    fn mask(&mut self, wave64: bool) -> Result<u8, Why> {
        if !wave64 {
            return self.s();
        }
        let r = self.pairs.pop().ok_or("no spare SGPR pair")?;
        self.sgprs.retain(|&s| s & !1 != r);
        Ok(r)
    }
}

/// The value register `r` holds as block `b` starts, or `None` where ways bring different ones.
fn at_start(p: &Program, b: usize, r: Reg, seen: &mut HashMap<usize, ()>) -> Result<Option<Value>, ()> {
    if seen.insert(b, ()).is_some() {
        return Ok(None);
    }
    let mut found = None;
    if p.blocks[b].preds.is_empty() {
        return p.inputs.iter().find(|i| i.0 == r).map(|i| Some(i.1)).ok_or(());
    }
    for &q in &p.blocks[b].preds {
        let v = match p.blocks[q].insts.iter().rev().find_map(|i| i.write(r)) {
            Some(v) => Some(v),
            None => at_start(p, q, r, seen)?,
        };
        match (found, v) {
            (_, None) => {}
            (None, v) => found = v,
            (Some(a), Some(b)) if a == b => {}
            _ => return Err(()),
        }
    }
    Ok(found)
}

/// The offset of the scalar load that gives register `r` at the start of block `b`: through
/// copies, a stay in a VGPR's lane, and the shift that makes an address a structure's.
fn view_load(p: &Program, b: usize, r: Reg, walk: &[usize]) -> Result<usize, Why> {
    // (what comes into the walk, not what goes round in it)
    let mut seen: HashMap<usize, ()> = walk.iter().filter(|&&w| w != b).map(|&w| (w, ())).collect();
    let mut v = at_start(p, b, r, &mut seen).ok().flatten().ok_or("the structure's view is not one load's")?;
    for _ in 0..16 {
        let Some(inst) = p.blocks.iter().flat_map(|b| &b.insts).find(|i| i.writes.iter().any(|w| w.1 == v)) else {
            let phi = p.blocks.iter().flat_map(|b| &b.phis).find(|ph| ph.value == v).ok_or("the structure's view is not loaded")?;
            let args: BTreeSet<Value> = phi.args.iter().copied().filter(|&a| a != v).collect();
            if args.len() != 1 {
                return Err("the structure's view is one of several".into());
            }
            v = *args.first().ok_or("the structure's view is not loaded")?;
            continue;
        };
        let place = inst.writes.iter().position(|w| w.1 == v).unwrap_or(0);
        if inst.name().starts_with("s_load") || inst.name().starts_with("s_buffer_load") {
            // (the host is told where the load starts, so the view must start there)
            return if place == 0 { Ok(inst.machine.offset) } else { Err("the structure's view is within a load".into()) };
        }
        let from: Vec<Value> = crate::ir::operand_reads(p, inst)
            .into_iter()
            .filter(|r| !matches!(r, Reg::Scc | Reg::S(EXEC..=127)))
            .filter_map(|r| inst.read(r))
            .collect();
        // (a lane picked by a register: the value is one scalar's, the same in every lane, or
        // the search ends at what is not)
        let from = match (inst.name(), &from[..]) {
            ("v_readlane_b32", [first, ..]) => vec![*first],
            _ => from,
        };
        v = match (inst.name(), &from[..]) {
            ("s_mov_b32" | "v_mov_b32" | "v_readlane_b32" | "v_readfirstlane_b32", [one]) => *one,
            ("s_mov_b64", [lo, hi]) => [*lo, *hi][place.min(1)],
            ("s_lshr_b64", [lo, _]) if place == 0 => *lo,
            (name, _) => return Err(format!("the structure's view comes from {name} at {:#x}: {}", inst.machine.offset, inst.machine.text(p.wave64))),
        };
    }
    Err("the structure's view is moved too often".into())
}

/// How many ray query objects the walks share, and which each uses: two share one unless a walk
/// runs while the other's hit still has loads to come.
fn slots(plan: &Plan, cfg: &super::Cfg) -> Vec<u32> {
    let n = cfg.blocks.len();
    // The graph with each walk its header going to its exit.
    let mut next: Vec<Vec<usize>> = (0..n).map(|b| cfg.successors(b)).collect();
    let mut owner = HashMap::new();
    for q in &plan.query_list {
        next[q.header] = vec![q.exit];
        q.loop_blocks.iter().for_each(|&b| {
            owner.insert(b, q.header);
        });
    }
    let mut preds = vec![Vec::new(); n];
    for (b, to) in next.iter().enumerate() {
        to.iter().filter(|&&t| t < n).for_each(|&t| preds[t].push(b));
    }
    let flood = |from: Vec<usize>, edges: &[Vec<usize>]| {
        let mut seen = vec![false; n];
        let mut work = from;
        while let Some(b) = work.pop() {
            if !std::mem::replace(&mut seen[b], true) {
                work.extend(edges[b].iter().copied().filter(|&t| t < n));
            }
        }
        seen
    };
    let mut uses = vec![Vec::new(); plan.query_list.len()];
    for (&(b, _), load) in &plan.attr_loads {
        let at = owner.get(&b).copied().unwrap_or(b);
        let of = match load.source {
            AttrSource::Single(q) => vec![q],
            AttrSource::Merged(m) => plan.merged_queries[m].queries.clone(),
        };
        for q in of {
            if at != plan.query_list[q].header {
                uses[q].push(at);
            }
        }
    }
    let live: Vec<Vec<bool>> = plan
        .query_list
        .iter()
        .zip(uses)
        .map(|(q, u)| {
            let (from, to) = (flood(vec![q.header], &next), flood(u, &preds));
            from.iter().zip(&to).map(|(&f, &t)| f && t).collect()
        })
        .collect();
    let header = |q: usize| plan.query_list[q].header;
    let mut slot: Vec<u32> = Vec::new();
    for i in 0..live.len() {
        let clash = |j: usize| live[i][header(j)] || live[j][header(i)];
        let s = (0..).find(|&s| (0..i).all(|j| slot[j] != s || !clash(j))).unwrap_or(i as u32);
        slot.push(s);
    }
    slot
}

/// What a query's `i`th place in the plan is named by in the registers the walk leaves.
fn name_of(q: usize) -> u32 {
    (q as u32 + 1) << 3
}

fn src(s: InputSrc) -> Src {
    match s {
        InputSrc::Const(k) => Src::Const(k),
        InputSrc::Reg(r) => Src::Reg(reg(r)),
    }
}

fn reg(r: super::Reg) -> Reg {
    match r {
        super::Reg::S(s) => Reg::S(s),
        super::Reg::V(v) => Reg::V(v),
        super::Reg::Scc => Reg::Scc,
    }
}

fn vector(r: super::Reg, what: &str) -> Result<u8, Why> {
    match r {
        super::Reg::V(v) => Ok(v),
        r => Err(format!("{what} is not in a VGPR ({r:?})")),
    }
}

/// The flags a walk traces with, and which bits of its register of flags count.
fn flags(q: &Query) -> (u32, u32) {
    let mut fixed = q.const_ray_flags | ray_flag::SKIP_AABBS;
    // The console walks the nearest box first, so the first hit it takes is as a rule the
    // nearest; the host may give any. Who reads how far it is needs the nearest.
    let nearest = q.live_outs.iter().any(|o| o.1 == LiveOutKind::CommittedRayT);
    if nearest {
        fixed &= !ray_flag::ACCEPT_FIRST_HIT_AND_END_SEARCH;
    }
    let mut bits = 0xF7;
    for (set, other) in [
        (ray_flag::FORCE_OPAQUE, ray_flag::FORCE_NON_OPAQUE),
        (ray_flag::CULL_BACK_FACING_TRIANGLES, ray_flag::CULL_FRONT_FACING_TRIANGLES),
        (ray_flag::CULL_OPAQUE, ray_flag::CULL_NON_OPAQUE),
    ] {
        if fixed & set != 0 {
            bits &= !other;
        }
        if fixed & other != 0 {
            bits &= !set;
        }
    }
    if nearest {
        bits &= !ray_flag::ACCEPT_FIRST_HIT_AND_END_SEARCH;
    }
    (fixed, bits)
}

/// The program with every walk a host ray query, or why not. `Ok(None)`: it has no walk.
pub(crate) fn lifted(native: &crate::NativeProgram, p: &Program) -> Result<Option<(Program, usize)>, Why> {
    let node_test = |p: &Program| p.blocks.iter().flat_map(|b| &b.insts).any(|i| is_bvh(i.machine.name()));
    if !node_test(p) {
        return Ok(None);
    }
    let cfg = super::Cfg::build(&native.patched_code(), p.wave64).map_err(|e| e.to_string())?;
    let plan = super::analyze(&cfg, p.wave64);
    if plan.query_list.is_empty() {
        return Err("no walk recognised".into());
    }
    if let Some((_, at, what)) = plan.unrewritten_hit_loads.first() {
        return Err(format!("{} loads of a hit not understood, the first at {at:#x}: {what}", plan.unrewritten_hit_loads.len()));
    }
    let known = Known::of(native, p)?;
    let mut why = None;
    let q = crate::ir::rebuilt(p, |blocks| {
        edit(&plan, &cfg, p, &known, blocks).map_err(|e| {
            why = Some(e);
            "a walk"
        })
    });
    let q = q.map_err(|e| why.unwrap_or_else(|| e.to_string()))?;
    if node_test(&q) {
        return Err("a walk is left".into());
    }
    Ok(Some((q, plan.query_list.len())))
}

/// What resource tracking says of the program as the console has it.
struct Known {
    /// The first-lane reads of the loops over the lanes' own descriptors, by offset: each is
    /// the lane's own value ([`crate::resource::Waterfall`]).
    own: BTreeSet<usize>,
    /// Where each scalar load reads, by its offset: root parameter and byte.
    loads: HashMap<usize, (usize, u32)>,
}

impl Known {
    fn of(native: &crate::NativeProgram, p: &Program) -> Result<Self, Why> {
        let st = crate::structure::structure(p).map_err(|e| e.to_string())?;
        let res = crate::resource::track(p, &native.layout, native.stage, Some(&st)).map_err(|e| e.to_string())?;
        let reads: BTreeSet<Value> = res.waterfall.reads.iter().copied().collect();
        let own = p
            .blocks
            .iter()
            .flat_map(|b| &b.insts)
            .filter(|i| i.name() == "v_readfirstlane_b32" && i.writes.iter().any(|w| reads.contains(&w.1)))
            .map(|i| i.machine.offset)
            .collect();
        let loads = res
            .scalar
            .iter()
            .filter(|(_, a)| a.dynamic.is_none())
            .map(|((b, i), a)| (p.blocks[*b].insts[*i].machine.offset, (a.param, a.offset)))
            .collect();
        Ok(Known { own, loads })
    }
}

fn edit(plan: &Plan, cfg: &super::Cfg, p: &Program, known: &Known, blocks: &mut Vec<Block>) -> Result<(), Why> {
    let w64 = p.wave64;
    let mut spare = Spare::of(p);
    // The IR's block of each of the detector's.
    let block = |b: usize| -> Result<usize, Why> {
        let at = cfg.blocks[b].offset;
        let mut of = p.blocks.iter().enumerate().filter(|(_, x)| x.offset == at).map(|(i, _)| i);
        match (of.next(), of.next()) {
            (Some(i), None) => Ok(i),
            (None, _) => Err(format!("no block at {at:#x}")),
            _ => Err(format!("the block at {at:#x} has copies")),
        }
    };
    let slot = slots(plan, cfg);
    let made: Vec<u32> = (0..plan.query_list.len())
        .map(|i| (0..slot.len()).filter(|&j| slot[j] == slot[i]).fold(u32::MAX, |f, j| f & flags(&plan.query_list[j]).0))
        .collect();
    let mut zeroed = Vec::new();
    for _ in 0..plan.query_list.len().div_ceil(32) {
        zeroed.push(spare.v()?);
    }
    // (the load that names each, and where that reads: two loads of one view are one)
    let mut views: Vec<(usize, Option<(usize, u32)>)> = Vec::new();
    let mut view_of: Vec<(usize, u32)> = Vec::new();
    for q in &plan.query_list {
        let InputSrc::Reg(base) = q.tlas.base_lo else { return Err("a walk of a structure at a constant address".into()) };
        let within = q.loop_blocks.iter().map(|&b| block(b)).collect::<Result<Vec<_>, _>>()?;
        let view = view_load(p, block(q.header)?, reg(base), &within)?;
        let place = known.loads.get(&view).copied();
        let k = views.iter().position(|&(v, at)| v == view || (at.is_some() && at == place)).unwrap_or_else(|| {
            views.push((view, place));
            views.len() - 1
        });
        // (one picked from the view heap takes none of the bound ones)
        view_of.push((view, k as u32));
    }
    // The bound views count from 0; the heap's come after them all.
    let bound: Vec<usize> = (0..views.len()).filter(|&k| views[k].1.is_some()).collect();
    if bound.len() > VIEWS {
        return Err("more structures in a program than the layer binds".into());
    }
    for v in &mut view_of {
        v.1 = bound.iter().position(|&k| k == v.1 as usize).map_or(HEAP_VIEW, |k| k as u32);
    }
    let at = |q: usize| At { slot: slot[q], flags: made[q], traced: zeroed[q / 32], bit: q as u32 % 32, view: view_of[q].1 };

    // Loads of a hit, and what only the walks used.
    let mut loads: Vec<_> = plan.attr_loads.iter().collect();
    loads.sort_by_key(|l| *l.0);
    let mut select = HashMap::new();
    for (m, merged) in plan.merged_queries.iter().enumerate() {
        select.insert(m, (spare.v()?, merged.inst_reg));
    }
    let mut new: HashMap<usize, Inst> = HashMap::new();
    for (&(_, offset), load) in loads {
        let inst = p.blocks.iter().flat_map(|b| &b.insts).find(|i| i.machine.offset == offset);
        // (one in a block nothing reaches any more)
        let Some(inst) = inst else { continue };
        let crate::gfx10::Fields::Flat { dst: Some(crate::gfx10::Operand::Vector { reg: dst, dwords }), .. } = inst.fields else {
            return Err(format!("the load of a hit at {offset:#x} is {}", inst.name()));
        };
        let attr = match load.kind {
            AttrKind::ConstU32(k) => {
                let one = Asm { offset, wave64: w64, vgprs: p.vgprs };
                let words = vec![0x7E00_0200 | u32::from(dst) << 17 | 255, k];
                new.insert(offset, one.real(words, Encoding::Vop1, 1, "v_mov_b32")?);
                continue;
            }
            AttrKind::InstanceId => Attr::InstanceId,
            AttrKind::InstanceContribution => Attr::InstanceContribution,
            AttrKind::InstanceIndex => Attr::InstanceIndex,
            AttrKind::GeometryIndexShl8 => Attr::GeometryIndexShl8,
            AttrKind::PrimitiveIndex => Attr::PrimitiveIndex,
            AttrKind::ObjToWorldRow(r) => Attr::ObjectToWorld(u32::from(r.min(2))),
            AttrKind::TriVertex(v) => Attr::Vertex(u32::from(v.min(2))),
        };
        let (select, of) = match load.source {
            AttrSource::Single(q) => (None, vec![(name_of(q), at(q))]),
            AttrSource::Merged(m) => {
                (Some(select[&m].0), plan.merged_queries[m].queries.iter().map(|&q| (name_of(q), at(q))).collect())
            }
        };
        let step = Step::Load { candidate: load.candidate, attr, dst, dwords, select, of };
        new.insert(offset, step.inst(offset, w64));
    }
    for (&(_, offset), &value) in &plan.dead_sites {
        if new.contains_key(&offset) {
            continue;
        }
        let Some(inst) = p.blocks.iter().flat_map(|b| &b.insts).find(|i| i.machine.offset == offset) else { continue };
        let stub = super::make_stub_inst(&inst.machine, value, w64);
        if let Some(stub) = crate::ir::inst_of(stub, w64, p.vgprs).map_err(|e| e.to_string())? {
            new.insert(offset, stub);
        } else {
            // (dropped: keeps its place, writes nothing)
            new.insert(offset, Step::Init { regs: Vec::new() }.inst(offset, w64));
        }
    }
    for b in blocks.iter_mut() {
        for i in &mut b.insts {
            if let Some(n) = new.get(&i.machine.offset) {
                *i = n.clone();
            }
        }
    }
    for (&b, merged) in &plan.merged_by_block {
        let b = block(b)?;
        let asm = Asm { offset: blocks[b].offset, wave64: w64, vgprs: p.vgprs };
        for &m in merged {
            let (to, from) = select[&m];
            blocks[b].insts.insert(0, asm.vmov(to, Reg::V(from))?);
        }
    }

    let keep = Keep { flag: spare.v()?, commit: spare.v()?, tmax: spare.v()?, front: spare.v()?, exec: spare.mask(w64)?, lanes: spare.mask(w64)?, more: spare.mask(w64)? };
    // (walks do not nest: what one keeps the next may write over)
    let (vgpr, sgprs, pairs) = (spare.vgpr, spare.sgprs.clone(), spare.pairs.clone());
    let mut top = vgpr;
    let mut own = BTreeSet::new();
    for (i, q) in plan.query_list.iter().enumerate() {
        let mut spare = Spare { vgpr, sgprs: sgprs.clone(), pairs: pairs.clone() };
        let view = view_of[i].0;
        walk(q, i, at(i), view, cfg, p, known, &mut own, blocks, &block, &keep, &mut spare)
            .map_err(|w| format!("the walk at {:#x}: {w}", cfg.blocks[q.header].offset))?;
        top = top.max(spare.vgpr);
    }
    if top > 256 {
        return Err("no spare VGPR".into());
    }
    let start = blocks[0].offset;
    blocks[0].insts.insert(0, Step::Init { regs: zeroed }.inst(start, w64));
    if !own.is_empty() {
        blocks[0].insts.insert(0, Step::Own { offsets: own.into_iter().collect() }.inst(start, w64));
    }
    crate::emit::sites::drop_unreachable(blocks);
    Ok(())
}

/// Registers every walk of a program uses for itself.
struct Keep {
    flag: u8,
    commit: u8,
    tmax: u8,
    front: u8,
    exec: u8,
    lanes: u8,
    more: u8,
}

#[allow(clippy::too_many_arguments)]
fn walk(
    q: &Query,
    i: usize,
    at: At,
    view: usize,
    cfg: &super::Cfg,
    p: &Program,
    known: &Known,
    own: &mut BTreeSet<u32>,
    blocks: &mut Vec<Block>,
    block: &dyn Fn(usize) -> Result<usize, Why>,
    keep: &Keep,
    spare: &mut Spare,
) -> Result<(), Why> {
    let w64 = p.wave64;
    let (e, x) = (block(q.header)?, block(q.exit)?);
    let asm = Asm { offset: blocks[e].offset, wave64: w64, vgprs: p.vgprs };
    let step = |s: Step| s.inst(asm.offset, w64);
    let name = name_of(i);

    // E
    let mut head = vec![asm.mask(keep.exec, EXEC)?];
    if let Some(m) = q.active_mask_sgpr {
        head.push(asm.and_exec(m)?);
    }
    head.push(asm.mask(keep.lanes, EXEC)?);
    let tmax = src(q.tmax_src);
    head.push(match tmax {
        Src::Reg(r) => asm.vmov(keep.tmax, r)?,
        Src::Const(k) => asm.real(vec![0x7E00_0200 | u32::from(keep.tmax) << 17 | 255, k], Encoding::Vop1, 1, "v_mov_b32")?,
    });
    // (register, where it is kept)
    let mut back: Vec<(Reg, Reg)> = Vec::new();
    let mut into: Vec<(Reg, Reg)> = Vec::new();
    if let Some(cb) = &q.callback {
        let wanted = cb.saved_invariants.iter().map(|&r| (r, r, true)).chain(cb.forwarded_regs.iter().map(|&(d, s)| (d, s, false)));
        for (dst, from, invariant) in wanted {
            let (dst, from) = (reg(dst), reg(from));
            let kept = match from {
                Reg::V(_) => {
                    let v = spare.v()?;
                    head.push(asm.vmov(v, from)?);
                    Reg::V(v)
                }
                Reg::S(s) => {
                    let v = spare.s()?;
                    head.push(asm.smov(v, u32::from(s), false)?);
                    Reg::S(v)
                }
                Reg::Scc => return Err("the body needs SCC".into()),
            };
            if invariant { &mut back } else { &mut into }.push((dst, kept));
        }
    }
    let mut sums = Vec::new();
    for acc in &q.accumulators {
        let v = spare.v()?;
        head.push(asm.vmov(v, reg(acc.header_reg))?);
        sums.push(v);
    }
    let get = |list: &[(Reg, Reg)], out: &mut Vec<Inst>| -> Result<(), Why> {
        for &(to, from) in list {
            out.push(match (to, from) {
                (Reg::V(t), from) => asm.vmov(t, from)?,
                (Reg::S(t), Reg::S(f)) => asm.smov(t, u32::from(f), false)?,
                _ => return Err("the body wants a VGPR in an SGPR".into()),
            });
        }
        Ok(())
    };
    let (fixed, bits) = flags(q);
    let (mask, shift) = match q.instance_mask {
        InstanceMask::Const(m) => (Src::Const(u32::from(m)), 0),
        InstanceMask::Reg(r) => (Src::Reg(reg(r)), 0),
        InstanceMask::RegShr24(r) => (Src::Reg(reg(r)), 24),
    };
    let tmin = match q.tmin {
        TMin::Zero => Src::Const(0),
        TMin::Reg(r) => Src::Reg(reg(r)),
    };
    let (o, d) = (q.origin_srcs.map(src), q.dir_srcs.map(src));
    // (before anything above writes a register of the ray: nothing does, they are spare)
    head.push(step(Step::Trace {
        at,
        view,
        flags: fixed,
        dynamic: q.dyn_ray_flags.map(|r| (Src::Reg(reg(r)), bits)),
        mask,
        shift,
        ray: [tmax, o[0], o[1], o[2], d[0], d[1], d[2], tmin],
        run: q.callback.is_none(),
    }));

    // X'
    let mut tail = Vec::new();
    if q.callback.is_some() {
        // (the last test leaves none)
        tail.push(asm.mask(EXEC, keep.lanes)?);
    }
    get(&back, &mut tail)?;
    let mut gives = Vec::new();
    let mut moves = Vec::new();
    for &(r, kind) in &q.live_outs {
        let r = reg(r);
        match (kind, r) {
            (LiveOutKind::IterOverflowZero, Reg::S(s)) => tail.push(asm.smov(s, 128, false)?),
            (LiveOutKind::Accumulator(k), Reg::V(v)) => moves.push((v, sums[k])),
            (_, Reg::V(v)) => gives.push((
                v,
                match kind {
                    LiveOutKind::CommittedRayT => Gives::HitT(keep.tmax),
                    LiveOutKind::CommittedHitSentinel => Gives::HitConst(name),
                    LiveOutKind::CommittedBaryU => Gives::HitU,
                    LiveOutKind::CommittedBaryV => Gives::HitV,
                    LiveOutKind::CommittedFrontFace => Gives::HitFace,
                    _ => Gives::Const(0),
                },
            )),
            _ => return Err(format!("it leaves {kind:?} in {r:?}")),
        }
    }
    for (acc, &kept) in q.accumulators.iter().zip(&sums) {
        for &r in &acc.out_regs {
            moves.push((vector(r, "what it adds up")?, kept));
        }
        // (as the walk leaves its own register, if nothing else goes there)
        let own = vector(acc.header_reg, "what it adds up")?;
        if q.callback.is_some() && !gives.iter().any(|g| g.0 == own) && !moves.iter().any(|m| m.0 == own) {
            moves.push((own, kept));
        }
    }
    if !gives.is_empty() {
        tail.push(step(Step::Committed { at, gives }));
    }
    for (to, from) in moves.into_iter().collect::<BTreeSet<_>>() {
        tail.push(asm.vmov(to, Reg::V(from))?);
    }
    tail.push(asm.mask(EXEC, keep.exec)?);

    let Some(cb) = &q.callback else {
        head.extend(tail);
        blocks[e].insts = head;
        blocks[e].exit = Exit::Jump(x);
        return Ok(());
    };

    // C
    let mut first = Vec::new();
    // (what the walk itself left in SGPRs, addresses of its nodes, is gone: 0, and no older
    // value of the register, which may be a lane mask)
    let body: BTreeSet<usize> = match &cb.body {
        CallbackBody::Inline { insts, .. } => insts.iter().map(|i| i.offset).collect(),
        CallbackBody::Blocks { sub_cfg } => {
            sub_cfg.orig_block_ids.iter().filter(|b| q.loop_blocks.contains(b)).flat_map(|&b| cfg.blocks[b].insts.iter().map(|i| i.offset)).collect()
        }
    };
    let mut stale: BTreeSet<u8> = BTreeSet::new();
    for &b in &q.loop_blocks {
        for i in p.blocks[block(b)?].insts.iter().filter(|i| !body.contains(&i.machine.offset)) {
            stale.extend(i.writes.iter().filter_map(|w| match w.0 {
                Reg::S(s) if s < VCC => Some(s),
                _ => None,
            }));
        }
    }
    for s in stale {
        first.push(asm.smov(s, 128, false)?);
    }
    get(&back, &mut first)?;
    get(&into, &mut first)?;
    for (acc, &kept) in q.accumulators.iter().zip(&sums) {
        for &r in std::iter::once(&acc.header_reg).chain(&acc.in_loop_regs) {
            first.push(asm.vmov(vector(r, "what it adds up")?, Reg::V(kept))?);
        }
    }
    let always = matches!(cb.commit_decision, CommitDecision::Always);
    let mut gives = vec![(keep.commit, Gives::Const(u32::from(always)))];
    let mut scalars = Vec::new();
    for &r in cb.cand_tri_regs.iter().chain(&cb.cand_inst_regs) {
        if let super::Reg::S(s) = r {
            // (the wave's one pointer: only names the query to the loads made of it)
            scalars.push(asm.real(vec![0xBE80_0000 | u32::from(s) << 16 | 3 << 8 | 255, name], Encoding::Sop1, 3, "s_mov_b32")?);
        }
    }
    let mut give = |r: super::Reg, g: Gives| vector(r, "what the body reads of its triangle").map_err(|e| format!("{e}: {g:?}")).map(|v| gives.push((v, g)));
    give(cb.cand_t_reg, Gives::T)?;
    give(cb.cand_inv_d_reg, Gives::Sign)?;
    for (r, g) in [(cb.cand_u_reg, Gives::U), (cb.cand_v_reg, Gives::V), (cb.cand_ff_reg, Gives::Face)] {
        r.map_or(Ok(()), |r| give(r, g))?;
    }
    for &r in cb.cand_tri_regs.iter().chain(&cb.cand_inst_regs).filter(|r| !matches!(r, super::Reg::S(_))) {
        give(r, Gives::Const(name))?;
    }
    for &r in &cb.cand_flag_regs {
        if let super::Reg::S(s) = r {
            scalars.push(asm.real(vec![0xBE80_0000 | u32::from(s) << 16 | 3 << 8 | 255, cb.cand_flag_init], Encoding::Sop1, 3, "s_mov_b32")?);
        } else {
            give(r, Gives::Const(cb.cand_flag_init))?;
        }
    }
    give(cb.committed_t_old_reg, Gives::HitT(keep.tmax))?;
    let old = [Gives::HitConst(name), Gives::HitConst(name), Gives::HitU, Gives::HitV, Gives::HitFace];
    for (r, g) in cb.committed_old_regs.iter().zip(old) {
        r.map_or(Ok(()), |r| give(r, g))?;
    }
    if cb.prebound_sgpr_masks.iter().any(|m| matches!(m.1, PreboundLane::CandFrontFace)) {
        gives.push((keep.front, Gives::Front));
    }
    // (the last to write a register has it, as the detector lists them)
    let mut last: Vec<(u8, Gives)> = Vec::new();
    for g in gives {
        last.retain(|l| l.0 != g.0);
        last.push(g);
    }
    first.extend(scalars);
    first.push(step(Step::Candidate { at, gives: last }));
    for &(m, lane) in &cb.prebound_sgpr_masks {
        match lane {
            PreboundLane::Const(true) => first.push(asm.mask(m, EXEC)?),
            PreboundLane::Const(false) => first.push(asm.smov(m, 128, w64)?),
            PreboundLane::CandFrontFace => first.push(asm.lanes(m, keep.front)?),
        }
    }

    // The body, with the decision taken where the walk took it.
    let decide = |insts: &mut Vec<Inst>| -> Result<bool, Why> {
        let CommitDecision::Mask { mask_reg, at_offset, invert } = cb.commit_decision else { return Ok(true) };
        let Some(i) = insts.iter().position(|i| i.machine.offset == at_offset) else { return Ok(false) };
        insts.insert(i, asm.bit(keep.commit, mask_reg, invert)?);
        Ok(true)
    };
    let n = blocks.len();
    let (step_at, cand, join, out) = (n, n + 1, n + 2, n + 3);
    let mut decided = false;
    let added;
    let enter = match &cb.body {
        CallbackBody::Inline { orig_block, insts } => {
            let b = block(*orig_block)?;
            let within: BTreeSet<usize> = insts.iter().map(|i| i.offset).collect();
            let mut list: Vec<Inst> = blocks[b].insts.iter().filter(|i| within.contains(&i.machine.offset)).cloned().collect();
            decided |= decide(&mut list)?;
            if !decided && let CommitDecision::Mask { mask_reg, invert, .. } = cb.commit_decision {
                // (decided after the body's last instruction)
                list.push(asm.bit(keep.commit, mask_reg, invert)?);
                decided = true;
            }
            check(&list, false, known, own)?;
            added = Some(Block { offset: cfg.blocks[*orig_block].offset, preds: Vec::new(), phis: Vec::new(), insts: list, exit: Exit::Jump(join) });
            n + 4
        }
        CallbackBody::Blocks { sub_cfg } => {
            added = None;
            let of: Vec<usize> = sub_cfg.orig_block_ids[..].iter().map(|&b| block(b)).collect::<Result<_, _>>()?;
            // (a last block the detector adds for ways that leave the body holds nothing)
            let mine: Vec<usize> = of.iter().zip(&sub_cfg.orig_block_ids).filter(|(_, b)| q.loop_blocks.contains(b)).map(|(&b, _)| b).collect();
            let body: Vec<usize> = mine
                .iter()
                .copied()
                .enumerate()
                .filter(|&(i, _)| i + 1 < of.len() || !sub_cfg.cfg.blocks[i].insts.is_empty() || of.len() == 1)
                .map(|(_, b)| b)
                .collect();
            let go = |t: usize| if body.contains(&t) { t } else { join };
            for &b in &body {
                decided |= decide(&mut blocks[b].insts)?;
                let retries = blocks[b].exit.successors().contains(&b);
                check(&blocks[b].insts, retries, known, own)?;
                blocks[b].exit = match blocks[b].exit {
                    Exit::Jump(t) => Exit::Jump(go(t)),
                    Exit::Branch { taken, not_taken } => Exit::Branch { taken: go(taken), not_taken: go(not_taken) },
                    _ => return Err("the body ends the program".into()),
                };
            }
            *of.first().ok_or("an empty body")?
        }
    };
    if !decided {
        return Err("the body does not hold its decision".into());
    }

    let made = |insts: Vec<Inst>, exit: Exit| Block { offset: asm.offset, preds: Vec::new(), phis: Vec::new(), insts, exit };
    // (EXEC alone says who goes on: VCC stays the program's)
    let test = asm.lanes(keep.more, keep.flag)?;
    let branch = asm.real(vec![0xBF80_0000 | 8 << 16], Encoding::Sopp, 8, "s_cbranch_execz")?;
    let mut after = vec![asm.mask(EXEC, keep.lanes)?, step(Step::Commit { at, decision: keep.commit, abort: cb.abort_on_commit })];
    for (acc, &kept) in q.accumulators.iter().zip(&sums) {
        after.push(asm.vmov(kept, reg(acc.next_reg))?);
    }
    blocks[e].insts = head;
    blocks[e].exit = Exit::Jump(step_at);
    blocks.push(made(vec![step(Step::Proceed { at, flag: keep.flag }), test, asm.and_exec(keep.more)?, branch], Exit::Branch { taken: out, not_taken: cand }));
    blocks.push(made(first, Exit::Jump(enter)));
    blocks.push(made(after, Exit::Jump(step_at)));
    blocks.push(made(tail, Exit::Jump(x)));
    blocks.extend(added);
    Ok(())
}

/// Lanes of the console's wave share the triangle a body looks at; the host's do not. A
/// first-lane read there is of what the triangle gives every lane alike, so it becomes the
/// lane's own (added to `own`), unless the loop it heads picks the lanes that hold it: such a
/// loop gives each lane its own as it is. What else would mix lanes is refused.
fn check(insts: &[Inst], retries: bool, known: &Known, own: &mut BTreeSet<u32>) -> Result<(), Why> {
    let sources = |i: &Inst| -> Vec<Value> { i.reads.iter().filter(|r| matches!(r.0, Reg::V(_))).map(|r| r.1).collect() };
    for (n, i) in insts.iter().enumerate() {
        if i.name() == "v_readfirstlane_b32" {
            let picks = retries
                && insts[n + 1..].iter().any(|c| {
                    c.name() == "v_cmpx_eq_u32" && i.writes.iter().all(|w| c.reads.iter().any(|r| r.1 == w.1)) && sources(i).iter().all(|v| sources(c).contains(v))
                });
            if !picks && !known.own.contains(&i.machine.offset) {
                own.insert(i.machine.offset as u32);
            }
        } else if crate::emit::sites::across_lanes(i) {
            return Err(format!("its body reads other lanes: {} at {:#x}", i.name(), i.machine.offset));
        }
        if matches!(i.fields, crate::gfx10::Fields::Ds { .. }) {
            return Err(format!("its body uses group memory at {:#x}", i.machine.offset));
        }
    }
    Ok(())
}

/// The scalar values of `p` that are each lane's own by a [`Step::Own`], and which of them are
/// first-lane reads themselves.
pub(crate) fn own_scalars(p: &Program) -> (BTreeSet<Value>, Vec<Value>) {
    let insts = || p.blocks.iter().flat_map(|b| &b.insts);
    let offsets: BTreeSet<usize> = insts()
        .filter_map(|i| match Step::of(&i.machine) {
            Some(Step::Own { offsets }) => Some(offsets),
            _ => None,
        })
        .flatten()
        .map(|o| o as usize)
        .collect();
    if offsets.is_empty() {
        return Default::default();
    }
    let reads: Vec<Value> = insts()
        .filter(|i| i.name() == "v_readfirstlane_b32" && offsets.contains(&i.machine.offset))
        .flat_map(|i| i.writes.iter().map(|w| w.1))
        .collect();
    let mut own: BTreeSet<Value> = reads.iter().copied().collect();
    let scalar = |r: Reg| matches!(r, Reg::Scc) || matches!(r, Reg::S(c) if c != EXEC && c != EXEC + 1);
    loop {
        let before = own.len();
        for b in &p.blocks {
            for phi in &b.phis {
                if scalar(phi.reg) && phi.args.iter().any(|a| own.contains(a)) {
                    own.insert(phi.value);
                }
            }
            for i in &b.insts {
                if i.reads.iter().any(|r| scalar(r.0) && own.contains(&r.1)) {
                    own.extend(i.writes.iter().filter(|w| scalar(w.0)).map(|w| w.1));
                }
            }
        }
        if own.len() == before {
            return (own, reads);
        }
    }
}

/// What the steps of `p` ask of the host's root signature: the structure views bound, and those
/// whose triangles' positions are read.
pub(crate) fn asks(p: &Program) -> (u32, u32) {
    let (mut views, mut vertices) = (BTreeSet::new(), BTreeSet::new());
    for i in p.blocks.iter().flat_map(|b| &b.insts) {
        match Step::of(&i.machine) {
            Some(Step::Trace { at, .. }) if at.view != HEAP_VIEW => {
                views.insert(at.view);
            }
            Some(Step::Load { attr: Attr::Vertex(_), of, .. }) => vertices.extend(of.iter().map(|o| o.1.view)),
            _ => {}
        }
    }
    (views.len() as u32, vertices.len() as u32)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every step survives its own words, and the reads and writes it is given are its own.
    #[test]
    fn a_step_reads_back_from_its_words() {
        let at = At { slot: 1, flags: 512, traced: 81, bit: 7, view: HEAP_VIEW };
        let r = |v| Src::Reg(Reg::V(v));
        let steps = [
            Step::Init { regs: vec![3, 200] },
            Step::Own { offsets: vec![0x40, 0x12340] },
            Step::Trace {
                at,
                view: 0x1234,
                flags: 16,
                dynamic: Some((Src::Reg(Reg::S(7)), 0x30)),
                mask: Src::Const(0xFF),
                shift: 24,
                ray: [r(1), r(2), r(3), r(4), r(5), r(6), r(7), Src::Const(0)],
                run: true,
            },
            Step::Trace { at, view: 8, flags: 0, dynamic: None, mask: r(9), shift: 0, ray: [Src::Const(1); 8], run: false },
            Step::Proceed { at, flag: 90 },
            Step::Candidate {
                at,
                gives: vec![(1, Gives::T), (2, Gives::Sign), (3, Gives::Face), (4, Gives::Front), (5, Gives::U), (6, Gives::V), (7, Gives::Const(9)), (8, Gives::HitT(92))],
            },
            Step::Commit { at, decision: 91, abort: true },
            Step::Committed { at, gives: vec![(1, Gives::HitU), (2, Gives::HitV), (3, Gives::HitFace), (4, Gives::HitConst(8)), (5, Gives::HitT(92))] },
            Step::Load { candidate: false, attr: Attr::Vertex(2), dst: 40, dwords: 3, select: Some(77), of: vec![(8, at), (16, At { slot: 0, ..at })] },
            Step::Load { candidate: true, attr: Attr::ObjectToWorld(1), dst: 40, dwords: 4, select: None, of: vec![(8, at)] },
        ];
        for wave64 in [false, true] {
            for s in &steps {
                assert_eq!(Step::of(&s.inst(0x100, wave64).machine).as_ref(), Some(s));
            }
        }
    }

    /// An instruction of the console's own is no step.
    #[test]
    fn a_real_instruction_is_no_step() {
        let asm = Asm { offset: 0, wave64: false, vgprs: 100 };
        for i in [asm.vmov(3, Reg::V(4)).unwrap(), asm.smov(5, 128, false).unwrap(), asm.and_exec(20).unwrap()] {
            assert_eq!(Step::of(&i.machine), None);
        }
        assert_ne!(name_of(0), name_of(1));
    }
}
