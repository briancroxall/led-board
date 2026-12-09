# CoolLEDX Bluetooth protocol notes

What `ledsign.py` relies on. It's based on
[UpDryTwist/coolledx-driver](https://github.com/UpDryTwist/coolledx-driver), with the
details we confirmed against a real 96 × 16 7-colour sign (firmware 6) noted below.

## Discovery

- The advertised name is `CoolLEDX`. The phone app adds a suffix of its own (`CoolLEDX-786E`)
  that doesn't come from the sign's address.
- The sign advertises the 16-bit service `0xFFF0`.
- Manufacturer data, company key `0xCCBC`, has 11 bytes:
  `MAC(6) | height(1) | width(2, big-endian) | colour mode(1) | firmware(1)`.
  Example: `ff 00 00 01 f9 9a 10 00 60 01 06` = 16 high, 96 wide, colour mode 1
  (7-colour), firmware 6.
- **The sign stops advertising while a client is connected**, and it accepts only one
  connection at a time.

## GATT

- Service `0000fff0-…`, characteristic `0000fff1-…`, with properties
  `read, write-without-response, notify`.
- **Confirmed:** the characteristic doesn't support acknowledged writes. Write without
  response, split into packets of MTU − 3 bytes (MTU was 23, so 20-byte packets). The
  sign reassembles packets using the framing below.
- Subscribe to notifications on the same characteristic. The sign acknowledges each data
  chunk there.

## Framing

```
0x01 | escape( len16_be(payload) + payload ) | 0x03
```

Escaping applies inside the frame: `0x01 → 02 05`, `0x02 → 02 06`, `0x03 → 02 07`.

## Simple commands (payload = 2 bytes)

| Cmd | Meaning | Value |
|---|---|---|
| `0x06` | mode | 1 static, 2 left, 3 right, 4 up, 5 down, 6 snow, 7 picture, 8 laser |
| `0x07` | speed | 0–255 |
| `0x08` | brightness | 0–255 (untested here) |
| `0x09` | display on/off | 1 / 0 |

## Bulk data (text, image, animation)

The data is split into 128-byte chunks. Each chunk is sent as its own frame:

```
cmd | 00 | total_len16 | chunk_index16 | chunk_len8 | data… | xor(all bytes after cmd)
```

`cmd` is `0x02` for text, `0x03` for image and `0x04` for animation.

**Confirmed:** the sign acknowledges every chunk with a notification whose payload is
`cmd 00 00 <chunk_index_lo> 00`, where the last byte is `00` on success.

### Pixel packing

Pixels are packed one column at a time, left to right. Within a column, each byte holds 8
rows, with the top pixel in the most significant bit. With 16 rows that's 2 bytes per
column. There is one *bit-plane* per colour: all red bytes, then all green, then all blue.
So each LED's R, G and B are on or off, giving 7 colours plus black.

### Text (`0x02`)

```
24 × 00 | n_chars(1) | 80 bytes of char metadata (0x30 per char, zero-padded)
        | pixel_len16 | R plane | G plane | B plane
```

The sign displays the *pixels*; the character bytes don't seem to matter. The image can
be wider than the panel (the motion mode scrolls it). **Confirmed** working, and it's also
what this project uses to send still pictures.

### Animation (`0x04`)

```
24 × 00 | n_frames(1) | delay16 | R planes of all frames | G … | B …
```

Every frame must be exactly panel-sized. **Confirmed** with 6 and 31 frames. Not yet
known: the unit of `delay` (milliseconds is assumed) and the maximum frame count.

## Throughput

About 400 bytes/s with 20-byte packets and per-chunk acknowledgements. A 96 × 16 frame is
576 bytes, so a 31-frame animation takes around 30–40 s to send.
