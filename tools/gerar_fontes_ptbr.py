"""Gera as 24 fontes PT-BR a partir do .data ORIGINAL do jogo (v1.03).

As fontes antigas foram descartadas. Este gerador:
- le somente `original files/ShantaeCurse.data` (ou SHANTAE_ORIGINAL_DATA);
- preserva todos os glifos originais byte a byte;
- compoe os glifos que faltam (Ã, Õ, ã, õ e, nos botoes coloridos, J, Ç, Õ)
  a partir dos bitmaps ORIGINAIS da propria fonte (letra-base + til original
  de ñ/Ñ, cedilha original de ç, J original da familia UiNormal*), para manter
  exatamente o mesmo traco, peso e antialiasing do resto da fonte;
- codifica cada bitmap 4bpp no formato RLE comprimido nativo dos arquivos
  .font (o mesmo decodificado pelo jogo);
- usa as metricas dos glifos originais equivalentes (ex.: á para ã) para
  encaixar cada glifo novo no mesmo espacamento/altura do original.

Uso:
  python tools/gerar_fontes_ptbr.py --out locales/pt-BR/fonts
  python tools/gerar_fontes_ptbr.py --out reports/fontes_novas_teste --preview reports/fontes_novas_preview.png
"""
from __future__ import annotations

import argparse
import collections
import math
import statistics
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / "pipeline").is_dir():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from pipeline.databuild import load_index, inflate_raw
from pipeline.volbuild import parse_vol, read_entry

FONT_MAGIC = 0xBAF8A21A

DIALOG_FONTS = [
    "Conversation.font",
    "Credits0.font",
    "Credits1.font",
    "FileSelectBanner.font",
    "FileSelectBanner2.font",
    "FileSelectButton.font",
    "HudBanner.font",
    "IntroSequence.font",
    "IslandSelectBanner.font",
    "PirateMode.font",
    "UiNormal.font",
    "UiNormal2.font",
    "UiNormalSmaller.font",
    "UiNormalSmaller2.font",
    "UiNormalSmaller3.font",
    "UiNormal_Half.font",
    "UiSmall.font",
]
BOSS_FONT = "BossName.font"
BUTTON_FONTS = [
    "UiColorButton.font",
    "UiColorButton2.font",
    "UiColorButton3.font",
    "UiColorButton4.font",
    "UiColorButton5.font",
    "UiColorButton6.font",
]
TARGETS = {name: [0xE3, 0xF5, 0xC3, 0xD5] for name in DIALOG_FONTS}
TARGETS[BOSS_FONT] = [0xE3]
for _name in BUTTON_FONTS:
    TARGETS[_name] = [0x4A, 0xC7, 0xD5]

BUCKETS_32 = {0xC3: 27, 0xD5: 23, 0xE3: 19, 0xF5: 26}
BUCKETS_4 = {0x4A: 0, 0xC7: 2, 0xD5: 3}

# Referencias originais (mesmo desenho-base + acento existente no jogo).
# Cada tupla: codepoints de referencia em ordem de preferencia, base, desenho, acento.
ACCENT_REFS = {
    0xE3: ([0xE1, 0xE2, 0xE0], 0x61, "a", "tilde"),
    0xF5: ([0xF3, 0xF4], 0x6F, "o", "tilde"),
    0xC3: ([0xC1, 0xC2, 0xC0], 0x41, "A", "tilde"),
    0xD5: ([0xD3, 0xD4], 0x4F, "O", "tilde"),
}

S = 8  # supersampling da arte vetorial


def load_original_fonts(data_path: Path) -> dict[str, bytes]:
    raw = data_path.read_bytes()
    names, _A, C, _D, E = load_index(raw)
    bi = names.index("Boot.vol")
    boot = inflate_raw(raw[E[bi]:E[bi] + C[bi]])
    _hdr, entries = parse_vol(boot)
    return {
        e["name"]: read_entry(boot, e)
        for e in entries
        if e["name"].lower().endswith(".font")
    }


def parse_font(d: bytes):
    if len(d) < 44 or struct.unpack_from("<I", d, 0)[0] != FONT_MAGIC:
        raise ValueError("font com magic invalido")
    cnt = struct.unpack_from("<H", d, 6)[0]
    go = struct.unpack_from("<I", d, 0x14)[0]
    t2 = struct.unpack_from("<I", d, 0x28)[0]
    i0 = struct.unpack_from("<I", d, 0x0C)[0]
    i1 = struct.unpack_from("<I", d, 0x10)[0]
    lut = list(struct.unpack_from("<%dH" % ((i1 - i0) // 2), d, i0))
    recs = [struct.unpack_from("<I6hI", d, go + 20 * i) for i in range(cnt)]
    secs = [struct.unpack_from("<hhhhI", d, t2 + 12 * i) for i in range(cnt)]
    offs = sorted(set(
        [r[7] for r in recs if r[7]]
        + [s[4] for s in secs if s[4]]
    ))
    nxt = {offs[i]: (offs[i + 1] if i + 1 < len(offs) else len(d)) for i in range(len(offs))}
    items = []
    for i, r in enumerate(recs):
        mo = r[7]
        so = secs[i][4]
        items.append({
            "code": r[0],
            "mf": tuple(r[1:7]),
            "sf": tuple(secs[i][:4]),
            "mb": d[mo:nxt[mo]] if mo else b"",
            "sb": d[so:nxt[so]] if so else b"",
        })
    gap = d[go + cnt * 20:t2]
    return items, lut, i0, go, gap


def build_font(d: bytes, items: list[dict], lut: list[int], i0: int, go: int, gap: bytes) -> bytes:
    n = len(items)
    main_end = go + n * 20
    new_t2 = main_end + len(gap)
    cur = new_t2 + n * 12
    recs = bytearray()
    secs = bytearray()
    data = bytearray()
    for it in items:
        mo = cur if it["mb"] else 0
        cur += len(it["mb"])
        data += it["mb"]
        so = cur if it["sb"] else 0
        cur += len(it["sb"])
        data += it["sb"]
        recs += struct.pack("<I6hI", it["code"], *it["mf"], mo)
        secs += struct.pack("<hhhhI", *it["sf"], so)
    out = bytearray(d[:go])
    struct.pack_into("<H", out, 6, n)
    struct.pack_into("<%dH" % len(lut), out, i0, *lut)
    struct.pack_into("<I", out, 0x24, main_end)
    struct.pack_into("<I", out, 0x28, new_t2)
    out += recs + gap + secs + data
    return bytes(out)


# ---------------------------------------------------------------------------
# Desenho vetorial proprio (coordenadas normalizadas 0..1 dentro da caixa)
# ---------------------------------------------------------------------------

def _bezier(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0]
        y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]
        pts.append((x, y))
    return pts


def _stroke(draw, pts, width, fill=255):
    if len(pts) < 2:
        return
    w = max(1, int(round(width)))
    draw.line([(float(x), float(y)) for x, y in pts], fill=fill, width=w, joint="curve")
    r = w / 2.0
    for x, y in (pts[0], pts[-1]):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _ellipse_ring(draw, cx, cy, rx, ry, width, fill=255):
    w = max(1, int(round(width)))
    draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=fill, width=w)


def _arc_pts(cx, cy, rx, ry, a0, a1, n=64):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def render_letter(letter: str, w: int, body_h: int, bold: bool) -> np.ndarray:
    """Renderiza a letra-base (bool) em alta resolucao (w*S x body_h*S)."""
    W, H = w * S, body_h * S
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    t = (0.215 if bold else 0.155) * H
    t = min(t, 0.30 * min(W, H))

    def P(x, y):
        return (x * W, y * H)

    if letter == "a":
        # 'a' de um andar, traco grosso arredondado (estilo desenho a mao)
        cx, cy = 0.42 * W, 0.62 * H
        _ellipse_ring(dr, cx, cy, 0.30 * W, 0.27 * H, t)
        _stroke(dr, [P(0.78, 0.25), P(0.78, 0.85), P(0.80, 0.93), P(0.86, 0.93)], t)
        # leve gancho no topo para dar o desenho manuscrito
        _stroke(dr, [P(0.60, 0.18), P(0.70, 0.10), P(0.80, 0.13)], t * 0.92)
    elif letter == "o":
        _ellipse_ring(dr, 0.50 * W, 0.54 * H, 0.36 * W, 0.37 * H, t)
    elif letter == "A":
        _stroke(dr, [P(0.09, 0.94), P(0.48, 0.07), P(0.51, 0.07), P(0.91, 0.94)], t)
        _stroke(dr, [P(0.23, 0.65), P(0.78, 0.65)], t * 0.90)
    elif letter == "O":
        _ellipse_ring(dr, 0.50 * W, 0.50 * H, 0.39 * W, 0.41 * H, t)
    elif letter == "C":
        pts = _arc_pts(0.50 * W, 0.50 * H, 0.39 * W, 0.40 * H, 42, 318, 72)
        _stroke(dr, pts, t)
    elif letter == "J":
        # haste a direita descendo e gancho para a esquerda
        pts = [P(0.64, 0.06), P(0.64, 0.55)]
        pts += _bezier(P(0.64, 0.55), P(0.64, 0.82), P(0.56, 0.94), P(0.37, 0.94), 28)
        pts += _bezier(P(0.37, 0.94), P(0.27, 0.94), P(0.20, 0.86), P(0.18, 0.76), 16)
        _stroke(dr, pts, t)
        _stroke(dr, [P(0.46, 0.06), P(0.74, 0.06)], t * 0.72)
    else:
        raise ValueError(letter)
    return np.asarray(img) > 127


def draw_tilde(canvas: Image.Image, w: int, extra: int, body_h: int, bold: bool):
    dr = ImageDraw.Draw(canvas)
    W = w * S
    E = extra * S
    Hbody = body_h * S
    weight = max(1.0, min(0.16 * Hbody, 0.32 * E))
    amp = max(1.2 * S, 0.17 * E)
    cy = E * 0.52
    x0, x1 = 0.20 * W, 0.80 * W
    pts = []
    for i in range(41):
        u = i / 40.0
        x = x0 + (x1 - x0) * u
        y = cy - amp * math.sin(2.0 * math.pi * u)
        pts.append((x, y))
    _stroke(dr, pts, weight)


def draw_cedilla(canvas: Image.Image, w: int, body_h: int, extra: int, bold: bool):
    dr = ImageDraw.Draw(canvas)
    W = w * S
    Hbody = body_h * S
    E = extra * S
    weight = max(1.0, min(0.135 * Hbody, 0.40 * E))
    # comeca no pe da letra e desce em curva para a esquerda
    p0 = (0.54 * W, Hbody - 0.02 * Hbody)
    p1 = (0.52 * W, Hbody + 0.35 * E)
    p2 = (0.47 * W, Hbody + 0.72 * E)
    p3 = (0.31 * W, Hbody + 0.77 * E)
    pts = _bezier(p0, p1, p2, p3, 30)
    # pequeno gancho final para cima
    pts += _bezier(p3, (0.25 * W, Hbody + 0.80 * E), (0.22 * W, Hbody + 0.68 * E), (0.25 * W, Hbody + 0.57 * E), 12)
    _stroke(dr, pts, weight)


def make_glyph_art(letter: str, w: int, h: int, body_h: int, kind: str, bold: bool):
    """Retorna (mask_hi_main, mask_hi_sec_sem_contorno) para o glifo completo."""
    W, H = w * S, h * S
    canvas = Image.new("L", (W, H), 0)
    if kind == "top_accent":
        extra = h - body_h
        body = render_letter(letter, w, body_h, bold)
        arr = np.asarray(canvas).copy()
        y0 = extra * S
        arr[y0:y0 + body_h * S, 0:w * S] = (body.astype(np.uint8) * 255)
        canvas = Image.fromarray(arr, "L")
        draw_tilde(canvas, w, extra, body_h, bold)
    elif kind == "cedilla":
        extra = h - body_h
        body = render_letter(letter, w, body_h, bold)
        arr = np.asarray(canvas).copy()
        arr[0:body_h * S, 0:w * S] = (body.astype(np.uint8) * 255)
        canvas = Image.fromarray(arr, "L")
        draw_cedilla(canvas, w, body_h, extra, bold)
    elif kind == "plain":
        body = render_letter(letter, w, h, bold)
        canvas = Image.fromarray((body.astype(np.uint8) * 255), "L")
    else:
        raise ValueError(kind)
    return np.asarray(canvas) > 127


def downsample_alpha(mask: np.ndarray, w: int, h: int, scale: int = S) -> np.ndarray:
    a = mask.astype(np.float32).reshape(h, scale, w, scale).mean(axis=(1, 3))
    return np.clip(np.rint(a * 15.0), 0, 15).astype(np.uint8)


def dilate_disk(mask: np.ndarray, radius: int) -> np.ndarray:
    """Dilatacao euclidiana (disco) via convolucao FFT."""
    if radius <= 0:
        return mask.copy()
    R = radius
    yy, xx = np.ogrid[-R:R + 1, -R:R + 1]
    disk = ((xx * xx + yy * yy) <= R * R).astype(np.float32)
    H, Wd = mask.shape
    k = 2 * R + 1
    fh = H + k - 1
    fw = Wd + k - 1
    nfh = 1 << (fh - 1).bit_length()
    nfw = 1 << (fw - 1).bit_length()
    fm = np.fft.rfft2(mask.astype(np.float32), s=(nfh, nfw))
    fd = np.fft.rfft2(disk, s=(nfh, nfw))
    conv = np.fft.irfft2(fm * fd, s=(nfh, nfw))
    return conv[R:R + H, R:R + Wd] > 0.5


def make_sec_mask(main_mask: np.ndarray, w: int, h: int, sw: int, sh: int, r: int) -> np.ndarray:
    """Coloca o glifo principal na caixa do contorno e dilata pelo raio r."""
    mx = max(0, (sw - w) // 2)
    my = max(0, (sh - h) // 2)
    canvas = np.zeros((sh * S, sw * S), dtype=bool)
    mh, mw = main_mask.shape
    y1 = min(canvas.shape[0], my * S + mh)
    x1 = min(canvas.shape[1], mx * S + mw)
    canvas[my * S:y1, mx * S:x1] = main_mask[:y1 - my * S, :x1 - mx * S]
    # se a sobra for impar, centraliza o resto do espaco no outro lado
    if (sw - w) % 2 == 1 and mx * 2 + w < sw:
        # pequeno deslocamento de meio pixel nao e necessario; mantem margem esquerda
        pass
    dial = dilate_disk(canvas, r * S)
    return dial


def pack_rle(grid: np.ndarray) -> bytes:
    """Codifica o bitmap 4bpp no formato RLE comprimido nativo dos .font.

    O decodificador do jogo le uma sequencia de nibbles (low nibble primeiro)
    em ciclos de 4 fases: 0=corrida de 0, 1=literais, 2=corrida de 15 (F),
    3=literais. Cada fase comeca por um comprimento em base 8, com o bit 8
    (continuacao) ligado nos digitos que nao sao o ultimo.
    """
    pix = [int(x) for x in grid.reshape(-1)]
    nibs = []

    def emit_len(v):
        if v == 0:
            digits = [0]
        else:
            digits = []
            while v:
                digits.append(v & 7)
                v >>= 3
            digits.reverse()
        for idx, d in enumerate(digits):
            nibs.append(d | (8 if idx < len(digits) - 1 else 0))

    i, n = 0, len(pix)
    while i < n:
        j = i
        while j < n and pix[j] == 0:
            j += 1
        emit_len(j - i)
        i = j
        if i >= n:
            break

        j = i
        while j < n and pix[j] not in (0, 15):
            j += 1
        emit_len(j - i)
        nibs.extend(pix[i:j])
        i = j
        if i >= n:
            break

        j = i
        while j < n and pix[j] == 15:
            j += 1
        emit_len(j - i)
        i = j
        if i >= n:
            break

        j = i
        while j < n and pix[j] != 0:
            j += 1
        emit_len(j - i)
        nibs.extend(pix[i:j])
        i = j

    if len(nibs) % 2:
        nibs.append(0)
    return bytes(nibs[2 * k] | (nibs[2 * k + 1] << 4) for k in range(len(nibs) // 2))


def unpack_rle(blob: bytes, w: int, h: int) -> np.ndarray:
    """Decodifica um bitmap 4bpp no RLE nativo (inverso de pack_rle)."""
    n = w * h
    nibbles = []
    for b in blob:
        nibbles.append(b & 0xF)
        nibbles.append((b >> 4) & 0xF)
    out = []
    p = 0
    phase = 0

    def read_len():
        nonlocal p
        v = 0
        while True:
            nib = nibbles[p]
            p += 1
            v = (v << 3) | (nib & 7)
            if not (nib & 8):
                break
        return v

    while len(out) < n:
        N = read_len()
        if phase == 0:
            out.extend([0] * N)
        elif phase == 1:
            out.extend(nibbles[p:p + N])
            p += N
        elif phase == 2:
            out.extend([15] * N)
        else:
            out.extend(nibbles[p:p + N])
            p += N
        phase = (phase + 1) & 3
    return np.array(out[:n], dtype=np.uint8).reshape(h, w)


# ---------------------------------------------------------------------------
# Composicao dos glifos novos a partir dos bitmaps originais da mesma fonte
# ---------------------------------------------------------------------------

def decode_glyph_alpha(it: dict) -> np.ndarray:
    w, h = int(it["mf"][0]), int(it["mf"][1])
    if not it.get("mb") or w <= 0 or h <= 0:
        return np.zeros((max(h, 0), max(w, 0)), dtype=np.uint8)
    return unpack_rle(it["mb"], w, h)


def resize_alpha(alpha: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    new_w, new_h = int(new_w), int(new_h)
    if new_w <= 0 or new_h <= 0:
        return np.zeros((max(new_h, 0), max(new_w, 0)), dtype=np.uint8)
    if alpha.shape == (new_h, new_w):
        return alpha.copy()
    img = Image.fromarray(np.clip(alpha.astype(np.float32) * 17.0, 0, 255).astype(np.uint8), "L")
    img = img.resize((new_w, new_h), Image.LANCZOS)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return np.clip(np.rint(arr * 15.0), 0, 15).astype(np.uint8)


def tight_alpha(a: np.ndarray):
    ys, xs = np.nonzero(a)
    if len(xs) == 0:
        return None
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], int(ys.min()), int(xs.min())


def extract_top_accent(acc_it: dict, acc_base_it: dict):
    """Recorta o acento superior (ex.: til de ñ/Ñ) de um glifo original."""
    full = decode_glyph_alpha(acc_it)
    top_h = full.shape[0] - int(acc_base_it["mf"][1])
    if top_h <= 0:
        top_h = max(1, full.shape[0] // 2)
    top = full[:top_h]
    tb = tight_alpha(top)
    if tb is None:
        raise ValueError("acento superior vazio em U+%04X" % acc_it["code"])
    acc, y0, _x0 = tb
    gap_src = max(0, top_h - (y0 + acc.shape[0]))
    return acc, gap_src, top_h


def extract_bottom_accent(acc_it: dict, acc_base_it: dict):
    """Recorta a cedilha inferior (ex.: ç) de um glifo original."""
    full = decode_glyph_alpha(acc_it)
    body_h = min(int(acc_base_it["mf"][1]), full.shape[0])
    bot = full[body_h:]
    tb = tight_alpha(bot)
    if tb is None:
        raise ValueError("acento inferior vazio em U+%04X" % acc_it["code"])
    acc, y0, x0 = tb
    src_extra = full.shape[0] - body_h
    gap_src = max(0, y0)
    return acc, x0, gap_src, src_extra


def compose_top_accent(base_it: dict, ref_it: dict, acc_it: dict, acc_base_it: dict):
    """Letra-base original + acento superior original (til de ñ/Ñ) na caixa de referencia."""
    base = decode_glyph_alpha(base_it)
    W, H = int(ref_it["mf"][0]), int(ref_it["mf"][1])
    if base.shape[1] > W or base.shape[0] > H:
        base = resize_alpha(base, min(base.shape[1], W), min(base.shape[0], H))
    bh, bw = base.shape[0], base.shape[1]
    acc, gap_src, src_extra = extract_top_accent(acc_it, acc_base_it)
    ah, aw = acc.shape
    src_base_w = max(1, int(acc_base_it["mf"][0]))
    E = H - bh
    if E <= 0:
        raise ValueError("sem espaco vertical para acento U+%04X" % ref_it["code"])
    tw = max(1, int(round(W * aw / src_base_w)))
    tw = min(tw, W)
    th = max(1, int(round(ah * tw / max(1, aw))))
    max_h = max(1, E - 1)
    if th > max_h:
        scale = max_h / th
        th = max_h
        tw = max(1, int(round(tw * scale)))
    gap = int(round(gap_src * E / max(1, src_extra)))
    if gap < 1 and E - th >= 1:
        gap = 1
    top = max(0, E - gap - th)
    x0 = (W - tw) // 2
    xb = (W - bw) // 2
    yb = H - bh
    grid = np.zeros((H, W), dtype=np.uint8)
    grid[yb:yb + bh, xb:xb + bw] = np.maximum(grid[yb:yb + bh, xb:xb + bw], base)
    acc_r = resize_alpha(acc, tw, th)
    grid[top:top + th, x0:x0 + tw] = np.maximum(grid[top:top + th, x0:x0 + tw], acc_r)
    return grid


def compose_cedilla(base_it: dict, acc_it: dict, acc_base_it: dict, W: int, extra: int):
    """Letra-base original + cedilha original (de ç) abaixo, em caixa W x (base_h + extra)."""
    base = decode_glyph_alpha(base_it)
    if base.shape[1] > W:
        base = resize_alpha(base, W, int(round(base.shape[0] * W / base.shape[1])))
    bh, bw = base.shape[0], base.shape[1]
    H = bh + extra
    grid = np.zeros((H, W), dtype=np.uint8)
    xb = (W - bw) // 2
    grid[0:bh, xb:xb + bw] = base
    acc, x_src, gap_src, src_extra = extract_bottom_accent(acc_it, acc_base_it)
    ah, aw = acc.shape
    scale = extra / max(1, src_extra)
    gap = int(round(gap_src * scale))
    th = max(1, int(round(ah * scale)))
    if th > max(1, extra - gap):
        th = max(1, extra - gap)
    tw = max(1, int(round(aw * th / max(1, ah))))
    if tw > W:
        sc = W / tw
        tw = W
        th = max(1, int(round(th * sc)))
    src_base_w = max(1, int(acc_base_it["mf"][0]))
    rel_center = (x_src + aw / 2.0) / src_base_w
    tx = int(round(rel_center * bw - tw / 2.0)) + xb
    tx = max(0, min(W - tw, tx))
    ty = min(H - th, bh + gap)
    acc_r = resize_alpha(acc, tw, th)
    grid[ty:ty + th, tx:tx + tw] = np.maximum(grid[ty:ty + th, tx:tx + tw], acc_r)
    return grid


def compose_scaled_glyph(donor_it: dict, donor_O_it: dict, target_O_it: dict, stats):
    """Copia um glifo original da familia (ex.: J da UiNormal*) escalado pela altura do O."""
    s = int(target_O_it["mf"][1]) / max(1, int(donor_O_it["mf"][1]))
    dmf = donor_it["mf"]
    w = max(1, int(round(dmf[0] * s)))
    h = max(1, int(round(dmf[1] * s)))
    ml = int(round(dmf[2] * s))
    mr = int(round(dmf[3] * s))
    base_v = int(round(dmf[4] * s))
    mf = (w, h, ml, mr, base_v, 0)
    dw, dh, sxo, syo = stats
    sf = (w + dw, h + dh, sxo, syo)
    alpha = resize_alpha(decode_glyph_alpha(donor_it), w, h)
    return mf, sf, alpha


def outline_from_alpha(main_alpha: np.ndarray, sw: int, sh: int, r: int) -> np.ndarray:
    """Gera a camada de contorno/sombra a partir do bitmap final (mesma dilatacao de antes)."""
    h, w = main_alpha.shape
    hi_img = Image.fromarray(np.clip(main_alpha.astype(np.float32) * 17.0, 0, 255).astype(np.uint8), "L")
    hi_img = hi_img.resize((w * S, h * S), Image.BICUBIC)
    main_hi = np.asarray(hi_img) >= 128
    sec_hi = make_sec_mask(main_hi, w, h, sw, sh, r)
    return downsample_alpha(sec_hi, sw, sh)


SCRIPT_DONORS = [
    "UiNormal.font",
    "UiNormal2.font",
    "UiNormalSmaller.font",
    "UiNormalSmaller2.font",
    "UiNormalSmaller3.font",
    "UiNormal_Half.font",
]


def choose_script_donor(by, font_name: str, fonts: dict, glyph_cp: int = 0x4F):
    """Escolhe a fonte da familia de traco (UiNormal*) com tamanho mais proximo."""
    target_O = by.get(0x4F)
    best = None
    for name in SCRIPT_DONORS:
        if name not in fonts:
            continue
        d_items, *_ = parse_font(fonts[name])
        d_by = by_code(d_items)
        if glyph_cp not in d_by or 0x4F not in d_by:
            continue
        dist = abs(d_by[0x4F]["mf"][1] - target_O["mf"][1]) + abs(d_by[0x4F]["mf"][0] - target_O["mf"][0])
        if best is None or dist < best[0]:
            best = (dist, name, d_by)
    if best is None:
        raise KeyError("sem fonte doadora para " + font_name)
    return best[1], best[2]


# ---------------------------------------------------------------------------
# Metricas dos glifos novos a partir do .data original
# ---------------------------------------------------------------------------

def by_code(items):
    return {it["code"]: it for it in items}


def choose_ref(by, cps):
    for cp in cps:
        if cp in by:
            return by[cp]
    raise KeyError("referencia ausente: %s" % ",".join("U+%04X" % c for c in cps))


def modal(values):
    return collections.Counter(values).most_common(1)[0][0]


def font_outline_stats(items):
    dw, dh, sxs, sys_ = [], [], [], []
    for it in items:
        w, h = it["mf"][0], it["mf"][1]
        if w == 0 and h == 0:
            continue
        sw, sh, sxo, syo = it["sf"]
        if sw and sh:
            dw.append(sw - w)
            dh.append(sh - h)
            sxs.append(sxo)
            sys_.append(syo)
    # mediana arredondada evita distorcoes de glifos com bbox atipico
    return (
        int(round(statistics.median(dw))),
        int(round(statistics.median(dh))),
        modal(sxs),
        modal(sys_),
    )


TILDE_SRC = {
    0xE3: (0xF1, 0x6E),  # ã = a + til de ñ
    0xF5: (0xF1, 0x6E),  # õ = o + til de ñ
    0xC3: (0xD1, 0x4E),  # Ã = A + til de Ñ
    0xD5: (0xD1, 0x4E),  # Õ = O + til de Ñ
}


def build_new_glyph(font_name: str, cp: int, by: dict, stats, fonts: dict):
    if cp in ACCENT_REFS and font_name in DIALOG_FONTS:
        refs, base_cp, _letter, _kind = ACCENT_REFS[cp]
        ref = choose_ref(by, refs)
        base = by[base_cp]
        mf = ref["mf"]
        sf = ref["sf"]
        if mf[1] <= base["mf"][1]:
            raise ValueError("altura inesperada em %s U+%04X" % (font_name, cp))
        acc_cp, acc_base_cp = TILDE_SRC[cp]
        main_alpha = compose_top_accent(base, ref, by[acc_cp], by[acc_base_cp])
        art_kind = "composed_tilde"
    elif cp in ACCENT_REFS and font_name == BOSS_FONT:
        # BossName: apenas U+00E3, usa o á original como referencia
        ref = choose_ref(by, ACCENT_REFS[cp][0])
        base = by[0x61]
        mf = ref["mf"]
        sf = ref["sf"]
        if mf[1] <= base["mf"][1]:
            raise ValueError("altura inesperada em %s U+%04X" % (font_name, cp))
        acc_cp, acc_base_cp = TILDE_SRC[cp]
        main_alpha = compose_top_accent(base, ref, by[acc_cp], by[acc_base_cp])
        art_kind = "composed_tilde"
    elif font_name in BUTTON_FONTS and cp == 0xD5:
        # Õ nos botoes: O original + til original da familia UiNormal* (mesmo traco)
        ref = by[0xD6]  # metricas do Ö original (mesma caixa O + diacritico)
        base = by[0x4F]
        mf = ref["mf"]
        sf = ref["sf"]
        if mf[1] <= base["mf"][1]:
            raise ValueError("altura inesperada em %s U+%04X" % (font_name, cp))
        _donor_name, donor_by = choose_script_donor(by, font_name, fonts, 0xD1)
        main_alpha = compose_top_accent(base, ref, donor_by[0xD1], donor_by[0x4E])
        art_kind = "composed_tilde"
    elif font_name in BUTTON_FONTS and cp == 0xC7:
        base = by[0x43]
        w, h, s2, s3, s4, _s5 = base["mf"]
        extra = max(3, int(round(h * 0.36)))
        mf = (w, h + extra, s2, s3, s4 + extra, 0)
        bsf = base["sf"]
        sf = (bsf[0], bsf[1] + extra, bsf[2], bsf[3])
        _donor_name, donor_by = choose_script_donor(by, font_name, fonts, 0xE7)
        main_alpha = compose_cedilla(base, donor_by[0xE7], donor_by[0x63], w, extra)
        art_kind = "composed_cedilla"
    elif font_name in BUTTON_FONTS and cp == 0x4A:
        _donor_name, donor_by = choose_script_donor(by, font_name, fonts, 0x4A)
        mf, sf, main_alpha = compose_scaled_glyph(donor_by[0x4A], donor_by[0x4F], by[0x4F], stats)
        art_kind = "composed_scaled"
    else:
        raise ValueError("sem regra para %s U+%04X" % (font_name, cp))

    w, h = mf[0], mf[1]
    sw, sh = sf[0], sf[1]
    if main_alpha.shape != (h, w):
        raise ValueError("bitmap %dx%d difere da caixa %dx%d em %s U+%04X" % (
            main_alpha.shape[1], main_alpha.shape[0], w, h, font_name, cp))

    # raio do contorno: media entre as sobras horizontais/verticais da fonte
    r = max(1, int(round(((sw - w) + (sh - h)) / 4.0)))
    sec_alpha = outline_from_alpha(main_alpha, sw, sh, r)

    return {
        "code": cp,
        "mf": tuple(int(x) for x in mf),
        "sf": tuple(int(x) for x in sf),
        "mb": pack_rle(main_alpha),
        "sb": pack_rle(sec_alpha),
        "_main_alpha": main_alpha,
        "_sec_alpha": sec_alpha,
        "_art_kind": art_kind,
    }


def insert_into_font(d: bytes, additions: list[dict]) -> bytes:
    items, lut, i0, go, gap = parse_font(d)
    n_buckets = len(lut) - 1
    if n_buckets == 32:
        buckets = BUCKETS_32
    elif n_buckets == 4:
        buckets = BUCKETS_4
    else:
        raise ValueError("LUT inesperada: %d buckets" % n_buckets)
    existing = {it["code"] for it in items}
    for add in sorted(additions, key=lambda x: x["code"]):
        cp = add["code"]
        if cp in existing:
            raise ValueError("codepoint ja existe: U+%04X" % cp)
        if cp not in buckets:
            raise ValueError("bucket desconhecido para U+%04X" % cp)
        b = buckets[cp]
        pos = lut[b + 1]
        items.insert(pos, {k: add[k] for k in ("code", "mf", "sf", "mb", "sb")})
        for k in range(b + 1, len(lut)):
            lut[k] += 1
        existing.add(cp)
    if lut[-1] != len(items):
        raise ValueError("LUT inconsistente apos insercao")
    return build_font(d, items, lut, i0, go, gap)


def validate_font(raw: bytes):
    if len(raw) < 44 or struct.unpack_from("<I", raw, 0)[0] != FONT_MAGIC:
        raise ValueError("magic invalido")
    cnt = struct.unpack_from("<H", raw, 6)[0]
    go = struct.unpack_from("<I", raw, 0x14)[0]
    main_end = struct.unpack_from("<I", raw, 0x24)[0]
    t2 = struct.unpack_from("<I", raw, 0x28)[0]
    i0 = struct.unpack_from("<I", raw, 0x0C)[0]
    i1 = struct.unpack_from("<I", raw, 0x10)[0]
    if cnt <= 0 or go + cnt * 20 > len(raw) or t2 + cnt * 12 > len(raw):
        raise ValueError("tabelas fora dos limites")
    if main_end < go + cnt * 20 or t2 < main_end:
        raise ValueError("cabecalho inconsistente")
    if not (44 <= i0 < i1 <= go) or (i1 - i0) % 2 or i1 - i0 < 4:
        raise ValueError("LUT fora dos limites")
    lut = list(struct.unpack_from("<%dH" % ((i1 - i0) // 2), raw, i0))
    if lut[0] != 0 or lut[-1] != cnt or any(lut[i] >= lut[i + 1] for i in range(len(lut) - 1)):
        raise ValueError("LUT inconsistente")
    seen = set()
    for i in range(cnt):
        cp = struct.unpack_from("<I", raw, go + 20 * i)[0]
        _cp, _w, _h, _s2, _s3, _s4, _s5, off = struct.unpack_from("<I6hI", raw, go + 20 * i)
        _sw, _sh, _sx, _sy, soff = struct.unpack_from("<hhhhI", raw, t2 + 12 * i)
        if cp in seen:
            raise ValueError("codepoint duplicado U+%04X" % cp)
        seen.add(cp)
        if off and off >= len(raw):
            raise ValueError("offset principal invalido U+%04X" % cp)
        if soff and soff >= len(raw):
            raise ValueError("offset secundario invalido U+%04X" % cp)
    return cnt


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------

def make_preview(glyphs, out_path: Path):
    """Monta uma folha de contato com os glifos novos (contorno preto + miolo branco)."""
    from PIL import ImageFont
    tiles = []
    label_h = 18
    for font_name, cp, add in glyphs:
        ma = add["_main_alpha"]
        sa = add["_sec_alpha"]
        w, h = ma.shape[1], ma.shape[0]
        sw, sh = sa.shape[1], sa.shape[0]
        mx, my = max(0, (sw - w) // 2), max(0, (sh - h) // 2)
        # compoe: contorno preto, miolo branco
        img = Image.new("RGB", (sw + 4, sh + 4), (236, 190, 90))
        px = img.load()
        for y in range(sh):
            for x in range(sw):
                a_sec = int(sa[y, x])
                if a_sec:
                    c = int(255 - round(a_sec * 255 / 15.0))
                    px[x + 2, y + 2] = (c, c, c)
        for y in range(h):
            for x in range(w):
                a_main = int(ma[y, x])
                if a_main:
                    c = int(round(255 * a_main / 15.0))
                    px[x + 2 + mx, y + 2 + my] = (c, c, c)
        tiles.append((font_name, cp, img))

    cols = 8
    cell_w = max(t[2].width for t in tiles) + 10
    cell_h = max(t[2].height for t in tiles) + label_h + 10
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (40, 40, 40))
    dr = ImageDraw.Draw(sheet)
    for i, (font_name, cp, img) in enumerate(tiles):
        cx = (i % cols) * cell_w + 5
        cy = (i // cols) * cell_h + label_h + 2
        sheet.paste(img, (cx, cy))
        dr.text((cx, cy - label_h + 2), "%s U+%04X" % (font_name.replace(".font", ""), cp), fill=(255, 255, 255))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "original files" / "ShantaeCurse.data"))
    ap.add_argument("--out", default=str(ROOT / "locales" / "pt-BR" / "fonts"))
    ap.add_argument("--preview", default=str(ROOT / "reports" / "fontes_novas_preview.png"))
    args = ap.parse_args()

    data_path = Path(args.data)
    if not data_path.exists():
        raise SystemExit("Original nao encontrado: %s" % data_path)
    fonts = load_original_fonts(data_path)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    preview_glyphs = []
    for font_name in sorted(TARGETS):
        if font_name not in fonts:
            raise SystemExit("Fonte nao existe no .data original: " + font_name)
        d = fonts[font_name]
        items, *_ = parse_font(d)
        by = by_code(items)
        stats = font_outline_stats(items)
        adds = []
        for cp in TARGETS[font_name]:
            add = build_new_glyph(font_name, cp, by, stats, fonts)
            adds.append(add)
            preview_glyphs.append((font_name, cp, add))
        new_d = insert_into_font(d, adds)
        cnt = validate_font(new_d)
        (out_dir / font_name).write_bytes(new_d)
        print("%-24s %3d glifos | +%d | %6d -> %6d bytes" % (
            font_name, cnt, len(adds), len(d), len(new_d)))

    if args.preview:
        make_preview(preview_glyphs, Path(args.preview))
        print("Preview:", args.preview)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
