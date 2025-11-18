export function apiUrl(path) {
    const dev = location.port === '5173'
    if (dev) {
        return `${location.protocol}//${location.hostname}:8000${path}`
    }
    return path
}

export function wsUrl() {
    const scheme = location.protocol === 'https:' ? 'wss://' : 'ws://'
    const dev = location.port === '5173'
    if (dev) {
        return `${scheme}${location.hostname}:8000/ws`
    }
    return `${scheme}${location.host}/ws`
}