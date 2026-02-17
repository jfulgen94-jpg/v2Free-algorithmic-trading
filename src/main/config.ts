/**
 * L8: Single source of truth for configuration constants.
 * All port references should import from here.
 */

export const API_PORT = Number(process.env.V2FREE_API_PORT) || 8888
export const API_BASE = `http://127.0.0.1:${API_PORT}`
