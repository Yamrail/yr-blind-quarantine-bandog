//! 128k f32 logit-mask application kernels using shared-index 64-bit bitmasks.
//!
//! All three kernels (`apply_logit_mask_word_skip_branchless`,
//! `apply_logit_mask_if`, and `apply_logit_mask_branchless`) are bit-exact:
//! - Allowed tokens (`bit == 1`) preserve exact IEEE-754 bits (including NaN and `-0.0`).
//! - Forbidden tokens (`bit == 0`) are mapped to `f32::NEG_INFINITY`.
//! - Tail tokens (`logits.len() % 64 != 0`) and short `node_mask_words` fail closed.

const NEG_INF_BITS: u32 = f32::NEG_INFINITY.to_bits();

/// Convert a node bitmask byte slice (little-endian) into `u64` words.
/// Trailing partial bytes (if any) are zero-padded (fail-closed).
pub fn mask_bytes_to_u64_words(mask_bytes: &[u8]) -> Vec<u64> {
    let word_count = mask_bytes.len().div_ceil(8);
    let mut words = Vec::with_capacity(word_count);
    for chunk in mask_bytes.chunks(8) {
        let mut buf = [0u8; 8];
        buf[..chunk.len()].copy_from_slice(chunk);
        words.push(u64::from_le_bytes(buf));
    }
    words
}

/// Recommended production kernel (P010):
/// 64-bit word-level fast skip (`word == u64::MAX`) combined with branchless
/// bitwise masking for partial or forbidden words.
#[inline(never)]
pub fn apply_logit_mask_word_skip_branchless(logits: &mut [f32], node_mask_words: &[u64]) {
    for (w_idx, chunk) in logits.chunks_mut(64).enumerate() {
        let word = node_mask_words.get(w_idx).copied().unwrap_or(0);
        if word == u64::MAX {
            continue;
        }
        let mut m = word;
        for slot in chunk.iter_mut() {
            let bit = (m & 1) as u32;
            let keep = 0u32.wrapping_sub(bit);
            let orig = slot.to_bits();
            let masked = (orig & keep) | (NEG_INF_BITS & !keep);
            *slot = f32::from_bits(masked);
            m >>= 1;
        }
    }
}

/// Pure branchless kernel (unconditional read-modify-write across all logits).
#[inline(never)]
pub fn apply_logit_mask_branchless(logits: &mut [f32], node_mask_words: &[u64]) {
    for (w_idx, chunk) in logits.chunks_mut(64).enumerate() {
        let mut m = node_mask_words.get(w_idx).copied().unwrap_or(0);
        for slot in chunk.iter_mut() {
            let bit = (m & 1) as u32;
            let keep = 0u32.wrapping_sub(bit);
            let orig = slot.to_bits();
            let masked = (orig & keep) | (NEG_INF_BITS & !keep);
            *slot = f32::from_bits(masked);
            m >>= 1;
        }
    }
}

/// Per-token conditional branch kernel (`if (m & 1) == 0`).
#[inline(never)]
pub fn apply_logit_mask_if(logits: &mut [f32], node_mask_words: &[u64]) {
    for (w_idx, chunk) in logits.chunks_mut(64).enumerate() {
        let mut m = node_mask_words.get(w_idx).copied().unwrap_or(0);
        for slot in chunk.iter_mut() {
            if (m & 1) == 0 {
                *slot = f32::NEG_INFINITY;
            }
            m >>= 1;
        }
    }
}
