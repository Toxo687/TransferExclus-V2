/**
 * Générateur de QR Code 100 % local (ISO/IEC 18004, mode Byte, ECC M, versions 1 à 10).
 * Aucune requête réseau externe : protège la confidentialité des liens secrets (/e/CODE, /t/CODE).
 */

// Tables GF(256) avec polynôme primitif 0x11d
const GF_EXP = new Uint8Array(512)
const GF_LOG = new Uint8Array(256)
{
  let x = 1
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x
    GF_LOG[x] = i
    x <<= 1
    if (x & 0x100) x ^= 0x11d
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255]
}

function gfMul(a, b) {
  return a === 0 || b === 0 ? 0 : GF_EXP[GF_LOG[a] + GF_LOG[b]]
}

function rsGeneratorPoly(degree) {
  let poly = [1]
  for (let i = 0; i < degree; i++) {
    const next = Array.from({ length: poly.length + 1 }, () => 0)
    const factor = GF_EXP[i]
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j]
      next[j + 1] ^= gfMul(poly[j], factor)
    }
    poly = next
  }
  return poly
}

function rsComputeEcc(data, eccLen) {
  const gen = rsGeneratorPoly(eccLen)
  const buf = new Uint8Array(data.length + eccLen)
  buf.set(data)
  for (let i = 0; i < data.length; i++) {
    const coef = buf[i]
    if (coef !== 0) {
      for (let j = 0; j < gen.length; j++) {
        buf[i + j] ^= gfMul(gen[j], coef)
      }
    }
  }
  return Array.from(buf.slice(data.length))
}

// Paramètres ECC niveau M pour versions 1..10 : [totalCodewords, eccPerBlock, numBlocksGroup1, dataPerBlockG1, numBlocksGroup2, dataPerBlockG2]
const VERSION_PARAMS_M = {
  1: [26, 10, 1, 16, 0, 0],
  2: [44, 16, 1, 28, 0, 0],
  3: [70, 26, 1, 44, 0, 0],
  4: [100, 18, 2, 32, 0, 0],
  5: [134, 24, 2, 43, 0, 0],
  6: [172, 16, 4, 27, 0, 0],
  7: [196, 18, 4, 31, 0, 0],
  8: [242, 22, 2, 38, 2, 39],
  9: [292, 22, 3, 36, 2, 37],
  10: [346, 26, 4, 43, 1, 44],
}

const ALIGNMENT_CENTERS = {
  1: [],
  2: [6, 18],
  3: [6, 22],
  4: [6, 26],
  5: [6, 30],
  6: [6, 34],
  7: [6, 22, 38],
  8: [6, 24, 42],
  9: [6, 26, 46],
  10: [6, 28, 50],
}

// Bits d'information de version (versions 7..10)
const VERSION_INFO_BITS = {
  7: 0x07c94,
  8: 0x085bc,
  9: 0x09a99,
  10: 0x0a4d3,
}

function encodeFormatBits(eccLevelBits, maskId) {
  const data = (eccLevelBits << 3) | maskId
  let rem = data
  for (let i = 0; i < 10; i++) {
    rem = (rem << 1) ^ ((rem >>> 9) * 0x537)
  }
  return ((data << 10) | rem) ^ 0x5412
}

function pickVersion(byteLen) {
  for (let v = 1; v <= 10; v++) {
    const [, , b1, d1, b2, d2] = VERSION_PARAMS_M[v]
    const totalDataBytes = b1 * d1 + b2 * d2
    const charCountBits = v < 10 ? 8 : 16
    const totalBitsNeeded = 4 + charCountBits + byteLen * 8
    if (totalBitsNeeded <= totalDataBytes * 8) return v
  }
  return 10
}

function buildCodewords(bytes, version) {
  const [, eccPerBlock, b1, d1, b2, d2] = VERSION_PARAMS_M[version]
  const totalDataBytes = b1 * d1 + b2 * d2
  const bits = []
  const pushBits = (val, len) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1)
  }

  // Mode Byte = 0100
  pushBits(0b0100, 4)
  pushBits(bytes.length, version < 10 ? 8 : 16)
  for (const b of bytes) pushBits(b, 8)

  // Terminateur + padding
  const maxBits = totalDataBytes * 8
  const termLen = Math.min(4, maxBits - bits.length)
  pushBits(0, termLen)
  while (bits.length % 8 !== 0) bits.push(0)

  const dataBytes = []
  for (let i = 0; i < bits.length; i += 8) {
    let v = 0
    for (let j = 0; j < 8; j++) v = (v << 1) | bits[i + j]
    dataBytes.push(v)
  }
  const padSeq = [0xec, 0x11]
  let padIdx = 0
  while (dataBytes.length < totalDataBytes) {
    dataBytes.push(padSeq[padIdx++ & 1])
  }

  // Découpage en blocs + calcul Reed-Solomon + entrelacement
  const blocks = []
  const eccBlocks = []
  let offset = 0
  for (let i = 0; i < b1; i++) {
    const slice = dataBytes.slice(offset, offset + d1)
    offset += d1
    blocks.push(slice)
    eccBlocks.push(rsComputeEcc(slice, eccPerBlock))
  }
  for (let i = 0; i < b2; i++) {
    const slice = dataBytes.slice(offset, offset + d2)
    offset += d2
    blocks.push(slice)
    eccBlocks.push(rsComputeEcc(slice, eccPerBlock))
  }

  const out = []
  const maxDataLen = Math.max(d1, d2)
  for (let i = 0; i < maxDataLen; i++) {
    for (const blk of blocks) {
      if (i < blk.length) out.push(blk[i])
    }
  }
  for (let i = 0; i < eccPerBlock; i++) {
    for (const ecc of eccBlocks) {
      out.push(ecc[i])
    }
  }
  return out
}

function drawFunctionPatterns(version) {
  const size = version * 4 + 17
  const modules = Array.from({ length: size }, () => new Uint8Array(size))
  const isFunc = Array.from({ length: size }, () => new Uint8Array(size))

  const setFunc = (r, c, dark) => {
    if (r < 0 || c < 0 || r >= size || c >= size) return
    modules[r][c] = dark ? 1 : 0
    isFunc[r][c] = 1
  }

  // Finder patterns + séparateurs
  const drawFinder = (top, left) => {
    for (let r = -1; r <= 7; r++) {
      for (let c = -1; c <= 7; c++) {
        const rr = top + r
        const cc = left + c
        if (rr < 0 || cc < 0 || rr >= size || cc >= size) continue
        const inOuter = r >= 0 && r <= 6 && c >= 0 && c <= 6
        const dark =
          inOuter &&
          (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4))
        setFunc(rr, cc, dark)
      }
    }
  }
  drawFinder(0, 0)
  drawFinder(0, size - 7)
  drawFinder(size - 7, 0)

  // Timing patterns
  for (let i = 8; i < size - 8; i++) {
    const dark = (i & 1) === 0
    setFunc(6, i, dark)
    setFunc(i, 6, dark)
  }

  // Alignment patterns
  const centers = ALIGNMENT_CENTERS[version] || []
  for (const r of centers) {
    for (const c of centers) {
      if (isFunc[r][c]) continue
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          const dist = Math.max(Math.abs(dr), Math.abs(dc))
          setFunc(r + dr, c + dc, dist !== 1)
        }
      }
    }
  }

  // Dark module fixe
  setFunc(size - 8, 8, true)

  // Zones réservées Format Info
  for (let i = 0; i <= 8; i++) {
    if (!isFunc[8][i]) setFunc(8, i, false)
    if (!isFunc[i][8]) setFunc(i, 8, false)
  }
  for (let i = size - 8; i < size; i++) {
    setFunc(8, i, false)
    setFunc(i, 8, false)
  }

  // Version info (>= 7)
  if (version >= 7) {
    const bits = VERSION_INFO_BITS[version]
    for (let i = 0; i < 18; i++) {
      const bit = ((bits >>> i) & 1) === 1
      const a = size - 11 + (i % 3)
      const b = Math.floor(i / 3)
      setFunc(a, b, bit)
      setFunc(b, a, bit)
    }
  }

  return { size, modules, isFunc }
}

function applyFormatInfo(modules, size, maskId) {
  // ECC level M => 00
  const bits = encodeFormatBits(0b00, maskId)
  for (let i = 0; i <= 5; i++) modules[8][i] = (bits >>> (14 - i)) & 1
  modules[8][7] = (bits >>> 8) & 1
  modules[8][8] = (bits >>> 7) & 1
  modules[7][8] = (bits >>> 6) & 1
  for (let i = 0; i <= 5; i++) modules[5 - i][8] = (bits >>> (5 - i)) & 1

  for (let i = 0; i < 8; i++) modules[8][size - 1 - i] = (bits >>> i) & 1
  for (let i = 0; i < 7; i++) modules[size - 7 + i][8] = (bits >>> (14 - i)) & 1
}

function maskBit(maskId, r, c) {
  switch (maskId) {
    case 0: return (r + c) % 2 === 0
    case 1: return r % 2 === 0
    case 2: return c % 3 === 0
    case 3: return (r + c) % 3 === 0
    case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0
    case 5: return ((r * c) % 2) + ((r * c) % 3) === 0
    case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0
    case 7: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0
    default: return false
  }
}

function penaltyScore(modules, size) {
  let score = 0
  // Lignes & colonnes consécutives
  for (let r = 0; r < size; r++) {
    let runH = 1
    let runV = 1
    for (let c = 1; c < size; c++) {
      if (modules[r][c] === modules[r][c - 1]) {
        runH++
      } else {
        if (runH >= 5) score += 3 + (runH - 5)
        runH = 1
      }
      if (modules[c][r] === modules[c - 1][r]) {
        runV++
      } else {
        if (runV >= 5) score += 3 + (runV - 5)
        runV = 1
      }
    }
    if (runH >= 5) score += 3 + (runH - 5)
    if (runV >= 5) score += 3 + (runV - 5)
  }
  // Blocs 2x2
  for (let r = 0; r < size - 1; r++) {
    for (let c = 0; c < size - 1; c++) {
      const v = modules[r][c]
      if (v === modules[r][c + 1] && v === modules[r + 1][c] && v === modules[r + 1][c + 1]) {
        score += 3
      }
    }
  }
  return score
}

/**
 * Génère la matrice booléenne (taille N x N) d'un QR Code à partir d'une chaîne UTF-8.
 */
export function genererMatriceQr(texte) {
  const encoder = new TextEncoder()
  const bytes = Array.from(encoder.encode(String(texte || '')))
  const version = pickVersion(bytes.length)
  const codewords = buildCodewords(bytes, version)
  const { size, modules: base, isFunc } = drawFunctionPatterns(version)

  // Placement zigzag des bits de données
  let bitIdx = 0
  const totalBits = codewords.length * 8
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5
    for (let vert = 0; vert < size; vert++) {
      const upward = ((right + 1) & 2) === 0
      const r = upward ? size - 1 - vert : vert
      for (let j = 0; j < 2; j++) {
        const c = right - j
        if (isFunc[r][c]) continue
        let dark = 0
        if (bitIdx < totalBits) {
          dark = (codewords[bitIdx >>> 3] >>> (7 - (bitIdx & 7))) & 1
          bitIdx++
        }
        base[r][c] = dark
      }
    }
  }

  // Choix du meilleur masque (0..7)
  let bestMatrix = null
  let bestPenalty = Infinity
  for (let m = 0; m < 8; m++) {
    const candidate = base.map((row) => new Uint8Array(row))
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        if (!isFunc[r][c] && maskBit(m, r, c)) {
          candidate[r][c] ^= 1
        }
      }
    }
    applyFormatInfo(candidate, size, m)
    const p = penaltyScore(candidate, size)
    if (p < bestPenalty) {
      bestPenalty = p
      bestMatrix = candidate
    }
  }

  return bestMatrix
}
