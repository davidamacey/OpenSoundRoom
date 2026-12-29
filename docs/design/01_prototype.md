# Step 0: GPU prototype results

Run on 2026-12-26 for [`00_plan.md`](00_plan.md) §8, on one RTX A6000 (48 GB), with the weights, revisions and source commits of §5. The prototype itself was throwaway.

**Result: go for both models.** ACE-Step 1.5 XL turbo and MOSS-SoundEffect v2.0 run through their official code with no network, a read-only root, read-only weights and a non-root user. Neither has been judged by ear yet: that is D5.

**How to read the numbers.** Each container had 8 CPU cores and 64 GB of memory. The host was busy with other work, so start and compile times are upper values, not benchmarks. No other new process used the card. Memory is the peak of our processes in `nvidia-smi`, sampled each second, so a shorter spike can be missed. Most cells are one or two runs.

## ACE-Step 1.5 XL turbo (music)

Its own API server (`acestep-api`), 8 steps, one track per job. Times are from submitting the job to the result.

| Mode | Container start until ready | First job (10 s) | 10 s | 30 s | 120 s | Peak memory |
| --- | --- | --- | --- | --- | --- | --- |
| Without the language model | 88 s | 9.5 s | 2.9 s | 2.8 s | 4.7 s | 14,014 MiB |
| With the 1.7B language model, fast backend | 141 to 150 s | 11.2 s | 4.3 s | 5.5 to 6.0 s | 11.2 to 11.5 s | 21,612 MiB |
| With the language model, PyTorch fallback | 195 s | 16.8 s | 10.9 s | 22 to 23 s | 66 to 68 s | 19,874 MiB |
| Without the language model, offloaded to CPU | 87 s | not run | not run | 13 to 15 s | not run | 11,244 MiB |

- **Length** was exact in every file (10, 30 and 120 s), 48 kHz stereo, about -11.9 to -16.5 LUFS, with peaks up to -0.4 dBTP.
- **Instrumental** is asked for with the lyrics `[Instrumental]`; the server also treats empty lyrics as instrumental. Whether voices still appear has not been checked by ear.
- **Seed:** without the language model, the same seed gave the same audio. With it, it did not.
- **A run cannot be stopped politely.** SIGTERM in mid-run was ignored for the 10 s allowed. After SIGKILL all memory was back in 1.7 s.

**Tempo**, measured with a beat tracker on 30 s tracks (two prompts, two seeds). Within 3 % of the tempo asked for, and in brackets when half or double time also counts:

| Asked | Without language model | Language model, PyTorch | Language model, fast backend |
| --- | --- | --- | --- |
| 90 BPM | 0 of 4 (3) | 2 of 4 (3) | 1 of 4 (2) |
| 120 BPM | 4 of 4 | 4 of 4 | 3 of 4 (3) |
| 140 BPM | 4 of 4 | 4 of 4 | 4 of 4 |

In total 26 of 36, or 31 of 36 with half and double time. The tracker itself can pick double time, so part of the 90 BPM result may be its reading.

## MOSS-SoundEffect v2.0 (effects)

The official Gradio demo first (it worked unchanged), then `MossSoundEffectPipeline`, 100 steps.

| Mode | Load | First sound | Later sounds | Peak memory |
| --- | --- | --- | --- | --- |
| Compiled, empty cache | 30 to 65 s | **246 to 435 s** | 13.5 to 14.0 s | 15,286 MiB |
| Compiled, filled cache | 30 s | 45 s | 13.6 s | 15,164 MiB |
| `TORCHDYNAMO_DISABLE=1` | 38 s | 32 s | 23.5 s | 18,282 MiB |

- Importing the package adds 24 to 41 s before the load.
- **A 10 s sound costs as much as a 30 s one:** the pipeline always makes 30 s and cuts it. `max_inference_seconds=10` brings a sound to 7.9 s, but it is a new shape and compiled for another 596 s.
- **Fewer steps are faster in proportion:** 50 steps 7.1 s, 25 steps 3.8 s. The quality difference has not been judged.
- **Output is mono**, 48 kHz, exact length. Levels vary widely (-9.7 to -31.8 LUFS) and several files reach 0 dBTP or just above, so loud results may be clipped.
- **After SIGKILL** all memory was back in 1.5 s. SIGTERM did nothing, as expected for a plain Python process running as PID 1.

## Against the plan's go or stop table

| Question | Answer | Consequence |
| --- | --- | --- |
| Does ACE-Step start offline? | Yes | keep its server; ComfyUI is not needed |
| Does the memory come back? | Yes, under 2 s after SIGKILL | the engine stops its child with SIGKILL after a short grace |
| Does MOSS need over 11 GB, or minutes to compile? | Both | A6000 only, with a persistent compile cache |
| Is the tempo often over 3 % off? | At 90 BPM yes, at 120 and 140 rarely | `bpm` stays a wish, always measured, as planned |
| Is a model rejected by ear? | Open | D5 |

## For lanes `engine-music` and `engine-effects`

- **Leases:** 16,000 MiB for ACE-Step without the language model, 24,000 MiB with it, 18,000 MiB for compiled MOSS, 20,000 MiB uncompiled. These are the measured peaks plus a margin.
- **Default without the language model.** It is faster, needs a third less memory and repeats a seed. Offer the language model only if the listening test shows it is worth it.
- **ACE-Step cannot use a read-only checkpoint folder:** it copies its `.py` files there and fails with `Errno 30`. What works is a writable `/app/checkpoints` with links to the `.safetensors` files and copies of the rest.
- **It also needs `/app/gradio_outputs` and `/app/.cache` writable, and `.cache` must allow execution.** Docker's tmpfs is `noexec` by default. The language model then falls back to PyTorch, about four times slower, with only a log line. The health route does not show it, so check the log or time a job.
- **Set `ACESTEP_NO_INIT=false`,** or the model loads on the first request and `/health` is green before it can work.
- **Never leave `ACESTEP_DOWNLOAD_SOURCE` on auto with a network:** it can fall back to ModelScope.
- **Keep MOSS's cache** with `TORCHINDUCTOR_CACHE_DIR` and `TRITON_CACHE_DIR` on a persistent, writable folder (40 MB). Fill it once at install or on first start and show that state in the app.
- **Level control belongs in the app:** the two models differed by up to 17 LU on the same prompt, and MOSS can reach full scale.
- **The Hugging Face organisation `ACE-Step` was renamed to `ACE-Music`;** the old names redirect. Put the new names in the registry.
- **Worker images** were 10 GB (ACE-Step) and 8.8 GB (MOSS).

## Not tested

Sound quality, two jobs at once, tracks over 120 s (one 600 s job was started only to be killed), the 4B language model, Stable Audio 3 (D3), and any card other than the A6000.

## Listening test (D5)

Ten prompts, five music and five effects, each made by both models with one fixed seed: 20 files named `<prompt>_A` and `<prompt>_B` in random order, with levels matched within each pair and tags removed. They are not fully blind: MOSS is mono, and for the door effect ACE-Step's shortest length is 10 s against 6 s. The key is kept in a separate folder.
