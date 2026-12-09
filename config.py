from sqlalchemy.engine.url import make_url
from urllib.parse import urlparse
import os


basedir = os.path.abspath(os.path.dirname(__file__))


def parse_url_with_defaults(url, default_scheme="http", default_port=5000):
    # Ensure the URL has a scheme, add the default if missing
    if "://" not in url:
        url = f"{default_scheme}://{url}"

    # Parse the URL
    parsed_url = urlparse(url)

    # Extract components with defaults
    scheme = parsed_url.scheme or default_scheme
    host_name = parsed_url.hostname or "localhost"

    # If scheme is https, default port to 443
    if scheme == "https" and parsed_url.port is None:
        port = 443
    else:
        port = parsed_url.port or default_port

    # Construct the full URL
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        full_url = f"{scheme}://{host_name}/"
    else:
        full_url = f"{scheme}://{host_name}:{port}/"

    return scheme, host_name, port, full_url


class Config:
    APP_NAME = os.environ.get("APP_NAME", "Gapps")
    APP_SUBTITLE = os.environ.get("APP_SUBTITLE", "")
    CR_YEAR = os.environ.get("CR_YEAR", "2025")
    VERSION = os.environ.get("VERSION", "1.0.0")

    scheme, host_name, port, full_url = parse_url_with_defaults(
        os.environ.get("HOST_NAME", "localhost")
    )
    HOST_NAME = full_url
    SCHEME = scheme
    PORT = port

    LOG_TYPE = os.environ.get("LOG_TYPE", "stream")
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
    ENABLE_GCP_LOGGING = os.environ.get("ENABLE_GCP_LOGGING", "false").lower() == "true"

    SECRET_KEY = os.environ.get("SECRET_KEY", "change_secret_key")
    SQLALCHEMY_COMMIT_ON_TEARDOWN = True
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_RECORD_QUERIES = False
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.googlemail.com")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_DEBUG = os.environ.get("MAIL_DEBUG", "false").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    BASE_DIR = basedir

    # Only allowed if email is configured as well - see "is_self_registration_enabled"
    ENABLE_SELF_REGISTRATION = (
        os.environ.get("ENABLE_SELF_REGISTRATION", "false").lower() == "true"
    )
    DOC_LINK = os.environ.get("DOC_LINK", "https://github.com/bmarsh9/gapps")
    DEFAULT_EMAIL = os.environ.get("DEFAULT_EMAIL", "admin@example.com")
    DEFAULT_PASSWORD = os.environ.get("DEFAULT_PASSWORD", "admin1234567")
    HELP_EMAIL = os.environ.get("HELP_EMAIL", DEFAULT_EMAIL)

    ENABLE_GOOGLE_AUTH = os.environ.get("ENABLE_GOOGLE_AUTH", "false").lower() == "true"
    ENABLE_MICROSOFT_AUTH = (
        os.environ.get("ENABLE_MICROSOFT_AUTH", "false").lower() == "true"
    )

    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")

    MICROSOFT_CLIENT_ID = os.environ.get("MICROSOFT_CLIENT_ID")
    MICROSOFT_CLIENT_SECRET = os.environ.get("MICROSOFT_CLIENT_SECRET")

    # Microsoft sign-in: set ADFS_SERVER (FQDN only, e.g. sts.example.com) to log in
    # against an on-prem ADFS. If it is empty the standard Entra ID / Azure AD
    # endpoints are used (MICROSOFT_TENANT_ID optional, defaults to "common").
    ADFS_SERVER = (
        (os.environ.get("ADFS_SERVER") or "")
        .strip()
        .replace("https://", "")
        .replace("http://", "")
        .strip("/")
    ) or None
    MICROSOFT_TENANT_ID = os.environ.get("MICROSOFT_TENANT_ID")
    # Users who sign in through OIDC (ADFS / Entra ID / Google) have had their
    # address verified by the identity provider, so they are not asked to confirm
    # it by email (the account is marked as confirmed at login). false = old behaviour.
    OIDC_SKIP_EMAIL_CONFIRM = (
        os.environ.get("OIDC_SKIP_EMAIL_CONFIRM", "true").lower() == "true"
    )

    # Security audit log (JSON Lines on disk, one file per UTC day:
    # audit-YYYY-MM-DD.log next to AUDIT_LOG_PATH). 0 retention = never delete locally.
    AUDIT_LOG_ENABLED = os.environ.get("AUDIT_LOG_ENABLED", "true").lower() == "true"
    AUDIT_LOG_PATH = os.environ.get("AUDIT_LOG_PATH", "/var/log/app/audit.log")
    AUDIT_LOG_RETENTION_DAYS = int(os.environ.get("AUDIT_LOG_RETENTION_DAYS", 90))
    # Important events are also shown on the GUI Logs page (namespace "audit").
    # AUDIT_GUI_EVENTS: comma list of "event" or "event:Model"; empty = built-in default.
    AUDIT_GUI_ENABLED = os.environ.get("AUDIT_GUI_ENABLED", "true").lower() == "true"
    AUDIT_GUI_EVENTS = os.environ.get("AUDIT_GUI_EVENTS")
    AUDIT_GUI_RETENTION_DAYS = int(os.environ.get("AUDIT_GUI_RETENTION_DAYS", 90))
    # Standard risk review rhythm in months per risk level ("level=months,...").
    # A new risk gets its next review date from this. A level that is left out
    # (or 0) gets no automatic date.
    RISK_REVIEW_INTERVALS = os.environ.get(
        "RISK_REVIEW_INTERVALS", "very high=3,high=6,low=12,very low=12"
    )
    # Risk reminder emails, sent by tools/send_risk_reminders.py (run it daily from cron).
    # RISK_REMINDER_TO / _CC: comma list of assignee, project_managers, tenant_owner,
    # risk_managers or fixed email addresses. FALLBACK_TO is used when TO is empty.
    RISK_REMINDER_DAYS_BEFORE = int(os.environ.get("RISK_REMINDER_DAYS_BEFORE", 7))
    RISK_REMINDER_OVERDUE_REPEAT_DAYS = int(
        os.environ.get("RISK_REMINDER_OVERDUE_REPEAT_DAYS", 7)
    )
    RISK_REMINDER_TO = os.environ.get("RISK_REMINDER_TO", "assignee")
    RISK_REMINDER_CC = os.environ.get("RISK_REMINDER_CC", "")
    RISK_REMINDER_FALLBACK_TO = os.environ.get("RISK_REMINDER_FALLBACK_TO", "risk_managers")
    # Never send reminders to these domains (and their subdomains). The default keeps
    # the fake users of the demo tenant (tools/seed_demo.py) from receiving mail.
    RISK_REMINDER_EXCLUDE_DOMAINS = os.environ.get(
        "RISK_REMINDER_EXCLUDE_DOMAINS", "demo.example.com"
    )
    # Exceptions (deviations). An exception can be valid for at most this many
    # months from approval (0 = no limit). "Expiring soon" is shown this many days
    # before the expiry date. Self approval (approving an exception you requested
    # yourself) is off by default - turn it on only for a one-person setup.
    # Expiry reminders use the RISK_REMINDER_* settings (recipients, days before,
    # repeat) and are sent by the same tools/send_risk_reminders.py run.
    EXCEPTION_MAX_VALIDITY_MONTHS = int(os.environ.get("EXCEPTION_MAX_VALIDITY_MONTHS", 12))
    EXCEPTION_EXPIRING_SOON_DAYS = int(os.environ.get("EXCEPTION_EXPIRING_SOON_DAYS", 30))
    EXCEPTION_ALLOW_SELF_APPROVAL = (
        os.environ.get("EXCEPTION_ALLOW_SELF_APPROVAL", "false").lower() == "true"
    )
    # Who approves which level: level=approver, approvers from low to high are
    # project_manager, riskmanager (shown as Security manager) and ciso. A higher
    # approver may also approve lower levels. Admins approve only when nobody
    # (other than the requester) holds the required role.
    EXCEPTION_APPROVERS = os.environ.get(
        "EXCEPTION_APPROVERS",
        "very high=ciso,high=ciso,low=riskmanager,very low=riskmanager",
    )
    EXCEPTION_REMINDERS_ENABLED = (
        os.environ.get("EXCEPTION_REMINDERS_ENABLED", "true").lower() == "true"
    )
    # Public address of the app, used for the links in the emails.
    APP_BASE_URL = os.environ.get("APP_BASE_URL", "")
    # Session timeouts, enforced by the server (app/utils/session_timeout.py).
    # Idle: logged out after this many minutes without a request. Absolute: logged
    # out this many hours after login, whatever the activity. 0 = off.
    SESSION_IDLE_TIMEOUT_MINUTES = float(os.environ.get("SESSION_IDLE_TIMEOUT_MINUTES", 30))
    SESSION_ABSOLUTE_TIMEOUT_HOURS = float(
        os.environ.get("SESSION_ABSOLUTE_TIMEOUT_HOURS", 4)
    )
    # Session cookie. SECURE defaults to on when HOST_NAME is https.
    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", str(scheme == "https")).lower() == "true"
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")

    # Strict-Transport-Security max-age in seconds when HOST_NAME is https (0 = off)
    HSTS_MAX_AGE = int(os.environ.get("HSTS_MAX_AGE", 31536000))

    # API tokens (/api/v1/token): longest lifetime in days, also for tokens asked
    # for with expiration=0 ("never"). 0 = no limit (not recommended)
    API_TOKEN_MAX_DAYS = float(os.environ.get("API_TOKEN_MAX_DAYS", 90))
    # Uploads (evidence files): largest request in MB, and the allowed file
    # extensions (comma list, "*" = any)
    UPLOAD_MAX_MB = float(os.environ.get("UPLOAD_MAX_MB", 50))
    MAX_CONTENT_LENGTH = int(UPLOAD_MAX_MB * 1024 * 1024) if UPLOAD_MAX_MB else None
    UPLOAD_ALLOWED_EXTENSIONS = os.environ.get(
        "UPLOAD_ALLOWED_EXTENSIONS",
        "pdf,doc,docx,xls,xlsx,ppt,pptx,odt,ods,odp,rtf,txt,md,csv,json,xml,yaml,yml,"
        "log,png,jpg,jpeg,gif,bmp,tif,tiff,webp,zip,7z,gz,tar,msg,eml,vsdx",
    )

    # Brute force protection: lock a local account for LOGIN_LOCK_MINUTES after
    # LOGIN_MAX_FAILED wrong passwords in a row (0 = off)
    LOGIN_MAX_FAILED = int(os.environ.get("LOGIN_MAX_FAILED", 10))
    LOGIN_LOCK_MINUTES = float(os.environ.get("LOGIN_LOCK_MINUTES", 15))

    # Browser libraries (app/utils/vendor_assets.py). local = served from
    # app/static/vendor (on-prem / air-gapped), cdn = loaded from ASSET_CDN_URL
    # with SRI hashes. Same versions either way (vendor/package.json).
    ASSET_MODE = os.environ.get("ASSET_MODE", "local").lower()
    ASSET_CDN_URL = os.environ.get("ASSET_CDN_URL", "https://cdn.jsdelivr.net/npm")
    # Content-Security-Policy header: off, report-only (violations only shown in
    # the browser console) or enforce
    CSP_MODE = os.environ.get("CSP_MODE", "report-only").lower()

    # Reverse proxies in front of gapps (IPs or networks, comma list). Their
    # X-Forwarded-For / X-Forwarded-Proto are used, read from the right
    # (app/utils/client_ip.py). Empty = AUDIT_TRUST_FORWARDED_FOR below applies.
    TRUSTED_PROXIES = os.environ.get("TRUSTED_PROXIES", "")
    AUDIT_TRUST_FORWARDED_FOR = (
        os.environ.get("AUDIT_TRUST_FORWARDED_FOR", "true").lower() == "true"
    )

    UPLOAD_FOLDER = os.environ.get(
        "UPLOAD_FOLDER", os.path.join(basedir, "app/files/reports")
    )
    FRAMEWORK_FOLDER = os.environ.get(
        "FRAMEWORK_FOLDER", os.path.join(basedir, "app/files/base_controls")
    )
    POLICY_FOLDER = os.environ.get(
        "POLICY_FOLDER", os.path.join(basedir, "app/files/base_policies")
    )
    EVIDENCE_FOLDER = os.environ.get(
        "EVIDENCE_FOLDER", os.path.join(basedir, "app/files/evidence")
    )
    UPLOAD_EXTENSIONS = os.environ.get(
        "UPLOAD_EXTENSIONS", [".csv", ".jpg", ".png", ".pdf"]
    )

    STORAGE_PROVIDERS = ["local", "s3", "gcs"]

    # GCS storage backend
    STORAGE_METHOD = os.environ.get("STORAGE_METHOD", "local")
    GCS_BUCKET = os.environ.get("GCS_BUCKET")
    GOOGLE_CLOUD_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT")
    GOOGLE_APPLICATION_CREDENTIALS = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")

    # AWS storage backend
    AWS_BUCKET = os.environ.get("AWS_BUCKET")
    AWS_ACCESS_KEY = os.environ.get("AWS_ACCESS_KEY")
    AWS_SECRET_KEY = os.environ.get("AWS_SECRET_KEY")
    AWS_REGION = os.environ.get("AWS_REGION")

    # AI
    LLM_ENABLED = os.environ.get("LLM_ENABLED", "false").lower() == "true"
    LLM_NAME = os.environ.get("LLM_NAME")
    LLM_TOKEN = os.environ.get("LLM_TOKEN")

    # Integrations
    INTEGRATIONS_BASE_URL = os.environ.get("INTEGRATIONS_BASE_URL", "http://localhost:8080")
    INTEGRATIONS_TOKEN = os.environ.get("INTEGRATIONS_TOKEN", "changeme")

    # Expose certain env vars in front end (DO NOT PLACE SENSITIVE VARS)
    # Use csv (e.g. storage_method,gcs_bucket)
    DEBUG_ENV_VARS = (
        os.environ.get("DEBUG_ENV_VARS", "STORAGE_METHOD").upper().split(",")
    )

    LAYOUT = {
        "header": True,
        "footer": False,
        "sidebar": True,
        "second-panel": True,
        "settings-panel": False,
        "sidebar-open": False,
        "y-padding": "py-2 pt-3",
        "x-padding": "px-6 md:px-8 lg:px-10",
        "header-padding": "3",
        "container": False,
        "2xl-breakpoint": False,
        "xl-breakpoint": False,
        "lg-breakpoint": False,
        "hide-app-name": False,
        "header-border": True,
        "fixed-header": True,
    }

    """
    Do not store sensitive data in feature flags.
    Frontend uses $store.currentUser.featureFlags.flag_name
    Backend uses current_app.config["FEATURE_FLAGS"][flag_name]
    # e.g. feature_flag_name=true
    """
    FEATURE_FLAGS = {
        key[len("feature_") :].lower(): value.lower() in ("1", "true", "yes", "on")
        for key, value in os.environ.items()
        if key.lower().startswith("feature_")
    }

    @staticmethod
    def init_app(app):
        pass


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("SQLALCHEMY_DATABASE_URI") or "postgresql://db1:db1@postgres/db1"
    )
    url = make_url(SQLALCHEMY_DATABASE_URI)
    POSTGRES_HOST = url.host
    POSTGRES_USER = url.username
    POSTGRES_PASSWORD = url.password
    POSTGRES_DB = url.database


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("SQLALCHEMY_DATABASE_URI") or "postgresql://db1:db1@postgres/db1"
    )
    url = make_url(SQLALCHEMY_DATABASE_URI)
    POSTGRES_HOST = url.host
    POSTGRES_USER = url.username
    POSTGRES_PASSWORD = url.password
    POSTGRES_DB = url.database


class TestingConfig(Config):
    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("SQLALCHEMY_DATABASE_URI") or "postgresql://db1:db1@postgres/db1"
    )
    url = make_url(SQLALCHEMY_DATABASE_URI)
    POSTGRES_HOST = url.host
    POSTGRES_USER = url.username
    POSTGRES_PASSWORD = url.password
    POSTGRES_DB = url.database
    WTF_CSRF_ENABLED = False


config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "default": ProductionConfig,
}
