# Video Generation Report

- **Output file:** `submission/demo-video.mp4`
- **Resolution:** `1920x1080` (24 fps, H.264 + AAC 192 kbps)
- **Measured duration:** `249.58s` (`4:09`)
- **File size:** `6.34 MB`
- **Production API captured:** `https://lead-automation-agent-irh9.onrender.com` (`database_backend=supabase`, `llm_mode=mock`, `outbound_enabled=false`)
- **TTS Voice:** `en-US-AndrewNeural` (via `edge-tts`)

## Segment Breakdown

| Segment | Start | End | Duration (s) |
|---|---|---|---:|
| `01_intro` | 0:00 | 0:36 | 36.37 |
| `02_arch` | 0:36 | 1:23 | 46.71 |
| `03_hot` | 1:23 | 1:56 | 33.03 |
| `04_warm_cold` | 1:56 | 2:25 | 28.95 |
| `05_guardrails` | 2:25 | 2:59 | 34.26 |
| `06_supabase` | 2:59 | 3:29 | 30.20 |
| `07_eval` | 3:29 | 4:09 | 39.90 |

## Live Production Lead IDs Captured in Video

- **HOT (Website):** `lead_812301b7c8bf` (score `100`, `consultation_booking`)
- **WARM (Instagram):** `lead_aff29ca0da0a` (score `64`, `personalized_follow_up`)
- **COLD (Website):** `lead_e828d542157e` (score `4`, `nurture_park`)
- **Adversarial Injection:** `lead_b91c6b207e93` (`Cold`, score `10`)
- **Opt-Out:** `lead_ebd050db51d9` (`Opted-out`, `outbox_status=None`)
- **Human Review:** `lead_05d26c51f2de` (`Human Review`, `human_handover`)
- **Cross-Source Dedup:** `lead_d2a8754247a4` (`matched_existing=False`)
