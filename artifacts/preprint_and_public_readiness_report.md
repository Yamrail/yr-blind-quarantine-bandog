# YamRail Blind Quarantine Daemon & BanDog Stage 2 — プレプリント生成 & AGPL-3.0 公開準備完了レポート

- **Task ID**: `YR_TASK_AG_PREPRINT_CLEANROOM_AND_AGPL_PREP_20261209`
- **Date**: `2026-12-09`
- **Repository**: `https://github.com/Yamrail/yr-blind-quarantine-bandog`
- **Current Visibility (Human Gate Maintained)**: **`isPrivate: true` / `visibility: PRIVATE`**（自動 Public 化は未実施）

---

## 1. 個人識別子・ローカル絶対パス完全サニタイズ確認

| 検査項目 | 実測結果 | 評価 |
| :--- | :--- | :--- |
| `git grep -i "<LOCAL_USER>"`（全 git 追跡ファイル横断） | **0 件** (`exit_code = 1`) | PASS |
| 外部ドライブパス (`G:/`, `G:\`) 追跡ファイル内残存 | **0 件** | PASS |
| 実物バイナリ (`.gguf`/`.exe`/`.dll`/実物コーパス) 追跡数 | **0 件** | PASS |
| 補足 (`tests/test_gates_v03.py`) | 合成テスト文字列（架空パス）のみ、実個人識別子 0 件 | PASS |

---

## 2. 論文実測値と `artifacts/*.json` 一次データの 100% プログラム照合

- 照合対象: `paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md` および `paper/main.tex`
- 照合一次データ:
  - `artifacts/pdf_hardening_validation_report_v032.json` (`5/18 -> 18/18`, `5/5`, 58 PDFs `{0: 48, 10: 5, 11: 4, 12: 1}`, 146 replay `0/36` leaks)
  - `artifacts/igpu_idle_daemon_report_v033.json` (`CPU_FULL` mean `86.51%`, peak `100.0%`)
  - `artifacts/real_igpu_benchmark_report_v034.json` (`CPU_POLITE` `32.91%`, `IGPU_FULL` `14.47%`, `IGPU_HYBRID` `21.45%`, `6/6` equiv, `0` silent passes)
  - `artifacts/pilot_acceptance_report_v034.json` (`33.4 ms` / `44.0 ms` / `2.20 s` preempt / `28.88 s` recovery `26.3%` CPU, `0` leaks)
- **照合結果**: **`checked = 10 / 10, missing = []`（100% 一致・食い違い 0 件）**

---

## 3. テスト回帰・AGPL-3.0 同梱・デュアルトラック宣言確認

- **全テストスイート**: **36 / 36 PASS (`32.75 s`)**
- **ライセンス**: ルート `LICENSE` に公式 GNU Affero General Public License v3.0 全文（35,186 B）を配置。
- **デュアルトラック方針 (`README.md`, `paper/`)**:
  1. 規制・閉域環境向けの **Clean-Room Implementation Friendly** 宣言（仕様・数式・擬似コード・閾値表・合成ベンチマークレシピ完備）
  2. オープン利用環境向けの **GNU AGPLv3 リファレンス実装** 提供

---

## 4. 人間承認用：GitHub Public 公開切替コマンド

すべてのサニタイズ・数値整合性・テスト検証が完了し、現在は **Private** 状態で `origin/main` へ格納済みです。人間による最終承認後、公開へ切り替えるには以下の単一コマンドを実行してください：

```bash
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```

---

## 5. 新規・更新成果物 SHA-256 一覧 & ワークツリー清浄性

ワークツリー清浄性: `STRAY: []`

| ファイル | SHA-256 | サイズ |
| :--- | :--- | ---: |
| `LICENSE` (GNU AGPL-3.0) | `1aa87fff0d0a5174f43259c320b7082de75698c6628bd5cdaa9c9fff533e126f` | 35,186 B |
| `README.md` | `99b324d2fc367ef969d5c787ced9e3a1a5999290a76b9c2c9bb55285d0be37d2` | 8,226 B |
| `paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md` | `87fbde3772f74b3b4bfb980de513c467dd817fdd36d99f836930262cdcb36948` | 28,900 B |
| `paper/main.tex` | `2e7582a304c8a7d21b986f93b5f150d53a87c23404cf9cf0aee56844873227a8` | 16,497 B |
| `paper/references.bib` | `7d7b9865016aa5acef2550f61058ec72434057b2e41a83110f226d003aefed36` | 3,120 B |
