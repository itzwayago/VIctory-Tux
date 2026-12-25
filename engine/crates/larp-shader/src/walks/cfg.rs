// From PengVIn 0.3.2 (d3d6687), crates/pengvin-shader, GPL-3.0-or-later; adapted to this
// crate's decoder. See the module's documentation.
use super::blocks;
pub(crate) use super::blocks::{Cond, Terminator};
use crate::ShaderError;
use crate::gfx10::{self, Instruction};

#[derive(Debug, Clone)]
pub(crate) struct BasicBlock {
    pub offset: usize,
    pub insts: Vec<Instruction>,
    pub term: Terminator,
}

#[derive(Debug, Clone)]
pub(crate) struct Cfg {
    pub blocks: Vec<BasicBlock>,
}

impl Cfg {
    pub(crate) fn build(code: &[u8], wave64: bool) -> Result<Self, ShaderError> {
        let list = gfx10::decode(code)?;
        if list.is_empty() {
            return Ok(Self { blocks: vec![BasicBlock { offset: 0, insts: Vec::new(), term: Terminator::End }] });
        }
        let layout = blocks::split(&list, code.len(), wave64)?;
        let mut out = Vec::with_capacity(layout.len());
        let mut decoded = list.into_iter();
        for block in layout {
            let mut insts: Vec<Instruction> = decoded.by_ref().take(block.range.len()).collect();
            let offset = insts.first().map_or(0, |i| i.offset);
            insts.truncate(block.body_len);
            out.push(BasicBlock { offset, insts, term: block.term });
        }
        Ok(Self { blocks: out })
    }

    pub(crate) fn successors(&self, b: usize) -> Vec<usize> {
        let term = &self.blocks[b].term;
        let mut next: Vec<_> = term.outgoing(&[]).collect();
        if let Terminator::Call { ret_block, .. } = *term
            && ret_block < self.blocks.len()
        {
            next.push(ret_block);
        }
        next
    }
}
