//! Zero-dependency deterministic core for BanDog containment gates,
//! 2-bit packed 4-state tokenizer profiles, GGUF header metadata compiler,
//! and 128k f32 logit-mask application kernels.

// Isolated x86_64 hardware POPCNT trampoline module (the only module permitted
// to use `#[target_feature(enable = "popcnt")]` under runtime CPUID guard).
mod gate_hw;
#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
pub(crate) use gate_hw::gate_hw_dispatch;

#[forbid(unsafe_code)]
pub mod gate;

#[forbid(unsafe_code)]
pub mod state4;

#[forbid(unsafe_code)]
pub mod tokenizer_profile;

#[forbid(unsafe_code)]
pub mod logit_mask;
