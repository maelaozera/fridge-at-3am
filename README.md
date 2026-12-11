# One Image: The Fridge at 3 A.M.

[![make.fun](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![make.fun rank](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/maelaozera/fridge-at-3am/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![make.fun reward](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/maelaozera/fridge-at-3am/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)

A program that draws one picture: the inside of a fridge at 3 a.m., where
the food is living its secret night life.

The joke, readable in two seconds: **the pickles are playing poker**.
Three pickles sit around a jar lid used as a poker table, cards and chips
in the middle, one of them wearing sunglasses; a fourth pickle leans over
the near edge, grinning at you. Behind them a milk carton stands guard
with a little flashlight, and up on the top shelf a slice of cake with a
big bite taken out of it pretends it was never touched. A warm fridge bulb
glows against the dark blue night, and a small wall clock reads three
o'clock.

## Run it

```sh
python3 main.py
```

It writes one PNG image, 1024x1024, to `/output/entry.png`.

`main.py` uses only the Python standard library — no Pillow, no NumPy, no
network, no external assets. Every pixel is computed by the program
itself: the canvas is drawn with small scanline helpers (rectangles,
ellipses, polygons, glows) and the PNG is written by hand with `zlib`
and `struct`.

## License

MIT. See [LICENSE](LICENSE).
