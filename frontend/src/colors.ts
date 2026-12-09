// Cores das contas bancárias. A mesma paleta é usada na migração 0003 do backend.
export const ACCOUNT_COLORS = [
  '#1D4ED8', // azul
  '#7C3AED', // roxo
  '#DB2777', // rosa
  '#EA580C', // laranja
  '#059669', // verde
  '#0891B2', // ciano
  '#CA8A04', // mostarda
  '#DC2626', // vermelho
  '#475569', // grafite
  '#65A30D', // verde-limão
]

/** Primeira cor da paleta que nenhuma conta usa ainda (ou a próxima da fila, se todas já foram usadas). */
export function nextAccountColor(used: string[]): string {
  const taken = new Set(used.map((c) => c.toUpperCase()))
  return ACCOUNT_COLORS.find((c) => !taken.has(c)) ?? ACCOUNT_COLORS[used.length % ACCOUNT_COLORS.length]
}

/** Texto legível sobre a cor: branco em cores escuras, quase preto em cores claras. */
export function textOn(hex: string): string {
  const n = parseInt(hex.slice(1), 16)
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
  return lum > 0.4 ? '#13201c' : '#ffffff'
}
