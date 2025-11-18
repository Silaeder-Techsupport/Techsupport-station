import { createI18n } from 'vue-i18n'

const messages = {
    en: {
        mixer: {
            title: 'Mixer',
            channel: 'Channel',
            volume: 'Volume',
            mute: 'Mute',
            unmute: 'Unmute'
        },
        files: {
            title: 'Files',
            upload: 'Upload Audio',
            uploading: 'Uploading...',
            noFiles: 'No audio files',
            delete: 'Delete'
        },
        playlist: {
            title: 'Playlist',
            queue: 'Queue',
            trash: 'Trash',
            play: 'Play',
            pause: 'Pause',
            stop: 'Stop',
            next: 'Next',
            clear: 'Clear',
            restore: 'Restore',
            empty: 'Empty',
            noTracks: 'No tracks in playlist',
            noTrash: 'Trash is empty'
        },
        obs: {
            title: 'OBS Scenes',
            current: 'Current',
            switch: 'Switch',
            refresh: 'Refresh Preview',
            noScenes: 'No scenes available'
        },
        common: {
            language: 'Language',
            settings: 'Settings'
        }
    },
    ru: {
        mixer: {
            title: 'Микшер',
            channel: 'Канал',
            volume: 'Громкость',
            mute: 'Выключить',
            unmute: 'Включить'
        },
        files: {
            title: 'Файлы',
            upload: 'Загрузить аудио',
            uploading: 'Загрузка...',
            noFiles: 'Нет аудио файлов',
            delete: 'Удалить'
        },
        playlist: {
            title: 'Плейлист',
            queue: 'Очередь',
            trash: 'Корзина',
            play: 'Воспроизвести',
            pause: 'Пауза',
            stop: 'Стоп',
            next: 'Следующий',
            clear: 'Очистить',
            restore: 'Восстановить',
            empty: 'Очистить',
            noTracks: 'Нет треков в плейлисте',
            noTrash: 'Корзина пуста'
        },
        obs: {
            title: 'Сцены OBS',
            current: 'Текущая',
            switch: 'Переключить',
            refresh: 'Обновить превью',
            noScenes: 'Нет доступных сцен'
        },
        common: {
            language: 'Язык',
            settings: 'Настройки'
        }
    }
}

const i18n = createI18n({
    legacy: false,
    locale: localStorage.getItem('locale') || 'en',
    fallbackLocale: 'en',
    messages
})

export default i18n
