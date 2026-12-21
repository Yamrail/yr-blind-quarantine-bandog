#![forbid(unsafe_code)]

use std::env;
use std::fs;
use std::hint::black_box;
use std::path::Path;
use std::process;
use std::time::Instant;

use bandog_core::gate::{
    build_default_policy_masks, eval_bitmask_and_eq, eval_bitmask_runtime_dispatch,
    eval_bitmask_sw_only, eval_current_if, generate_synthetic_records, shuffle_records,
    CompactRecord,
};
use bandog_core::logit_mask::{
    apply_logit_mask_branchless, apply_logit_mask_if, apply_logit_mask_word_skip_branchless,
    mask_bytes_to_u64_words,
};
use bandog_core::tokenizer_profile::{
    compile_from_gguf_header, verify_profile_dir, NODE_NAMES,
};

fn arg_val<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    args.windows(2).find(|w| w[0] == flag).map(|w| w[1].as_str())
}

/// X04: Strict bounded numeric CLI argument parser.
/// Distinguishes unset (returns default) vs invalid (missing value, 0, negative, non-numeric,
/// or out-of-range), rejecting invalid inputs with an explicit error and non-zero exit code.
fn parse_bounded_usize(
    args: &[String],
    flag: &str,
    default: usize,
    min: usize,
    max: usize,
) -> Result<usize, String> {
    for (i, tok) in args.iter().enumerate() {
        if tok == flag {
            let raw = args
                .get(i + 1)
                .ok_or_else(|| format!("INVALID_ARG: `{}` requires a value ({}..={})", flag, min, max))?;
            let val: usize = raw
                .parse()
                .map_err(|_| format!("INVALID_ARG: `{}` value `{}` is not a valid unsigned integer", flag, raw))?;
            if val < min || val > max {
                return Err(format!(
                    "INVALID_ARG: `{}` value {} out of allowed bounds ({}..={})",
                    flag, val, min, max
                ));
            }
            return Ok(val);
        }
    }
    Ok(default)
}

fn usage() {
    eprintln!(
        "bandog-core CLI\n\
         Subcommands:\n\
         \x20 verify-profile --profile-dir <dir>\n\
         \x20 compile-gguf   --gguf <path> --out-dir <dir>\n\
         \x20 bench-gate     --records <N> --rounds <R> --order <sorted|shuffled|both>\n\
         \x20 bench-mask     --profile-dir <dir> --node <planner|executor|evaluator|verifier|auditor|governor> --steps <S>"
    );
}

fn run_bench_gate_order(
    order_name: &str,
    records: &[CompactRecord],
    masks: &[u64; 256],
    rounds: usize,
) -> usize {
    let n = records.len();
    let mut out_and = vec![0u8; n];
    let mut out_sw = vec![0u8; n];
    let mut out_rt = vec![0u8; n];
    let mut out_if = vec![0u8; n];

    let p_and = eval_bitmask_and_eq(records, masks, &mut out_and);
    let p_sw = eval_bitmask_sw_only(records, masks, &mut out_sw);
    let p_rt = eval_bitmask_runtime_dispatch(records, masks, &mut out_rt);
    let p_if = eval_current_if(records, masks, &mut out_if);

    let mut mismatches = 0usize;
    if p_and != p_sw || p_and != p_rt || p_and != p_if {
        mismatches += 1;
    }
    for i in 0..n {
        if out_and[i] != out_sw[i] || out_and[i] != out_rt[i] || out_and[i] != out_if[i] {
            mismatches += 1;
        }
    }

    type EvalFn = fn(&[CompactRecord], &[u64; 256], &mut [u8]) -> usize;
    let impls: [(&str, EvalFn); 4] = [
        ("CURRENT_IF", eval_current_if),
        ("BITMASK_SW_ONLY", eval_bitmask_sw_only),
        ("BITMASK_RUNTIME_DISPATCH", eval_bitmask_runtime_dispatch),
        ("BITMASK_AND_EQ", eval_bitmask_and_eq),
    ];

    let mut out_buf = vec![0u8; n];
    for (name, func) in impls {
        for _ in 0..5 {
            black_box(func(black_box(records), black_box(masks), black_box(&mut out_buf)));
        }
        let mut samples = Vec::with_capacity(rounds);
        for _ in 0..rounds {
            let t0 = Instant::now();
            let p = func(black_box(records), black_box(masks), black_box(&mut out_buf));
            let dt = t0.elapsed().as_nanos() as u64;
            black_box(p);
            if p != p_and {
                mismatches += 1;
            }
            samples.push(dt);
        }
        samples.sort_unstable();
        let med_us = samples[rounds / 2] as f64 / 1000.0;
        let p99_us = samples[((rounds - 1) * 99) / 100] as f64 / 1000.0;
        let ns_per_rec = (med_us * 1000.0) / (n as f64);
        let m_rec_s = (n as f64) / med_us;
        println!(
            "order={} records={} rounds={} impl={} pass={} median_us={:.3} p99_us={:.3} ns_per_rec={:.3} m_rec_s={:.3} mismatches={}",
            order_name, n, rounds, name, p_and, med_us, p99_us, ns_per_rec, m_rec_s, mismatches
        );
    }
    mismatches
}

fn cmd_bench_mask(profile_dir: &Path, node_name: &str, steps: usize) {
    let summary = verify_profile_dir(profile_dir).unwrap_or_else(|e| {
        eprintln!("verify_profile_dir failed: {}", e);
        process::exit(1);
    });
    let node_idx = NODE_NAMES
        .iter()
        .position(|&n| n == node_name)
        .unwrap_or_else(|| {
            eprintln!("unknown node `{}`", node_name);
            process::exit(2);
        });
    let masks_bin = fs::read(profile_dir.join("node_masks.bin")).expect("read node_masks.bin");
    let per_node = summary.vocab_size.div_ceil(8);
    let node_bytes = &masks_bin[node_idx * per_node..(node_idx + 1) * per_node];
    let mask_words = mask_bytes_to_u64_words(node_bytes);

    let vocab = summary.vocab_size;
    if vocab == 0 {
        eprintln!("bench-mask failed: vocab_size must be > 0");
        process::exit(1);
    }
    let base_logits: Vec<f32> = (0..vocab)
        .map(|i| ((i as f32) * 0.00137).sin() * 10.0)
        .collect();

    let mut out_ws = base_logits.clone();
    let mut out_bl = base_logits.clone();
    let mut out_if = base_logits.clone();
    apply_logit_mask_word_skip_branchless(&mut out_ws, &mask_words);
    apply_logit_mask_branchless(&mut out_bl, &mask_words);
    apply_logit_mask_if(&mut out_if, &mask_words);

    let mut mismatches = 0usize;
    let mut forbidden_leaks = 0usize;
    let mut allowed_mods = 0usize;
    for i in 0..vocab {
        if out_ws[i].to_bits() != out_bl[i].to_bits() || out_ws[i].to_bits() != out_if[i].to_bits() {
            mismatches += 1;
        }
        let allowed = ((mask_words[i / 64] >> (i % 64)) & 1) == 1;
        if allowed {
            if out_ws[i].to_bits() != base_logits[i].to_bits() {
                allowed_mods += 1;
            }
        } else if out_ws[i].to_bits() != f32::NEG_INFINITY.to_bits() {
            forbidden_leaks += 1;
        }
    }

    let batches = 101usize;
    type MaskFn = fn(&mut [f32], &[u64]);
    let impls: [(&str, MaskFn); 3] = [
        ("WORD_SKIP_BRANCHLESS", apply_logit_mask_word_skip_branchless),
        ("IF", apply_logit_mask_if),
        ("BRANCHLESS", apply_logit_mask_branchless),
    ];

    println!(
        "profile_vocab={} node={} steps_per_batch={} batches={} mismatches={} forbidden_leaks={} allowed_mods={}",
        vocab, node_name, steps, batches, mismatches, forbidden_leaks, allowed_mods
    );

    let mut buf = base_logits.clone();
    for (name, func) in impls {
        for _ in 0..5 {
            buf.copy_from_slice(&base_logits);
            func(black_box(&mut buf), black_box(&mask_words));
        }
        let mut step_ns = Vec::with_capacity(batches);
        for _ in 0..batches {
            buf.copy_from_slice(&base_logits);
            let t0 = Instant::now();
            for _ in 0..steps {
                func(black_box(&mut buf), black_box(&mask_words));
                black_box(buf.first().copied().unwrap_or(0.0));
            }
            let dt = t0.elapsed().as_nanos() as u64;
            step_ns.push(dt / (steps as u64));
        }
        step_ns.sort_unstable();
        let med_us = step_ns[batches / 2] as f64 / 1000.0;
        let p99_us = step_ns[((batches - 1) * 99) / 100] as f64 / 1000.0;
        let ns_per_tok = (med_us * 1000.0) / (vocab as f64);
        println!(
            "mask_impl={} median_us={:.3} p99_us={:.3} ns_per_token={:.3}",
            name, med_us, p99_us, ns_per_tok
        );
    }

    if mismatches != 0 || forbidden_leaks != 0 || allowed_mods != 0 {
        process::exit(3);
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        usage();
        process::exit(2);
    }

    match args[1].as_str() {
        "verify-profile" => {
            let dir = arg_val(&args, "--profile-dir").unwrap_or_else(|| {
                usage();
                process::exit(2);
            });
            match verify_profile_dir(Path::new(dir)) {
                Ok(s) => {
                    println!(
                        "VERIFY_OK vocab_size={} state_bin_bytes={} masks_bin_bytes={} authority_leak_count={} state_sha256={} masks_sha256={} manifest_sha256={}",
                        s.vocab_size,
                        s.state_bin_bytes,
                        s.masks_bin_bytes,
                        s.authority_leak_count,
                        s.state_bin_sha256,
                        s.masks_bin_sha256,
                        s.manifest_sha256
                    );
                }
                Err(e) => {
                    eprintln!("VERIFY_FAIL: {}", e);
                    process::exit(1);
                }
            }
        }
        "compile-gguf" => {
            let gguf = arg_val(&args, "--gguf").unwrap_or_else(|| {
                usage();
                process::exit(2);
            });
            let out_dir = arg_val(&args, "--out-dir").unwrap_or_else(|| {
                usage();
                process::exit(2);
            });
            match compile_from_gguf_header(Path::new(gguf), Path::new(out_dir)) {
                Ok(s) => {
                    println!(
                        "COMPILE_OK vocab_size={} model_type={} extract_ms={:.3} compile_ms={:.3} state_bin_bytes={} masks_bin_bytes={} counts={:?} authority_leak_count={} state_sha256={} masks_sha256={} manifest_sha256={}",
                        s.vocab_size,
                        s.gguf_model_type,
                        s.extract_ms,
                        s.compile_ms,
                        s.state_bin_bytes,
                        s.masks_bin_bytes,
                        s.counts,
                        s.authority_leak_count,
                        s.state_bin_sha256,
                        s.masks_bin_sha256,
                        s.manifest_sha256
                    );
                }
                Err(e) => {
                    eprintln!("COMPILE_FAIL: {}", e);
                    process::exit(1);
                }
            }
        }
        "bench-gate" => {
            let records_n = match parse_bounded_usize(&args, "--records", 100_000, 1, 10_000_000) {
                Ok(v) => v,
                Err(e) => {
                    eprintln!("{}", e);
                    process::exit(2);
                }
            };
            let rounds = match parse_bounded_usize(&args, "--rounds", 51, 1, 10_000) {
                Ok(v) => v,
                Err(e) => {
                    eprintln!("{}", e);
                    process::exit(2);
                }
            };
            let order = arg_val(&args, "--order").unwrap_or("both");
            if !matches!(order, "sorted" | "shuffled" | "both") {
                eprintln!("INVALID_ARG: `--order` must be sorted|shuffled|both (got `{}`)", order);
                process::exit(2);
            }

            let masks = build_default_policy_masks(0x5941_4D52_4149_4C01);
            let base = generate_synthetic_records(records_n, 0x5941_4D52_4149_4C17);
            let mut total_mm = 0usize;

            if order == "sorted" || order == "both" {
                let mut sorted = base.clone();
                sorted.sort_by_key(|r| (r.format_id(), r.corrupt_flag(), r.reach_zone(), r.node_idx()));
                total_mm += run_bench_gate_order("sorted", &sorted, &masks, rounds);
            }
            if order == "shuffled" || order == "both" {
                let mut shuffled = base;
                shuffle_records(&mut shuffled, 0x5941_4D52_4149_4C05);
                total_mm += run_bench_gate_order("shuffled", &shuffled, &masks, rounds);
            }
            if total_mm != 0 {
                eprintln!("PARITY_FAILURE total_mismatches={}", total_mm);
                process::exit(3);
            }
        }
        "bench-mask" => {
            let dir = arg_val(&args, "--profile-dir").unwrap_or_else(|| {
                usage();
                process::exit(2);
            });
            let node = arg_val(&args, "--node").unwrap_or("executor");
            let steps = match parse_bounded_usize(&args, "--steps", 100, 1, 1_000_000) {
                Ok(v) => v,
                Err(e) => {
                    eprintln!("{}", e);
                    process::exit(2);
                }
            };
            cmd_bench_mask(Path::new(dir), node, steps);
        }
        _ => {
            usage();
            process::exit(2);
        }
    }
}
