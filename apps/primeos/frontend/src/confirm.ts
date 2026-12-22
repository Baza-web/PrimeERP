import { reactive } from 'vue'
import { act } from './docActions'

// One confirmation dialog for the whole app (rendered once by ConfirmHost in App.vue), for
// actions that change a record's state: cancel a reservation, sign an agreement, and so on.

export const confirmState = reactive({
  open: false,
  busy: false,
  title: '',
  message: '',
  confirmLabel: 'Confirm',
  danger: false,
  run: null as null | (() => Promise<boolean>),
})

interface ConfirmOptions {
  title: string
  message: string
  confirmLabel?: string
  danger?: boolean
  /** Toast shown when the action succeeds. */
  done: string
  action: () => Promise<any>
  /** Called after a successful action, typically to reload lists. */
  then?: () => void
}

export function confirmAct(options: ConfirmOptions) {
  confirmState.title = options.title
  confirmState.message = options.message
  confirmState.confirmLabel = options.confirmLabel || 'Confirm'
  confirmState.danger = !!options.danger
  confirmState.busy = false
  confirmState.run = async () => {
    const ok = await act(options.done, options.action)
    if (ok) options.then?.()
    return ok
  }
  confirmState.open = true
}
