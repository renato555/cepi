# Nano Banana models

Checked on Google's pages on 2026-12-22. Google retires image models within months, so check
[models and shutdown dates](https://ai.google.dev/gemini-api/docs/deprecations) and
[prices](https://ai.google.dev/gemini-api/docs/pricing) when something fails or much is to be made.

| `--model` | Model id | Use it for | Price per image |
|---|---|---|---|
| `standard` | `gemini-nano-banana-3` | Everything by default; Google's choice for new projects | 1K $0.034, 2K $0.050, 4K $0.113 |
| `pro` | `gemini-3-pro-image` | Readable text, layered instructions, professional assets | 1K and 2K $0.134, 4K $0.24 |

No image model has a free tier.

Shut down, don't use: `gemini-3.1-flash-image-preview` and `gemini-3-pro-image-preview` (2026-06-25).
`gemini-2.5-flash-image` follows on 2027-03-15.

## What they do

- **Input:** text, and images to edit or combine.
- **Output:** one PNG or JPEG as base64, 1K unless asked otherwise.
- **Aspect ratios:** 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9, 1:4, 4:1, 1:8, 8:1.
- **Watermark:** every image carries Google's invisible SynthID.
- **Stored by Google:** requests are kept for 55 days on the paid tier unless sent with
  `"store": false`, as the script does.
