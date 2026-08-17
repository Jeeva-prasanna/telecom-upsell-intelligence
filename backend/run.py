"""
Development/production entrypoint.

    python run.py

NOTE ON SERVERS
---------------
The brief listed `waitress`. Waitress is a WSGI server and FastAPI is an ASGI
application, so waitress cannot serve this app directly. Uvicorn is the correct
equivalent and is what the FastAPI project itself recommends. For production on
Linux, run uvicorn behind gunicorn:

    gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000
"""

import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info",
    )
