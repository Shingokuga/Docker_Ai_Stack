> **Portée** : ces règles valent pour les workflows Qwen (`modifier_image`, repli `image-qwen-2-1.json`). Le générateur d'images par défaut est MiniMax H3 Image : voir la skill `minimax-h3-image-prompting` (anglais, pas de chinois).

## Language: Chinese (mandarin simplified)

Qwen-Image 2.1 is built by Alibaba and the CLIP text encoder is `qwen3vl_8b_bf16` (Qwen3-VL, natively Chinese). Prompts written in Chinese produce dramatically better results than English:

- Scene composition is more accurate (elements placed where described).
- Text/UI in the rendered image matches the prompt intent.
- The model "understands" spatial relationships expressed in Chinese.

Write the **scene description** in Chinese. The prompt is a single flowing paragraph, no markers (`[]`, `S1:`/`S2:`, `|`), no line breaks inside the paragraph.

## Hyper-specificity: list every element

Generic descriptions produce generic results. For every element visible in the scene, describe:

- **Position** (spatial: top-left, center, bottom-right quadrant, etc.)
- **Color** (explicit: 深灰色, 暖琥珀色, 冷蓝白色 — not just "dark" or "warm")
- **Form / shape** (geometric: 圆形, 长方形, 六边形, etc.)
- **Quantity** (4根手指, 5条主裂纹, 4个导航图标)
- **Material / texture** (if relevant: 玻璃, 塑料, 丝绸, 亚光, etc.)
- **Lighting** (source, direction, temperature in Kelvin, shadow behavior)
- **State** (新/旧/破损/干净/凌乱)

Tested with a scene containing 6+ distinct visual elements (phone screen, hands, fractures, background tiles, light source, reflections). The hyper-specific Chinese prompt rendered all elements correctly. A generic short prompt rendered only 2–3.

## Inscriptions: Chinese describes the scene, text stays in original language

When the image must show specific text/numbers/inscriptions (UI labels, amounts, timestamps), the rule is:

- The **scene description** is in Chinese.
- The **text that must appear rendered in the image** is written in its original language and format, inside single quotes.

Examples:

| Rendered element | In the prompt |
|---|---|
| App UI label (French) | `'Mon Compte'` |
| Amount (euros) | `'1 400 000,00 €'` |
| Timestamp | `'14:32'` |
| IBAN partial | `'FR76 ••• ••• 4521'` |
| Transaction rows | `'VIREMENT REÇU • 12/10'`, `'+12 500,00 €'` |

Never translate the rendered text into Chinese in the prompt. The model renders it as-is in the image.

## denoise for i2i: 0.9 to 0.95

- `< 0.85`: copies too much of the source image (background, composition). The prompt's environment reshapes barely register.
- `0.9–0.95`: character identity preserved, environment reshapes to the prompt. Tested sweet spot.
- `1.0`: regenerates from scratch, identity drifts, loses the reference character's face.

The general "0.6 sweet spot" advice (see `comfyui-i2i-vs-t2i-workflow`) does not apply to Qwen-Image 2.1.

## JSON submission: single quotes for text content

When submitting to ComfyUI's `/prompt` endpoint, the `image_prompt` field is a JSON string. Unescaped double quotes (`"`) in the prompt break the JSON parser and the run fails silently with a parse error. The prompt never reaches the sampler.

Use **single quotes** (`'...'`) for any text content in the prompt. Or omit quotes entirely and use prose structure. Never use unescaped double quotes.

Example (wrong — breaks JSON):

```json
{"image_prompt": "app header \"Mon Compte\" in bold"}
```

Example (correct):

```json
{"image_prompt": "app header 'Mon Compte' in bold"}
```

Or even better, no quotes:

```json
{"image_prompt": "app header reading Mon Compte in bold"}
```

## Prompt structure

Single flowing Chinese paragraph. The skeleton:

```
<角色描述> <动作>，<构图>. <场景空间 + 2-3 元素>. <光线与氛围>. <表情>. <色调>. <style overlay>
```

Style overlay (always exact, at the end — never modify):

```
干净的卡通插画风格，锐利黑色外轮廓线（线宽2-3px），扁平色块无渐变，人物参考一致性绝对保持，半写实比例（头身比约1:7），分镜构图感。
```

Length: 120–300 字 (characters). Go up to 350 for complex UI/inscription scenes. Below 80 is too vague.

## References

- Model family wiring (CLIP / VAE / UNET / text-encoder matching): `qwen-image-comfyui-model-family`
- i2i vs t2i wiring (LoadImage → VAEEncode → KSampler chain): `comfyui-i2i-vs-t2i-workflow`
- VLM-enhanced scene generation (product → scene, VLM writes the prompt): `comfyui-vlm-scene-generation`
