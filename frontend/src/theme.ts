import { onScopeDispose, ref, watchEffect } from 'vue'
import type { ConsoleAppearance } from './wire'
import type { useAuth } from './store'

export const defaultAppearance: ConsoleAppearance = { color: '#1191d3', mode: 'system' }

// Preserve the chosen swatch, but keep links and filled controls readable on either surface.
function primaryChannels(hex: string, dark: boolean) {
  const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
  const weights = [0.2126, 0.7152, 0.0722]
  for (let step = 0; step <= 20; step++) {
    const channels = rgb.map((c) => Math.round(c + (((dark ? 255 : 0) - c) * step) / 20))
    const luminance = channels.reduce((sum, value, i) => {
      const c = value / 255
      return sum + weights[i] * (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    }, 0)
    if (dark ? luminance >= 0.38 : luminance <= 0.15) return channels
  }
  return rgb
}

export function useConsoleTheme(auth: ReturnType<typeof useAuth>) {
  const media = window.matchMedia('(prefers-color-scheme: dark)')
  const systemDark = ref(media.matches)
  const sync = () => {
    systemDark.value = media.matches
  }
  media.addEventListener('change', sync)
  onScopeDispose(() => media.removeEventListener('change', sync))
  watchEffect(() => {
    const { color, mode } = auth.account?.appearance ?? defaultAppearance
    const dark = mode === 'system' ? systemDark.value : mode === 'dark'
    const root = document.documentElement
    root.classList.toggle('dark', dark)
    root.style.setProperty('--accent', color)
    root.style.setProperty('--el-color-primary-rgb', primaryChannels(color, dark).join(', '))
  })
}
