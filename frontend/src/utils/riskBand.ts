import type { BadgeTone } from '@/components/ui/Badge'

/**
 * Maps a risk band to an accessible badge tone. The band text always
 * travels with the colour (never colour alone). Display concern only —
 * this never derives the predicted class.
 */
export function riskBandTone(band: string): BadgeTone {
  switch (band) {
    case 'Low':
      return 'success'
    case 'Moderate':
      return 'warning'
    case 'High':
      return 'critical'
    default:
      return 'neutral'
  }
}
