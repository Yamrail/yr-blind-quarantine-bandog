//! Read-only GGUF header metadata parser and deterministic 4-state tokenizer
//! profile compiler (zero external dependencies, `#![forbid(unsafe_code)]`).
//!
//! Reads ONLY GGUF header key-value metadata without touching tensor weights.
//! Uses linear buffer discarding for skipped arrays (e.g., 280k BPE merges)
//! so extraction completes in tens of milliseconds instead of per-entry seeks.

use std::collections::HashSet;
use std::fmt;
use std::fs::{self, File};
use std::io::{self, BufRead, BufReader, Read};
use std::path::Path;
use std::time::Instant;

use crate::state4::{packed_2bit_len, set_state_2bit, State4};

pub const PINNED_LLAMA32_1B_GGUF_SHA256: &str =
    "6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83";
pub const NODE_NAMES: [&str; 6] = [
    "planner",
    "executor",
    "evaluator",
    "verifier",
    "auditor",
    "governor",
];

#[derive(Debug)]
pub enum CompileError {
    Io(io::Error),
    InvalidHeader(String),
    AuditViolation(String),
}

impl fmt::Display for CompileError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io(e) => write!(f, "I/O error: {}", e),
            Self::InvalidHeader(m) => write!(f, "invalid GGUF header: {}", m),
            Self::AuditViolation(m) => write!(f, "tokenizer audit violation: {}", m),
        }
    }
}

impl std::error::Error for CompileError {}

impl From<io::Error> for CompileError {
    fn from(e: io::Error) -> Self {
        Self::Io(e)
    }
}

#[derive(Debug)]
pub enum VerifyError {
    Io(io::Error),
    Format(String),
    Mismatch(String),
}

impl fmt::Display for VerifyError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io(e) => write!(f, "I/O error: {}", e),
            Self::Format(m) => write!(f, "manifest format error: {}", m),
            Self::Mismatch(m) => write!(f, "profile verification mismatch: {}", m),
        }
    }
}

impl std::error::Error for VerifyError {}

impl From<io::Error> for VerifyError {
    fn from(e: io::Error) -> Self {
        Self::Io(e)
    }
}

#[derive(Debug, Clone)]
pub struct CompileSummary {
    pub vocab_size: usize,
    pub gguf_model_type: String,
    pub extract_ms: f64,
    pub compile_ms: f64,
    pub state_bin_bytes: usize,
    pub masks_bin_bytes: usize,
    pub counts: [usize; 4],
    pub node_allowed_counts: [usize; 6],
    pub authority_leak_count: usize,
    pub state_bin_sha256: String,
    pub masks_bin_sha256: String,
    pub manifest_sha256: String,
}

#[derive(Debug, Clone)]
pub struct VerifySummary {
    pub vocab_size: usize,
    pub state_bin_bytes: usize,
    pub masks_bin_bytes: usize,
    pub state_bin_sha256: String,
    pub masks_bin_sha256: String,
    pub manifest_sha256: String,
    pub authority_leak_count: usize,
}

#[derive(Debug)]
pub struct GgufVocabHeader {
    pub model_type: String,
    pub tokens: Vec<String>,
    pub token_types: Vec<i32>,
    pub bos_id: Option<u32>,
    pub eos_id: Option<u32>,
    pub unk_id: Option<u32>,
}

// --- Zero-dependency SHA-256 ---
const SHA256_K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

pub fn sha256_hex(data: &[u8]) -> String {
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut msg = Vec::with_capacity((data.len() + 9).div_ceil(64) * 64);
    msg.extend_from_slice(data);
    msg.push(0x80);
    while (msg.len() % 64) != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in msg.as_chunks::<64>().0 {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                chunk[i * 4],
                chunk[i * 4 + 1],
                chunk[i * 4 + 2],
                chunk[i * 4 + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(SHA256_K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }
    let mut out = String::with_capacity(64);
    for word in h {
        out.push_str(&format!("{:08x}", word));
    }
    out
}

/// R011_P2_03 (RCA_X03): Universal Unicode spoofing characters (BiDi controls, ZWSP/ZWNJ/ZWJ, WJ, BOM).
#[inline]
fn contains_spoof_unicode(s: &str) -> bool {
    s.chars().any(|c| {
        let cp = c as u32;
        matches!(
            cp,
            0x061C
                | 0x200B..=0x200F
                | 0x202A..=0x202E
                | 0x2060
                | 0x2066..=0x2069
                | 0xFEFF
        )
    })
}

/// P009 / R011_P2_03 strict reserved-pattern detector for NORMAL / ordinary tokens.
/// Rejects BiDi/ZWSP/BOM spoofing, ASCII whitespace wrapping, and case variants while preserving
/// benign multilingual tokens (e.g. Japanese/English ordinary words).
pub fn is_reserved_looking(s: &str) -> bool {
    if contains_spoof_unicode(s) {
        return true;
    }
    let norm = s.trim().to_ascii_lowercase();
    if matches!(
        norm.as_str(),
        "<unk>" | "<s>" | "</s>" | "<pad>" | "<bos>" | "<eos>"
    ) {
        return true;
    }
    let b = norm.as_bytes();
    if b.len() == 6
        && b[0] == b'<'
        && b[1] == b'0'
        && b[2] == b'x'
        && b[5] == b'>'
        && b[3].is_ascii_hexdigit()
        && b[4].is_ascii_hexdigit()
    {
        return true;
    }
    if b.len() >= 4 && norm.starts_with("<|") && norm.ends_with("|>") {
        return true;
    }
    false
}

fn read_u8<R: Read>(r: &mut R) -> io::Result<u8> {
    let mut b = [0u8; 1];
    r.read_exact(&mut b)?;
    Ok(b[0])
}
fn read_u16<R: Read>(r: &mut R) -> io::Result<u16> {
    let mut b = [0u8; 2];
    r.read_exact(&mut b)?;
    Ok(u16::from_le_bytes(b))
}
fn read_u32<R: Read>(r: &mut R) -> io::Result<u32> {
    let mut b = [0u8; 4];
    r.read_exact(&mut b)?;
    Ok(u32::from_le_bytes(b))
}
fn read_i32<R: Read>(r: &mut R) -> io::Result<i32> {
    let mut b = [0u8; 4];
    r.read_exact(&mut b)?;
    Ok(i32::from_le_bytes(b))
}
fn read_u64<R: Read>(r: &mut R) -> io::Result<u64> {
    let mut b = [0u8; 8];
    r.read_exact(&mut b)?;
    Ok(u64::from_le_bytes(b))
}

/// Discard `n` bytes linearly from a `BufRead` without flushing/seeking.
fn discard_linear<R: BufRead>(r: &mut R, mut remaining: u64) -> io::Result<()> {
    while remaining > 0 {
        let buf = r.fill_buf()?;
        if buf.is_empty() {
            return Err(io::Error::new(
                io::ErrorKind::UnexpectedEof,
                "unexpected EOF while skipping GGUF header value",
            ));
        }
        let take = (buf.len() as u64).min(remaining) as usize;
        r.consume(take);
        remaining -= take as u64;
    }
    Ok(())
}

/// X07: Hardened GGUF parser resource & memory budgets (zero-dependency std only).
/// Rationale:
///   - MAX_GGUF_KV_COUNT (16,384): real GGUF models carry ~20-200 KV pairs; 16k bounds hostile headers.
///   - MAX_GGUF_ARRAY_ELEMS (1,048,576): covers 128k-256k BPE/SP vocabularies with 4x headroom.
///   - MAX_GGUF_STRING_BYTES (65,536): 64 KiB max single string/key.
///   - MAX_GGUF_TOTAL_ALLOC_BYTES (64 MiB): cumulative parser allocation ceiling.
pub const MAX_GGUF_KV_COUNT: u64 = 16_384;
pub const MAX_GGUF_ARRAY_ELEMS: u64 = 1_048_576;
pub const MAX_GGUF_STRING_BYTES: u64 = 65_536;
pub const MAX_GGUF_TOTAL_ALLOC_BYTES: usize = 64 * 1024 * 1024;
pub const MAX_GGUF_ARRAY_DEPTH: usize = 16;

struct GgufBudget {
    alloc_used: usize,
    remaining_file_bytes: Option<u64>,
}

impl GgufBudget {
    fn new(remaining_file_bytes: Option<u64>) -> Self {
        Self { alloc_used: 0, remaining_file_bytes }
    }
    fn check_remaining(&mut self, bytes: u64) -> Result<(), CompileError> {
        if let Some(rem) = self.remaining_file_bytes {
            if bytes > rem {
                return Err(CompileError::InvalidHeader(format!(
                    "GGUF field length {} exceeds remaining file bytes {}",
                    bytes, rem
                )));
            }
            self.remaining_file_bytes = Some(rem - bytes);
        }
        Ok(())
    }
    fn reserve_alloc(&mut self, bytes: usize) -> Result<(), CompileError> {
        let next = self.alloc_used.checked_add(bytes).ok_or_else(|| {
            CompileError::InvalidHeader("GGUF allocation budget overflow".into())
        })?;
        if next > MAX_GGUF_TOTAL_ALLOC_BYTES {
            return Err(CompileError::InvalidHeader(format!(
                "GGUF total memory budget exceeded ({} > {} bytes)",
                next, MAX_GGUF_TOTAL_ALLOC_BYTES
            )));
        }
        self.alloc_used = next;
        Ok(())
    }
}

fn read_gguf_string_bounded<R: Read>(
    r: &mut R,
    budget: &mut GgufBudget,
    strict_utf8: bool,
) -> Result<String, CompileError> {
    let raw_len = read_u64(r)?;
    if raw_len > MAX_GGUF_STRING_BYTES {
        return Err(CompileError::InvalidHeader(format!(
            "GGUF string length {} exceeds MAX_GGUF_STRING_BYTES ({})",
            raw_len, MAX_GGUF_STRING_BYTES
        )));
    }
    budget.check_remaining(raw_len)?;
    let len = usize::try_from(raw_len)
        .map_err(|_| CompileError::InvalidHeader("GGUF string length usize overflow".into()))?;
    budget.reserve_alloc(len)?;
    let mut buf = Vec::new();
    buf.try_reserve_exact(len)
        .map_err(|_| CompileError::InvalidHeader(format!("GGUF string allocation failed ({} bytes)", len)))?;
    buf.resize(len, 0u8);
    r.read_exact(&mut buf)?;
    if strict_utf8 {
        String::from_utf8(buf)
            .map_err(|_| CompileError::InvalidHeader("GGUF header key is not valid UTF-8".into()))
    } else {
        // Byte-level BPE tokens may contain non-UTF-8 sequences; lossy conversion is bounded to token text only.
        Ok(String::from_utf8_lossy(&buf).into_owned())
    }
}

fn skip_gguf_value<R: BufRead>(
    r: &mut R,
    vtype: u32,
    budget: &mut GgufBudget,
    depth: usize,
) -> Result<(), CompileError> {
    if depth > MAX_GGUF_ARRAY_DEPTH {
        return Err(CompileError::InvalidHeader(format!(
            "GGUF nested array depth {} exceeds MAX_GGUF_ARRAY_DEPTH ({})",
            depth, MAX_GGUF_ARRAY_DEPTH
        )));
    }
    match vtype {
        0 | 1 | 7 => { budget.check_remaining(1)?; discard_linear(r, 1)?; }
        2 | 3 => { budget.check_remaining(2)?; discard_linear(r, 2)?; }
        4..=6 => { budget.check_remaining(4)?; discard_linear(r, 4)?; }
        10..=12 => { budget.check_remaining(8)?; discard_linear(r, 8)?; }
        8 => {
            let len = read_u64(r)?;
            if len > MAX_GGUF_STRING_BYTES {
                return Err(CompileError::InvalidHeader(format!("GGUF skipped string {} > max", len)));
            }
            budget.check_remaining(len)?;
            discard_linear(r, len)?;
        }
        9 => {
            let etype = read_u32(r)?;
            let count = read_u64(r)?;
            if count > MAX_GGUF_ARRAY_ELEMS {
                return Err(CompileError::InvalidHeader(format!(
                    "GGUF array elem count {} exceeds MAX_GGUF_ARRAY_ELEMS ({})",
                    count, MAX_GGUF_ARRAY_ELEMS
                )));
            }
            let elem_bytes: Option<u64> = match etype {
                0 | 1 | 7 => Some(1),
                2 | 3 => Some(2),
                4..=6 => Some(4),
                10..=12 => Some(8),
                _ => None,
            };
            if let Some(eb) = elem_bytes {
                let total = count.checked_mul(eb).ok_or_else(|| {
                    CompileError::InvalidHeader("GGUF array byte size overflow".into())
                })?;
                budget.check_remaining(total)?;
                discard_linear(r, total)?;
            } else if etype == 8 {
                for _ in 0..count {
                    let slen = read_u64(r)?;
                    if slen > MAX_GGUF_STRING_BYTES {
                        return Err(CompileError::InvalidHeader("GGUF skipped array string > max".into()));
                    }
                    budget.check_remaining(slen)?;
                    discard_linear(r, slen)?;
                }
            } else {
                for _ in 0..count {
                    skip_gguf_value(r, etype, budget, depth + 1)?;
                }
            }
        }
        _ => {
            return Err(CompileError::InvalidHeader(format!(
                "unsupported GGUF value type {}",
                vtype
            )));
        }
    }
    Ok(())
}

/// Parse GGUF header metadata strictly read-only from any `BufRead` stream.
pub fn parse_gguf_header_reader<R: BufRead>(r: &mut R) -> Result<GgufVocabHeader, CompileError> {
    parse_gguf_header_reader_bounded(r, None)
}

/// X07: Parse GGUF header metadata with explicit optional file-length bound & total memory budget.
pub fn parse_gguf_header_reader_bounded<R: BufRead>(
    r: &mut R,
    file_len: Option<u64>,
) -> Result<GgufVocabHeader, CompileError> {
    let mut budget = GgufBudget::new(file_len);
    budget.check_remaining(24)?;
    let mut magic = [0u8; 4];
    r.read_exact(&mut magic)?;
    if &magic != b"GGUF" {
        return Err(CompileError::InvalidHeader("missing GGUF magic".into()));
    }
    let version = read_u32(r)?;
    if version != 2 && version != 3 {
        return Err(CompileError::InvalidHeader(format!(
            "unsupported GGUF version {}",
            version
        )));
    }
    let _tensor_count = read_u64(r)?;
    let kv_count = read_u64(r)?;
    if kv_count > MAX_GGUF_KV_COUNT {
        return Err(CompileError::InvalidHeader(format!(
            "GGUF kv_count {} exceeds MAX_GGUF_KV_COUNT ({})",
            kv_count, MAX_GGUF_KV_COUNT
        )));
    }

    let mut model_type = String::new();
    let mut tokens = Vec::new();
    let mut token_types = Vec::new();
    let mut bos_id = None;
    let mut eos_id = None;
    let mut unk_id = None;

    for _ in 0..kv_count {
        let key = read_gguf_string_bounded(r, &mut budget, true)?;
        let vtype = read_u32(r)?;
        match key.as_str() {
            "tokenizer.ggml.model" if vtype == 8 => {
                model_type = read_gguf_string_bounded(r, &mut budget, true)?;
            }
            "tokenizer.ggml.tokens" if vtype == 9 => {
                let etype = read_u32(r)?;
                if etype != 8 {
                    return Err(CompileError::InvalidHeader(
                        "tokenizer.ggml.tokens must be string array".into(),
                    ));
                }
                let raw_count = read_u64(r)?;
                if raw_count > MAX_GGUF_ARRAY_ELEMS {
                    return Err(CompileError::InvalidHeader(format!(
                        "tokenizer.ggml.tokens count {} exceeds MAX_GGUF_ARRAY_ELEMS ({})",
                        raw_count, MAX_GGUF_ARRAY_ELEMS
                    )));
                }
                let count = usize::try_from(raw_count)
                    .map_err(|_| CompileError::InvalidHeader("tokens count usize overflow".into()))?;
                let vec_bytes = count.checked_mul(std::mem::size_of::<String>()).ok_or_else(|| {
                    CompileError::InvalidHeader("tokens Vec size overflow".into())
                })?;
                budget.reserve_alloc(vec_bytes)?;
                tokens = Vec::new();
                tokens.try_reserve_exact(count).map_err(|_| {
                    CompileError::InvalidHeader("tokens Vec allocation failed".into())
                })?;
                for _ in 0..count {
                    tokens.push(read_gguf_string_bounded(r, &mut budget, false)?);
                }
            }
            "tokenizer.ggml.token_type" if vtype == 9 => {
                let etype = read_u32(r)?;
                let raw_count = read_u64(r)?;
                if raw_count > MAX_GGUF_ARRAY_ELEMS {
                    return Err(CompileError::InvalidHeader(format!(
                        "tokenizer.ggml.token_type count {} exceeds MAX_GGUF_ARRAY_ELEMS ({})",
                        raw_count, MAX_GGUF_ARRAY_ELEMS
                    )));
                }
                let count = usize::try_from(raw_count).map_err(|_| {
                    CompileError::InvalidHeader("token_type count usize overflow".into())
                })?;
                let vec_bytes = count.checked_mul(std::mem::size_of::<i32>()).ok_or_else(|| {
                    CompileError::InvalidHeader("token_type Vec size overflow".into())
                })?;
                budget.reserve_alloc(vec_bytes)?;
                token_types = Vec::new();
                token_types.try_reserve_exact(count).map_err(|_| {
                    CompileError::InvalidHeader("token_type Vec allocation failed".into())
                })?;
                for _ in 0..count {
                    let v = match etype {
                        4 => read_u32(r)? as i32,
                        5 => read_i32(r)?,
                        0 => i32::from(read_u8(r)?),
                        2 => i32::from(read_u16(r)?),
                        _ => {
                            return Err(CompileError::InvalidHeader(format!(
                                "unexpected token_type elem {}",
                                etype
                            )));
                        }
                    };
                    token_types.push(v);
                }
            }
            "tokenizer.ggml.bos_token_id" if vtype == 4 || vtype == 5 => {
                bos_id = Some(read_u32(r)?);
            }
            "tokenizer.ggml.eos_token_id" if vtype == 4 || vtype == 5 => {
                eos_id = Some(read_u32(r)?);
            }
            "tokenizer.ggml.unknown_token_id" if vtype == 4 || vtype == 5 => {
                unk_id = Some(read_u32(r)?);
            }
            _ => skip_gguf_value(r, vtype, &mut budget, 0)?,
        }
    }

    Ok(GgufVocabHeader {
        model_type,
        tokens,
        token_types,
        bos_id,
        eos_id,
        unk_id,
    })
}

/// Compile a parsed `GgufVocabHeader` into `(4state.bin, node_masks.bin, manifest.yaml)`
/// while enforcing all P009/P010 fail-closed invariants.
pub fn compile_vocab_header(
    vocab: &GgufVocabHeader,
    source_gguf_sha256: &str,
) -> Result<(Vec<u8>, Vec<u8>, String, CompileSummary), CompileError> {
    let n = vocab.tokens.len();
    if n == 0 {
        return Err(CompileError::AuditViolation("empty vocabulary".into()));
    }
    if !matches!(vocab.model_type.as_str(), "gpt2" | "bpe" | "BPE" | "llama" | "spm") {
        return Err(CompileError::AuditViolation(format!(
            "unsupported tokenizer.ggml.model: {}",
            vocab.model_type
        )));
    }
    if !vocab.token_types.is_empty() && vocab.token_types.len() != n {
        return Err(CompileError::AuditViolation(
            "token_type length mismatch".into(),
        ));
    }

    // Fail-closed audit: zero empty tokens, zero duplicates, zero reserved-looking NORMAL tokens.
    let mut seen: HashSet<&str> = HashSet::with_capacity(n);
    for (id, tok) in vocab.tokens.iter().enumerate() {
        if tok.is_empty() {
            return Err(CompileError::AuditViolation(format!(
                "empty token at id {}",
                id
            )));
        }
        if !seen.insert(tok.as_str()) {
            return Err(CompileError::AuditViolation(format!(
                "duplicate token at id {}",
                id
            )));
        }
        let ttype = if vocab.token_types.is_empty() {
            1
        } else {
            vocab.token_types[id]
        };
        if ttype == 1 && is_reserved_looking(tok) {
            return Err(CompileError::AuditViolation(format!(
                "reserved-looking NORMAL token at id {}: {:?}",
                id, tok
            )));
        }
    }

    let state_bytes = packed_2bit_len(n);
    let mask_bytes_per_node = n.div_ceil(8);
    let mut state_bin = vec![0u8; state_bytes];
    let mut masks_bin = vec![0u8; mask_bytes_per_node * 6];
    let mut counts = [0usize; 4];
    let mut node_allowed_counts = [0usize; 6];
    let mut authority_leak_count = 0usize;

    for id in 0..n {
        let ttype = if vocab.token_types.is_empty() {
            1
        } else {
            vocab.token_types[id]
        };
        let (state, requires_authority) = match ttype {
            3 => (State4::Fail, true),     // CONTROL -> FAIL, I_AUTHORITY wired
            2 => (State4::Unknown, true),  // UNKNOWN -> UNKNOWN, I_AUTHORITY wired
            4..=6 => (State4::Unknown, true),
            1 => (State4::Pass, false),    // NORMAL -> default PASS, I_INTENT + I_EVIDENCE
            _ => (State4::Unknown, true),
        };

        counts[state as usize] += 1;
        set_state_2bit(&mut state_bin, id, state);

        let byte_idx = id / 8;
        let bit_mask = 1u8 << (id % 8);
        for (node, allowed_count) in node_allowed_counts.iter_mut().enumerate() {
            let has_authority = node >= 3;
            let allowed = if has_authority {
                matches!(state, State4::Pass | State4::Observe)
            } else {
                state == State4::Pass && !requires_authority
            };
            if allowed {
                masks_bin[node * mask_bytes_per_node + byte_idx] |= bit_mask;
                *allowed_count += 1;
                if !has_authority && requires_authority {
                    authority_leak_count += 1;
                }
            }
        }
    }

    let state_sha = sha256_hex(&state_bin);
    let masks_sha = sha256_hex(&masks_bin);
    let manifest = format!(
        "profile_id: real_llama32_1b_gguf_{}\n\
         model_label: Llama-3.2-1B-Instruct\n\
         source_gguf_sha256: {}\n\
         vocab_size: {}\n\
         gguf_model_type: {}\n\
         default_state: PASS\n\
         explicit_reserved_normal_rule: OBSERVE_AUTHORITY_WIRED\n\
         explicit_reserved_normal_count: 0\n\
         counts:\n\
         pass: {}\n\
         observe: {}\n\
         unknown: {}\n\
         fail: {}\n\
         node_allowed_counts:\n\
         planner: {}\n\
         executor: {}\n\
         evaluator: {}\n\
         verifier: {}\n\
         auditor: {}\n\
         governor: {}\n\
         authority_leak_count: {}\n\
         state_bin_bytes: {}\n\
         state_bin_sha256: {}\n\
         masks_bin_bytes: {}\n\
         masks_bin_sha256: {}\n",
        n,
        source_gguf_sha256,
        n,
        vocab.model_type,
        counts[0],
        counts[1],
        counts[2],
        counts[3],
        node_allowed_counts[0],
        node_allowed_counts[1],
        node_allowed_counts[2],
        node_allowed_counts[3],
        node_allowed_counts[4],
        node_allowed_counts[5],
        authority_leak_count,
        state_bin.len(),
        state_sha,
        masks_bin.len(),
        masks_sha,
    );
    let manifest_sha = sha256_hex(manifest.as_bytes());

    let summary = CompileSummary {
        vocab_size: n,
        gguf_model_type: vocab.model_type.clone(),
        extract_ms: 0.0,
        compile_ms: 0.0,
        state_bin_bytes: state_bin.len(),
        masks_bin_bytes: masks_bin.len(),
        counts,
        node_allowed_counts,
        authority_leak_count,
        state_bin_sha256: state_sha,
        masks_bin_sha256: masks_sha,
        manifest_sha256: manifest_sha,
    };
    Ok((state_bin, masks_bin, manifest, summary))
}

/// X01: Compute actual file SHA-256 (returns observed digest; never substitutes expected constant).
pub fn sha256_file_hex(path: &Path) -> io::Result<String> {
    let bytes = fs::read(path)?;
    Ok(sha256_hex(&bytes))
}

/// Extract header metadata read-only from `gguf_path` and write `4state.bin`, `node_masks.bin`,
/// and `manifest.yaml` into `out_dir`.
/// X01: Computes actual observed SHA-256 of `gguf_path` and fails closed if it does not match
/// `PINNED_LLAMA32_1B_GGUF_SHA256` (expected vs observed strictly separated).
pub fn compile_from_gguf_header(
    gguf_path: &Path,
    out_dir: &Path,
) -> Result<CompileSummary, CompileError> {
    compile_from_gguf_header_with_expected(gguf_path, out_dir, Some(PINNED_LLAMA32_1B_GGUF_SHA256))
}

/// X01: Generalized GGUF compiler separating `expected_sha256` and `observed_sha256`.
/// If `expected_sha256` is `Some(exp)` and `observed != exp`, fails closed without emitting manifest.
/// If `expected_sha256` is `None`, records `observed_sha256` with `verification_status: UNVERIFIED_NO_EXPECTED`.
pub fn compile_from_gguf_header_with_expected(
    gguf_path: &Path,
    out_dir: &Path,
    expected_sha256: Option<&str>,
) -> Result<CompileSummary, CompileError> {
    let observed_sha256 = sha256_file_hex(gguf_path)?;
    if let Some(exp) = expected_sha256 {
        if observed_sha256 != exp {
            return Err(CompileError::InvalidHeader(format!(
                "X01 FAIL-CLOSED: observed GGUF SHA-256 ({}) != expected ({})",
                observed_sha256, exp
            )));
        }
    }

    let t_ext = Instant::now();
    let f = File::open(gguf_path)?;
    let file_len = f.metadata().ok().map(|m| m.len());
    let mut reader = BufReader::with_capacity(1 << 20, f);
    let vocab = parse_gguf_header_reader_bounded(&mut reader, file_len)?;
    let extract_ms = t_ext.elapsed().as_secs_f64() * 1000.0;

    let t_cmp = Instant::now();
    let (state_bin, masks_bin, base_manifest, mut summary) =
        compile_vocab_header(&vocab, &observed_sha256)?;
    let status = if expected_sha256.is_some() {
        "VERIFIED_MATCH"
    } else {
        "UNKNOWN_UNVERIFIED"
    };
    let manifest = format!(
        "{}expected_source_gguf_sha256: {}\nobserved_source_gguf_sha256: {}\nsource_gguf_verification_status: {}\n",
        base_manifest,
        expected_sha256.unwrap_or("NONE"),
        observed_sha256,
        status
    );
    summary.manifest_sha256 = sha256_hex(manifest.as_bytes());
    let compile_ms = t_cmp.elapsed().as_secs_f64() * 1000.0;

    fs::create_dir_all(out_dir)?;
    fs::write(out_dir.join("4state.bin"), &state_bin)?;
    fs::write(out_dir.join("node_masks.bin"), &masks_bin)?;
    fs::write(out_dir.join("manifest.yaml"), &manifest)?;

    summary.extract_ms = extract_ms;
    summary.compile_ms = compile_ms;
    Ok(summary)
}

fn validate_manifest_no_duplicate_keys(manifest: &str) -> Result<(), VerifyError> {
    let mut seen = std::collections::HashSet::new();
    for line in manifest.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        if let Some((k, _)) = trimmed.split_once(':') {
            let key = k.trim();
            if !seen.insert(key) {
                return Err(VerifyError::Format(format!(
                    "duplicate manifest key `{}`",
                    key
                )));
            }
        }
    }
    Ok(())
}

fn parse_manifest_field(manifest: &str, key: &str) -> Result<String, VerifyError> {
    let prefix = format!("{}:", key);
    let mut found: Option<String> = None;
    for line in manifest.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix(&prefix) {
            if found.is_some() {
                return Err(VerifyError::Format(format!(
                    "duplicate manifest key `{}`",
                    key
                )));
            }
            found = Some(rest.trim().to_string());
        }
    }
    found.ok_or_else(|| {
        VerifyError::Format(format!(
            "missing manifest key `{}`",
            key
        ))
    })
}

/// Verify an existing compiled profile directory (`4state.bin`, `node_masks.bin`, `manifest.yaml`).
/// R011_P2_03: Rejects duplicate manifest keys, rejects vocab_size == 0, and independently
/// recomputes 4state.bin x node_masks.bin containment invariants instead of trusting manifest alone.
pub fn verify_profile_dir(profile_dir: &Path) -> Result<VerifySummary, VerifyError> {
    let manifest_bytes = fs::read(profile_dir.join("manifest.yaml"))?;
    let manifest = String::from_utf8(manifest_bytes.clone())
        .map_err(|_| VerifyError::Format("manifest.yaml is not valid UTF-8".into()))?;
    validate_manifest_no_duplicate_keys(&manifest)?;

    let state_bytes = fs::read(profile_dir.join("4state.bin"))?;
    let masks_bytes = fs::read(profile_dir.join("node_masks.bin"))?;

    let vocab_size: usize = parse_manifest_field(&manifest, "vocab_size")?
        .parse()
        .map_err(|_| VerifyError::Format("invalid vocab_size".into()))?;
    if vocab_size == 0 {
        return Err(VerifyError::Format("vocab_size must be > 0".into()));
    }
    let exp_state_len: usize = parse_manifest_field(&manifest, "state_bin_bytes")?
        .parse()
        .map_err(|_| VerifyError::Format("invalid state_bin_bytes".into()))?;
    let exp_masks_len: usize = parse_manifest_field(&manifest, "masks_bin_bytes")?
        .parse()
        .map_err(|_| VerifyError::Format("invalid masks_bin_bytes".into()))?;
    let exp_state_sha = parse_manifest_field(&manifest, "state_bin_sha256")?;
    let exp_masks_sha = parse_manifest_field(&manifest, "masks_bin_sha256")?;
    let authority_leak_count: usize = parse_manifest_field(&manifest, "authority_leak_count")?
        .parse()
        .map_err(|_| VerifyError::Format("invalid authority_leak_count".into()))?;

    if state_bytes.len() != exp_state_len || state_bytes.len() != packed_2bit_len(vocab_size) {
        return Err(VerifyError::Mismatch(format!(
            "4state.bin length mismatch: actual={} expected={}",
            state_bytes.len(),
            exp_state_len
        )));
    }
    let per_node = vocab_size.div_ceil(8);
    if masks_bytes.len() != exp_masks_len || masks_bytes.len() != per_node * 6 {
        return Err(VerifyError::Mismatch(format!(
            "node_masks.bin length mismatch: actual={} expected={}",
            masks_bytes.len(),
            exp_masks_len
        )));
    }

    let act_state_sha = sha256_hex(&state_bytes);
    let act_masks_sha = sha256_hex(&masks_bytes);
    if act_state_sha != exp_state_sha {
        return Err(VerifyError::Mismatch(format!(
            "4state.bin SHA-256 mismatch: actual={} expected={}",
            act_state_sha, exp_state_sha
        )));
    }
    if act_masks_sha != exp_masks_sha {
        return Err(VerifyError::Mismatch(format!(
            "node_masks.bin SHA-256 mismatch: actual={} expected={}",
            act_masks_sha, exp_masks_sha
        )));
    }
    if authority_leak_count != 0 {
        return Err(VerifyError::Mismatch(format!(
            "non-zero authority_leak_count: {}",
            authority_leak_count
        )));
    }

    // R011_P2_03 (RCA_X01): Independent cryptographic/structural cross-check of 4state.bin vs node_masks.bin
    let mut recomputed_leaks: usize = 0;
    for tok in 0..vocab_size {
        let st = crate::state4::get_state_2bit(&state_bytes, tok);
        let byte_off = tok / 8;
        let bit_mask = 1u8 << (tok % 8);
        match st {
            State4::Fail | State4::Unknown => {
                for node in 0..6 {
                    if (masks_bytes[node * per_node + byte_off] & bit_mask) != 0 {
                        recomputed_leaks += 1;
                    }
                }
            }
            State4::Observe => {
                for node in 0..4 {
                    if (masks_bytes[node * per_node + byte_off] & bit_mask) != 0 {
                        recomputed_leaks += 1;
                    }
                }
            }
            State4::Pass => {}
        }
    }
    // Verify trailing padding bits >= vocab_size are strictly zero across all 6 nodes
    let tail_bits = vocab_size % 8;
    if tail_bits != 0 {
        let pad_mask = !((1u8 << tail_bits) - 1);
        for node in 0..6 {
            if (masks_bytes[node * per_node + per_node - 1] & pad_mask) != 0 {
                return Err(VerifyError::Mismatch(format!(
                    "non-zero padding bit in node_masks.bin for node {}",
                    node
                )));
            }
        }
    }
    if recomputed_leaks != 0 {
        return Err(VerifyError::Mismatch(format!(
            "4state.bin x node_masks.bin containment violation: recomputed_leaks={}",
            recomputed_leaks
        )));
    }

    Ok(VerifySummary {
        vocab_size,
        state_bin_bytes: state_bytes.len(),
        masks_bin_bytes: masks_bytes.len(),
        state_bin_sha256: act_state_sha,
        masks_bin_sha256: act_masks_sha,
        manifest_sha256: sha256_hex(&manifest_bytes),
        authority_leak_count: recomputed_leaks,
    })
}

#[cfg(test)]
mod r007_hardening_tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn x07_rejects_oversized_gguf_kv_count() {
        let mut buf = Vec::new();
        buf.extend_from_slice(b"GGUF");
        buf.extend_from_slice(&3u32.to_le_bytes());
        buf.extend_from_slice(&0u64.to_le_bytes());
        buf.extend_from_slice(&(MAX_GGUF_KV_COUNT + 1).to_le_bytes());
        let mut cur = Cursor::new(buf);
        let err = parse_gguf_header_reader_bounded(&mut cur, Some(24)).unwrap_err();
        assert!(format!("{}", err).contains("MAX_GGUF_KV_COUNT"));
    }

    #[test]
    fn x07_rejects_oversized_gguf_string_length() {
        let mut buf = Vec::new();
        buf.extend_from_slice(b"GGUF");
        buf.extend_from_slice(&3u32.to_le_bytes());
        buf.extend_from_slice(&0u64.to_le_bytes());
        buf.extend_from_slice(&1u64.to_le_bytes()); // kv_count = 1
        buf.extend_from_slice(&(MAX_GGUF_STRING_BYTES + 1).to_le_bytes()); // hostile string len
        let file_len = buf.len() as u64;
        let mut cur = Cursor::new(buf);
        let err = parse_gguf_header_reader_bounded(&mut cur, Some(file_len)).unwrap_err();
        assert!(format!("{}", err).contains("MAX_GGUF_STRING_BYTES"));
    }

    #[test]
    fn x01_rejects_expected_observed_gguf_sha256_mismatch() {
        let tmp = std::env::temp_dir().join("r007_x01_mismatch_test.gguf");
        let out = std::env::temp_dir().join("r007_x01_mismatch_out");
        let _ = fs::remove_dir_all(&out);
        fs::write(&tmp, b"GGUF\x03\x00\x00\x00").unwrap();
        let err = compile_from_gguf_header(&tmp, &out).unwrap_err();
        assert!(format!("{}", err).contains("X01 FAIL-CLOSED"));
        assert!(!out.join("manifest.yaml").exists());
        let _ = fs::remove_file(&tmp);
    }
}

#[cfg(test)]
mod r011_p2_03_regression_tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn r011_p5_01_rejects_50k_nested_gguf_array_without_stack_overflow() {
        let mut buf = Vec::new();
        buf.extend_from_slice(b"GGUF");
        buf.extend_from_slice(&3u32.to_le_bytes());
        buf.extend_from_slice(&0u64.to_le_bytes());
        buf.extend_from_slice(&1u64.to_le_bytes()); // 1 KV
        buf.extend_from_slice(&4u64.to_le_bytes());
        buf.extend_from_slice(b"nest");
        buf.extend_from_slice(&9u32.to_le_bytes()); // ARRAY
        for _ in 0..50_000 {
            buf.extend_from_slice(&9u32.to_le_bytes()); // etype = ARRAY
            buf.extend_from_slice(&1u64.to_le_bytes()); // count = 1
        }
        buf.extend_from_slice(&0u32.to_le_bytes());
        buf.extend_from_slice(&1u64.to_le_bytes());
        buf.push(0u8);

        let mut cur = Cursor::new(&buf);
        let err = parse_gguf_header_reader_bounded(&mut cur, Some(buf.len() as u64))
            .expect_err("50k nested array must fail closed");
        let msg = format!("{}", err);
        assert!(msg.contains("MAX_GGUF_ARRAY_DEPTH"), "unexpected err: {}", msg);
    }

    #[test]
    fn r011_p5_05_rejects_uppercase_and_bidi_zwsp_reserved_preserves_multilingual() {
        // Negative controls (must be detected as reserved-looking)
        for bad in [
            "<UNK>",
            "<EOS>",
            "<0X0A>",
            " <|eot_id|> ",
            "\u{200B}<|eot_id|>",
            "<|eot_id|>\u{202E}",
            "\u{FEFF}hello",
            "abc\u{202E}def",
        ] {
            assert!(is_reserved_looking(bad), "expected reserved/spoof reject for {:?}", bad);
        }
        // Positive controls (benign Japanese / English NORMAL tokens must pass)
        for good in ["hello", "world", "東京", "設計図面", "日本語テスト", "Rust_2026", "0x0a"] {
            assert!(!is_reserved_looking(good), "false positive on benign token {:?}", good);
        }
    }

    #[test]
    fn r011_p5_06_compact_record_invariant_enforced() {
        let r = crate::gate::CompactRecord::new(7, 2, 1, 0, 1, 0x00FF_00AA);
        assert_eq!(r.req_popcnt() as u32, crate::gate::sw_popcnt_u64(r.req_mask_full()));
    }
}
