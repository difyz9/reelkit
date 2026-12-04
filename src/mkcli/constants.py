"""Shared API paths and supported generation options."""

BASE_URL = "https://metaso.cn/api/minimax/v2"
RESOLUTIONS = ("480p", "768P", "1080p", "2K")
RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
VIDEO_MODELS = {
    "MiniMax-H3": (RESOLUTIONS, 30),
    "seedance-2.0-mini": (("480p", "720p"), 15),
    "seedance-2.0-fast": (("480p", "720p"), 15),
    "seedance-2.0": (("480p", "720p", "1080p", "4k"), 15),
    "seedance-2.5": (("480p", "720p", "1080p"), 30),
}
VIDEO_RESOLUTIONS = tuple(
    dict.fromkeys(
        resolution for resolutions, _ in VIDEO_MODELS.values() for resolution in resolutions
    )
)
ENDPOINTS = {
    "create": "video_generation",
    "optimize": "h3_context_ir",
    "regenerate": "video_regeneration",
    "image-create": "image_generation",
}
