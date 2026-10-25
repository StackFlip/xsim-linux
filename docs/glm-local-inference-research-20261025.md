# Running GLM-5.3 (or a smaller GLM) locally: research 2026-10-25

Question (user): is there a compressed GLM-5.3 that stays strong at
security work but fits on a PC, or another way to run it locally?

Researcher: Claude Opus 5.5 (`claude-opus-5-5`), as a subagent. Sources were
fetched on 2026-10-25. Anything marked **unverified** came from a secondary
source or could not be checked against a primary page. Nothing was downloaded
and no repo file other than this one was changed.

## Short answer

- GLM-5.3 open weights exist. They total 753B parameters and are far too big
  for this machine. Even the smallest 1-bit GGUF needs about 223 GB of
  RAM+VRAM.
- The official "smaller" sibling, GLM-5.3-Flash (320B total, 18B active, MIT),
  is also too big. Its 1-bit GGUF is 93 GB and needs about 100 GB of memory.
- No official GLM-5.x model is small enough for a 32 GB laptop. The only
  official GLM that fits here is the older **GLM-4.7-Flash** (30B total, 3B
  active, MIT), which is a clear step down. It publishes no cyber benchmarks.
- Looking beyond GLM (section 9), the best local pick for this PC is
  **Qwen3.6-35B-A3B** (Apache-2.0, 3B active, SWE-bench Verified 73.4,
  Terminal-Bench 2.0 51.5) at a 3-4-bit quant of about 17-18 GB.
  **gpt-oss-20b** (12.1 GB) is the fastest option. None of the models that
  fit publish cyber/CTF benchmark scores.
- For GLM-5.3-level security work the realistic route is still a hosted
  endpoint: the current OpenCode Go Plus, or Z.ai's GLM Coding Plan. A local
  model can sit beside it as an offline helper.

## 1. This machine (measured 2026-10-25)

Commands: `nproc`, `free -h`, `lscpu`, `nvidia-smi`, `lspci`, `df -h`,
`lsblk -d -o NAME,ROTA,SIZE,MODEL,TRAN`, `cat /sys/module/nvidia/version`.

| Item | Value |
| --- | --- |
| CPU | Intel Core i7-9750H, 6 cores / 12 threads, max 4.5 GHz, AVX2 + FMA, **no AVX-512, no AMX** |
| RAM | 31 GiB total (about 20 GiB available at the time), plus 31 GiB swap (zram) |
| GPU | NVIDIA GeForce GTX 1660 Ti Mobile (TU116M, Turing). The 6 GB VRAM figure is NVIDIA's spec for this part and was **not measured here** (see next row) |
| NVIDIA driver | `nvidia-smi` fails with "Driver/library version mismatch": the kernel module is 580.173.02 and userspace NVML is 580.178.04. **CUDA cannot be used until a reboot or module reload.** |
| `/mnt/DATA` (where `.cache/large` lives) | 932 GB Toshiba MQ04ABF100 **SATA spinning HDD** (ROTA=1), 414 GB free |
| Root disk | Samsung 990 PRO NVMe, 162 GB free (82% used; the project rules keep large artifacts off it) |

What this means: about 32 GB of memory plus a 6 GB card. The only fast disk is
the root NVMe, which the project rules reserve. Model weights would have to sit
on a spinning HDD that reads roughly 100-200 MB/s (typical for a 2.5" HDD;
**not benchmarked here**).

## 2. GLM-5.3: what actually exists

Source: the official model card <https://huggingface.co/zai-org/GLM-5.3>
and the org page <https://huggingface.co/zai-org>.

- **Open weights: yes.** `zai-org/GLM-5.3` (FP8) and `zai-org/GLM-5.3-BF16`
  are public on Hugging Face. The safetensors metadata says 753B parameters.
  The architecture tag is `glm_moe_dsa`. The card says GLM-5.3 "uses the same
  base model as GLM-5.2", with the gains coming from post-training.
- **Active parameters:** the official card does not state them. A secondary
  source says 40B active (**unverified**:
  <https://gigazine.net/gsc_news/en/20260829-glm-5-3-open/>).
- **Release:** the weights followed a roughly two-week API-only period and
  appeared around 2026-08-27/28. The org page shows the collection updated
  Aug 27. The exact date comes from secondary reporting (**unverified**:
  <https://mer.vin/news/glm-5-3-ships-open-weights-after-two-weeks-as-an-api-only-model/?amp=1>).
- **Context:** the card states no limit. Its evaluation footnotes use 300K,
  400K and 1M contexts.
- **Frameworks the card lists:** SGLang, vLLM, TokenSpeed, Transformers,
  KTransformers, Unsloth, Docker Model Runner, plus llama.cpp, Ollama and LM
  Studio through community quantizations.
- **License** (<https://huggingface.co/zai-org/GLM-5.3/blob/main/LICENSE>):
  the custom "GLM-5.3 License". It is permissive and lets you run, deploy,
  fine-tune and redistribute. One extra condition applies: a Model-as-a-Service
  operator whose group revenue exceeds US$10B over 12 months "must pass Z.AI's
  security review". The text has no prohibited-use list (nothing on cyber
  offense) and does not mention local use by name, but the grant to "run" and
  "deploy" covers it. A personal local run is not affected.

### Official benchmarks (from the GLM-5.3 card)

| Benchmark | GLM-5.3 | GLM-5.2 | Opus 4.8 | GPT-5.6 Sol |
| --- | --- | --- | --- | --- |
| CyberGym | 84.5 | 77.2 | 78.1 | 83.6 |
| ExploitGym (2h / 6h) | 105 / 130 | 29 / 39 | 80 / 120 | 216 / 293 |
| ExploitBench | 54.4 | 24.4 | 40.0 | 76.5 |
| Terminal Bench 2.1 | 88.2 | 81.0 | 85.0 | 88.8 |
| Terminal Bench 3.0 | 28.3 | 4.6 | 21.1 | 34.6 |
| DeepSWE v1.1 | 66.9 | 46.2 | 58.0 | 72.7 |

The card calls GLM-5.3 "state of the art on CyberGym for vulnerability
discovery" and says its largest gains are on exploitation benchmarks. It
reports no Cybench, CTF or SWE-bench Verified numbers.

## 3. Smaller official siblings

| Model | Total / active | License | Cyber numbers? | Fits this PC? |
| --- | --- | --- | --- | --- |
| GLM-5.3 | 753B / not stated (40B per secondary sources) | GLM-5.3 License | yes (above) | no |
| GLM-5.3-Flash | 320B / 18B ("320B total parameters and just 18B active") | MIT | **none published** | no |
| GLM-4.7-Flash | 30B / 3B ("30B-A3B MoE") | MIT | none | **yes** |

Sources: <https://huggingface.co/zai-org/GLM-5.3-Flash>,
<https://unsloth.ai/docs/models/glm-5.3-flash.md>,
<https://huggingface.co/zai-org/GLM-4.7-Flash>, and the org model list
<https://huggingface.co/models?author=zai-org&sort=modified&search=GLM>.
The list shows no "Air" or "Lite" GLM-5.x. The only official sub-100B text
LLM from 2026 is GLM-4.7-Flash.

- **GLM-5.3-Flash is not a distillation.** Its card calls it "a newly trained
  base model" with hybrid sparse plus linear attention and mHC, and it is the
  first natively multimodal model in the GLM-5 line. Published scores:
  Terminal-Bench 2.1 84.3 (GLM-5.3: 88.2), DeepSWE 63.4 (GLM-5.3: 66.9),
  ALE-CLI 26.3 (GLM-5.3: 28.5). It publishes no CyberGym, ExploitGym or
  ExploitBench numbers, so nobody can say from primary data how much exploit
  skill it keeps.
- **GLM-4.7-Flash** card scores: SWE-bench Verified 59.2, τ²-Bench 79.5,
  GPQA 75.2, BrowseComp 42.8. No Terminal-Bench and no cyber benchmarks. These
  numbers cannot be compared directly with the GLM-5.3 table because the
  benchmark sets differ. Treat it as a generation older and much smaller.

## 4. Quantized releases and memory needs

### GLM-5.3 GGUF (Unsloth)

<https://huggingface.co/unsloth/GLM-5.3-GGUF>; memory figures and KLD from
<https://unsloth.ai/docs/models/glm-5.3.md>.

| Quant | File | Memory Unsloth states (RAM+VRAM) | Top-1 agreement / mean KLD |
| --- | --- | --- | --- |
| UD-IQ1_S | 217 GB | ~223 GB | 72.56% |
| UD-IQ1_M | 228 GB | | 75.64% |
| UD-IQ2_M | 239 GB | ~245 GB (recommended for 256 GB machines) | 78.53% / 0.454 |
| UD-Q2_K_XL | 254 GB | | 80.93% |
| UD-IQ3_XXS | 282 GB | 290-360 GB (3-bit) | |
| UD-Q3_K_XL | 343 GB | | |
| UD-IQ4_XS | 365 GB | 372-475 GB (4-bit) | |
| UD-Q4_K_XL | 467 GB | | mean KLD 0.0369 ("very close to the baseline") |
| UD-Q5_K_XL | 562 GB | | mean KLD 0.0197 |
| Q8_0 | 801 GB | ~810 GB | |
| BF16 | 1.51 TB | | |

Official precisions: FP8 (`zai-org/GLM-5.3`) and BF16 (`zai-org/GLM-5.3-BF16`).
The org list shows no official AWQ, GPTQ or GGUF repo.

### GLM-5.3-Flash GGUF (Unsloth)

<https://huggingface.co/unsloth/GLM-5.3-Flash-GGUF>,
<https://unsloth.ai/docs/models/glm-5.3-flash.md>. Unsloth's stated memory
needs: 1-bit 100 GB, 2-bit 115 GB, 3-bit 128-150 GB, 4-bit 162-210 GB.

| Quant | Size | Top-1 | Mean KLD |
| --- | --- | --- | --- |
| UD-IQ1_S | 93.09 GB | 70.89% | 0.670 |
| UD-IQ2_XXS | 101.84 GB | 76.30% | 0.450 |
| UD-Q2_K_XL | 108.72 GB | 78.34% | 0.380 |
| UD-IQ3_XXS | 120.37 GB | 81.63% | 0.284 |
| UD-Q3_K_XL | 147.54 GB | 86.25% | 0.160 |
| UD-IQ4_XS | 156.82 GB | 88.18% | 0.117 |
| UD-Q4_K_XL | 199.71 GB | 92.22% | 0.049 |
| UD-Q5_K_XL | 240.31 GB | 94.35% | 0.027 |
| UD-Q6_K_XL | 291.83 GB | 95.23% | 0.019 |

The only throughput figures are Unsloth's, measured on one **B200**: UD-IQ1_S
gives tg32 ≈ 63 t/s, and MTP n=2 gives 86.5 t/s at 4K. Unsloth published no
consumer-hardware numbers.

### GLM-4.7-Flash (the one that fits)

- GGUF: <https://huggingface.co/unsloth/GLM-4.7-Flash-GGUF>. UD-Q4_K_XL is
  17.5 GB, Q4_K_M 18.3 GB, IQ4_XS 16.3 GB, UD-Q3_K_XL 13.8 GB,
  Q5_K_M 21.4 GB, Q6_K 24.7 GB, Q8_0 31.8 GB, BF16 59.9 GB. Unsloth notes a
  llama.cpp looping fix: GGUFs made before 2026-01-21 must be re-downloaded.
  It recommends `--temp 1.0 --top-p 0.95 --min-p 0.01` and
  `--repeat-penalty 1.0`.
- Ollama: <https://ollama.com/library/glm-4.7-flash>. `q4_K_M` is 19 GB,
  `q8_0` 32 GB, context 198K, and it needs Ollama ≥ 0.14.3.

### What aggressive quantization costs

- Unsloth's own KLD tables (above) show that 1-2-bit quants of these models
  agree with full precision on the top token only 71-81% of the time. 4-bit
  reaches about 92% on Flash.
- Unsloth's Dynamic 3.0 page advises against 1-bit quants for agentic or
  tool-calling work (<https://unsloth.ai/docs/basics/unsloth-dynamic-2.0-ggufs>).
  An agent loop running gdb or strace is exactly that kind of workload.
- Unsloth says the GLM-5.3 1-bit quant "ran a Snake game well". That is
  anecdotal, not a security result.
- **No quantizer has published CyberGym or Exploit* numbers for any quant**,
  so how much security skill a quant keeps is unmeasured.

## 5. Runtime support for the architectures

| Runtime | GLM-5.3 (`glm_moe_dsa`) | GLM-5.3-Flash (`glm5_next`) | GLM-4.7-Flash |
| --- | --- | --- | --- |
| llama.cpp | Unsloth GGUFs exist and its guide says to use latest llama.cpp. A llama.cpp commit for GLM-5.2 notes the DSA indexer runtime "is not yet implemented", so the model runs as full MLA attention (secondary summary of commit #24770, **unverified** for 5.3: <https://app.semanticdiff.com/gh/ngxson/llama.cpp/commit/796f41bedca8a786ab3eb5584cd97b7730b303d8>) | merged upstream in PR #27773 (<https://github.com/ggml-org/llama.cpp/pull/27773>). MTP was split out to #27917. Early Unsloth GGUFs needed a shard rewrite because tensor names changed; multi-sequence use needs `--kv-unified`. The earlier PR #27754 was closed unmerged (<https://github.com/ggml-org/llama.cpp/pull/27754>) and recommended `NVIDIA_TF32_OVERRIDE=0` and `-fa off` for correct CUDA output | supported (Unsloth and Ollama builds) |
| vLLM / SGLang | listed on the official card | listed on the official card | listed (main branch) |
| KTransformers | GLM-5 and GLM-5.2 day-0 support; 5.3 not named (<https://github.com/kvcache-ai/ktransformers>) | native support (Aug 26, 2026) | GLM4-MoE support |
| ExLlamaV3 (EXL3) | GLM 5.2 listed | listed | listed (<https://github.com/turboderp-org/exllamav3>) |

### MoE CPU offload in llama.cpp

From the llama-server README
(<https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md>):

- `-cmoe, --cpu-moe`: "keep all Mixture of Experts (MoE) weights in the CPU"
- `-ncmoe, --n-cpu-moe N`: "keep the Mixture of Experts (MoE) weights of the
  first N layers in the CPU"
- `-ot, --override-tensor <pattern>=<buffer type>`: "override tensor buffer
  type"
- `-ngl N`: layers kept in VRAM
- `-lm, --load-mode` with `mmap` or `mlock` options

This lets the attention and shared weights go on the GPU while the experts
stay in system RAM. It still needs the whole model to fit in RAM, or the
experts get paged in from disk (see section 6).

## 6. Layer-by-layer and disk-offload runners (AirLLM and others)

These answer "can I run a model bigger than my RAM?". The answer is yes, but
every token has to stream the weights it uses from disk.

- **AirLLM** (<https://github.com/lyogavin/airllm>). It keeps one layer on
  the GPU at a time and loads layers from a pre-split copy on disk. The
  README names ChatGLM (a ChatGLM3-6B example), DeepSeek V2/V3/R1, Qwen3 MoE
  and Kimi K3. **GLM-4.x and GLM-5.x are not supported.** The issues
  "Add support for GLM 4.7" (#242) and PR #245 appear open, and the
  "Add GLM-5.2 and Kimi streaming support" draft PR #308 was closed
  2026-07-22 (<https://github.com/lyogavin/airllm/issues?q=GLM>). The only
  measured speed in its release notes is Kimi K3 (2.8T) on an RTX 6000 Ada:
  **"292 s/token, disk-bound"**, after a 900 s init
  (<https://github.com/lyogavin/airllm/releases>). That is fine for batch
  jobs and useless for an interactive agent.
- **llama.cpp mmap.** With the default mmap load, a model larger than RAM is
  paged from disk on demand. A MoE only touches its active experts per token,
  so the cost scales with active size, not total size. That still means
  several GB of random reads per token. On this machine those reads would hit
  the spinning HDD at roughly 100-200 MB/s, so expect **tens of seconds or
  more per token** for GLM-5.3-Flash at 1-bit. This is an estimate from
  active size ÷ disk bandwidth and was **not measured**.
- **KTransformers** (<https://github.com/kvcache-ai/ktransformers>). It runs
  experts on the CPU (AMX/AVX-512/AVX2 kernels; an AVX2-only backend was
  added 2026-03-26) and keeps the rest on the GPU. It supports GLM-5, GLM-5.2
  and GLM-5.3-Flash. Its published speeds are on server hardware. A DataCamp
  tutorial reports GLM-5.3-Flash FP8 at about 11 t/s on 2× RTX PRO 6000 with
  350 GB+ of system RAM (secondary, **unverified**:
  <https://www.datacamp.com/tutorial/ktransformers-tutorial>). It does not get
  around the need to hold the weights in DRAM.
- **PowerInfer** (<https://github.com/SJTU-IPADS/PowerInfer>). It only
  supports ReLU/ReGLU/squared-ReLU models: Falcon-40B, ReLU Llama 2,
  ProSparse and Bamboo. GLM is not listed, and GLM's SwiGLU-family experts
  are outside its stated scope.
- **DeepSpeed ZeRO-Inference / HF accelerate disk offload.** These are the
  same class of tool as AirLLM. No primary source covering GLM-5.x was
  checked, so their GLM-5.x support is **unverified**. The same disk-bandwidth
  limit applies.

Conclusion for this section: disk offload can make GLM-5.3-Flash *start* on
this PC, but at minutes per answer or worse. That cannot drive a gdb/strace
agent loop.

## 7. LiteLLM: what it is and where it fits

The LiteLLM docs describe it as "an open-source library that gives you a
single, unified interface to call 100+ LLMs", plus a self-hosted
OpenAI-compatible gateway (<https://docs.litellm.ai/docs/>). **It is a
proxy/SDK, not an inference engine.** It runs no model weights and makes no
model smaller or faster.

Where it fits here: put LiteLLM in front of a local server and the hosted one.
For example, llama-server or vLLM serving GLM-4.7-Flash on `localhost` as
`openai/<name>` with an `api_base` ending in `/v1`, or `hosted_vllm/...`
(<https://docs.litellm.ai/docs/providers/openai_compatible>), next to the
Z.ai / OpenCode endpoint. OpenCode then talks to one endpoint and LiteLLM
routes or falls back between them. This is optional: llama-server already
exposes an OpenAI-compatible API that OpenCode can call directly.

## 8. Distillation and quantization methods

### Distills of GLM-5.x

- **Official:** none. Z.ai publishes no distilled GLM-5.x student. Flash is a
  separately trained base model (section 3).
- **Community** (all small SFT runs on GLM-5.1 reasoning traces, none on 5.3):
  - `Jackrong/Qwen3.5-9B-GLM5.1-Distill-v1`
    (<https://huggingface.co/Jackrong/Qwen3.5-9B-GLM5.1-Distill-v1>): a LoRA
    SFT of Qwen3.5-9B on a filtered subset of
    `Jackrong/GLM-5.1-Reasoning-1M-Cleaned`, Apache-2.0. Its card gives **no
    numeric benchmarks** in text, makes no security claims, and calls itself
    "an experimental test version".
  - Smaller ones, `yasserrmd/glm5.1-distill` (LFM2.5-1.2B) and
    `constructai/QwenGLM3.5-0.8B-GGUF`, were found only through a search
    summary (**unverified**, cards not opened).
- **None of these publish CyberGym, Exploit*, Terminal-Bench or SWE-bench
  numbers.** SFT on chat or reasoning traces copies the teacher's style, not
  its agentic exploit skill. Expect them to be well below GLM-4.7-Flash on
  agent work. This is an inference, not a measurement.

### Quantization methods (summary)

- **imatrix GGUF** (llama.cpp): "Compute an importance matrix for a model and
  given text dataset … Can be used during quantization to enhance the quality
  of the quantized models." The matrix is passed to `llama-quantize
  --imatrix` (<https://github.com/ggml-org/llama.cpp/blob/master/tools/imatrix/README.md>).
- **Unsloth Dynamic 2.0/3.0 GGUF** (the `UD-*` files above): picks a quant
  type per layer, uses imatrix calibration tuned toward agentic coding and
  chat, and is post-training only ("no QAT or QAD"). Its gains (">10% top-1
  better at the same size") are **self-reported**
  (<https://unsloth.ai/docs/basics/unsloth-dynamic-2.0-ggufs>).
- **EXL3** (ExLlamaV3): a QTIP-derived format for consumer GPUs with CPU
  offload for big MoEs. It lists GLM 4.7 Flash, GLM 5.2 and GLM 5.3-Flash
  (<https://github.com/turboderp-org/exllamav3>). It is mainly useful when
  most of the model fits in VRAM, which 6 GB does not allow for any of these.
- **AWQ / GPTQ / FP8 / NVFP4**: GPU-serving formats for vLLM and SGLang.
  The official GLM-5.3 weights already ship in FP8. A community NVFP4
  GLM-5.3-Flash exists (<https://huggingface.co/libertaidai/glm-5.3-flash-nvfp4>,
  not evaluated). NVFP4 needs Blackwell-class GPUs, and AWQ/GPTQ still need
  the whole model in VRAM. **Not applicable to a 6 GB Turing card.**
- **QAT** (quantization-aware training): Z.ai publishes no QAT GLM-5.x
  checkpoint, and Unsloth states its GLM quants are not QAT.

## 9. Non-GLM open-weight alternatives

Scope widened by the user: the model need not be GLM. Numbers below come from
each model's official card or announcement unless marked otherwise.
**No model in this section publishes a CyberGym or Cybench score on its
card.** The only CyberGym figures for open models are the comparison columns
in the GLM-5.3 card (section 2): DeepSeek-V4 Pro-0813 83.3, Kimi K3 80.0.
Terminal-Bench versions (2.0 vs 2.1) and SWE-bench variants (Verified vs Pro)
differ between rows and cannot be compared directly.

### Frontier-size models (rent or hosted only; none fit this PC)

| Model | Total / active | License | Published agentic / cyber numbers | Source |
| --- | --- | --- | --- | --- |
| Kimi K3 | 2.8T / 104B | Kimi K3 License | Terminal-Bench 2.1 88.3; no SWE-bench or cyber on card. CyberGym 80.0, ExploitBench 32.2 in the GLM-5.3 card | <https://huggingface.co/moonshotai/Kimi-K3> |
| DeepSeek-V4-Pro | 1.6T / 49B | MIT (per V4-Flash card family) | SWE-bench Verified 80.6, SWE Pro 55.4, Terminal Bench 2.0 67.9 (Max mode). CyberGym 83.3 (as "DeepSeek-V4 Pro-0813") in the GLM-5.3 card | <https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash> |
| DeepSeek-V4-Flash | 284B / 13B | MIT | SWE-bench Verified 79.0, SWE Pro 52.6, Terminal Bench 2.0 56.9 | <https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash> |
| MiniMax-M3 | ~428B / ~23B | minimax-community | SWE-bench Verified 80.5, SWE-bench Pro 59; Long-Horizon Terminal-Bench 2.0 46.9 (a different benchmark from Terminal-Bench) | <https://huggingface.co/MiniMaxAI/MiniMax-M3> |
| Qwen3.8-Flash-Next | 125B / 6B (180B stored incl. n-gram embedding and MTP, per secondary sources) | Qwen Community License 1.0 (secondary) | SWE-bench Pro 62.5 (aggregator, **unverified**) | <https://huggingface.co/models?author=Qwen&sort=created&search=Qwen3.8>, <https://benchlm.ai/models/qwen3-8-flash-next> |
| gpt-oss-120b | 117B / 5.1B (not re-checked; from the gpt-oss card family) | Apache 2.0 | SWE-bench Verified 62.4 (high). In OpenAI's preparedness evals, CTF results were "comparable" to o3 and "below our High capability threshold"; cyber range: "No model is able to solve any scenario unaided or with hints" | <https://arxiv.org/html/2508.10925> |

Qwen3.8-Flash-Next and gpt-oss-120b are the nearest to "PC-sized" in this
group, but their 4-bit weights (roughly 60-70 GB, an estimate from parameter
count) still exceed 32 GB of RAM.

### Models that fit this PC (≤ ~22 GB at 4-bit)

| Model | Total / active | License | Published coding numbers | Cyber numbers | 4-bit size | Speed class here (estimate) |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3.6-35B-A3B | 35B / 3B (MoE) | Apache-2.0 | SWE-bench Verified 73.4, SWE-bench Pro 49.5, Terminal-Bench 2.0 51.5 | none | UD-IQ4_XS 17.7 GB, UD-Q3_K_XL 16.8 GB, UD-Q4_K_XL 22.4 GB | ~5-15 t/s |
| Qwen3.8-27B | 27B dense | Apache-2.0 | SWE-bench Pro 61.7, Terminal Bench 2.1 73.0 | none | UD-IQ4_XS 14.3 GB, UD-Q4_K_M 16.5 GB | ~1.5-3 t/s (dense: every token reads all weights) |
| Devstral Small 2 | 24B dense | Apache 2.0 | SWE-bench Verified 68.0 | none | not checked (about 14 GB at Q4, an estimate from parameter count) | ~2-3 t/s |
| gpt-oss-20b | 21B / 3.6B (MoE) | Apache 2.0 | SWE-bench Verified 60.7 (high), 53.2 (medium) | the preparedness cyber evals cover 120b, not 20b | MXFP4 12.1 GB (official ggml-org GGUF; runs "within 16GB") | ~10-20 t/s |
| GLM-4.7-Flash | 30B / 3B (MoE) | MIT | SWE-bench Verified 59.2 | none | UD-Q4_K_XL 17.5 GB | ~5-15 t/s |
| Foundation-Sec-8B-Reasoning (Cisco) | 8B dense (Llama-3.1-8B base) | "other" (NOTICE.md) | none (not an agent or coding model) | CTI-MCQA 0.691, CTI-RCM 0.753, CTI-VSP 0.856 | not checked (about 5 GB at Q4; fits fully in 6 GB VRAM) | ~25-50 t/s on GPU |

Sources: <https://huggingface.co/Qwen/Qwen3.6-35B-A3B>,
<https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF>,
<https://huggingface.co/Qwen/Qwen3.8-27B>,
<https://huggingface.co/unsloth/Qwen3.8-27B-GGUF>,
<https://mistral.ai/news/devstral-2-vibe-cli/>,
<https://huggingface.co/openai/gpt-oss-20b>,
<https://huggingface.co/ggml-org/gpt-oss-20b-GGUF>,
<https://arxiv.org/html/2508.10925>,
<https://huggingface.co/zai-org/GLM-4.7-Flash>,
<https://huggingface.co/fdtn-ai/Foundation-Sec-8B-Reasoning>.

How the speed classes were estimated (none were measured):

- Generation speed is bounded by the bytes of weights read per token divided
  by memory bandwidth.
- The laptop's dual-channel DDR4 is assumed to give about 35-40 GB/s. It was
  not measured, because `dmidecode` needs root.
- The GTX 1660 Ti's GDDR6 is about 288 GB/s per NVIDIA's spec (not measured).
- MoE models with about 3B active read roughly 1.7-2 GB per token. Dense
  27B/24B models at Q4 read 14-16 GB per token.
- All of this assumes the NVIDIA driver mismatch (section 1) is fixed.

Security fine-tunes: the only one found with a public eval is Cisco's
Foundation-Sec-8B family. It is a CTI/SOC knowledge model (CVE→CWE mapping,
CVSS estimation, MCQA), not an agentic reverse-engineering model, and its
card lists no coding or tool-use results. No credible open security fine-tune
with CyberGym, Cybench or Exploit* numbers was found.

### Ranked: best that runs on this PC (agentic coding plus security reasoning)

1. **Qwen3.6-35B-A3B at UD-IQ4_XS (17.7 GB) or UD-Q3_K_XL (16.8 GB).** It
   has the strongest published agentic numbers among the fast (3B-active)
   models that fit: SWE-bench Verified 73.4, Terminal-Bench 2.0 51.5.
2. **Qwen3.8-27B at UD-IQ4_XS (14.3 GB).** Its published numbers are
   stronger (Terminal Bench 2.1 73.0, SWE-bench Pro 61.7), but it is dense,
   so expect only about 2 t/s here. Use it for single hard questions, not
   long agent loops.
3. **gpt-oss-20b at MXFP4 (12.1 GB).** It is the fastest and has the most
   RAM headroom beside the Darling containers. SWE-bench Verified is 60.7.
4. **Devstral Small 2 (24B dense).** SWE-bench Verified 68.0, but slow for
   the same dense-model reason as Qwen3.8-27B.
5. **GLM-4.7-Flash (UD-Q4_K_XL, 17.5 GB).** SWE-bench Verified 59.2. It is
   the only GLM that fits.
6. **Foundation-Sec-8B-Reasoning.** Use only as a side tool for CVE/CWE/CTI
   questions, not as the agent.

None of these has a published security-agent score. Their gap to GLM-5.3
(CyberGym 84.5) on exploit work is therefore unmeasured and is expected to be
large.

### Best if you rent GPUs

- **Strongest published cyber numbers among open weights: GLM-5.3 itself.**
  It has CyberGym 84.5 and ExploitBench 54.4, beating DeepSeek-V4 Pro (83.3)
  and Kimi K3 (80.0 / 32.2) on the GLM-5.3 card. Those numbers are reported
  by Z.ai.
  - The official FP8 weights are about 753B parameters, roughly 760 GB at one
    byte per parameter (arithmetic estimate).
  - That needs a node with well over 640 GB of GPU memory, for example
    8× H200 141 GB, rather than 8× H100 80 GB (estimate).
  - Unsloth's UD-IQ2_M (239 GB, about 245 GB of memory) fits a 256 GB
    CPU-RAM or unified-memory box, at the KLD cost shown in section 4.
- **Cheaper rental with an MIT license:** GLM-5.3-Flash FP8 (about 328 GB,
  secondary figure) on a multi-GPU node, or DeepSeek-V4-Flash (284B/13B,
  SWE-bench Verified 79.0). Neither publishes cyber numbers.
- For this project, a hosted GLM-5.3 subscription (section 10, item 4) is
  almost certainly cheaper than renting an 8× H200 node. This is an
  inference; rental prices were not checked.

## 10. Verdict for this machine

1. **GLM-5.3 locally: not viable.** The smallest quant needs about 223 GB of
   memory against about 32 GB here, roughly 7× too much. Streaming it from
   the HDD would take minutes per token (estimate).
2. **GLM-5.3-Flash locally: not viable for agent work.** It needs at least
   100 GB of memory at 1-bit, and the 1-bit KLD (top-1 70.9%) is in the range
   Unsloth itself warns against for tool calling. HDD-backed mmap would work
   in principle but be far too slow (estimate).
3. **What does run.** Among all vendors the best pick is Qwen3.6-35B-A3B
   (section 9 ranking), set up the same way as below. **If it must be a GLM:
   GLM-4.7-Flash, UD-Q4_K_XL (17.5 GB) or IQ4_XS (16.3 GB)**,
   under llama.cpp with `-ngl 99 --n-cpu-moe <N>` (attention and shared
   weights on the 1660 Ti, experts in RAM).
   - Fix the NVIDIA driver/library mismatch first; a reboot is needed for
     CUDA. CPU-only also works.
   - About 20 GB was available at the time of measurement, so running it
     beside the Darling containers will be tight. Q3_K_XL (13.8 GB) leaves
     more headroom.
   - Speed class **(estimate, not measured)**: about 3B active parameters at
     ~4.5 bits is ~1.7 GB of weights per token. Dual-channel DDR4 laptop
     bandwidth (~35-40 GB/s, not measured here) gives an upper bound of about
     20 t/s. Expect **~5-15 t/s generation** and slow prefill on long agent
     contexts.
   - Capability: a 30B-A3B model from the GLM-4.7 generation. It is fine for
     explaining gdb/strace output, small scripts and lookups. It is **not** a
     stand-in for GLM-5.3's measured CyberGym 84.5 or ExploitBench 54.4, and
     it publishes no security numbers of its own.
   - Downloads must go to `/mnt/DATA` (`.cache/large`), never the root disk.
     Load once into RAM; the HDD only slows startup.
4. **Option that best preserves capability: keep using hosted GLM-5.3.** That
   means either the current OpenCode Go Plus route or Z.ai's GLM Coding Plan
   (<https://docs.z.ai/devpack/overview>).
   - Lite starts at US$18/month, with Pro and Max above it.
   - GLM-5.3 and GLM-5.3-Flash are on all tiers.
   - Usage is credit-limited per 5 hours and per week.
   - It supports OpenCode, Claude Code and Codex.
   - Off-peak use is billed at 50%.
   - Pro and Max prices are not on that page. Secondary sources disagree
     (**unverified**:
     <https://emergent.sh/learn/glm-5-3-pricing>,
     <https://hyscaler.com/insights/glm-coding-plan-review>).
   Note that Z.ai's own coding plan is a hosted service under Z.ai's
   policies, like any API. It does not change what the model will accept.
5. **A local option with GLM-5.3-class capability would need** roughly 256 GB
   of unified memory or RAM, for UD-IQ2_M of GLM-5.3 (Unsloth's
   recommendation), or 128 GB for GLM-5.3-Flash UD-IQ3_XXS. Examples are a
   Mac Studio, 2× DGX Spark, or a server board with 256 GB+ DDR5.

## Sources

- <https://huggingface.co/zai-org/GLM-5.3>
- <https://huggingface.co/zai-org/GLM-5.3/blob/main/LICENSE>
- <https://huggingface.co/zai-org>
- <https://huggingface.co/models?author=zai-org&sort=modified&search=GLM>
- <https://huggingface.co/zai-org/GLM-5.3-Flash>
- <https://huggingface.co/zai-org/GLM-4.7-Flash>
- <https://huggingface.co/unsloth/GLM-5.3-GGUF>
- <https://unsloth.ai/docs/models/glm-5.3.md>
- <https://huggingface.co/unsloth/GLM-5.3-Flash-GGUF>
- <https://unsloth.ai/docs/models/glm-5.3-flash.md>
- <https://huggingface.co/unsloth/GLM-4.7-Flash-GGUF>
- <https://ollama.com/library/glm-4.7-flash>
- <https://unsloth.ai/docs/basics/unsloth-dynamic-2.0-ggufs>
- <https://github.com/ggml-org/llama.cpp/pull/27773>
- <https://github.com/ggml-org/llama.cpp/pull/27754>
- <https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md>
- <https://github.com/ggml-org/llama.cpp/blob/master/tools/imatrix/README.md>
- <https://github.com/kvcache-ai/ktransformers>
- <https://github.com/turboderp-org/exllamav3>
- <https://github.com/lyogavin/airllm>, <https://github.com/lyogavin/airllm/releases>, <https://github.com/lyogavin/airllm/issues?q=GLM>
- <https://github.com/SJTU-IPADS/PowerInfer>
- <https://docs.litellm.ai/docs/>, <https://docs.litellm.ai/docs/providers/openai_compatible>
- <https://huggingface.co/Jackrong/Qwen3.5-9B-GLM5.1-Distill-v1>
- <https://docs.z.ai/devpack/overview>
- Secondary or unverified: <https://gigazine.net/gsc_news/en/20260829-glm-5-3-open/>,
  <https://mer.vin/news/glm-5-3-ships-open-weights-after-two-weeks-as-an-api-only-model/?amp=1>,
  <https://www.datacamp.com/tutorial/ktransformers-tutorial>,
  <https://app.semanticdiff.com/gh/ngxson/llama.cpp/commit/796f41bedca8a786ab3eb5584cd97b7730b303d8>,
  <https://emergent.sh/learn/glm-5-3-pricing>,
  <https://hyscaler.com/insights/glm-coding-plan-review>,
  <https://huggingface.co/libertaidai/glm-5.3-flash-nvfp4>
