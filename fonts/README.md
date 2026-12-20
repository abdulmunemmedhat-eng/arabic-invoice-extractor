# Fonts

`Amiri-Regular.ttf` and `Amiri-Bold.ttf` are the Amiri typeface by the Amiri
Project Authors (https://github.com/aliftype/amiri), licensed under the SIL
Open Font License 1.1 (see `OFL.txt`).

The font is bundled because the generator must draw Arabic without a network
call at runtime, and it needs a face that covers both Arabic (including the
presentation forms the shaper emits) and Latin letters. ReportLab does no font
fallback, so one complete face is simpler and more predictable than switching
between two.
