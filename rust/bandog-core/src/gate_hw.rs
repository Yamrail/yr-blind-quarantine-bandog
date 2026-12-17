//! Isolated hardware POPCNT trampoline for x86 / x86_64 targets.
//!
//! # Safety Audit
//! This module is the sole location in `bandog-core` that uses `unsafe`, strictly
//! to invoke a `#[target_feature(enable = "popcnt")]` function after a single
//! outer `std::arch::is_x86_feature_detected!("popcnt")` guard.
//! No raw pointer arithmetic, FFI, or unchecked memory access is performed.

use crate::gate::CompactRecord;

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
#[inline(never)]
#[target_feature(enable = "popcnt")]
unsafe fn eval_bitmask_popcnt_hw(
    records: &[CompactRecord],
    masks: &[u64; 256],
    out: &mut [u8],
) -> usize {
    let n = records.len().min(out.len());
    let recs = &records[..n];
    let dst = &mut out[..n];
    let mut pass = 0usize;
    for (r, slot) in recs.iter().zip(dst.iter_mut()) {
        let allowed = masks[(r.node_idx as usize) & 0xFF];
        let matched = (allowed & r.req_mask_full).count_ones() as u8;
        let ok = u8::from(matched == r.req_popcnt);
        *slot = ok;
        pass += ok as usize;
    }
    pass
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
pub(crate) fn gate_hw_dispatch(
    records: &[CompactRecord],
    masks: &[u64; 256],
    out: &mut [u8],
) -> usize {
    // SAFETY: Caller verified `is_x86_feature_detected!("popcnt")` immediately prior.
    unsafe { eval_bitmask_popcnt_hw(records, masks, out) }
}
