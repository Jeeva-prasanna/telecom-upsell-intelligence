/** Notify all open app views that a bulk upsert committed successfully. */
const EVENT = 'dataset-updated'
const STORAGE_KEY = 'tuip_dataset_updated'
const CHANNEL = 'tuip_dataset_updates'

export function announceDatasetUpdate(detail) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail }))
  // Storage events reach other browser tabs; the custom event handles this tab.
  localStorage.setItem(STORAGE_KEY, JSON.stringify({ at: Date.now(), detail }))
  if ('BroadcastChannel' in window) {
    const channel = new BroadcastChannel(CHANNEL)
    channel.postMessage(detail)
    channel.close()
  }
}

export function subscribeToDatasetUpdates(callback) {
  const onLocal = (event) => callback(event.detail)
  const onStorage = (event) => {
    if (event.key === STORAGE_KEY && event.newValue) callback(JSON.parse(event.newValue).detail)
  }
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel(CHANNEL) : null
  const onChannel = (event) => callback(event.data)
  window.addEventListener(EVENT, onLocal)
  window.addEventListener('storage', onStorage)
  channel?.addEventListener('message', onChannel)
  return () => {
    window.removeEventListener(EVENT, onLocal)
    window.removeEventListener('storage', onStorage)
    channel?.removeEventListener('message', onChannel)
    channel?.close()
  }
}
