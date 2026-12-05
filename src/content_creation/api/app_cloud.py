"""Cloud-deployable FastAPI app: topics/workflow/scripts only, no clipper.

The clipper router depends on ffmpeg, faster-whisper, and a persistent ChromaDB
index, none of which fit a $0 free-tier host. Run the full app
(content_creation.api.app:app) locally when you need clipper endpoints.
"""

from content_creation.api.app import create_app

app = create_app(include_clipper=False)
