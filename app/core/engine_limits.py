"""Centralized resource limits and allowlists for file pipeline and engines."""

MAX_FILE_SIZE_BYTES = 500 * 1024 * 1024          # 500 MB hard upload limit
MAX_UPLOAD_AGGREGATE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB per request
MAX_FILES_PER_REQUEST = 50

MAX_IMAGE_PIXELS = 150_000_000                   # ~150 MP
MAX_PDF_PAGES = 2_000
MAX_PDF_RENDER_PAGES = 500

MAX_ARCHIVE_MEMBERS = 1_000
MAX_ARCHIVE_EXPANDED_BYTES = 1 * 1024 * 1024 * 1024  # 1 GB
MAX_ARCHIVE_RATIO = 100                          # compressed vs expanded

MAX_SPREADSHEET_ROWS = 500_000
MAX_SPREADSHEET_COLS = 1_000
MAX_SPREADSHEET_SHEETS = 50

MAX_TEXT_READ_BYTES = 50 * 1024 * 1024           # 50 MB for read_text() calls
MAX_EMBEDDED_IMAGE_BYTES = 20 * 1024 * 1024      # 20 MB per embedded DOCX image
MAX_TOTAL_EMBEDDED_IMAGE_BYTES = 100 * 1024 * 1024  # 100 MB total embedded images

ALLOWED_ENCODINGS = {"utf-8", "utf-16", "latin-1", "ascii", "cp1252"}

FFMPEG_ALLOWED_AUDIO_CODECS = {
    "libmp3lame",
    "aac",
    "libvorbis",
    "flac",
    "pcm_s16le",
    "opus",
    "copy",
}
FFMPEG_ALLOWED_VIDEO_CODECS = {"libx264", "libx265", "libvpx-vp9", "copy"}

SUBPROCESS_TIMEOUT_SECONDS = 300

# Job manager bounds
MAX_QUEUED_JOBS = 100
MAX_JOB_RECORDS = 500
JOB_TTL_SECONDS = 3600
