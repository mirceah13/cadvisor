import { defineMessages } from '@/lib/i18n/core'

/** What a screen reader says for the brick scenes. */
export const messages = defineMessages({
  en: {
    hero: 'A small building assembled from toy bricks on an orange baseplate',
    formats: (list: string) => `Supported formats: ${list}`,
  },
  ro: {
    hero: 'O clădire mică, asamblată din cărămizi de jucărie pe o placă de bază portocalie',
    formats: (list: string) => `Formate acceptate: ${list}`,
  },
})
