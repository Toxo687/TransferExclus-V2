<script setup>
defineProps({
    name: {
        type: String,
        required: true
    },
    size: {
        type: [Number, String],
        default: 18
    },
    strokeWidth: {
        type: [Number, String],
        default: 1.8
    }
})
</script>

<template>
    <svg
        :width="size"
        :height="size"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        :stroke-width="strokeWidth"
        stroke-linecap="round"
        stroke-linejoin="round"
        class="ui-icon"
        aria-hidden="true"
    >
        <!-- Emblème Audio + Cadenas -->
        <template v-if="name === 'logo'">
            <rect x="4" y="11" width="16" height="10" rx="2.5" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
            <path d="M9 16v-1m3 2v-3m3 2v-1" />
        </template>

        <template v-else-if="name === 'arrow-right'">
            <path d="M5 12h14" />
            <path d="m13 6 6 6-6 6" />
        </template>

        <template v-else-if="name === 'arrow-left'">
            <path d="M19 12H5" />
            <path d="m11 18-6-6 6-6" />
        </template>

        <template v-else-if="name === 'exchange'">
            <path d="m16 3 4 4-4 4" />
            <path d="M20 7H4" />
            <path d="m8 21-4-4 4-4" />
            <path d="M4 17h16" />
        </template>

        <template v-else-if="name === 'upload'">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="17 8 12 3 7 8" />
            <line x1="12" y1="3" x2="12" y2="15" />
        </template>

        <template v-else-if="name === 'download'">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="7 10 12 15 17 10" />
            <line x1="12" y1="15" x2="12" y2="3" />
        </template>

        <template v-else-if="name === 'music'">
            <path d="M9 18V5l12-2v13" />
            <circle cx="6" cy="18" r="3" />
            <circle cx="18" cy="16" r="3" />
        </template>

        <template v-else-if="name === 'waveform'">
            <path d="M3 12h2m3-6v12m4-15v18m4-13v8m4-5v2" />
        </template>

        <template v-else-if="name === 'disc'">
            <circle cx="12" cy="12" r="9" />
            <circle cx="12" cy="12" r="2.5" />
            <path d="M12 7a5 5 0 0 1 5 5" />
        </template>

        <template v-else-if="name === 'lock'">
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
        </template>

        <template v-else-if="name === 'unlock'">
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 7.8-1" />
        </template>

        <template v-else-if="name === 'shield'">
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="m9 12 2 2 4-4" />
        </template>

        <template v-else-if="name === 'check'">
            <polyline points="20 6 9 17 4 12" />
        </template>

        <template v-else-if="name === 'x'">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
        </template>

        <template v-else-if="name === 'alert'">
            <circle cx="12" cy="12" r="9" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
        </template>

        <template v-else-if="name === 'play'">
            <polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none" />
        </template>

        <template v-else-if="name === 'pause'">
            <rect x="6" y="4" width="4" height="16" rx="1" fill="currentColor" stroke="none" />
            <rect x="14" y="4" width="4" height="16" rx="1" fill="currentColor" stroke="none" />
        </template>

        <template v-else-if="name === 'copy'">
            <rect x="9" y="9" width="12" height="12" rx="2" />
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </template>

        <template v-else-if="name === 'link'">
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
        </template>

        <template v-else-if="name === 'qr'">
            <rect x="3" y="3" width="7" height="7" rx="1" />
            <rect x="14" y="3" width="7" height="7" rx="1" />
            <rect x="3" y="14" width="7" height="7" rx="1" />
            <path d="M14 14h3v3h-3zm4 4h3v3h-3zm0-4h3m-7 7h3" />
        </template>

        <template v-else-if="name === 'trash'">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        </template>

        <template v-else-if="name === 'refresh'">
            <path d="M21 2v6h-6" />
            <path d="M3 12a9 9 0 0 1 15-6.7L21 8" />
            <path d="M3 22v-6h6" />
            <path d="M21 12a9 9 0 0 1-15 6.7L3 16" />
        </template>

        <template v-else-if="name === 'search'">
            <circle cx="11" cy="11" r="7" />
            <line x1="21" y1="21" x2="16.35" y2="16.35" />
        </template>

        <template v-else-if="name === 'radar'">
            <circle cx="12" cy="12" r="9" />
            <circle cx="12" cy="12" r="5" />
            <circle cx="12" cy="12" r="1.5" fill="currentColor" />
            <path d="M12 3v3" />
        </template>

        <template v-else-if="name === 'folder'">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
        </template>

        <template v-else-if="name === 'users'">
            <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
            <circle cx="9" cy="7" r="4" />
            <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
            <path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </template>

        <template v-else-if="name === 'user'">
            <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
            <circle cx="12" cy="7" r="4" />
        </template>

        <template v-else-if="name === 'clock'">
            <circle cx="12" cy="12" r="9" />
            <polyline points="12 7 12 12 15.5 14" />
        </template>

        <template v-else-if="name === 'settings'">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1.02 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </template>

        <template v-else-if="name === 'bell'">
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </template>

        <template v-else-if="name === 'key'">
            <path d="m21 2-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0 3 3L22 7l-3-3m-3.5 3.5L19 4" />
        </template>

        <template v-else-if="name === 'mail'">
            <rect x="2" y="4" width="20" height="16" rx="2" />
            <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
        </template>

        <template v-else-if="name === 'globe'">
            <circle cx="12" cy="12" r="9" />
            <line x1="3" y1="12" x2="21" y2="12" />
            <path d="M12 3a14.5 14.5 0 0 0 0 18 14.5 14.5 0 0 0 0-18" />
        </template>

        <template v-else-if="name === 'eye'">
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
            <circle cx="12" cy="12" r="3" />
        </template>

        <template v-else-if="name === 'eye-off'">
            <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-6.5 0-10-8-10-8a18.45 18.45 0 0 1 5.06-5.94" />
            <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c6.5 0 10 8 10 8a18.5 18.5 0 0 1-2.16 3.19" />
            <line x1="2" y1="2" x2="22" y2="22" />
        </template>

        <template v-else-if="name === 'plus'">
            <line x1="12" y1="5" x2="12" y2="19" />
            <line x1="5" y1="12" x2="19" y2="12" />
        </template>

        <template v-else-if="name === 'video'">
            <rect x="2" y="5" width="15" height="14" rx="2" />
            <polygon points="17 10 22 7 22 17 17 14 17 10" />
        </template>

        <template v-else-if="name === 'badge-check'">
            <path d="M12 2.5l2.4 1.8 3-.3.9 2.9 2.5 1.7-1.2 2.8 1.2 2.8-2.5 1.7-.9 2.9-3-.3L12 20.3l-2.4-1.8-3 .3-.9-2.9-2.5-1.7 1.2-2.8-1.2-2.8 2.5-1.7.9-2.9 3 .3L12 2.5z" />
            <path d="m8.8 11.6 2.1 2.1 4.4-4.4" />
        </template>

        <template v-else-if="name === 'send'">
            <line x1="22" y1="2" x2="11" y2="13" />
            <polygon points="22 2 15 22 11 13 2 9 22 2" />
        </template>

        <template v-else-if="name === 'bar-chart'">
            <line x1="18" y1="20" x2="18" y2="10" />
            <line x1="12" y1="20" x2="12" y2="4" />
            <line x1="6" y1="20" x2="6" y2="14" />
        </template>

        <template v-else-if="name === 'smartphone'">
            <rect x="6" y="2" width="12" height="20" rx="2.5" />
            <line x1="12" y1="18" x2="12.01" y2="18" />
        </template>

        <template v-else-if="name === 'message-square'">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </template>

        <template v-else-if="name === 'flag'">
            <path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z" />
            <line x1="4" y1="22" x2="4" y2="15" />
        </template>

        <template v-else-if="name === 'file-text'">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
        </template>

        <template v-else-if="name === 'chevron-down'">
            <polyline points="6 9 12 15 18 9" />
        </template>

        <template v-else-if="name === 'chevron-left'">
            <polyline points="15 18 9 12 15 6" />
        </template>

        <template v-else-if="name === 'chevron-right'">
            <polyline points="9 18 15 12 9 6" />
        </template>

        <template v-else-if="name === 'logout'">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
            <polyline points="16 17 21 12 16 7" />
            <line x1="21" y1="12" x2="9" y2="12" />
        </template>

        <template v-else-if="name === 'crown'">
            <path d="m2 6 5 5 5-7 5 7 5-5-2 13H4L2 6z" />
            <line x1="4" y1="22" x2="20" y2="22" />
        </template>

        <template v-else-if="name === 'gift'">
            <rect x="3" y="8" width="18" height="4" rx="1" />
            <path d="M12 8v13" />
            <path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7" />
            <path d="M7.5 8a2.5 2.5 0 0 1 0-5C10 3 12 8 12 8s2-5 4.5-5a2.5 2.5 0 0 1 0 5" />
        </template>

        <template v-else-if="name === 'share'">
            <circle cx="18" cy="5" r="3" />
            <circle cx="6" cy="12" r="3" />
            <circle cx="18" cy="19" r="3" />
            <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
            <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
        </template>

        <template v-else-if="name === 'layers'">
            <polygon points="12 2 2 7 12 12 22 7 12 2" />
            <polyline points="2 17 12 22 22 17" />
            <polyline points="2 12 12 17 22 12" />
        </template>

        <template v-else-if="name === 'user-plus'">
            <path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
            <circle cx="8.5" cy="7" r="4" />
            <line x1="20" y1="8" x2="20" y2="14" />
            <line x1="23" y1="11" x2="17" y2="11" />
        </template>

        <template v-else-if="name === 'compass'">
            <circle cx="12" cy="12" r="9" />
            <polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" />
        </template>

        <template v-else-if="name === 'ban'">
            <circle cx="12" cy="12" r="9" />
            <line x1="5.7" y1="5.7" x2="18.3" y2="18.3" />
        </template>

        <template v-else-if="name === 'headphones'">
            <path d="M3 18v-6a9 9 0 0 1 18 0v6" />
            <path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z" />
        </template>

        <template v-else-if="name === 'skip-back'">
            <polygon points="19 20 9 12 19 4 19 20" fill="currentColor" stroke="none" />
            <line x1="5" y1="19" x2="5" y2="5" stroke-width="2.2" />
        </template>

        <template v-else-if="name === 'skip-forward'">
            <polygon points="5 4 15 12 5 20 5 4" fill="currentColor" stroke="none" />
            <line x1="19" y1="5" x2="19" y2="19" stroke-width="2.2" />
        </template>

        <template v-else-if="name === 'shuffle'">
            <polyline points="16 3 21 3 21 8" />
            <line x1="4" y1="20" x2="21" y2="3" />
            <polyline points="21 16 21 21 16 21" />
            <line x1="15" y1="15" x2="21" y2="21" />
            <line x1="4" y1="4" x2="9" y2="9" />
        </template>

        <template v-else-if="name === 'repeat'">
            <polyline points="17 1 21 5 17 9" />
            <path d="M3 11V9a4 4 0 0 1 4-4h14" />
            <polyline points="7 23 3 19 7 15" />
            <path d="M21 13v2a4 4 0 0 1-4 4H3" />
        </template>

        <template v-else-if="name === 'repeat-one'">
            <polyline points="17 1 21 5 17 9" />
            <path d="M3 11V9a4 4 0 0 1 4-4h14" />
            <polyline points="7 23 3 19 7 15" />
            <path d="M21 13v2a4 4 0 0 1-4 4H3" />
            <path d="M11 10h1v4" stroke-width="2" />
        </template>

        <template v-else-if="name === 'list-plus'">
            <line x1="8" y1="6" x2="21" y2="6" />
            <line x1="8" y1="12" x2="21" y2="12" />
            <line x1="8" y1="18" x2="15" y2="18" />
            <line x1="3" y1="6" x2="3.01" y2="6" />
            <line x1="3" y1="12" x2="3.01" y2="12" />
            <line x1="19" y1="16" x2="19" y2="22" />
            <line x1="16" y1="19" x2="22" y2="19" />
        </template>

        <template v-else-if="name === 'folder-plus'">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
            <line x1="12" y1="11" x2="12" y2="17" />
            <line x1="9" y1="14" x2="15" y2="14" />
        </template>

        <template v-else-if="name === 'edit'">
            <path d="M12 20h9" />
            <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
        </template>

        <template v-else-if="name === 'youtube-play'">
            <rect x="2" y="5" width="20" height="14" rx="4" />
            <polygon points="10 9 15.5 12 10 15 10 9" fill="currentColor" stroke="none" />
        </template>

        <template v-else-if="name === 'external-link'">
            <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
            <polyline points="15 3 21 3 21 9" />
            <line x1="10" y1="14" x2="21" y2="3" />
        </template>

        <template v-else-if="name === 'more-horizontal'">
            <circle cx="5" cy="12" r="1.6" fill="currentColor" stroke="none" />
            <circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none" />
            <circle cx="19" cy="12" r="1.6" fill="currentColor" stroke="none" />
        </template>

        <template v-else-if="name === 'sun'">
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2" />
            <path d="M12 20v2" />
            <path d="m4.93 4.93 1.41 1.41" />
            <path d="m17.66 17.66 1.41 1.41" />
            <path d="M2 12h2" />
            <path d="M20 12h2" />
            <path d="m6.34 17.66-1.41 1.41" />
            <path d="m19.07 4.93-1.41 1.41" />
        </template>

        <template v-else-if="name === 'moon'">
            <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
        </template>

        <template v-else>
            <circle cx="12" cy="12" r="8" />
        </template>
    </svg>
</template>

<style scoped>
.ui-icon {
    display: inline-block;
    vertical-align: middle;
    flex-shrink: 0;
}
</style>
