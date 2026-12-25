import { useApi } from './api'

export interface Site { demo_mode: boolean; setup_needed: boolean; states: string[] }

/** How this installation runs. Undefined until the server has answered. */
export const useSite = () => useApi<Site>('/auth/site').data
