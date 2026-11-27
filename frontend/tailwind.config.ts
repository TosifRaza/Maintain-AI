import type { Config } from 'tailwindcss'

/**
 * MAINTAIN AI design tokens (Stage 4 design system).
 *
 * Palette, typography and spacing follow the approved visual direction:
 * midnight-navy sidebar, industrial-teal accent, light workspace, white
 * cards, slate borders, and honest status colours that are always paired
 * with text labels (never colour alone).
 */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}', './tests/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#0F172A',
          800: '#1E293B',
          700: '#334155',
        },
        teal: {
          DEFAULT: '#0D9488',
          600: '#0D9488',
          700: '#0F766E',
          50: '#F0FDFA',
          100: '#CCFBF1',
        },
        workspace: '#F8FAFC',
        card: '#FFFFFF',
        line: '#E2E8F0',
        muted: '#64748B',
        ink: '#0F172A',
        success: '#16A34A',
        warning: '#D97706',
        critical: '#DC2626',
        // Risk-band tokens (paired with visible text labels in the UI)
        band: {
          low: '#16A34A',
          moderate: '#D97706',
          high: '#DC2626',
        },
      },
      fontFamily: {
        sans: [
          'Inter',
          'ui-sans-serif',
          'system-ui',
          '-apple-system',
          'Segoe UI',
          'Roboto',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      fontSize: {
        // Type scale on an 8px-friendly rhythm
        'display': ['1.875rem', { lineHeight: '2.25rem', fontWeight: '700', letterSpacing: '-0.02em' }],
        'title': ['1.5rem', { lineHeight: '2rem', fontWeight: '600', letterSpacing: '-0.01em' }],
        'headline': ['1.25rem', { lineHeight: '1.75rem', fontWeight: '600' }],
        'body': ['0.9375rem', { lineHeight: '1.5rem' }],
        'caption': ['0.8125rem', { lineHeight: '1.25rem' }],
        'micro': ['0.75rem', { lineHeight: '1rem' }],
      },
      borderRadius: {
        card: '12px',
        control: '8px',
      },
      boxShadow: {
        card: '0 1px 2px 0 rgb(15 23 42 / 0.05), 0 1px 3px 0 rgb(15 23 42 / 0.06)',
        pop: '0 8px 24px rgb(15 23 42 / 0.14)',
      },
      spacing: {
        'page-x': '2rem',
        'section-y': '1.5rem',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0', transform: 'translateY(4px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'pulse-soft': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.55' },
        },
      },
      animation: {
        'fade-in': 'fade-in 200ms ease-out',
        'pulse-soft': 'pulse-soft 1.6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
} satisfies Config
