# ADR-001: Local inference runtime and judge model

- Status: runtime **accepted** (2026-12-03); judge model **proposed**, pending user confirmation before download
- Context date: 2026-12-03

## Context
- Budget is $0. Live inference must be local and open-weight.
- Hardware: Windows 10 Pro 20H2 (build 19042), i7-8650U (4C/8T, AVX2), 7.8 GB RAM, Intel UHD 620 (no usable GPU acceleration), ~3.3 GB free on D:.
- Ollama's official Windows docs (docs.ollama.com/windows, checked 2026-12-03) require Windows 10 22H2 or newer and at least 4 GB for the binary install. This machine meets neither condition.

## Decision
- Runtime: llama.cpp `llama-server`, Windows CPU x64 build (MIT license). Checked candidate: `llama-b12939-bin-win-cpu-x64.zip`, 24.4 MB, SHA-256 `68a6b1fa1c3ed2ee6e0944fb2b377b6f751c6f6942d45d12ba186773332978be`. Pin the exact build used at download time and record its hash.
- The server is started manually, bound to `127.0.0.1` only, and kept outside the application and its container.
- GateBench talks to it through the OpenAI-compatible `/v1/chat/completions` endpoint with `response_format.json_schema`. The adapter must stay provider-independent.
- Proposed judge: `Qwen3-4B-Instruct-2507`, GGUF Q4_K_M (~2.5 GB), Apache-2.0, text-only, non-thinking. Pin it by file SHA-256.
- Fallback: Qwen3-1.7B (~1.4 GB) if a measured call takes more than ~3 min, or the machine swaps memory.
- Qwen3.5-4B was not chosen: thinking mode is on by default and it is multimodal, which adds CPU latency.

## Consequences
- Slow inference. The estimate of ~1–1.5 min per call is unverified until the P3-1 smoke test. That makes the run budget small and resumable runs mandatory.
- Constrained JSON decoding cuts down malformed output, but outputs are still validated in Python.
- Temperature 0 with a fixed seed does not guarantee determinism. Repeatability is measured, not assumed.
- Likely benchmark contamination: MT-Bench has been public since 2023. This is reported as a limitation.
- Live work is blocked until the user frees ≥8 GB on D: and approves the downloads.
