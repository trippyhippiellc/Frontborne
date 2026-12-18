"""Small pure-Python Ed25519 (RFC 8032) signer and verifier.

The game and server check Frontborne service signatures with the same
algorithm as libsodium. No third-party package is needed.
"""

import hashlib

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
I = pow(2, (P - 1) // 4, P)


def _inv(x):
    return pow(x, P - 2, P)


def _xrecover(y):
    xx = (y * y - 1) * _inv(D * y * y + 1) % P
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P != 0:
        x = (x * I) % P
    if x & 1:
        x = P - x
    return x


_BY = 4 * _inv(5) % P
_BX = _xrecover(_BY)
_B = (_BX, _BY)


def _add(a, b):
    x1, y1 = a
    x2, y2 = b
    t = D * x1 * x2 * y1 * y2 % P
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + t) % P
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - t) % P
    return (x3, y3)


def _mul(point, e):
    out = (0, 1)
    addend = point
    while e:
        if e & 1:
            out = _add(out, addend)
        addend = _add(addend, addend)
        e >>= 1
    return out


def _encode(point):
    x, y = point
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


def _decode(data):
    if len(data) != 32:
        raise ValueError("bad point length")
    y = int.from_bytes(data, "little") & ((1 << 255) - 1)
    if y >= P:
        raise ValueError("bad point")
    sign = data[31] >> 7
    x = _xrecover(y)
    if (x & 1) != sign:
        x = P - x
    if (-x * x + y * y - 1 - D * x * x * y * y) % P != 0:
        raise ValueError("point not on curve")
    return (x, y)


def _clamp(h):
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a


def public_key(seed):
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    return _encode(_mul(_B, _clamp(hashlib.sha512(seed).digest())))


def sign(message, seed, public=None):
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    if public is None:
        public = public_key(seed)
    h = hashlib.sha512(seed).digest()
    a = _clamp(h)
    r = int.from_bytes(hashlib.sha512(h[32:] + message).digest(), "little") % L
    big_r = _encode(_mul(_B, r))
    k = int.from_bytes(hashlib.sha512(big_r + public + message).digest(), "little") % L
    s = (r + k * a) % L
    return big_r + s.to_bytes(32, "little")


def verify(message, signature, public):
    if len(signature) != 64 or len(public) != 32:
        return False
    try:
        big_r = _decode(signature[:32])
        a = _decode(public)
    except ValueError:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= L:
        return False
    k = int.from_bytes(hashlib.sha512(signature[:32] + public + message).digest(), "little") % L
    return _encode(_mul(_B, s)) == _encode(_add(big_r, _mul(a, k)))
