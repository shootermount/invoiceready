"""Start InvoiceReady: python app.py"""
import os

import uvicorn

from backend.config import FRONTEND_DIST

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    if not FRONTEND_DIST.exists():
        print("Frontend is not built yet. Run: cd frontend && npm install && npm run build")
    print(f"InvoiceReady: http://127.0.0.1:{port}")
    uvicorn.run("backend.main:app", host="127.0.0.1", port=port)
