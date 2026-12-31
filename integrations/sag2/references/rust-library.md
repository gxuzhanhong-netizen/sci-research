# 作为 Rust 库引入 sag2-rs 与源码溯源

`sag2` 目前尚未发布到 crates.io；官方 README 说明先用 path（或 git）依赖。需要把 SAG2 作为库嵌入自己的 Rust 项目时使用本参考，不需要嵌入时直接用 `scripts/sag2` CLI 即可。

## 依赖方式

固定到本技能构建所用的提交 `9f932623f735ab691f00cfef865c0aa75a9ddea7`：

```toml
[dependencies]
sag2 = { git = "https://github.com/brianmiller123/sag2-rs.git", rev = "9f932623f735ab691f00cfef865c0aa75a9ddea7", package = "sag2" }
```

或按本地 checkout 的路径依赖（与上游 README 一致）：

```toml
[dependencies]
sag2 = { path = "../sag2-rs/crates/sag2" }
```

- `sag2` 已重导出消费端需要的内容，不必再直接依赖 `sag2-index` 或 `sag2-json`。
- 工作区 `rust-version = "1.88"`；低于 MSRV 会在依赖构建阶段失败，需要 Rust 1.88+。
- 默认 feature 为 `tiktoken`（完整 SAG2 judge 载荷/预算所需）；`--no-default-features` 可仅保留 BM25 路径；可选 `async`、`lindera`（日语/Korean 词典，需 Rust 1.88 并配置 `SAG2_DICT_DIR` 或 `--dict-dir`）。

## BM25-only 示例

```rust
let index = sag2::open_existing("index.sqlite", sag2::Profile::Sag2ZhV1)?; // 只读，校验 profile 与签名
let expression = index.match_query("anchor birthplace depicts")?;
let hits = index.retrieve(&expression, &Default::default(), 5, None)?;
for hit in hits {
    println!("{} {} {:.6}", hit.id, hit.title, hit.score);
}
```

## 完整 SAG2 循环示例

```rust
let index = sag2::open_existing("index.sqlite", sag2::Profile::Sag2ZhV1)?;
let judge = sag2::BatchedJudge::new(sag2::OracleJudge::new());
let result = sag2::search(&index, &judge, "anchor birthplace depicts", &SearchOptions::default())?;
for candidate in result.candidates.iter().take(5) {
    println!("{} {} {}", candidate.hit.id, candidate.hit.title, candidate.jev_score);
}
```

`OracleJudge` 是确定性 fixture transport，不联网；实际部署需要实现 `Judge`/`Transport`（`sag2-http` 提供 HTTP judge 的传输层）。

## Async 示例（启用 `async` feature）

```rust
let index = sag2::AsyncIndex::open("index.sqlite", sag2::Profile::Sag2ZhV1).await?;
let judge: std::sync::Arc<dyn sag2::Judge> =
    std::sync::Arc::new(sag2::BatchedJudge::new(sag2::OracleJudge::new()));
let result = index.search(judge, "anchor birthplace depicts", SearchOptions::default()).await?;
```

## 源码、构建与许可证

| 项 | 值 |
|---|---|
| 仓库 | <https://github.com/brianmiller123/sag2-rs> |
| 许可证 | MIT（`assets/LICENSE-sag2-rs.txt`，Copyright (c) 2026 brianmiller123） |
| 技能固定提交 | `9f932623f735ab691f00cfef865c0aa75a9ddea7`（2026-12-05） |
| crate 版本 | `0.3.0`（workspace；未发布到 crates.io） |
| 本机构建工具链 | `rustc 1.101.0` / `cargo 1.101.0`，`cargo build --release --locked -p sag2-cli` |
| CLI 构建命令 | `scripts/ensure_cli.sh`（克隆并固定到上述提交后构建 `crates/sag2-cli`） |

CLI 二进制随技能置于 `bin/sag2-cli`（Linux x86_64）；在其他平台或架构上运行时，删掉/忽略该二进制后执行 `scripts/ensure_cli.sh` 重新从源码构建。
