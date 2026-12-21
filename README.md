# font-ext.yazi

Preview the scripts a font can actually display. This Linux plugin reads the selected face with Fontconfig, checks every sample against its Unicode coverage and renders it with Pillow. The font file can stay uninstalled.

| Noto Sans CJK SC · face 3 of 10 | FiraCode Nerd Font |
| --- | --- |
| ![CJK preview with Chinese, Japanese and Korean samples](examples/cjk.png) | ![Code, Latin, private-use icons and Cyrillic samples](examples/nerd-font.png) |

## Installation

Requires the Yazi nightly APIs for scoped actions, file stats and time. Tested with [yazi-git cc02615c7](https://github.com/sxyazi/yazi/commit/cc02615c7cfba9371273e16b911bfa0776f55a16). Requires Python 3.10+, Pillow 10+, Fontconfig (`fc-query` and `fc-match`), and a terminal with Yazi image preview support. For scripts that require shaping, use a Pillow build with libraqm. The system sans-serif font draws the labels. The selected font draws the specimens.

On Arch Linux run

```sh
sudo pacman -S --needed fontconfig python python-pillow
ya pkg add sitiyou/font-ext
```

Add to `~/.config/yazi/init.lua`

```lua
require("font-ext"):setup {}
```

Add to `~/.config/yazi/yazi.toml` before other font rules. The extension match also catches fonts identified as generic binary files.

```toml
[[plugin.prepend_previewers]]
url = "*.{ttf,otf,ttc,otc,woff,woff2}"
run = "font-ext"

[[plugin.prepend_preloaders]]
url = "*.{ttf,otf,ttc,otc,woff,woff2}"
run = "font-ext"
```

Restart Yazi and hover a font. For TTC and OTC collections, press the keys bound to `seek` (by default `J` and `K`) to move one face at a time. To use Alt+j and Alt+k, merge the following bindings into `keymap.toml`. They also scroll other previews.

```toml
[mgr]
prepend_keymap = [
  { on = "<A-j>", run = "seek 5" },
  { on = "<A-k>", run = "seek -5" },
]
```

## Customization

Replace the empty setup call with any subset of these options.

```lua
require("font-ext"):setup {
  python = "python3",
  languages = { "zh-cn", "ja", "zh-tw", "ko", "en", "ru", "el", "ar", "he", "hi", "th" },
  max_languages = 4,
  samples = {
    ["zh-cn"] = "永和九年，岁在癸丑",
    ["zh-tw"] = "雲開月明，風過長橋",
    ja = "春の風に花が舞う",
    en = "The quick brown fox",
  },
  font_size = 104,
  foreground = "#192023",
  background = "#faf9f6",
  show_font_name = true,
  show_language = true,
}
```

- `languages` sets the candidates and breaks ranking ties. To add a language, include its key in this list and supply its text in `samples`. Each sample can have up to four lines and 120 characters. Use `\n` for line breaks.
- Font family hints such as SC, TC, JP and KR and Fontconfig language tags help rank CJK samples. Multiple regions share glyphs, so this ranking is a heuristic. A sample is only used if the face covers all its characters.
- The plugin can add `kana` for Japanese, `code` for monospaced fonts and `digits` for short Latin previews. Each has a customizable sample. Nerd Fonts can show private-use icons alongside code. Icon, emoji and subset fonts can show a grid sampled directly from the character map.
- `max_languages` limits all sections, including icon grids, to 1–10. `font_size` sets the primary size in pixels (24–180). Long samples shrink to fit. Color bitmap fonts use their native strike size.
- The cache separates faces and display settings. If you change the font libraries, clear stale previews using `ya cache clear`.
- The helper runs Python in isolated mode. If your shell uses a different virtual environment, set `python` to the absolute path of an interpreter with Pillow installed. WOFF, WOFF2 and color font support depend on the installed Fontconfig and FreeType builds.

## Development

Run `python3 -m unittest discover -s tests -v` with the dependencies above and an installed Latin sans-serif font. To inspect a specimen outside Yazi, run `python3 assets/preview.py /path/to/font.ttc preview.png 0`. The last argument is the zero-based face index.

Based on Yazi's [built-in font previewer](https://github.com/sxyazi/yazi/blob/v26.9.1/yazi-plugin/preset/plugins/font.lua). MIT licensed.
