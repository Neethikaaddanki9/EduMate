"""Launcher for EduMate – supports local development and Render/Railway cloud deployment."""

import os
import uvicorn

if __name__ == "__main__":
    env = os.getenv("EDUMATE_ENV", "development").strip().lower()
    default_host = "0.0.0.0" if (os.getenv("PORT") or env == "production") else "127.0.0.1"
    host = os.getenv("EDUMATE_HOST", default_host)
    port = int(os.getenv("PORT") or os.getenv("EDUMATE_PORT") or "8000")
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=False,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
