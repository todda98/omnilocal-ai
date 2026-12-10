import { LocalNotifications } from '@capacitor/local-notifications'
import { isCapacitorNative } from './server'

let permissionRequested = false

/**
 * Chiede il permesso notifiche (solo APK nativo). Va invocata da un gesto
 * utente in primo piano (es. avvio generazione): se il permesso è già concesso
 * oppure l'app è in background, non mostra il prompt.
 */
export async function ensureNotificationPermission(): Promise<boolean> {
  if (!isCapacitorNative()) return false
  try {
    const current = await LocalNotifications.checkPermissions()
    if (current.display === 'granted') return true
    if (permissionRequested || document.hidden) return false
    permissionRequested = true
    const req = await LocalNotifications.requestPermissions()
    return req.display === 'granted'
  } catch {
    return false
  }
}

/**
 * Notifica di completamento: solo su APK nativo, solo con l'app in background
 * (da foreground l'utente vede già il risultato) e con permesso già concesso.
 */
export async function notifyCompletion(title: string, body: string): Promise<void> {
  if (!isCapacitorNative() || !document.hidden) return
  try {
    const current = await LocalNotifications.checkPermissions()
    if (current.display !== 'granted') return
    await LocalNotifications.schedule({
      notifications: [
        {
          id: Date.now() % 2147483647,
          title,
          body,
          smallIcon: 'ic_stat_omnilocal',
        },
      ],
    })
  } catch (e) {
    console.error('Notifica non inviata:', e)
  }
}