# Nano Banana Models Reference

## Model Comparison

| Model | API ID | Speed | Quality | Best For |
|---|---|---|---|---|
| **Nano Banana 2** | `gemini-3.1-flash-image-preview` | Fast | High | Default choice. General generation, photo editing, icons, product shots. |
| **Nano Banana Pro** | `gemini-3-pro-image-preview` | Slow | Highest | Text in images, complex multi-step instructions, professional assets. |
| **Nano Banana** | `gemini-2.5-flash-image` | Fast | Medium | Legacy/budget. Prefer Nano Banana 2 when possible. |

## When to Use Pro vs Flash

Use **Nano Banana Pro** when:
- The image must contain readable text (headlines, labels, UI mockups)
- The prompt has many layered or conditional requirements
- The user explicitly asks for "high quality" or "professional" output
- Multiple revision rounds are expected and fidelity matters

Use **Nano Banana 2 (Flash)** for everything else — it's faster, has higher rate limits, and produces excellent results for most use cases.

## Rate Limits (free tier, as of early 2026)

| Model | RPM | RPD |
|---|---|---|
| Nano Banana 2 | 10 | 1,500 |
| Nano Banana Pro | 2 | 50 |

Paid tier limits are significantly higher. Check https://ai.google.dev/gemini-api/docs/rate-limits for current values.

## Capabilities

- **Input modalities**: Text, images (JPEG, PNG, WebP, HEIC, HEIF), up to 8 images per request
- **Output**: PNG images, inline base64 encoded in the response
- **Max output resolution**: 4K (Nano Banana 2), up to 8K (Nano Banana Pro)
- **Watermarking**: All generated images include an invisible SynthID watermark
- **Commercial use**: Permitted under Gemini API terms

## Aspect Ratio Tips

Nano Banana infers aspect ratio from the prompt — no explicit parameter needed. Be explicit in the prompt:
- `"16:9 landscape"` → widescreen
- `"9:16 portrait"` → phone wallpaper
- `"square 1:1"` → social media post
- `"2:3 portrait"` → book cover / magazine

## Pricing

Check current pricing at https://ai.google.dev/gemini-api/docs/pricing. As of early 2026, image generation is billed per image output, with Nano Banana Pro costing ~10x more than Nano Banana 2.
