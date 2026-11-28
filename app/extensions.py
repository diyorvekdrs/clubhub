"""Flask extensions, created here and attached to the app in create_app()."""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_talisman import Talisman
from flask_wtf.csrf import CSRFProtect

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "warning"

csrf = CSRFProtect()

# Limits are per client IP. Render puts the real client IP in X-Forwarded-For,
# which ProxyFix (in create_app) turns into request.remote_addr.
limiter = Limiter(key_func=get_remote_address, default_limits=["300 per hour"])

talisman = Talisman()
