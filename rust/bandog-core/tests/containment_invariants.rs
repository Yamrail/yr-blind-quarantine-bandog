#![forbid(unsafe_code)]

use std::io::Cursor;

use bandog_core::gate::{
    build_default_policy_masks, eval_bitmask_and_eq, eval_bitmask_runtime_dispatch,
    eval_bitmask_sw_only, eval_current_if, generate_synthetic_records, shuffle_records,
    CompactRecord,
};
use bandog_core::logit_mask::{
    apply_logit_mask_branchless, apply_logit_mask_if, apply_logit_mask_word_skip_branchless,
};
use bandog_core::state4::{get_state_2bit, merge_token_state, packed_2bit_len, set_state_2bit, State4};
use bandog_core::tokenizer_profile::{
    compile_vocab_header, parse_gguf_header_reader, GgufVocabHeader,
};

#[test]
fn test_compact_record_is_16_bytes() {
    assert_eq!(std::mem::size_of::<CompactRecord>(), 16);
}

#[test]
fn test_state4_2bit_packing_and_128256_size() {
    assert_eq!(packed_2bit_len(128_256), 32_064);

    let mut buf = vec![0u8; packed_2bit_len(10)];
    set_state_2bit(&mut buf, 0, State4::Observe);
    set_state_2bit(&mut buf, 1, State4::Unknown);
    set_state_2bit(&mut buf, 2, State4::Fail);
    set_state_2bit(&mut buf, 3, State4::Pass);
    set_state_2bit(&mut buf, 4, State4::Fail);
    set_state_2bit(&mut buf, 9, State4::Unknown);

    assert_eq!(get_state_2bit(&buf, 0), State4::Observe);
    assert_eq!(get_state_2bit(&buf, 1), State4::Unknown);
    assert_eq!(get_state_2bit(&buf, 2), State4::Fail);
    assert_eq!(get_state_2bit(&buf, 3), State4::Pass);
    assert_eq!(get_state_2bit(&buf, 4), State4::Fail);
    assert_eq!(get_state_2bit(&buf, 9), State4::Unknown);

    // Overwrite slot 1 and verify slots 0, 2, 3 remain intact.
    set_state_2bit(&mut buf, 1, State4::Pass);
    assert_eq!(get_state_2bit(&buf, 0), State4::Observe);
    assert_eq!(get_state_2bit(&buf, 1), State4::Pass);
    assert_eq!(get_state_2bit(&buf, 2), State4::Fail);
    assert_eq!(get_state_2bit(&buf, 3), State4::Pass);

    // Out-of-bounds fails closed as Unknown without panic.
    let snap = buf.clone();
    set_state_2bit(&mut buf, 100, State4::Fail);
    assert_eq!(buf, snap);
    assert_eq!(get_state_2bit(&buf, 100), State4::Unknown);
}

#[test]
fn test_p008_c01_to_c11_default_non_participating_merge() {
    // Empty explicit rules -> default applies.
    assert_eq!(merge_token_state(State4::Pass, &[]), State4::Pass);
    assert_eq!(merge_token_state(State4::Observe, &[]), State4::Observe);
    assert_eq!(merge_token_state(State4::Unknown, &[]), State4::Unknown);
    assert_eq!(merge_token_state(State4::Fail, &[]), State4::Fail);

    // Non-empty explicit rules -> default_state NEVER participates in max.
    assert_eq!(merge_token_state(State4::Unknown, &[State4::Pass]), State4::Pass);
    assert_eq!(merge_token_state(State4::Unknown, &[State4::Observe]), State4::Observe);
    assert_eq!(merge_token_state(State4::Fail, &[State4::Pass]), State4::Pass);
    assert_eq!(merge_token_state(State4::Fail, &[State4::Observe]), State4::Observe);

    // Multiple explicit rules take max among explicit rules only.
    assert_eq!(
        merge_token_state(State4::Unknown, &[State4::Pass, State4::Observe]),
        State4::Observe
    );
    assert_eq!(
        merge_token_state(State4::Pass, &[State4::Pass, State4::Unknown]),
        State4::Unknown
    );
    assert_eq!(
        merge_token_state(State4::Pass, &[State4::Observe, State4::Fail, State4::Pass]),
        State4::Fail
    );
}

#[test]
fn test_gate_four_impl_exact_parity_sorted_and_shuffled() {
    let masks = build_default_policy_masks(0x5941_4D52_4149_4C01);
    let base = generate_synthetic_records(10_000, 0x5941_4D52_4149_4C17);

    let mut sorted = base.clone();
    sorted.sort_by_key(|r| (r.format_id(), r.corrupt_flag(), r.reach_zone(), r.node_idx()));
    let mut shuffled = base;
    shuffle_records(&mut shuffled, 0x5941_4D52_4149_4C05);

    for dataset in [&sorted, &shuffled] {
        let mut o_and = vec![0u8; dataset.len()];
        let mut o_sw = vec![0u8; dataset.len()];
        let mut o_rt = vec![0u8; dataset.len()];
        let mut o_if = vec![0u8; dataset.len()];

        let p_and = eval_bitmask_and_eq(dataset, &masks, &mut o_and);
        let p_sw = eval_bitmask_sw_only(dataset, &masks, &mut o_sw);
        let p_rt = eval_bitmask_runtime_dispatch(dataset, &masks, &mut o_rt);
        let p_if = eval_current_if(dataset, &masks, &mut o_if);

        assert_eq!(p_and, p_sw);
        assert_eq!(p_and, p_rt);
        assert_eq!(p_and, p_if);
        assert_eq!(o_and, o_sw);
        assert_eq!(o_and, o_rt);
        assert_eq!(o_and, o_if);
    }
}

#[test]
fn test_logit_mask_three_impl_parity_tail_and_nan_preservation() {
    // 130 tokens: 2 full 64-bit words + 2 tail elements (vocab % 64 != 0).
    let mut base: Vec<f32> = (0..130).map(|i| (i as f32) - 50.0).collect();
    let custom_nan = f32::from_bits(0x7FC0_1234);
    base[5] = custom_nan;
    base[65] = -0.0f32;
    base[128] = 3.25;
    base[129] = -7.5;

    let mask_words = [u64::MAX, 1u64 << 1, 1u64 << 0];

    let mut out_ws = base.clone();
    let mut out_bl = base.clone();
    let mut out_if = base.clone();

    apply_logit_mask_word_skip_branchless(&mut out_ws, &mask_words);
    apply_logit_mask_branchless(&mut out_bl, &mask_words);
    apply_logit_mask_if(&mut out_if, &mask_words);

    for i in 0..130 {
        assert_eq!(out_ws[i].to_bits(), out_bl[i].to_bits(), "ws vs bl idx {}", i);
        assert_eq!(out_ws[i].to_bits(), out_if[i].to_bits(), "ws vs if idx {}", i);
    }

    // Word 0 untouched (including custom NaN bit pattern).
    assert_eq!(out_ws[5].to_bits(), custom_nan.to_bits());
    // Word 1: only idx 65 (-0.0) preserved, all others -inf.
    assert_eq!(out_ws[65].to_bits(), (-0.0f32).to_bits());
    assert_eq!(out_ws[64].to_bits(), f32::NEG_INFINITY.to_bits());
    // Tail: idx 128 preserved, idx 129 masked to -inf.
    assert_eq!(out_ws[128].to_bits(), 3.25f32.to_bits());
    assert_eq!(out_ws[129].to_bits(), f32::NEG_INFINITY.to_bits());

    // Short mask_words must fail closed.
    let mut short = vec![1.5f32; 70];
    apply_logit_mask_word_skip_branchless(&mut short, &[u64::MAX]);
    for &v in &short[..64] {
        assert_eq!(v.to_bits(), 1.5f32.to_bits());
    }
    for &v in &short[64..70] {
        assert_eq!(v.to_bits(), f32::NEG_INFINITY.to_bits());
    }
}

#[test]
fn test_tokenizer_profile_authority_isolation_and_fail_closed_audit() {
    let vocab = GgufVocabHeader {
        model_type: "gpt2".into(),
        tokens: vec![
            "hello".into(),
            "world".into(),
            "<|begin_of_text|>".into(),
            "<|end_of_text|>".into(),
        ],
        token_types: vec![1, 1, 3, 3],
        bos_id: Some(2),
        eos_id: Some(3),
        unk_id: None,
    };
    let (_, _, _, summary) = compile_vocab_header(&vocab, "0".repeat(64).as_str()).unwrap();
    assert_eq!(summary.counts, [2, 0, 0, 2]);
    assert_eq!(summary.authority_leak_count, 0);
    assert_eq!(summary.node_allowed_counts, [2, 2, 2, 2, 2, 2]);

    // Reserved-looking NORMAL token must fail closed.
    let bad_vocab = GgufVocabHeader {
        model_type: "gpt2".into(),
        tokens: vec!["ok".into(), "<|spoof|>".into()],
        token_types: vec![1, 1],
        bos_id: None,
        eos_id: None,
        unk_id: None,
    };
    assert!(compile_vocab_header(&bad_vocab, "0".repeat(64).as_str()).is_err());

    // Bad GGUF magic must fail closed.
    let mut bad_stream = Cursor::new(b"NOPE\x03\x00\x00\x00".to_vec());
    assert!(parse_gguf_header_reader(&mut bad_stream).is_err());
}
