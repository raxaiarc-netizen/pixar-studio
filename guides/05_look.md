# 5. The look

`build` gives every shot the look by itself. You normally do nothing here.

Raw AI video is crisp, contrasty and pink. The reels that work are soft, warm and glowing. The look was fitted shot by shot against such a reel:
1. **Softer detail:** fine texture down, edges stay.
2. **Glow:** bright lights bloom a little, slightly warm. Large white areas glow less.
3. **Tone:** open shadows, bright middle, soft whites (never pure white).
4. **Colour:** skin from pink to golden peach, everything a little warmer, slightly less colour.
5. **A trace of grain**, so the sky does not show bands. No vignette.

`build` compares our clips with the reference and sets warmth, skin tone, colour strength, softness and glow for this reel. A set that is already warm does not get warmer.

- Shots with `frame_text` or an app screen get half the strength, so the text stays sharp.
- If our set is darker than the reference, the middle tones are lifted a little by themselves.

## Change it (in plan.json)
| the user says | write |
|---|---|
| too soft, too much glow | `"look": {"strength": 0.6}` |
| too dark | `"look": {"lift": 5}` (0 to 8) |
| too yellow | `"look": {"params": {"warm_b": 1.0}}` |
| no look at all | `"look": {"strength": 0}` |

For a style that is not warm 3D (for example a dark hand-drawn cartoon) use strength 0 and change `style` at the top of the plan.
