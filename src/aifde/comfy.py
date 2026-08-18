from __future__ import annotations

import httpx


class ComfyUIClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 8188, timeout: float = 3.0) -> None:
        self.base = f"http://{host}:{port}"
        self.timeout = timeout

    def ping(self) -> dict:
        try:
            response = httpx.get(f"{self.base}/system_stats", timeout=self.timeout)
            if response.status_code >= 400:
                return {"ok": False, "error": f"HTTP {response.status_code}"}
            return {"ok": True, "stats": response.json()}
        except httpx.HTTPError as exc:
            return {"ok": False, "error": str(exc)}
