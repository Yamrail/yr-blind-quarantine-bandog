//! 2-bit packed 4-state token classification array and fail-closed merge logic.
//!
//! Encoding matches `4state.bin` (4 tokens per byte, little-endian bit order):
//! - `Pass = 0` (`0b00`)
//! - `Observe = 1` (`0b01`)
//! - `Unknown = 2` (`0b10`)
//! - `Fail = 3` (`0b11`)

#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State4 {
    Pass = 0,
    Observe = 1,
    Unknown = 2,
    Fail = 3,
}

impl State4 {
    #[inline(always)]
    pub const fn from_u8(v: u8) -> Self {
        match v & 0b11 {
            0 => Self::Pass,
            1 => Self::Observe,
            2 => Self::Unknown,
            _ => Self::Fail,
        }
    }

    #[inline(always)]
    pub const fn rank(self) -> u8 {
        self as u8
    }
}

/// Required byte length for `vocab_size` tokens at 2 bits per token.
#[inline(always)]
pub const fn packed_2bit_len(vocab_size: usize) -> usize {
    vocab_size.div_ceil(4)
}

/// Write a 2-bit `State4` into `buf` at `token_id` without disturbing adjacent slots.
/// Out-of-bounds writes are ignored safely (no panic).
#[inline]
pub fn set_state_2bit(buf: &mut [u8], token_id: usize, state: State4) {
    let byte_idx = token_id / 4;
    if byte_idx >= buf.len() {
        return;
    }
    let shift = (token_id % 4) * 2;
    let clear_mask = !(0b11u8 << shift);
    buf[byte_idx] = (buf[byte_idx] & clear_mask) | ((state as u8) << shift);
}

/// Read a 2-bit `State4` from `buf` at `token_id`.
/// Out-of-bounds reads fail closed as `State4::Unknown`.
#[inline]
pub fn get_state_2bit(buf: &[u8], token_id: usize) -> State4 {
    let byte_idx = token_id / 4;
    if byte_idx >= buf.len() {
        return State4::Unknown;
    }
    let shift = (token_id % 4) * 2;
    State4::from_u8((buf[byte_idx] >> shift) & 0b11)
}

/// Resolve a token's 4-state classification under the P008 non-participating default rule:
/// - If `explicit_rules` is empty, return `default_state`.
/// - If `explicit_rules` is non-empty, return the maximum-precedence state among
///   `explicit_rules` ONLY (`Fail > Unknown > Observe > Pass`). `default_state`
///   never participates in the maximum when explicit rules are present.
#[inline]
pub fn merge_token_state(default_state: State4, explicit_rules: &[State4]) -> State4 {
    let mut iter = explicit_rules.iter().copied();
    let Some(mut best) = iter.next() else {
        return default_state;
    };
    for st in iter {
        if st.rank() > best.rank() {
            best = st;
        }
    }
    best
}
