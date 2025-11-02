# ...existing code...captcha_solver.py............
import base64
from typing import Optional

from twocaptcha import TwoCaptcha

__all__ = ["solve_mstc_captcha"]


def solve_mstc_captcha(api_key: str, image_bytes: Optional[bytes] = None, site_key: Optional[str] = None,
                       page_url: Optional[str] = None, timeout: int = 120) -> str:
    """
    Solve an image captcha (provide image_bytes) or reCAPTCHA (provide site_key + page_url).
    Returns the solution token/text.
    NOTE: Set API_KEY in config.py before calling in production.
    """
    if not api_key or api_key.strip().upper().startswith("YOUR_"):
        raise RuntimeError(
            "2Captcha API key missing or looks like a placeholder. "
            "Set the MSTC_2CAPTCHA_KEY environment variable or update config.API_KEY with your 2Captcha key."
        )

    solver = TwoCaptcha(api_key, defaultTimeout=timeout)

    if image_bytes:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        result = solver.normal(base64=b64)
        return result.get("code")

    if site_key and page_url:
        result = solver.recaptcha(sitekey=site_key, url=page_url)
        return result.get("code")

    raise ValueError("Provide image_bytes for image captcha or site_key and page_url for reCAPTCHA.")
# ...existing code...