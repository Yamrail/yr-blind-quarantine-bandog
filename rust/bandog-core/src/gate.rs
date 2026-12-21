//! Deterministic 64-bit shared-index bitmask gate implementations.
//!
//! All four evaluators (`eval_bitmask_and_eq`, `eval_bitmask_sw_only`,
//! `eval_bitmask_runtime_dispatch`, and `eval_current_if`) compute the exact
//! same predicate for every `CompactRecord` and produce bit-identical `out`
//! slices and pass counts across arbitrary input orderings.

/// 16-byte L3-resident record layout (100,000 records = 1.6 MB).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CompactRecord {
    pub(crate) node_idx: u16,
    pub(crate) format_id: u8,
    pub(crate) size_tier: u8,
    pub(crate) corrupt_flag: u8,
    pub(crate) reach_zone: u8,
    pub(crate) req_popcnt: u8,
    pub(crate) _pad: u8,
    pub(crate) req_mask_full: u64,
}

impl CompactRecord {
    /// Construct a `CompactRecord` by packing permission, format, integrity,
    /// and reachability attributes into a single 64-bit shared-index word.
    pub fn new(
        node_idx: u16,
        format_id: u8,
        size_tier: u8,
        corrupt_flag: u8,
        reach_zone: u8,
        req_perms: u64,
    ) -> Self {
        let fmt = format_id.min(4);
        let corrupt = u8::from(corrupt_flag != 0);
        let reach = reach_zone.min(3);
        let req_mask_full = pack_req_mask_full(fmt, corrupt, reach, req_perms);
        let req_popcnt = sw_popcnt_u64(req_mask_full) as u8;
        Self {
            node_idx: node_idx & 0xFF,
            format_id: fmt,
            size_tier,
            corrupt_flag: corrupt,
            reach_zone: reach,
            req_popcnt,
            _pad: 0,
            req_mask_full,
        }
    }

    #[inline(always)]
    pub const fn node_idx(&self) -> u16 { self.node_idx }
    #[inline(always)]
    pub const fn format_id(&self) -> u8 { self.format_id }
    #[inline(always)]
    pub const fn size_tier(&self) -> u8 { self.size_tier }
    #[inline(always)]
    pub const fn corrupt_flag(&self) -> u8 { self.corrupt_flag }
    #[inline(always)]
    pub const fn reach_zone(&self) -> u8 { self.reach_zone }
    #[inline(always)]
    pub const fn req_popcnt(&self) -> u8 { self.req_popcnt }
    #[inline(always)]
    pub const fn req_mask_full(&self) -> u64 { self.req_mask_full }
}

#[inline(always)]
pub fn pack_req_mask_full(format_id: u8, corrupt_flag: u8, reach_zone: u8, req_perms: u64) -> u64 {
    let fmt_bit = 1u64 << (48 + u64::from(format_id.min(4)));
    let corrupt_bit = u64::from(corrupt_flag != 0) << 53;
    let reach_bit = 1u64 << (54 + u64::from(reach_zone.min(3)));
    (req_perms & 0x0000_FFFF_FFFF_FFFF) | fmt_bit | corrupt_bit | reach_bit
}

#[inline(always)]
pub fn sw_popcnt_u64(mut x: u64) -> u32 {
    x = x - ((x >> 1) & 0x5555_5555_5555_5555);
    x = (x & 0x3333_3333_3333_3333) + ((x >> 2) & 0x3333_3333_3333_3333);
    x = (x + (x >> 4)) & 0x0F0F_0F0F_0F0F_0F0F;
    ((x.wrapping_mul(0x0101_0101_0101_0101)) >> 56) as u32
}

/// Deterministic 256-node policy bitmask table generator for benchmarks and tests.
pub fn build_default_policy_masks(seed: u64) -> [u64; 256] {
    let mut masks = [0u64; 256];
    let mut s = seed;
    for slot in &mut masks {
        s = splitmix64(s);
        let mut fmt_mask = (s & 0x1F) as u8;
        fmt_mask |= 1u8 << ((s >> 5) % 5);
        fmt_mask |= 1u8 << (((s >> 8) + 1) % 5);
        fmt_mask |= 1u8 << (((s >> 11) + 2) % 5);
        let allow_q = u64::from((s >> 16).is_multiple_of(10));
        let max_reach = 1 + ((s >> 20) % 3);

        let s2 = splitmix64(s ^ 0xA5A5_5A5A_1234_5678);
        let s3 = splitmix64(s2 ^ 0xF0F0_0F0F_8765_4321);
        let allowed_perms = (s2 | s3 | (s2 >> 1)) & 0x0000_FFFF_FFFF_FFFF;

        let mut packed = allowed_perms;
        packed |= u64::from(fmt_mask) << 48;
        packed |= allow_q << 53;
        for rz in 0..=max_reach {
            packed |= 1u64 << (54 + rz);
        }
        *slot = packed;
    }
    masks
}

/// Generate a deterministic synthetic record batch for local benchmarking.
pub fn generate_synthetic_records(count: usize, seed: u64) -> Vec<CompactRecord> {
    let mut out = Vec::with_capacity(count);
    let mut s = seed;
    for _ in 0..count {
        s = splitmix64(s);
        let node_idx = (s & 0xFF) as u16;
        let format_id = ((s >> 8) % 5) as u8;
        let size_tier = ((s >> 12) % 5) as u8;
        let corrupt_flag = u8::from((s >> 16).is_multiple_of(20));
        let reach_zone = ((s >> 20) & 0x3) as u8;

        let mut cur = splitmix64(s ^ 0xD1B5_4A32_D192_ED03);
        let num_perms = 2 + (cur & 0x3) as usize;
        let mut req_perms = 0u64;
        for _ in 0..num_perms {
            cur = splitmix64(cur);
            req_perms |= 1u64 << (cur % 48);
        }
        out.push(CompactRecord::new(
            node_idx,
            format_id,
            size_tier,
            corrupt_flag,
            reach_zone,
            req_perms,
        ));
    }
    out
}

pub fn shuffle_records(records: &mut [CompactRecord], seed: u64) {
    let mut s = seed;
    let n = records.len();
    for i in (1..n).rev() {
        s = splitmix64(s);
        let j = (s as usize) % (i + 1);
        records.swap(i, j);
    }
}

#[inline(always)]
fn splitmix64(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E37_79B9_7F4A_7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^ (x >> 31)
}

/// Branchless subset check `(allowed & req) == req` with zero data-dependent
/// branches inside the hot loop.
#[inline(never)]
pub fn eval_bitmask_and_eq(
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
        let ok = u8::from((allowed & r.req_mask_full) == r.req_mask_full);
        *slot = ok;
        pass += ok as usize;
    }
    pass
}

/// Branchless shared-index bitmask evaluator using pure software SWAR popcount.
#[inline(never)]
pub fn eval_bitmask_sw_only(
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
        let matched = sw_popcnt_u64(allowed & r.req_mask_full) as u8;
        let ok = u8::from(matched == r.req_popcnt);
        *slot = ok;
        pass += ok as usize;
    }
    pass
}

/// Runtime-dispatched bitmask evaluator: checks `popcnt` once outside the loop
/// and dispatches to the isolated x86_64 hardware trampoline when available.
#[inline(never)]
pub fn eval_bitmask_runtime_dispatch(
    records: &[CompactRecord],
    masks: &[u64; 256],
    out: &mut [u8],
) -> usize {
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    {
        if std::arch::is_x86_feature_detected!("popcnt") {
            return crate::gate_hw_dispatch(records, masks, out);
        }
    }
    eval_bitmask_sw_only(records, masks, out)
}

/// Sequential IF branch-chain reference evaluator for parity verification.
#[inline(never)]
pub fn eval_current_if(
    records: &[CompactRecord],
    masks: &[u64; 256],
    out: &mut [u8],
) -> usize {
    let n = records.len().min(out.len());
    let recs = &records[..n];
    let dst = &mut out[..n];
    let mut pass = 0usize;
    for (r, slot) in recs.iter().zip(dst.iter_mut()) {
        let node_mask = masks[(r.node_idx as usize) & 0xFF];
        let fmt_bit = 1u64 << (48 + u64::from(r.format_id.min(4)));
        if (node_mask & fmt_bit) == 0 {
            *slot = 0;
            continue;
        }
        if r.corrupt_flag != 0 && ((node_mask >> 53) & 1) == 0 {
            *slot = 0;
            continue;
        }
        let reach_bit = 1u64 << (54 + u64::from(r.reach_zone.min(3)));
        if (node_mask & reach_bit) == 0 {
            *slot = 0;
            continue;
        }
        let req = r.req_mask_full & 0x0000_FFFF_FFFF_FFFF;
        let allow = node_mask & 0x0000_FFFF_FFFF_FFFF;
        if (req & 0x0000_0000_0FFF) != (allow & req & 0x0000_0000_0FFF) {
            *slot = 0;
            continue;
        }
        if (req & 0x0000_00FF_F000) != (allow & req & 0x0000_00FF_F000) {
            *slot = 0;
            continue;
        }
        if (req & 0x000F_FF00_0000) != (allow & req & 0x000F_FF00_0000) {
            *slot = 0;
            continue;
        }
        if (req & 0xFFF0_0000_0000) != (allow & req & 0xFFF0_0000_0000) {
            *slot = 0;
            continue;
        }
        *slot = 1;
        pass += 1;
    }
    pass
}
